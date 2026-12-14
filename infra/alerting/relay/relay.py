import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import time
from collections import OrderedDict
from concurrent.futures import Future
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from alert_charts import chart_for_alerts

def channel_path():
    channel = os.environ["DISCORD_CHANNEL_ID"]
    if not re.fullmatch(r"\d{17,20}", channel):
        raise ValueError("Invalid Discord channel")
    return f"/api/v10/channels/{channel}/messages"


STATES = ("firing", "resolved")
MAX_BODY = 4 * 1024 * 1024
CONTENT_LIMIT = 2000
SUPPRESS_EMBEDS = 1 << 2
DASHBOARDS = {
    "partner-alerts": "factory-alerting",
    "partner-overview": "fleet-overview",
    "partner-power": "power-operations",
    "partner-materials": "material-balance-and-shortages",
    "partner-stock": "inventory-and-stock",
    "partner-logistics": "logistics-and-resource-flow",
}


def dashboard_uid(alert, annotations):
    uid = annotations.get("__dashboardUid__", "")
    if uid not in DASHBOARDS:
        url = alert.get("dashboardURL")
        if not isinstance(url, str):
            return "partner-alerts"
        match = re.fullmatch(r"(?:https?://[^/?#]+)?/d/([\w-]+)(?:[/?#].*)?", url)
        uid = match[1] if match else ""
    return uid if uid in DASHBOARDS else "partner-alerts"


def plain(value):
    # Keep alert text on one line and neutralize mention and markdown syntax.
    value = " ".join(value.split()).replace("@", "@\u200b")
    return re.sub(r"([\\`*_~|<>\[\]])", r"\\\1", value)


def units(value):
    return len(value.encode("utf-16-le")) // 2


def clip(value, limit):
    raw = value.encode("utf-16-le")
    if len(raw) <= limit * 2:
        return value
    return raw[:(limit - 1) * 2].decode("utf-16-le", errors="ignore").rstrip() + "…"


COLORS = {"firing": 0xDA4545, "resolved": 0x349868}


def alert_details(labels):
    parts = []
    for caption, keys in (("Grid", ("circuit_id", "circuit")), ("Item", ("item_name", "item")),
                          ("Train", ("train_name", "train"))):
        value = next((labels[k] for k in keys if labels.get(k)), "")
        if caption == "Train" and not value and labels.get("category") == "logistics":
            value = labels.get("name", "")
        if value:
            parts.append(f"{caption} {plain(value)}")
    if labels.get("severity"):
        parts.append(plain(labels["severity"].capitalize()))
    return " · ".join(parts)


@dataclass
class Notification:
    rich: dict
    markdown: dict
    sections: list[tuple[str, list]]


def section_rows(state, alerts):
    names = {a.get("labels", {}).get("alertname") or "Factory alert" for a in alerts}
    shared_name = len(names) == 1
    heading = state.upper()
    if len(alerts) > 1:
        heading += f" ({len(alerts)})"
    if shared_name:
        heading += " · " + plain(names.pop())
    rows = []
    for alert in alerts:
        labels = alert.get("labels", {})
        subject = alert_details(labels)
        if not shared_name:
            name = plain(labels.get("alertname") or "Factory alert")
            subject = " · ".join(filter(None, (name, subject)))
        summary = plain(alert.get("annotations", {}).get("summary", ""))
        rows.append("\n".join(filter(None, (f"**{subject}**" if subject else "", summary))))
    return clip(heading, 256), rows


def fit_rows(rows, budget):
    full = "\n\n".join(rows).strip()
    if units(full) <= budget:
        return full
    shown = []
    for i, row in enumerate(rows):
        left = len(rows) - i - 1
        suffix = f"\n… {left} more" if left else ""
        separator = 2 if shown else 0
        room = budget - separator - units(suffix)
        if room < 1 or (shown and units(row) > room):
            return "\n\n".join(shown) + f"\n… {left + 1} more"
        text = clip(row, room)
        shown.append(text)
        if text != row:
            if left:
                return "\n\n".join(shown) + suffix
            break
        budget -= separator + units(text)
    return "\n\n".join(shown)


def render_sections(sections, budget, section_limit):
    # Share space between states and let a larger section use the smaller one's spare room.
    sizes = [min(section_limit, sum(units(row) for row in rows) + 2 * (len(rows) - 1))
             for _, _, rows in sections]
    budgets = sizes.copy()
    for index, i in enumerate(sorted(range(len(sizes)), key=sizes.__getitem__)):
        budgets[i] = min(sizes[i], budget // (len(sizes) - index))
        budget -= budgets[i]
    return [fit_rows(rows, room) for (_, _, rows), room in zip(sections, budgets)]


def fields(value):
    if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
        raise ValueError("invalid labels or annotations")
    return value


def discord_message(group):
    if not isinstance(group, dict) or group.get("status") not in STATES:
        raise ValueError("invalid group status")
    alerts = group.get("alerts")
    if not isinstance(alerts, list) or not alerts:
        raise ValueError("empty alert group")
    omitted = group.get("truncatedAlerts", 0)
    if type(omitted) is not int or not 0 <= omitted < 2**63:
        raise ValueError("invalid truncatedAlerts")
    by_state = {state: [] for state in STATES}
    dashboards = set()
    for alert in alerts:
        if not isinstance(alert, dict) or alert.get("status") not in STATES:
            raise ValueError("invalid alert status")
        by_state[alert["status"]].append(alert)
        fields(alert.get("labels", {}))
        dashboards.add(dashboard_uid(alert, fields(alert.get("annotations", {}))))

    uid = dashboards.pop() if len(dashboards) == 1 else "partner-alerts"
    url = f"http://localhost:3030/d/{uid}/{DASHBOARDS[uid]}"
    link = f"[Open dashboard]({url})"
    sections = [(state, *section_rows(state, members)) for state, members in by_state.items() if members]
    titles_size = sum(units(title) for _, title, _ in sections)
    note = f"{omitted} more omitted by Grafana" if omitted else ""
    rich_rows = render_sections(sections, 6000 - titles_size - units(note), 4096)
    embeds = []
    for (state, title, _), description in zip(sections, rich_rows):
        embed = {"color": COLORS[state], "title": title}
        if description:
            embed["description"] = description
        embeds.append(embed)
    embeds[0]["url"] = url
    if note:
        embeds[-1]["footer"] = {"text": note}

    # Budget the fallback independently of the larger native embed limits.
    tail = "\n".join(filter(None, (note, link)))
    fixed = titles_size + 5 * len(sections) + 2 * len(sections) + units(tail)
    plain_rows = render_sections(sections, CONTENT_LIMIT - fixed, CONTENT_LIMIT)
    blocks = [f"**{title}**\n{body}".rstrip() for (_, title, _), body in zip(sections, plain_rows)]
    mentions = {"parse": []}
    return Notification(
        {"embeds": embeds, "allowed_mentions": mentions},
        {"content": "\n\n".join([*blocks, tail]), "allowed_mentions": mentions, "flags": SUPPRESS_EMBEDS},
        [(state, by_state[state]) for state, _, _ in sections],
    )


def delivery_key(group):
    group_key = group.get("groupKey")
    if not isinstance(group_key, str) or not group_key:
        return None
    instances = []
    for alert in group["alerts"]:
        identity = tuple(alert.get(k, "") for k in ("fingerprint", "status", "startsAt", "endsAt"))
        if not identity[0] or not all(isinstance(v, str) for v in identity):
            return None
        instances.append(identity)
    identity = json.dumps([group_key, sorted(instances)], separators=(",", ":"))
    return hashlib.sha256(identity.encode()).digest()


class DeliveryCache:
    def __init__(self, ttl=30, capacity=1024, clock=time.monotonic):
        self.ttl = ttl
        self.capacity = capacity
        self.clock = clock
        self.lock = Lock()
        self.delivered = OrderedDict()
        self.pending = {}

    def deliver(self, key, send, message):
        if key is None:
            return send(message)
        with self.lock:
            now = self.clock()
            while self.delivered and next(iter(self.delivered.values())) <= now:
                self.delivered.popitem(last=False)
            if key in self.delivered:
                return 204, None
            future = self.pending.get(key)
            leader = future is None
            if leader:
                if len(self.pending) >= self.capacity:
                    return 503, "1"
                future = self.pending[key] = Future()
        if not leader:
            return future.result()
        try:
            result = send(message)
        except BaseException as error:
            with self.lock:
                del self.pending[key]
                future.set_exception(error)
            raise
        with self.lock:
            if 200 <= result[0] < 300:
                self.delivered[key] = self.clock() + self.ttl
                if len(self.delivered) > self.capacity:
                    self.delivered.popitem(last=False)
            del self.pending[key]
            future.set_result(result)
        return result


deliveries = DeliveryCache()


def chart_payload(notification):
    # Called by the delivery cache leader so a burst of duplicates renders only once.
    embeds = []
    attachments = []
    files = []
    for source, (state, alerts) in zip(notification.rich["embeds"], notification.sections, strict=True):
        embed = source.copy()
        embeds.append(embed)
        try:
            png = chart_for_alerts(state, alerts)
            if not isinstance(png, bytes) or not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("invalid chart")
            if len(png) > 10 * 1024 * 1024:
                raise ValueError("oversized chart")
        except Exception as error:
            # A renderer failure must not interrupt delivery of the underlying alert.
            print(f"{state} chart unavailable ({type(error).__name__})", flush=True)
            continue
        filename = f"{state}.png"
        embed["image"] = {"url": f"attachment://{filename}"}
        attachments.append({"id": len(files), "filename": filename})
        files.append((filename, png))
    payload = {**notification.rich, "embeds": embeds}
    if attachments:
        payload["attachments"] = attachments
    return payload, files


def request_body(message, files):
    payload = json.dumps(message).encode()
    if not files:
        return payload, "application/json"
    boundary = secrets.token_hex(24)
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
        'Content-Type: application/json\r\n\r\n'.encode(),
        payload,
    ]
    for index, (filename, png) in enumerate(files):
        header = (f'\r\n--{boundary}\r\nContent-Disposition: form-data; '
                  f'name="files[{index}]"; filename="{filename}"\r\nContent-Type: image/png\r\n\r\n')
        parts.extend([header.encode(), png])
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def post_message(message, files=()):
    body, content_type = request_body(message, files)
    conn = http.client.HTTPSConnection("discord.com", timeout=8)
    try:
        conn.request("POST", channel_path(), body, headers={
            "Authorization": "Bot " + os.environ["DISCORD_BOT_TOKEN"],
            "Content-Type": content_type,
            "User-Agent": "DiscordBot (https://discord.com/developers/docs, 1.0)",
        })
        response = conn.getresponse()
        code = None
        if response.status in (400, 403):
            try:
                error = json.loads(response.read(16384))
                if isinstance(error, dict):
                    code = error.get("code")
            except (ValueError, RecursionError):
                pass
        return response.status, response.getheader("Retry-After"), code
    finally:
        conn.close()


def send_discord(notification):
    payload, files = chart_payload(notification)
    status, retry_after, code = post_message(payload, files)
    # An embed-only POST can be rejected as empty if Discord strips its embeds.
    if (status, code) in ((403, 50013), (400, 50006)):
        status, retry_after, _ = post_message(notification.markdown)
    return status, retry_after


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def reply(self, status, retry_after=None):
        self.send_response_only(status)
        self.send_header("Content-Length", "0")
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        if retry_after:
            self.send_header("Retry-After", retry_after)
        self.end_headers()
        print(f"relay HTTP {status}", flush=True)

    def do_POST(self):
        if self.path != "/alerts":
            return self.reply(404)
        auth = self.headers.get("Authorization", "").split()
        if len(auth) != 2 or auth[0].lower() != "bearer" or not hmac.compare_digest(
            auth[1].encode(), os.environ["ALERT_RELAY_TOKEN"].encode()
        ):
            return self.reply(401)
        if self.headers.get("Transfer-Encoding"):
            return self.reply(411)
        try:
            length = int(self.headers.get("Content-Length", ""))
            if length < 1:
                return self.reply(400)
            if length > MAX_BODY:
                return self.reply(413)
            group = json.loads(self.rfile.read(length))
            message = discord_message(group)
            key = delivery_key(group)
        except (ValueError, RecursionError):
            return self.reply(400)
        try:
            status, retry_after = deliveries.deliver(key, send_discord, message)
        except TimeoutError:
            return self.reply(504)
        except (OSError, http.client.HTTPException):
            return self.reply(502)
        return self.reply(204 if 200 <= status < 300 else status, retry_after)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9095), Handler).serve_forever()

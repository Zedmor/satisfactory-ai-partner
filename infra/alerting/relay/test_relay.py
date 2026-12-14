import base64
import copy
import http.client
import json
import threading
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
from unittest.mock import Mock, patch

import relay


# A binary 1x1 PNG fixture. Check actual MIME part bytes at the HTTP boundary.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMwaY8EAAIHARVe/WUOAAAAAElFTkSuQmCC"
)


def decode_request(call):
    body = call.args[2]
    content_type = call.kwargs["headers"]["Content-Type"]
    if content_type == "application/json":
        return json.loads(body), []
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\n\r\n".encode() + body
    )
    parts = list(message.iter_parts())
    assert parts[0].get_param("name", header="Content-Disposition") == "payload_json"
    assert parts[0].get_content_type() == "application/json"
    payload = json.loads(parts[0].get_payload(decode=True))
    files = [(p.get_param("name", header="Content-Disposition"), p.get_filename(),
              p.get_content_type(), p.get_payload(decode=True)) for p in parts[1:]]
    return payload, files


def group():
    return {"groupKey": "factory:power", "status": "resolved", "alerts": [{
        "fingerprint": "abc", "status": "resolved", "startsAt": "start", "endsAt": "end",
        "labels": {"alertname": "Grid fuse", "category": "power", "severity": "critical",
                   "circuit_id": "1", "url": "private", "grafana_folder": "folder", "service": "route"},
        "annotations": {"summary": "The fuse has recovered. " * 10},
        "dashboardURL": "http://upstream:3000/d/partner-power/untrusted?orgId=2",
    }]}


class Formatting(unittest.TestCase):
    def test_dashboard_labels_and_summary(self):
        data = group()
        data["alerts"][0]["annotations"]["summary"] += "@everyone"
        message = relay.discord_message(data)
        embed, = message.rich["embeds"]
        content = message.markdown["content"]
        url = "http://localhost:3030/d/partner-power/power-operations"
        self.assertEqual(embed["url"], url)
        self.assertEqual(embed["title"], "RESOLVED · Grid fuse")
        self.assertEqual(embed["color"], relay.COLORS["resolved"])
        self.assertNotIn("flags", message.rich)
        self.assertTrue(content.endswith(f"[Open dashboard]({url})"))
        for body in (embed["description"], content):
            self.assertIn("The fuse has recovered. " * 10, body)
            self.assertIn("**Grid 1 · Critical**", body)
            for hidden in ("service=", "grafana_folder=", "category=", "url=", "upstream", "untrusted", "@everyone"):
                self.assertNotIn(hidden, body)
        self.assertEqual(message.markdown["flags"], 4)
        for payload in (message.rich, message.markdown):
            self.assertEqual(payload["allowed_mentions"], {"parse": []})

    def test_mixed(self):
        data = group()
        second = copy.deepcopy(data["alerts"][0])
        second.update(status="firing", dashboardURL="/d/partner-materials/ignored")
        second["labels"] = {"alertname": "Production shortfall", "item_name": "Iron plate"}
        second["annotations"]["summary"] = "Demand exceeds output."
        data["alerts"].append(second)
        message = relay.discord_message(data)
        firing, resolved = message.rich["embeds"]
        self.assertEqual(firing["title"], "FIRING · Production shortfall")
        self.assertEqual(firing["description"], "**Item Iron plate**\nDemand exceeds output.")
        self.assertIn("/d/partner-alerts/", firing["url"])
        self.assertNotIn("url", resolved)
        self.assertNotEqual(firing["color"], resolved["color"])
        self.assertEqual(resolved["title"], "RESOLVED · Grid fuse")
        self.assertIn(firing["description"], message.markdown["content"])
        self.assertIn(resolved["description"], message.markdown["content"])

    def test_group_budget(self):
        data = group()
        alert = data["alerts"][0]
        alert["labels"].update(category="logistics", name="Express", item_name="Iron")
        alert["dashboardURL"] = "https://invalid.example/d/untrusted"
        data["alerts"] = [alert] * 9
        alert["annotations"]["summary"] = "ok"
        self.assertEqual(relay.discord_message(data).markdown["content"].count("Train Express"), 9)
        alert["annotations"]["summary"] = "🚂" * 2000
        data["truncatedAlerts"] = 2
        for mixed in (False, True):
            if mixed:
                data["alerts"].append(dict(alert, status="firing"))
            message = relay.discord_message(data)
            embeds = message.rich["embeds"]
            total = 0
            for embed in embeds:
                description = embed["description"]
                self.assertIn("Item Iron · Train Express", description)
                self.assertLessEqual(relay.units(description), 4096)
                total += sum(relay.units(v) for v in (description, embed["title"], embed.get("footer", {}).get("text", "")))
            self.assertEqual(embeds[-1]["footer"]["text"], "2 more omitted by Grafana")
            self.assertIn("… 8 more", embeds[-1]["description"])
            self.assertLessEqual(total, 6000)
            content = message.markdown["content"]
            self.assertIn("2 more omitted by Grafana", content)
            self.assertLessEqual(relay.units(content), 2000)

    def test_summary_exceeding_plaintext_limit(self):
        data = group()
        data["alerts"][0]["annotations"]["summary"] = "x" * 3500
        message = relay.discord_message(data)
        self.assertIn("x" * 3500, message.rich["embeds"][0]["description"])
        self.assertLessEqual(relay.units(message.markdown["content"]), 2000)


class DiscordDelivery(unittest.TestCase):
    def deliver(self, responses, data=None, render=None):
        connection = Mock()
        upstream = []
        for status, code, retry in responses:
            response = Mock(status=status)
            response.read.return_value = json.dumps({"code": code}).encode()
            response.getheader.return_value = retry
            upstream.append(response)
        connection.getresponse.side_effect = upstream
        with patch.object(http.client, "HTTPSConnection", return_value=connection), \
             patch.object(relay, "chart_for_alerts", side_effect=render, return_value=PNG) as chart, \
             patch.dict(relay.os.environ, DISCORD_BOT_TOKEN="offline", DISCORD_CHANNEL_ID="1"*18):
            result = relay.send_discord(relay.discord_message(data or group()))
        return result, [decode_request(call) for call in connection.request.call_args_list], chart

    def test_embed_and_fallback(self):
        for error in ((403, 50013, None), (400, 50006, None)):
            result, posts, _ = self.deliver([error, (200, None, None)])
            self.assertEqual(result, (200, None))
            (rich, files), (fallback, fallback_files) = posts
            self.assertEqual(len(files), 1)
            self.assertEqual(fallback_files, [])
            self.assertNotIn("attachments", fallback)
            self.assertIn("embeds", rich)
            self.assertNotIn("embeds", fallback)
            self.assertIn("The fuse has recovered.", fallback["content"])

    def test_mixed_multipart(self):
        data = group()
        resolved = data["alerts"][0]
        firing = dict(resolved, status="firing")
        data["alerts"].append(firing)
        result, posts, chart = self.deliver([(200, None, None)], data)
        self.assertEqual(result, (200, None))
        self.assertEqual([call.args for call in chart.call_args_list],
                         [("firing", [firing]), ("resolved", [resolved])])
        (payload, files), = posts
        for index, state in enumerate(("firing", "resolved")):
            name = state + ".png"
            self.assertEqual(files[index], (f"files[{index}]", name, "image/png", PNG))
            self.assertEqual(payload["attachments"][index], {"id": index, "filename": name})
            self.assertEqual(payload["embeds"][index]["image"], {"url": "attachment://" + name})
        self.assertEqual(payload["allowed_mentions"], {"parse": []})

    def test_render_failure_keeps_alert(self):
        result, posts, _ = self.deliver([(200, None, None)], render=RuntimeError("chart unavailable"))
        self.assertEqual(result, (200, None))
        (payload, files), = posts
        self.assertEqual(files, [])
        self.assertNotIn("image", payload["embeds"][0])
        self.assertNotIn("attachments", payload)
        self.assertIn("The fuse has recovered.", payload["embeds"][0]["description"])

    def test_errors_and_retry_after(self):
        for status, code, retry in ((200, None, None), (400, 50035, None), (403, 50001, None),
                                    (429, None, "5"), (503, None, "3")):
            result, posts, _ = self.deliver([(status, code, retry)])
            self.assertEqual(result, (status, retry))
            self.assertEqual(len(posts), 1)
        result, posts, _ = self.deliver([(403, 50013, None), (429, None, "8")])
        self.assertEqual(result, (429, "8"))
        self.assertEqual(len(posts), 2)


class Deduplication(unittest.TestCase):
    def test_identity(self):
        data = group()
        data["alerts"].append(dict(data["alerts"][0], fingerprint="def"))
        original = relay.delivery_key(data)
        data["alerts"].reverse()
        self.assertEqual(relay.delivery_key(data), original)
        for field in ("fingerprint", "status", "startsAt", "endsAt", "groupKey"):
            changed = copy.deepcopy(data)
            target = changed if field == "groupKey" else changed["alerts"][0]
            target[field] = "changed"
            self.assertNotEqual(relay.delivery_key(changed), original)
        del data["alerts"][0]["fingerprint"]
        self.assertIsNone(relay.delivery_key(data))

    def test_retries_ttl_and_capacity(self):
        clock = Mock(return_value=0)
        cache = relay.DeliveryCache(clock=clock, capacity=2)
        send = Mock(side_effect=[TimeoutError(), (429, "9"), (200, None), (200, None),
                                 (200, None), (200, None)])
        with self.assertRaises(TimeoutError):
            cache.deliver("a", send, {})
        self.assertEqual(cache.deliver("a", send, {}), (429, "9"))
        self.assertEqual(cache.deliver("a", send, {}), (200, None))
        clock.return_value = 29
        self.assertEqual(cache.deliver("a", send, {}), (204, None))
        clock.return_value = 30
        self.assertEqual(cache.deliver("a", send, {}), (200, None))
        for key in ("b", "c"):
            cache.deliver(key, send, {})
        self.assertEqual(list(cache.delivered), ["b", "c"])
        self.assertEqual(send.call_count, 6)

    def test_overlapping_http_requests(self):
        # Block the fake Discord response until the duplicate HTTP handler is waiting.
        waiter = threading.Event()

        class ObservedFuture(Future):
            def result(self, timeout=None):
                waiter.set()
                return super().result(timeout=5)

        def fake_discord(message, files):
            self.assertTrue(waiter.wait(5))
            return 200, None, None

        server = relay.ThreadingHTTPServer(("127.0.0.1", 0), relay.Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def post():
            conn = http.client.HTTPConnection(*server.server_address, timeout=8)
            try:
                conn.request("POST", "/alerts", json.dumps(group()), {"Authorization": "Bearer offline"})
                return conn.getresponse().status
            finally:
                conn.close()

        with patch.dict(relay.os.environ, ALERT_RELAY_TOKEN="offline"), \
             patch.object(relay, "Future", ObservedFuture), \
             patch.object(relay, "deliveries", relay.DeliveryCache()), \
             patch.object(relay, "chart_for_alerts", return_value=PNG) as chart, \
             patch.object(relay, "post_message", side_effect=fake_discord) as send, \
             ThreadPoolExecutor(2) as pool:
            requests = [pool.submit(post) for _ in range(2)]
            self.assertEqual([r.result(timeout=10) for r in requests], [204, 204])
            self.assertEqual(post(), 204)
            send.assert_called_once()
            chart.assert_called_once_with("resolved", group()["alerts"])

"""Connect this PC's monitoring stack to its Discord alert channel."""
import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import URLError
from urllib.request import Request, urlopen

STACK = Path(__file__).resolve().parents[1] / "references/satisfactory-monitoring"
def destination():
    lines = (STACK.parents[1] / "bridge/.env").read_text().splitlines()
    values = dict(line.split("=", 1) for line in lines if "=" in line)
    keys = ("DISCORD_CHANNEL_ID", "DISCORD_GUILD_ID")
    if not all(re.fullmatch(r"[0-9]{17,20}", values.get(k, "")) for k in keys):
        raise SystemExit("Set DISCORD_CHANNEL_ID and DISCORD_GUILD_ID in bridge/.env")
    return (values[k] for k in keys)


def main():
    CHANNEL, GUILD = destination()
    env = STACK / ".env"
    if not env.is_file():
        raise SystemExit("Configure the monitoring .env before connecting alerts.")
    if "FRM_HOST=fakeserver" in env.read_text().splitlines():
        print("Monitoring uses sample data. Enabling this webhook routes demo power alerts to Discord.")
    webhook = getpass.getpass("Discord channel webhook URL (hidden): ").strip()
    if not re.fullmatch(r"https://discord\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+", webhook):
        raise SystemExit("Expected a Discord incoming webhook URL.")
    try:
        with urlopen(Request(webhook, headers={"User-Agent": "SatisfactoryPartner/1.0"}), timeout=10) as response:
            info = json.load(response)
    except (URLError, ValueError):
        raise SystemExit("Discord webhook lookup failed. Check the URL and connection.") from None
    if info.get("channel_id") != CHANNEL or info.get("guild_id") != GUILD:
        raise SystemExit("Webhook belongs to a different channel or server.")
    lines = [line for line in env.read_text().splitlines() if not line.startswith("DISCORD_WEBHOOK=")]
    with tempfile.NamedTemporaryFile(mode="w", dir=STACK, delete=False) as output:
        output.write("\n".join([*lines, "DISCORD_WEBHOOK=" + webhook, ""]))
    os.replace(output.name, env)
    subprocess.run(["docker", "compose", "up", "-d", "--force-recreate",
                    "alertmanager-config", "alertmanager"], cwd=STACK, check=True)


if __name__ == "__main__":
    main()

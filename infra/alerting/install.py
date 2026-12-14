"""Install native factory alerts into the running Grafana organization."""
import argparse
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONTACT = "Factory Discord"
CONTACT_UID = "sf-discord-relay"

def env_value(file, key):
    for line in file.read_text().splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    raise ValueError(f"Missing {key} in {file.name}")

class Grafana:
    def __init__(self):
        self.session = requests.Session()
        self.session.auth = ("admin", env_value(REPO / "references/satisfactory-monitoring/.env",
                                               "GF_SECURITY_ADMIN_PASSWORD"))
        self.session.headers["X-Disable-Provenance"] = "true"

    def call(self, method, resource, data=None):
        response = self.session.request(method, "http://localhost:3030/api/" + resource,
                                        json=data, timeout=20)
        if not response.ok:
            # A failed contact-point request may include secret fields.
            message = '' if 'contact-point' in resource else response.text[:400]
            raise RuntimeError(f"{method} {resource}: HTTP {response.status_code} {message}")
        return response.json() if response.content else None

    def factory_folder(self):
        return next(f["uid"] for f in self.call("GET","folders") if f["title"] == "Factory operations")

    def put_rule(self, rule, known):
        path = "v1/provisioning/alert-rules"
        if rule["uid"] in known:
            self.call("PUT", path + "/" + rule["uid"], rule)
        else:
            self.call("POST", path, rule)

def configure_notifications(api, refresh_secret=False):
    contact = {
        "uid":CONTACT_UID, "name":CONTACT, "type":"webhook", "disableResolveMessage":False,
        "settings":{"url":"http://partner-alert-relay:9095/alerts","httpMethod":"POST",
                    "authorization_scheme":"Bearer",
                    "authorization_credentials":env_value(HERE / ".env","ALERT_RELAY_TOKEN")}}
    path = "v1/provisioning/contact-points"
    known = api.call("GET", path)
    current = next((c for c in known if c["uid"] == CONTACT_UID), None)
    if current:
        changed = any(current.get(k) != contact[k] for k in ("name","type","disableResolveMessage"))
        changed |= any(current.get("settings",{}).get(k) != v for k,v in contact["settings"].items()
                       if k != "authorization_credentials")
        if changed or refresh_secret:
            api.call("PUT",path+"/"+CONTACT_UID,contact)
    else:
        api.call("POST",path,contact)
    path = "v1/provisioning/policies"
    policy = api.call("GET", path)
    # Keep unrelated routing and destinations intact.
    branch = {"receiver":CONTACT,"object_matchers":[["service","=","satisfactory"]],
              "group_by":["grafana_folder","alertname"],"group_wait":"10s",
              "group_interval":"1m","repeat_interval":"6h"}
    other = [r for r in policy.get("routes",[]) if not
             (r.get("receiver")==CONTACT and r.get("object_matchers")==branch["object_matchers"])]
    desired = [branch, *other]
    if policy.get("routes") != desired:
        policy["routes"] = desired
        api.call("PUT", path, policy)

def main():
    from rules import rules
    api = Grafana()
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh-relay-secret", action="store_true")
    args = parser.parse_args()
    configure_notifications(api,args.refresh_relay_secret)
    known = {r["uid"]:r for r in api.call("GET","v1/provisioning/alert-rules")}
    for rule in rules(api.factory_folder()):
        current = known.get(rule["uid"],{})
        if any(current.get(k) != v for k,v in rule.items()):
            api.put_rule(rule,known)
        print(rule["uid"],rule["title"])

if __name__ == "__main__":
    main()

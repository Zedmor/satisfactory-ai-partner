"""Apply the game session used by this Grafana installation."""

MAIN_SESSION = "test"


def pin_session(dashboard):
    for variable in dashboard.get("templating", {}).get("list", []):
        name = variable["name"]
        stock_session = dashboard["uid"] == "partner-batch" and name == "factory"
        if name != "session" and not stock_session:
            continue
        label = variable.get("label") or "Session"
        value = {"text": MAIN_SESSION, "value": MAIN_SESSION}
        variable.clear()
        variable.update(name=name, label=label, type="constant", hide=2, query=MAIN_SESSION,
                        current=value, options=[dict(value, selected=True)], skipUrlSync=True)

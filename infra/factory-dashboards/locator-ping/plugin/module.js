// Grafana supplies these AMD dependencies, including its own React instance.
define(["react", "@grafana/data", "@grafana/runtime", "@grafana/ui"], function (React, data, runtime, ui) {
  "use strict";

  const endpoint = "http://localhost:3032/ping";
  const storageKey = "satisfactory.locator.lastPing.v1";
  const listeners = new Set();
  let receipt = restoreReceipt();

  function restoreReceipt() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey));
      if (saved && typeof saved.key === "string" && typeof saved.message === "string" && JSON.parse(saved.key)?.site) {
        if (saved.phase === "sending") {
          return { key: saved.key, phase: "unknown", message: "Delivery unconfirmed" };
        }
        return saved;
      }
    } catch {
      // The in-memory receipt also supports browsers with storage disabled.
    }
    return null;
  }

  function publish(next) {
    receipt = next;
    try {
      if (next) {
        sessionStorage.setItem(storageKey, JSON.stringify(next));
      } else {
        sessionStorage.removeItem(storageKey);
      }
    } catch {
      // In-memory deduplication still applies to refreshes in this document.
    }
    listeners.forEach((notify) => notify());
  }

  function subscribeReceipt(notify) {
    listeners.add(notify);
    return () => listeners.delete(notify);
  }

  function subscribeLocation(notify) {
    return runtime.locationService.getHistory().listen(notify);
  }

  function concrete(value) {
    return !!value && value !== "*" && value !== "__none__" && value !== "$__all" && !value.startsWith("$");
  }

  async function ping(selection, repeat) {
    const key = JSON.stringify(selection);
    if (receipt?.key === key && (!repeat || receipt.phase === "sending")) {
      return;
    }

    // Claim the tuple before starting I/O so remounts and overlapping refreshes
    // cannot dispatch twice. Failed deliveries are retried only by Repeat ping.
    const attempt = { key, phase: "sending", message: "Sending ping…" };
    publish(attempt);
    let phase = "sent";
    let message = "Ping request accepted";
    try {
      const response = await fetch(selection.server ? endpoint + "/stock" : endpoint, {
        method: "POST",
        mode: "cors",
        credentials: "omit",
        redirect: "error",
        headers: { "Content-Type": "application/json" },
        body: key,
        signal: AbortSignal.timeout(15000),
      });
      const result = (await response.json().catch(() => null)) || {};
      if (response.ok) {
        if (typeof result.message === "string" && result.message.trim()) {
          message = result.message;
        }
        if (result.ok === false || response.status === 207 || result.partial === true || result.status === "partial" ||
            result.chatSent === false || result.pingSent === false) {
          phase = "partial";
        }
      } else {
        const reason = typeof result.message === "string" ? result.message : result.error;
        phase = "error";
        message = typeof reason === "string" ? reason : "Ping failed (HTTP " + response.status + ")";
      }
    } catch {
      phase = "unknown";
      message = "Delivery unconfirmed · check ping service";
    }
    if (receipt === attempt) {
      publish({ key, phase, message });
    }
  }

  function readField(series, name) {
    for (const frame of series) {
      const value = frame.fields.find((field) => field.name === name)?.values[0];
      if (value != null) {
        return String(value);
      }
    }
    return "—";
  }

  // Serialize edits from this tab, including rapid destination changes and panel remounts.
  let markerQueue = Promise.resolve();
  const visitedMarkers = new Map();
  function visitMarker(scope, destination) {
    const key = "satisfactory.locator.destination.v1." + JSON.stringify(scope);
    let previous = visitedMarkers.get(key);
    try { previous = sessionStorage.getItem(key) ?? previous; } catch {}
    if (previous === destination) return false;
    visitedMarkers.set(key, destination);
    try { sessionStorage.setItem(key, destination); } catch {}
    return true;
  }

  function MarkerControls({ scope, selection, ready, color }) {
    const [busy, setBusy] = React.useState(false);
    const [message, setMessage] = React.useState("");
    const sequence = React.useRef(0);
    const scoped = concrete(scope.session) && concrete(scope.pioneer);
    const destination = ready ? JSON.stringify(selection) : "";
    function request(action) {
      const version = ++sequence.current;
      setBusy(true);
      if (action !== "status") setMessage(action === "place" ? "Placing marker…" : "Removing marker…");
      const body = JSON.stringify(action === "place" ? selection : scope);
      markerQueue = markerQueue.then(async () => {
        try {
          const response = await fetch("http://localhost:3032/marker/" + action, {
            method: "POST", credentials: "omit", redirect: "error",
            headers: { "Content-Type": "application/json" }, body,
            signal: AbortSignal.timeout(15000),
          });
          const result = await response.json();
          if (version === sequence.current) setMessage(result.message || "Marker status unavailable");
        } catch {
          if (version === sequence.current) setMessage("Marker status unavailable · check the waypoint service");
        } finally {
          if (version === sequence.current) setBusy(false);
        }
      });
    }
    React.useEffect(() => {
      if (!scoped) return;
      if (ready && visitMarker(scope, destination)) request("place");
      else {
        if (!concrete(selection.site)) visitMarker(scope, "");
        request("status");
      }
      return () => { sequence.current++; };
    }, [scoped, destination, selection.site]);
    const h = React.createElement;
    return h("div", { style: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 } },
      h(ui.Button, { size: "sm", type: "button", disabled: busy || !ready,
        onClick: () => request("place") }, "Place marker"),
      h(ui.Button, { size: "sm", variant: "secondary", type: "button", disabled: busy || !scoped,
        onClick: () => request("remove") }, "Remove marker"),
      h("span", { role: "status", style: { color } }, message));
  }

  function PioneerPanel(props) {
    const url = new URL(React.useSyncExternalStore(subscribeLocation, () => window.location.href));
    const saved = React.useSyncExternalStore(subscribeReceipt, () => receipt);
    const lastSite = React.useRef(null);
    const locator = /\/d\/partner-locator(?:\/|$)/.test(url.pathname) && !url.searchParams.has("editPanel");
    const read = (name) => url.searchParams.get("var-" + name) || props.replaceVariables("${" + name + ":raw}");
    // A concrete URL destination represents either a dropdown selection or a
    // building link. The default All locations view never sends a command.
    const site = url.searchParams.get("var-site");
    const session = read("session");
    const pioneer = read("pioneer");
    const item = read("item");
    const ready = locator && [session, pioneer, item, site].every(concrete);
    const selection = { session, pioneer, item, site };
    const key = JSON.stringify(selection);

    React.useEffect(() => {
      if (!locator) {
        return;
      }
      if (!concrete(site)) {
        lastSite.current = null;
        if (receipt) {
          publish(null);
        }
      } else if (ready && lastSite.current !== site) {
        lastSite.current = site;
        void ping({ session, pioneer, item, site }, false);
      }
    }, [locator, ready, session, pioneer, item, site]);

    const current = ready && saved?.key === key ? saved : null;
    const status = current?.message || (!concrete(site) ? "Select a destination" :
      ready ? "Ready to ping" : "Select an active pioneer and item");
    const theme = ui.useTheme2();
    const color = current?.phase === "sent" ? theme.colors.success.text :
      ["partial", "error", "unknown"].includes(current?.phase) ? theme.colors.warning.text : theme.colors.text.secondary;
    const h = React.createElement;
    return h("div", { style: { height: "100%", overflow: "auto", display: "flex", flexDirection: "column", gap: 6 } },
      locator && h(MarkerControls, {
        key: JSON.stringify([session, pioneer]), scope: { session, pioneer }, selection, ready,
        color: theme.colors.text.secondary }),
      h("div", { style: { display: "flex", gap: "2px 14px", flexWrap: "wrap" } },
        h("span", null, "Facing ", h("strong", null, readField(props.data.series, "Facing"))),
        h("span", null, "X, Y, Z (m) ", h("strong", null, readField(props.data.series, "X, Y, Z (m)")))),
      h("div", { style: { display: "flex", alignItems: "center", gap: "4px 10px", flexWrap: "wrap" } },
        h(ui.Button, { type: "button", size: "sm", variant: "secondary", disabled: !ready || current?.phase === "sending",
          onClick: () => void ping(selection, true) }, "Repeat ping"),
        h("span", { role: "status", style: { color } }, status)));


  }

  function StockTable(props) {
    const saved = React.useSyncExternalStore(subscribeReceipt, () => receipt);
    const theme = ui.useTheme2();
    const h = React.createElement;
    const frame = props.data.series[0];
    if (!frame?.fields.length) {
      return h("div", null, props.data.errors?.[0]?.message || "No data");
    }
    const materials = props.options.stockView === "materials";
    const read = name => props.replaceVariables("${" + name + ":raw}");
    const column = name => frame.fields.find(field => field.name === name);
    const actionColumn = materials ? "Material" : "Container ID";
    const context = ["server", "session", "pioneer", "item"];
    const selected = { server: read("server"), session: read("session"), pioneer: read("pioneer"), item: read("stock_item") };
    const stockPage = /\/d\/partner-stock(?:\/|$)/.test(window.location.pathname) &&
      !new URLSearchParams(window.location.search).has("editPanel");

    function ActionCell({ value, rowIndex }) {
      const matches = (materials ? ["server", "session"] : context).every(name =>
        column(name)?.values[rowIndex] === selected[name] && concrete(selected[name]));
      const site = String(value);
      const itemClass = column("item")?.values[rowIndex];
      const enabled = stockPage && matches && props.data.state === "Done" &&
        (materials ? concrete(itemClass) : concrete(site) && saved?.phase !== "sending");
      const activate = () => {
        if (materials) {
          runtime.locationService.partial({ "var-stock_item": itemClass });
        } else {
          void ping({ ...selected, site }, true);
        }
      };
      return h("button", { type: "button", disabled: !enabled, onClick: activate,
        title: materials ? "Filter containers by material" : "Send Foreman ping",
        style: { border: 0, background: "none", padding: 0, color: theme.colors.text.link,
          cursor: enabled ? "pointer" : "default", textAlign: "left" } }, site);
    }

    const fields = frame.fields.filter(field => !context.includes(field.name)).map(field => {
      // Keep the native tables' column widths, filters, gauges and value colors.
      const custom = { ...props.fieldConfig.defaults.custom, ...field.config.custom };
      for (const override of props.fieldConfig.overrides) {
        if (override.matcher.id !== "byName" || override.matcher.options !== field.name) continue;
        for (const property of override.properties) {
          if (property.id.startsWith("custom.")) custom[property.id.slice(7)] = property.value;
        }
      }
      if (field.name === actionColumn) custom.cellOptions = { type: "custom", cellComponent: ActionCell };
      return { ...field, config: { ...field.config, custom } };
    });
    const current = !materials && saved && JSON.parse(saved.key);
    const feedback = current && context.every(name => current[name] === selected[name]) ? saved.message : "";
    return h(React.Fragment, null,
      feedback && h("div", { role: "status", style: { height: 28, overflow: "auto" } }, feedback),
      h(ui.Table, { data: { ...frame, fields }, height: Math.max(0, props.height - (feedback ? 28 : 0)),
        width: props.width, fieldConfig: props.fieldConfig, timeRange: props.timeRange, cellHeight: "sm" }));
  }

  function LocatorPanel(props) {
    return React.createElement(props.options.stockView ? StockTable : PioneerPanel, props);
  }

  return { plugin: new data.PanelPlugin(LocatorPanel).useFieldConfig() };
});

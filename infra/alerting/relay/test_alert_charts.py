import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import alert_charts as charts


START = 1704067200
END = START + 180
DATE = "2024-01-01T00:00:00Z"
RECOVERY = "2024-01-01T00:03:00+00:00"


def alert(rule_name, **labels):
    return {"labels": {"alertname": rule_name, **labels}, "startsAt": DATE,
            "endsAt": RECOVERY, "values": {"A": "18.5", "B": 1}}


class AlertCharts(unittest.TestCase):
    def setUp(self):
        self.render = self.enterContext(patch.object(charts, "render_chart", return_value=b"image"))

    def test_all_rule_signals_use_provisioned_thresholds_and_transition_window(self):
        self.assertEqual(set(charts._SIGNALS), {r["uid"] for r in charts._RULES.values()})
        labels = dict(url="http://live", session_name="Game", circuit_id="2",
                      name="Train", item_name="Iron")
        def history(query, scope, start, end, deadline):
            self.assertEqual(end, END + charts._STEP)
            self.assertEqual(start, end - charts._WINDOW)
            return {start: 0, start + 60: 3}
        with patch.object(charts, "_prom_history", side_effect=history) as prom, \
             patch.object(charts, "_stock_history", side_effect=history) as stock:
            for name, r in charts._RULES.items():
                with self.subTest(name=name):
                    uid = r["uid"]
                    self.assertEqual(charts.chart_for_alerts("resolved", [alert(name, **labels)]), b"image")
                    unit, keys = charts._SIGNALS[uid]
                    source = stock if uid.startswith("sf-stock-") else prom
                    self.assertEqual(source.call_args.args[1], {k: labels[k] for k in keys})
                    args, kwargs = self.render.call_args
                    self.assertEqual(args[1], unit)
                    points = args[2][0][1]
                    self.assertEqual([v for _, v in points[:3]], [0, None, 3])
                    evaluator = r["data"][1]["model"]["conditions"][0]["evaluator"]
                    self.assertEqual(kwargs["threshold"][0], evaluator["params"][0])

    def test_prometheus_exact_scope_escapes_and_rejects_ambiguous_results(self):
        scope = {"url": "http://live", "session_name": 'My "save"\\', "circuit_id": "2"}
        row = {"metric": scope, "values": [[START, "4"], [END, "NaN"]]}
        data = {"status": "success", "data": {"resultType": "matrix", "result": [row]}}
        expr = charts._RULES["Grid draw exceeds capacity"]["data"][0]["model"]["expr"]
        with patch.object(charts, "_json", return_value=data) as request:
            self.assertEqual(charts._prom_history(expr, scope, START, END, 0), {START: 4, END: None})
            host, port, path, _ = request.call_args.args
            self.assertEqual((host, port), ("prometheus", 9090))
            q = parse_qs(urlsplit(path).query)["query"][0]
            self.assertEqual(q.count('circuit_id="2"'), 2)
            self.assertEqual(q.count('session_name=' + charts.json.dumps(scope["session_name"])), 2)
            self.assertEqual(q.count("fakeserver"), 2)
            data["data"]["result"] = [row, row]
            self.assertFalse(charts._prom_history(expr, scope, START, END, 0))
            data["data"]["result"] = [dict(row, metric=dict(scope, circuit_id="1"))]
            self.assertFalse(charts._prom_history(expr, scope, START, END, 0))

    def test_stock_history_uses_as_of_counts_and_scoped_sql(self):
        response = {"results": {"A": {"frames": [{"data": {"values": [[START, END], [15, None]]}}]}}}
        for name in ("Stock collector is stale", "Stored material running low"):
            with self.subTest(name=name), patch.object(charts, "_json", return_value=response) as request:
                r = charts._RULES[name]
                scope = {"session_name": "a's save", "item_name": "Steel"}
                self.assertEqual(charts._stock_history(r, scope, START, END, 0), {START: 15, END: None})
                host, port, path, _, body = request.call_args.args
                self.assertEqual((host, port, path), ("grafana", 3000, "/api/ds/query"))
                query, = body["queries"]
                self.assertEqual(query["datasource"]["uid"], r["data"][0]["datasourceUid"])
                sql = query["rawSql"]
                self.assertIn("sampled_at <= tick", sql)
                self.assertIn("NOT ILIKE '%fakeserver%'", sql)
                self.assertNotIn("now()", sql)
                if name.startswith("Stored"):
                    self.assertNotIn(scope["session_name"], sql)
                    self.assertIn(scope["session_name"].encode().hex(), sql)
                    self.assertIn(scope["item_name"].encode().hex(), sql)
                    self.assertIn("count(*) >= 16", sql)

    def test_unscoped_no_data_and_unknown_rules_use_actual_events(self):
        for a in (alert("Grid fuse tripped", circuit_id="99"),
                  alert("Unrecognized rule"), alert("DatasourceNoData")):
            with self.subTest(a=a), patch.object(charts, "_json", side_effect=AssertionError):
                charts.chart_for_alerts("resolved", [a])
                _, unit, series = self.render.call_args.args
                self.assertIn("firing", unit)
                label, points = series[0]
                self.assertIn("A=18.5", label)
                self.assertEqual(points, [(START, 1), (END, 1), (END, 0)])
                self.assertNotIn("threshold", self.render.call_args.kwargs)

    def test_missing_samples_timeout_and_unknown_timestamps(self):
        a = alert("Grid fuse tripped", circuit_id="2", session_name="A", url="http://live")
        for response in ({}, {START: None}, TimeoutError()):
            with self.subTest(response=response), patch.object(charts, "_prom_history") as query:
                if isinstance(response, Exception):
                    query.side_effect = response
                else:
                    query.return_value = response
                charts.chart_for_alerts("firing", [a])
                self.assertEqual(self.render.call_args.args[2][0][1], [(START, 1)])
        a.update(startsAt="bad date", endsAt="0001-01-01T00:00:00Z")
        charts.chart_for_alerts("resolved", [a])
        self.assertEqual(self.render.call_args.args[2][0][1], [])

    def test_caps_requests_and_series_and_reports_omissions(self):
        alerts = [alert("Grid fuse tripped", circuit_id=str(i), url="http://live",
                        session_name="Game") for i in range(15)]
        with patch.object(charts, "_prom_history", return_value={START: 0}) as history:
            charts.chart_for_alerts("firing", alerts)
        self.assertEqual(history.call_count, charts._LIMIT)
        self.assertEqual(len(self.render.call_args.args[2]), charts._LIMIT)
        self.assertIn("9 more", self.render.call_args.kwargs["note"])

    def test_partial_history_preserves_observed_instance(self):
        alerts = [alert("Grid fuse tripped", circuit_id=str(i), url="http://live",
                        session_name="Game") for i in (1, 2)]
        with patch.object(charts, "_prom_history", side_effect=[{}, {START: 1}]):
            charts.chart_for_alerts("firing", alerts)
        series = self.render.call_args.args[2]
        self.assertEqual([label for label, _ in series], ["Game · Grid 2"])
        self.assertIn("1 missing", self.render.call_args.kwargs["note"])

    def test_expired_deadline_skips_connection(self):
        with patch.object(charts, "HTTPConnection") as conn, self.assertRaises(TimeoutError):
            charts._json("prometheus", 9090, "/", 0)
        conn.assert_not_called()


if __name__ == "__main__":
    unittest.main()

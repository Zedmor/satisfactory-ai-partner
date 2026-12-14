import ast
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import capture
import milestones
import publish
import scene
import snapshot


class EventPublishing(unittest.TestCase):
    def test_advance_only_on_real_event_and_successful_upload(self):
        job = {"id": "p1", "state": "running", "kind": "field", "changed": 1}
        board = {"jobs": [job], "time": 100}
        saves = []
        reports = {}
        with (
            TemporaryDirectory() as tmp,
            patch.object(publish, "STATE", Path(tmp)),
            patch.object(publish.time, "time", return_value=100),
            patch.object(
                publish,
                "read",
                side_effect=lambda key: saves if key == "saves.json" else {"p1": True},
            ),
            patch.object(publish, "local", side_effect=lambda _: json.dumps(board)),
            patch.object(publish, "approved_reports", return_value=reports),
            patch.object(publish, "publish") as upload,
        ):
            publish.run(force=True)
            upload.reset_mock()
            job.update(changed=50, note="new stock")
            board["jobs"].append(
                {**job, "id": "unreviewed", "state": "done", "completed": 9}
            )
            publish.run()
            job.update(state="waiting", completed=None, kind="stock")
            publish.run()
            upload.assert_not_called()
            job.update(state="done", completed=99)
            upload.side_effect = ValueError("No data")
            with self.assertRaises(ValueError):
                publish.run()
            upload.side_effect = None
            publish.run()
            publish.run()
            self.assertEqual(upload.call_count, 2)
            saves.append({"id": "yard", "sha": "q"})
            reports["hall"] = ["p1", "hash"]
            publish.run(check=True)
            self.assertEqual(upload.call_count, 2)
            publish.run()
            publish.run()
            self.assertEqual(upload.call_count, 3)
            saves.clear()
            publish.run()
            self.assertEqual(upload.call_count, 4)
            pending = Path(tmp) / "pending"
            pending.mkdir()
            ledger = pending / "events.json"
            ledger.write_text(json.dumps({"private": 99}))
            publish.run()
            self.assertEqual(upload.call_count, 4)
            ledger.write_text(
                json.dumps(
                    {"phase5-nuclear-pasta-first": 95, "phase5-nuclear-pasta-25": 99}
                )
            )
            publish.run()
            publish.run()
            self.assertEqual(upload.call_count, 5)

    def test_quarter_markers_restart_in_phase_five(self):
        from capture import order_marks

        rows = phase5(0.5)
        self.assertEqual(
            list(order_marks(rows, {"Nuclear Pasta": 100}))[:3],
            [
                "phase5-nuclear-pasta-first",
                "phase5-nuclear-pasta-25",
                "phase5-nuclear-pasta-50",
            ],
        )

    def test_all_planned_jobs_have_public_entries(self):
        source = Path(__file__).resolve().parents[1] / "pilot/phase5_queue.py"
        work = next(
            ast.literal_eval(node.value)
            for node in ast.parse(source.read_text()).body
            if isinstance(node, ast.Assign) and node.targets[0].id == "WORK"
        )
        catalog = snapshot.read("jobs.json")
        for suffix, *_ in work:
            self.assertIn(
                catalog["p5-" + suffix][1], snapshot.read("sites.json")["cad"]
            )

    @patch.object(capture, "local")
    def test_capture_is_idempotent_and_exports_only_approved_events(self, local):
        cfg = {"session": "test", "baseline": {}, "since": 50}
        events = {"job-private": 75, "phase5-private": 80}
        tech = [
            {"ID": k, "Name": "private", "Purchased": True} for k in milestones.RESEARCH
        ]
        local.side_effect = lambda path: json.dumps(
            tech if "Schematics" in path else {"SessionName": "test", "IsPaused": False}
        )

        def record(at, fraction, paused=False):
            capture.capture_progress(
                {"at": at, "elevator": phase5(fraction), "paused": paused},
                cfg,
                1000,
                events,
            )

        record(100, 1)
        record(950, 1, True)
        self.assertFalse(milestones.entries(events))
        record(970, 0.5)
        first = milestones.entries(events)
        self.assertEqual(len(first), 17)
        record(980, 0.5)
        self.assertEqual(first, milestones.entries(events))
        record(990, 1)
        all_rows = milestones.entries(events)
        self.assertEqual(len(all_rows), 25)
        self.assertNotIn("private", json.dumps(all_rows))
        jobs = [
            {"id": key, "area": "factory", "state": "waiting"}
            for key in {r["job"] for r in all_rows}
        ]
        model = {
            "milestones": all_rows,
            "jobs": jobs,
            "sites": {"labels": {}, "plans": {}},
            "plans": [],
            "reports": [],
        }
        from xml.etree import ElementTree as ET

        from news import rss

        items = ET.fromstring(rss(model, "example.org")).findall("channel/item")
        for key in ("guid", "link"):
            self.assertEqual(len({row.findtext(key) for row in items}), 25)


def phase5(fraction):
    return [
        {
            "item": k,
            "goal": n,
            "delivered": int(fraction * n),
            "remaining": n - int(fraction * n),
        }
        for k, (n, _) in milestones.TARGETS.items()
    ]


class Campaign(unittest.TestCase):
    def setUp(self):
        self.orders = [
            {"item": name, "goal": n, "remaining": 0, "delivered": n}
            for name, n in zip(snapshot.ORDERS, [500, 500, 250, 100], strict=True)
        ]
        self.before = {
            "at": 100,
            "play": 50,
            "id": "paid",
            "sha": "a",
            "paid": [500, 500, 250, 100],
        }
        self.after = {
            **self.before,
            "at": 120,
            "play": 65,
            "id": "launch",
            "sha": "b",
            "phase4PaidAt": 100,
        }

    @patch.object(snapshot, "delivery_history", return_value=[])
    def test_paid_is_not_launched(self, query):
        data = snapshot.campaign(110, self.orders, [self.before])
        query.assert_called_once_with(110, self.orders)
        self.assertNotIn("launch", data)
        for field, value in (
            ("goal", 250),
            ("delivered", 501),
            ("remaining", 1),
            ("item", "Next order"),
        ):
            with self.assertRaises(ValueError):
                snapshot.campaign(
                    110, [{**self.orders[0], field: value}, *self.orders[1:]], []
                )
        with self.assertRaises(ValueError):
            snapshot.campaign(125, [], [self.before])

    @patch.object(snapshot, "delivery_history", return_value=[])
    def test_launch_reads_only_new_phase(self, query):
        query.return_value = [[105, [500, 500, 250, 100]], [150, [500, 500, 128, 100]]]
        current = phase5(0.5)
        result = snapshot.campaign(150, current[::-1], [self.after, self.before])
        self.assertEqual(result["phase"], 5)
        self.assertEqual(result["elevator"], current)
        self.assertEqual(result["deliveries"], [[150, [500, 500, 128, 100]]])
        self.assertEqual(result["launch"]["before"], "paid")
        query.assert_called_once_with(150, current)
        for invalid in (
            self.orders,
            [],
            [{**current[0], "remaining": 1}, *current[1:]],
        ):
            with self.assertRaises(ValueError):
                snapshot.campaign(150, invalid, [self.after, self.before])
        self.assertEqual(
            snapshot.delivery_points(
                150, current, [(140, current[::-1]), (130, self.orders)]
            ),
            [[140, [500, 500, 128, 100]], [150, [500, 500, 128, 100]]],
        )

    @patch.object(snapshot, "delivery_history", return_value=[])
    def test_final_order_removal_needs_a_receipt_and_new_paid_save(self, query):
        raw = {"at": 170, "elevator": []}
        saves = [self.before, self.after]
        jobs = [{"id": "p5-elevator", "state": "done"}]
        with self.assertRaises(ValueError):
            snapshot.active_campaign(raw, saves, jobs)
        saves.append({"phase": 5, "at": 160, "paid": [1000, 1000, 256, 200]})
        with self.assertRaises(ValueError):
            snapshot.active_campaign(raw, saves, [])
        self.assertEqual(
            snapshot.active_campaign(raw, saves, jobs)["elevator"], phase5(1)
        )

    def test_launch_requires_a_unique_ordered_pair(self):
        for rows in (
            [],
            [self.before, self.before],
            [self.before, self.after],
            [{**self.before, "paid": [500, 500, 250, 99]}],
            [{**self.before, "play": 70}],
            [{**self.before, "at": 99}],
            [{**self.before, "sha": "b"}],
        ):
            with self.assertRaises(ValueError):
                snapshot.campaign(150, [], [self.after, *rows])


class Privacy(unittest.TestCase):
    def test_queue_excludes_chat_and_unknown_jobs(self):
        record = {
            "id": "p1",
            "title": "private",
            "state": "waiting",
            "rank": 1,
            "changed": 42,
            "note": "private",
            "reason": "private",
            "deps": ["private"],
        }
        result = snapshot.queue(
            {"jobs": [record, dict(record, id="private")]}, {"p1": ["Public", "p1"]}
        )
        self.assertEqual(len(result), 1)
        self.assertNotIn("private", repr(result))

    def test_signs_and_player_are_not_published(self):
        raw = {
            "meta": {"player": [1, 2, 3], "file": "private", "session": "private"},
            "map": {},
            "nodes": [],
            "groups": [
                {"label": "Sign", "cat": "sign", "n": 1, "info": ["private"]},
                {"cat": "player", "n": 1, "info": ["private"]},
            ],
            "labels": [{"text": "🚉 private"}, {"text": "★ private"}],
            "prod": {
                key: []
                for key in (
                    "machines",
                    "balance",
                    "factories",
                    "containers",
                    "totals",
                    "networks",
                    "others",
                    "power",
                )
            },
        }
        result = scene.world_data(raw)
        self.assertNotIn("private", repr(result))
        self.assertEqual(len(result["groups"]), 1)
        self.assertEqual(result["labels"], [{"text": "Rail station"}])

    def test_sensitive_strings_and_markup(self):
        for value in [
            "user@example.org",
            "http://example.org",
            "World.sav",
            "127.0.0.1",
            "0" * 18,
            "/home/example",
            "C:\\Users\\Example",
        ]:
            with self.assertRaises(ValueError):
                snapshot.encode({"value": value})
        self.assertNotIn(b"<", snapshot.encode("</script><script>"))

    def test_only_reviewed_images(self):
        with self.assertRaises(ValueError):
            snapshot.photo(("/../test.png", "0" * 64))
        with (
            TemporaryDirectory() as tmp,
            patch.object(snapshot, "STATE", Path(tmp)),
            patch.object(snapshot, "local", return_value=b"new"),
            self.assertRaises(ValueError),
        ):
            snapshot.photo(("/field/c8/test.png", "0" * 64))

    def test_archive_uses_only_reviewed_bytes(self):
        uri = "/archive/l2/Hamburg-station.png"
        with (
            TemporaryDirectory() as tmp,
            patch.object(snapshot, "STATE", Path(tmp)),
            patch.object(snapshot, "local") as local,
        ):
            folder = Path(tmp) / "reviewed"
            folder.mkdir()
            with self.assertRaises(ValueError):
                snapshot.photo((uri, "../something"))
            sha = "1" * 64
            (folder / (sha + ".png")).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Review updated image"):
                snapshot.photo((uri, sha))
            local.assert_not_called()

    def test_tampered_report_cache(self):
        with TemporaryDirectory() as tmp, patch.object(snapshot, "STATE", Path(tmp)):
            card = {"title": "new", "text": "unreviewed", "digest": "1" * 64, "at": 0}
            (Path(tmp) / "reports.json").write_text(json.dumps({"site": card}))
            with self.assertRaises(ValueError):
                snapshot.reports({"site": ["job", card["digest"]]})


class BuildNews(unittest.TestCase):
    def test_multiple_sites_use_only_reviewed_story_photos(self):
        from news import illustrate, rss

        story = {"job": "north", "title": "Shipment", "at": 60}
        sites = {"labels": {"n3": "Cooling", "o2b": "East"}, "plans": {}}
        model = {
            "jobs": [{"id": "north", "area": "n3", "state": "open", "cover": "stale"}],
            "reports": [story],
            "sites": sites,
            "plans": [{"name": k, "center": [1, 2, 3]} for k in sites["labels"]],
        }
        paths = ["images/" + c * 24 + ".webp" for c in "ab"]
        media = {"n3": {"flow": paths[0]}, "oil": {"field": paths[1]}}
        with self.assertRaises(ValueError):
            illustrate(story, [["n3", "../other", "test"]], media, sites)
        illustrate(
            story, [["n3", "flow", "Flow"], ["o2b", "field", "Oil"]], media, sites
        )
        feed = rss(model, "example.org").decode()
        for word in paths + ["plan=n3", "plan=o2b"]:
            self.assertIn(word, feed)
        self.assertIn("#queue/north/60000", feed)
        self.assertNotIn("stale", feed)

    def test_rss_follows_combined_feed_and_escapes_rich_text(self):
        import xml.etree.ElementTree as ET

        from news import attach_covers, rss

        path = "images/" + "a" * 24 + ".webp"
        jobs = [
            {"id": "p1", "area": "p1", "state": "done", "at": 100, "title": "Complete"}
        ]
        sites = {"labels": {"p1": "P1 & P2"}, "plans": {}, "jobs": {}, "covers": {}}
        attach_covers(jobs, {"p1": {"release": path}}, sites)
        model = {
            "jobs": jobs,
            "reports": [
                {"job": "p1", "at": 200, "title": "New", "text": "<script>"},
                {
                    "job": "p1",
                    "at": 4900,
                    "title": "Follow-up",
                    "text": "Checks passed",
                },
                {"job": "unlisted", "at": 5100, "title": "Private", "text": "Unknown"},
            ],
            "sites": sites,
            "plans": [{"name": "p1", "center": [1, 2, 3]}],
        }
        raw = rss(model, "example.org")
        self.assertNotIn(b"Private", raw)
        items = ET.fromstring(raw).findall("channel/item")
        self.assertEqual([i.findtext("title") for i in items], ["Follow-up", "New"])
        self.assertNotEqual(items[0].findtext("guid"), items[1].findtext("guid"))
        body = items[1].findtext("description")
        self.assertIn("https://example.org/" + path, body)
        self.assertIn("https://example.org/map.html?plan=p1", body)
        self.assertIn("P1 &amp; P2", body)
        self.assertIn("&lt;script&gt;", body)
        custom = ET.fromstring(rss(model, "works.example.org", identity="example.org"))
        self.assertEqual(
            custom.findtext("channel/item/guid"), items[0].findtext("guid")
        )
        self.assertTrue(
            custom.findtext("channel/item/link").startswith(
                "https://works.example.org/"
            )
        )
        self.assertIn(
            "https://works.example.org/images/",
            custom.findtext("channel/item/description"),
        )
        for domain in (
            "localhost",
            "host.example.org/path",
            "x.org:80",
            "a@b.org",
            "x..org",
            "127.0.0.1",
        ):
            with self.assertRaises(ValueError):
                rss(model, domain, identity="example.org")
        model["reports"].clear()
        updated = ET.fromstring(rss(model, "example.org"))
        self.assertEqual(updated.findtext("channel/item/title"), "Complete")
        with self.assertRaises(ValueError):
            rss(model, "localhost")
        jobs[0]["cover"] = "../file"
        with self.assertRaises(ValueError):
            rss(model, "example.org")


class Archive(unittest.TestCase):
    def test_only_reviewed_save(self):
        data = b"z" * 510000
        sha = snapshot.digest(data)
        outputs = [[name, 90] for name in ["Cable", "Wire", "Rod", "Motor"]]
        catalog = [
            {"id": "first", "at": 123, "sha": sha, "photo": "Works", "output": outputs}
        ]
        images = {"history": {"first": "image"}}
        with TemporaryDirectory() as root:
            p = Path(root)
            (p / "first.sav").write_bytes(data)
            (p / "other.sav").write_bytes(data)
            files = {}
            snapshot.releases(files, catalog, images, p)
            self.assertEqual(list(files), [f"saves/first-{sha[:12]}.sav"])
            for bad in (
                None,
                [],
                outputs[:3],
                [outputs[0]] * 4,
                outputs[:3] + [["Tin", 0]],
            ):
                with self.assertRaises(ValueError):
                    snapshot.releases({}, [dict(catalog[0], output=bad)], images, p)
            with self.assertRaises(ValueError):
                snapshot.releases({}, [dict(catalog[0], photo="")], images, p)
            (p / "first.sav").write_bytes(data + b"changed")
            with self.assertRaises(ValueError):
                snapshot.releases({}, catalog, images, p)
            for key in ("..", "/tmp/first", "first.sav"):
                with self.assertRaises(ValueError):
                    snapshot.releases({}, [dict(catalog[0], id=key)], images, p)

    def test_first_stable_post_event_save(self):
        from capture import choose

        events = {"a": 50, "b": 100, "c": 180}
        files = [(180, "writing"), (119, "later"), (92, "first"), (30, "old")]
        self.assertEqual(
            list(choose(events, files, 184)),
            [("a", (92, "first")), ("b", (119, "later"))],
        )
        self.assertFalse(list(choose({"old": 5}, [(1000, "late")], 1100)))


class Publication(unittest.TestCase):
    def test_all_page_dependencies_are_pinned(self):
        files = {}
        html = snapshot.page_assets(files)
        self.assertEqual(len(files), 8)
        for key, body in files.items():
            self.assertIn("ui-" + snapshot.digest(body)[:24] + "-", key)
            self.assertIn(f'"{key}"'.encode(), html)

    def test_publish_contention_does_not_report_success(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(publish, "STATE", Path(tmp)),
            patch.object(publish, "release") as upload,
        ):
            with (Path(tmp) / "publish.lock").open("a") as lock:
                publish.fcntl.flock(lock, publish.fcntl.LOCK_EX)
                publish.run()
                upload.assert_not_called()
                self.assertFalse((Path(tmp) / "success").exists())
            publish.run()
            upload.assert_called_once()

    def test_delivery_history_only_emits_numeric_counters(self):
        def rows(qty):
            return [
                {"item": item, "goal": 500, "delivered": qty + i, "secret": "private"}
                for i, item in enumerate(snapshot.ORDERS)
            ]

        current = rows(15)
        samples = [
            (9700, rows(13)[::-1]),
            (9100, rows(11)),
            (8800, rows(22)),
            (8500, rows(2)),
        ]
        self.assertEqual(
            snapshot.delivery_points(10000, current, samples),
            [
                [9100, [11, 12, 13, 14]],
                [9700, [13, 14, 15, 16]],
                [10000, [15, 16, 17, 18]],
            ],
        )
        for invalid in (
            rows(-1),
            rows(10)[:-1],
            [None] * 4,
            None,
            [dict(r, delivered="private") for r in rows(0)],
            [dict(r, goal=20) for r in rows(0)],
        ):
            self.assertEqual(
                len(snapshot.delivery_points(10000, current, [(9700, invalid)])), 1
            )
        self.assertFalse(snapshot.delivery_points(10000, [], samples))


if __name__ == "__main__":
    unittest.main()

"""Offline tests. Use only a private temporary database."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class ViewerTest(unittest.TestCase):
    def test_survey_and_feeder_links(self):
        for key in ("p5-sam", "p5-rail", "p5-copper", "p5-aluminum"):
            self.assertEqual(server.site(key), "phase5")
        for ext in ("png", "dxf"):
            self.assertIn("site-cad/Eastern-survey." + ext, server.MEDIA["phase5"])
            for key in ("p5-handover", "p5-matter", "p5-components"):
                self.assertIn("site-cad/Tier9-nitrogen." + ext, server.MEDIA[server.site(key)])
            self.assertIn("site-cad/C8-feeder." + ext, server.MEDIA[server.site("p5-grid")])
        self.assertEqual(server.site("p4-grid-reserve"), "g5")

    def test_copper_projects_have_distinct_drawings(self):
        self.assertEqual(server.site("p4-powder"), "c6")
        self.assertEqual(server.site("c5-sheets"), "c5")
        self.assertIn("site-cad/C6-survey.png", server.MEDIA["c6"])
        self.assertIn("production/F-C6/cad/pfd.dxf", server.MEDIA["c6"])

    def test_board_order_and_real_completion_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'queue.sqlite'
            with sqlite3.connect(path) as db:
                db.executescript("""
                    create table settings(key,v);
                    create table events(job,state,note,at);
                    create table jobs(id,title,rank,kind,params,state,changed,note,requires);
                    insert into jobs values
                      ('old','',1,'field','{}','done',900,'','[]'),
                      ('later','',20,'field','{}','waiting',300,'','[]'),
                      ('first','',1,'field','{}','queued',100,'','[]'),
                      ('tie','',1,'field','{}','review',400,'','[]'),
                      ('cancel','',1,'field','{}','cancelled',500,'','[]'),
                      ('second','',50,'field','{}','done',400,'','[]'),
                      ('new','',90,'field','{}','done',400,'','[]');
                    insert into events values
                      ('old','done','built',100), ('new','done','first pass',90),
                      ('new','queued','reopen',200), ('second','done','',400),
                      ('new','done','second pass',400), ('old','done','edited',900);
                """)
            jobs = server.read_queue(path)['jobs']
            self.assertEqual([j['id'] for j in jobs],
                             ['first','tie','later','new','second','old','cancel'])
            self.assertEqual([j['completed'] for j in jobs if j['state']=='done'],[400,400,100])

    def test_queue_only_returns_public_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'queue.sqlite'
            with sqlite3.connect(path) as db:
                db.executescript("""
                    create table settings(key,v);
                    insert into settings values('paused','1'), ('secret','private');
                    create table events(job,state,note,at);
                    insert into events values('gate','waiting','Check',100);
                    create table jobs(id,title,rank,kind,params,state,changed,note,requires);
                    insert into jobs values('gate','Gate',1,'stamp',
                        '{"cost":{"Cable":5},"base":"private","epoch":"private"}',
                        'waiting',100,'Check','["work"]');
                """)
            data = server.read_queue(path)
            self.assertNotIn("private",json.dumps(data))
            self.assertTrue(data['paused'])
            self.assertEqual(data['jobs'][0]['blocked'],['work'])
            self.assertEqual(data['jobs'][0]['stamp']['cost'],{'Cable':5})
            self.assertEqual(len(server.history('gate',path)),1)
            self.assertFalse(server.history("' or 1=1",path))

    def test_network_scope(self):
        home={'address':'192.168.0.2','router':'00:11:22:33:44:55','gateway':'192.168.0.1'}
        self.assertTrue(server.allowed('127.0.0.1','localhost:8650',None,8652))
        self.assertFalse(server.allowed('127.0.0.1','bad.host:8650',None,8652))
        self.assertFalse(server.allowed('127.0.0.1','localhost:8650',home,8651))
        with patch.object(Path,'read_text',return_value='header\n192.168.0.1 0x1 0x2 00:11:22:33:44:55 * eth1'):
            self.assertTrue(server.allowed('127.0.0.1','192.168.0.2:8650',home,8651))
            self.assertFalse(server.allowed('127.0.0.1','192.168.0.2:8650',dict(home,router='other'),8651))
            self.assertFalse(server.allowed('10.1.1.2','192.168.0.2:8650',home,8651))

    def test_stale_telemetry(self):
        with patch.object(server,'read_queue',return_value={'worker':'offline'}), \
             patch.object(server,'designs',return_value=[]),patch.object(server,'cache',None), \
             patch.object(server,'elevator',side_effect=TimeoutError):
            self.assertIsNone(server.snapshot()['elevator'])
            self.assertEqual(server.snapshot()['worker'],'offline')

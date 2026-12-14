"""Offline terrain routing regression tests. No live game or movement calls."""

import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import terrain_route as tr


class TerrainTests(unittest.TestCase):
    def setUp(self):
        self.h = np.zeros((41, 41), np.float32)
        self.land = np.ones(self.h.shape, bool)
        self.r = tr._Raster(self.h, self.land)
        self.r.cell_m = 4.0

    def point(self, x, y, z=0):
        return {"x": (tr.WEST_M + x * 4) * 100, "y": (tr.NORTH_M + y * 4) * 100, "z": z}

    def route(self, a, b, mode="foot", avoid=()):
        return tr._plan(
            self.r, tr._point(a), tr._point(b), mode, list(map(tr._point, avoid))
        )

    def test_exact_goal_cm_ground_elevations_and_spacing(self):
        self.h[:] = np.arange(41, dtype=np.float32)[None, :] * 0.25 + 12.5
        a, b = self.point(0.01, 3.9, 1400), self.point(40.89, 3.99, 2190)
        way = self.route(a, b)
        self.assertEqual(way[-1], b)
        self.assertNotIn(a, way)
        self.assertGreater(len(way), 1)
        for p in way[:-1]:
            x, y = self.r.grid(tr._point(p))
            self.assertEqual(p["z"], self.h[int(y), int(x)] * 100)
        for p, q in zip([a] + way, way):
            self.assertLessEqual(math.hypot(q["x"] - p["x"], q["y"] - p["y"]), 7500)
        self.assertEqual(self.route(b, b), [b])

    def test_water_mask_separates_lake_ocean_void_and_light_land(self):
        pixels = [
            [
                [82, 154, 173],
                [33, 36, 41],
                [10, 10, 10],
                [246, 244, 249],
                [155, 150, 144],
            ]
        ]
        z = np.array([[131.68, -20.18, -522.82, 99, math.nan]])
        mask = tr._land_mask(z, np.array(pixels, dtype=np.uint8))
        self.assertEqual(mask.tolist(), [[False, False, False, True, False]])

    def test_water_barrier_and_open_gap(self):
        self.land[:, 15] = False
        a, b = self.point(3.5, 5.5), self.point(34.5, 5.5)
        with self.assertRaisesRegex(ValueError, "No traversable"):
            self.route(a, b)
        self.land[28, 15] = True
        self.r.base_graph.clear()
        route = self.route(a, b)
        self.assertTrue(any(self.r.grid(tr._point(p))[1] >= 28 for p in route))
        edges = self.r.graph("foot", [])[1]
        for p, q in zip([a] + route, route):
            self.assertTrue(
                tr._visible(edges, self.r.grid(tr._point(p)), self.r.grid(tr._point(q)))
            )

    def test_diagonally_touching_land_cannot_cut_a_corner(self):
        self.land[:] = False
        self.land[0, 0] = self.land[1, 1] = True
        with self.assertRaisesRegex(ValueError, "No traversable"):
            self.route(self.point(0.99, 0.99), self.point(1.01, 1.01))
        edges = self.r.graph("foot", [])[1]
        self.assertFalse(tr._visible(edges, (0.5, 0.5), (1.5, 1.5)))

    def test_mode_specific_grade_and_isolated_summit(self):
        self.h[:, 19:] = 2  # 50% grade on the only east-west crossing
        a, b = self.point(12.5, 5.5), self.point(25.5, 5.5)
        self.assertEqual(self.route(a, b)[-1], b)
        with self.assertRaisesRegex(ValueError, "No traversable"):
            self.route(a, b, "vehicle")
        self.h[5, 25] = 7
        self.r.base_graph.clear()
        with self.assertRaisesRegex(ValueError, "No traversable"):
            self.route(a, b)

    def test_avoid_replans_at_all_heights_without_mutating_cached_graph(self):
        a, b = self.point(1.6, 12.5), self.point(32.8, 12.5)
        block = self.point(14.5, 12.5, 16000)
        for mode, radius in (("foot", 400), ("vehicle", 800)):
            prior = self.route(a, b, mode)
            diverted = self.route(a, b, mode, [block])
            self.assertNotEqual(prior, diverted)
            self.assertEqual(prior, self.route(a, b, mode))
            for p, q in zip([a] + diverted, diverted):
                start = np.array([p["x"], p["y"]])
                delta = np.array([q["x"], q["y"]]) - start
                diff = np.array([block["x"], block["y"]]) - start
                fraction = np.clip(diff.dot(delta) / delta.dot(delta), 0, 1)
                self.assertGreater(np.linalg.norm(diff - fraction * delta), radius)

    def test_bounds_blocks_and_search_budget(self):
        for x, y in [(-0.01, 0), (0, -0.01), (41.0, 0.5), (0.5, 41.0)]:
            with self.assertRaisesRegex(ValueError, "outside"):
                self.route(self.point(0.1, 0.1), self.point(x, y))
        a, b = self.point(0.5, 0.5), self.point(36, 36)
        with self.assertRaisesRegex(ValueError, "field exclusion"):
            self.route(a, b, avoid=[a])
        with (
            patch.object(tr, "MAX_EXPANSIONS", 2),
            self.assertRaisesRegex(ValueError, "exceeded"),
        ):
            self.route(a, b)

    def test_boundary_ray_positive_and_negative_exact_endpoints(self):
        edges = self.r.graph("foot", [])[1]
        for a, b in [
            ((2.0, 4.0), (19.0, 12.0)),
            ((3.0, 10.0), (3.0, 2.0)),
            ((0.1, 0.1), (0.0, 0.0)),
        ]:
            self.assertTrue(tr._visible(edges, a, b))
            self.assertTrue(tr._visible(edges, b, a))

    def test_public_plan_cache_override_replacement_and_invalid_inputs(self):
        a, b = self.point(1, 1), self.point(2, 2, 91)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "cache.npz"
            with patch.dict(os.environ, {"SATISFACTORY_TERRAIN_CACHE": str(path)}):
                with self.assertRaisesRegex(ValueError, "Cannot read terrain cache"):
                    tr.plan(a, b)
                np.savez(path, version=1, height=self.h, land=self.land)
                self.assertEqual(tr.plan(a, b), [b])
                temp = path.with_name("replace.npz")
                np.savez(temp, version=1, height=self.h, land=np.zeros_like(self.land))
                os.replace(temp, path)
                with self.assertRaisesRegex(ValueError, "water"):
                    tr.plan(a, b)
                for invalid in [{}, {"x": 0, "y": 0, "z": math.nan}, [0, 0, 0]]:
                    with self.assertRaises(ValueError):
                        tr.plan(invalid, b)
                with self.assertRaisesRegex(ValueError, "mode"):
                    tr.plan(a, b, mode="air")


if __name__ == "__main__":
    unittest.main()

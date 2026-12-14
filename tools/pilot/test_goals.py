"""Regression cases for MiniLM plus the local intent guards."""
import os
import unittest
from pathlib import Path

from pilot import GoalModel


class GoalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        default = Path(__file__).resolve().parents[2] / "downloads" / "pilot-minilm"
        cls.model = GoalModel(Path(os.environ.get("PILOT_MODEL_DIR", default)))

    def test_goals(self):
        cases = {
            "getHubTerminal": ["go back to the hub terminal", "walk to the habitat", "head for my base"],
            "getSpaceElevator": ["approach the orbital elevator", "go over to project assembly", "walk to the launch elevator"],
            "stop": ["cancel navigation", "don't walk to the HUB", "stop walking to the elevator"],
            "unknown": ["smelt iron for me", "go to the train station", "go to the HUB or the space elevator",
                        "go to the factory hub storage building", "walk to the HM-1 warehouse"],
        }
        for goal, phrases in cases.items():
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    self.assertEqual(goal, self.model.choose(phrase)[0])


if __name__ == "__main__":
    unittest.main()

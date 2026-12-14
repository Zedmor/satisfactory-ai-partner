"""Regression tests for inspection of lightweight construction in a running game."""
import unittest
from pathlib import Path

from install_sensor import validate_extension


class ExtensionTests(unittest.TestCase):
    def test_workshop_requires_ui(self):
        with self.assertRaisesRegex(ValueError, "workshop UI"):
            validate_extension(b"bench:RemoveIngredientsAndAwardRewards(bag, recipe)")

    def test_nested_native_array_is_quarantined(self):
        for lua in (b"local rows=proxy.mLightweightClassAndIndices", b'proxy["mLightweightClassAndIndices"]'):
            with self.assertRaisesRegex(ValueError, "offline save reader"):
                validate_extension(lua)
        validate_extension(b"local items=proxy:GetBuildables()")

    def test_pipe_networks_use_game_tool(self):
        for lua in (b"first:SetConnection(second)", b"a:ClearConnection()", b"x: SetConnection (other)"):
            with self.assertRaisesRegex(ValueError, "native tools"):
                validate_extension(lua)
        validate_extension(b"local id=c.mPipeNetworkID")

    def test_deployed_sources_pass(self):
        for src in Path(__file__).parent.glob("*.lua"):
            if not src.name.startswith("test_"):
                validate_extension(src.read_bytes())

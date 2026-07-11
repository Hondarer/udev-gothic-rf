import copy
import sys
import unittest
from pathlib import Path

from fontTools import ttLib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fonttools_script as script


class SvgEmojiTests(unittest.TestCase):
    def test_svg_source_has_colored_glyph_and_direct3d_bounds(self):
        source = ttLib.TTFont(ROOT / "source" / "NotoColorEmoji-Regular.ttf")
        self.assertIn("SVG ", source)
        glyph_name = source.getBestCmap()[0x1F600]
        self.assertIn(glyph_name, script.collect_colored_glyph_names(source))

        shell = script.make_emoji_merge_font(
            source, {"target_width": 2048, "target_bottom": -246}
        )
        self.assertGreater(shell["glyf"][glyph_name].numberOfContours, 0)
        shell.close()
        source.close()


    def test_svg_groups_are_limited_to_selected_color_bases(self):
        source = ttLib.TTFont(ROOT / "source" / "NotoColorEmoji-Regular.ttf")
        smile = source.getBestCmap()[0x1F600]
        grin = source.getBestCmap()[0x1F601]
        selected = script.collect_selected_svg_color_glyph_names(
            source, set(), {smile}
        )
        self.assertIn(smile, selected)
        self.assertNotIn(grin, selected)
        source["SVG "] = copy.deepcopy(source["SVG "])
        del source["COLR"]
        del source["CPAL"]
        script.remap_svg_glyph_ids(
            source["SVG "],
            source.getGlyphOrder(),
            {name: index for index, name in enumerate(source.getGlyphOrder())},
            set(),
            {"scale_x": 1, "scale_y": 1, "translate_x": 0, "translate_y": 0},
            {smile},
        )
        colored = script.collect_colored_glyph_names(source)
        self.assertIn(smile, colored)
        self.assertNotIn(grin, colored)
        source.close()
if __name__ == "__main__":
    unittest.main()
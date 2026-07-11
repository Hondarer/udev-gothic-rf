import copy
import sys
import unittest
from pathlib import Path

from fontTools import ttLib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fonttools_script as script


class SvgEmojiTests(unittest.TestCase):
    def test_excluded_emoji_reports_are_aggregated_independent_of_style_order(self):
        common = {(0x1F600,), (0x1F601,)}
        bold = (common, {(0x1F600,), (0x1F601,)})
        italic = (common, {(0x1F600,)})

        self.assertEqual(
            script.aggregate_excluded_emoji_reports([bold, italic]),
            script.aggregate_excluded_emoji_reports([italic, bold]),
        )
        self.assertEqual(
            script.aggregate_excluded_emoji_reports([bold, italic]),
            (common, {(0x1F600,), (0x1F601,)}),
        )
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


    def test_color_tables_keep_svg_and_colr_cpal_for_selected_emoji(self):
        source = ttLib.TTFont(ROOT / "source" / "NotoColorEmoji-Regular.ttf")
        merged = ttLib.TTFont(ROOT / "source" / "NotoColorEmoji-Regular.ttf")
        smile = source.getBestCmap()[0x1F600]

        script.transplant_emoji_color_tables(
            merged,
            source,
            set(),
            {"scale_x": 1, "scale_y": 1, "translate_x": 0, "translate_y": 0},
            {smile},
        )

        self.assertIn("SVG ", merged)
        self.assertIn("COLR", merged)
        self.assertIn("CPAL", merged)
        self.assertIn(smile, script.collect_colored_glyph_names(merged))
        self.assertIn(
            smile, script.collect_colr_base_glyph_names(merged["COLR"])
        )
        self.assertNotIn(
            source.getBestCmap()[0x1F601],
            script.collect_colr_base_glyph_names(merged["COLR"]),
        )
        merged.close()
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
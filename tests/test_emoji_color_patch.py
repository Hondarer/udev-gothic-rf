import re
import sys
import unittest
from pathlib import Path

from fontTools import ttLib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import emoji_color_patch as patcher

GENERATED_SAMPLE = (
    ROOT
    / "release_files"
    / "build_20260712002632"
    / "UDEVGothic_EM_v2.2.0.1"
    / "UDEVGothic35EM-Regular.ttf"
)
SOURCE_EMOJI = ROOT / "source" / "NotoColorEmoji-Regular.ttf"


class EmojiColorPatchTests(unittest.TestCase):
    def test_hue_shift_preserves_saturation_value_and_relative_hue(self):
        source_colors = ["#f77e00", "#ff9800", "#ffbd52"]
        color_map = patcher.build_color_map_for_glyph(
            source_colors, 210.4, target_saturation=0.63, target_value=0.94
        )
        self.assertEqual(len(set(color_map.values())), 3)
        new_center = patcher.compute_center_hue(color_map.values())
        new_sat, new_val = patcher.compute_center_sv(color_map.values())
        self.assertAlmostEqual(new_center, 210.4, delta=1.5)
        self.assertAlmostEqual(new_sat, 0.63, delta=0.05)
        self.assertAlmostEqual(new_val, 0.94, delta=0.05)

    def test_zodiac_saturation_and_value_align_across_different_source_colors(self):
        # 暗い青緑の ♏ と明るい黄緑の ♍ が、彩度・明度とも統一された紫トーンに揃うこと
        scorpio_map = patcher.build_color_map_for_glyph(
            ["#00796b", "#26a69a"], 259.5, target_saturation=0.55, target_value=0.86
        )
        virgo_map = patcher.build_color_map_for_glyph(
            ["#689f38", "#9ccc65", "#bfe094"], 259.5, target_saturation=0.55, target_value=0.86
        )
        s_sat, s_val = patcher.compute_center_sv(scorpio_map.values())
        v_sat, v_val = patcher.compute_center_sv(virgo_map.values())
        self.assertAlmostEqual(s_sat, v_sat, delta=0.05)
        self.assertAlmostEqual(s_val, v_val, delta=0.05)
        self.assertEqual(len(set(scorpio_map.values())), 2)
        self.assertEqual(len(set(virgo_map.values())), 3)

    def test_apply_patch_updates_colr_and_svg_without_affecting_non_targets(self):
        target_path = GENERATED_SAMPLE if GENERATED_SAMPLE.is_file() else SOURCE_EMOJI
        before_font = ttLib.TTFont(target_path, recalcBBoxes=False)
        patched_font = ttLib.TTFont(target_path, recalcBBoxes=False)

        stats = patcher.apply_emoji_color_patch(
            patched_font, str(ROOT / patcher.DEFAULT_PATCH_CONFIG_PATH)
        )
        self.assertEqual(stats["patched_glyphs"], 204)
        self.assertGreater(stats["colr_paint_updates"], 0)
        self.assertGreater(stats["svg_docs_updated"], 0)

        cmap = patched_font.getBestCmap()
        palette = patched_font["CPAL"].palettes[0]

        # 1. ⏸ (U+23F8): COLR と SVG の両方が青系（3色維持）になり、白も維持
        pause_g = cmap[0x23F8]
        pause_colr = patcher._collect_colr_v1_glyph_colors(
            patched_font["COLR"], palette, pause_g
        )
        pause_chrom = [c for c in pause_colr if patcher.is_chromatic_hex(c)]
        self.assertEqual(len(pause_chrom), 3)
        self.assertAlmostEqual(patcher.compute_center_hue(pause_chrom), 210.4, delta=2.0)
        self.assertIn("#fafafa", pause_colr)

        pause_gid = patched_font.getGlyphID(pause_g)
        pause_svg_doc = next(
            d
            for d in patched_font["SVG "].docList
            if d.startGlyphID <= pause_gid <= d.endGlyphID
        )
        pause_svg_chrom = patcher._extract_svg_glyph_chromatic_colors(
            pause_svg_doc.data, pause_gid, 0.15, 0.15
        )
        self.assertEqual(set(pause_chrom), pause_svg_chrom)

        # 2. ♂ (U+2642): グラデーションが維持されつつ青系へ変換され、SVG グラデーションが複製されている
        male_g = cmap[0x2642]
        male_colr = patcher._collect_colr_v1_glyph_colors(
            patched_font["COLR"], palette, male_g
        )
        male_chrom = [c for c in male_colr if patcher.is_chromatic_hex(c)]
        self.assertEqual(len(male_chrom), 4)
        self.assertAlmostEqual(patcher.compute_center_hue(male_chrom), 210.4, delta=2.0)

        male_gid = patched_font.getGlyphID(male_g)
        male_svg_doc = next(
            d
            for d in patched_font["SVG "].docList
            if d.startGlyphID <= male_gid <= d.endGlyphID
        )
        m_group = re.search(
            rf'<g id="glyph{male_gid}"[^>]*>.*?</g>', male_svg_doc.data, re.DOTALL
        )
        self.assertIsNotNone(m_group)
        self.assertIn(f"_p{male_gid}", m_group.group(0))
        male_svg_chrom = patcher._extract_svg_glyph_chromatic_colors(
            male_svg_doc.data, male_gid, 0.15, 0.15
        )
        self.assertEqual(set(male_chrom), male_svg_chrom)

        # 3. 各代表グループの確認
        for cp, expected_hue in [
            (0x2648, 259.5),
            (0x2640, 322.4),
            (0x1F6BA, 259.5),
            (0x267E, 216.5),
            (0x2611, 254.5),
            (0x2705, 149.0),
            (0x2795, 254.5),
            (0x1F504, 210.4),
            (0x2764, 344.0),
            (0x1F7E0, 11.0),
            (0x1F7E3, 259.5),
            (0x1F3E7, 210.4),
            (0x1F19A, 24.2),
            (0x1F7E1, 33.0),
        ]:
            gname = cmap[cp]
            cols = patcher._collect_colr_v1_glyph_colors(
                patched_font["COLR"], palette, gname
            )
            chrom = [c for c in cols if patcher.is_chromatic_hex(c)]
            self.assertAlmostEqual(
                patcher.compute_center_hue(chrom),
                expected_hue,
                delta=2.5,
                msg=f"Unexpected hue for U+{cp:04X}",
            )

        # 3b. 白系図形 (⚪) は白ハイライトを維持しつつ薄紫トーンへティントされること
        white_circle_cols = patcher._collect_colr_v1_glyph_colors(
            patched_font["COLR"], palette, cmap[0x26AA]
        )
        self.assertIn("#ffffff", white_circle_cols)
        tinted_circle = [c for c in white_circle_cols if not patcher.is_near_white_hex(c)]
        self.assertEqual(len(tinted_circle), 2)
        self.assertAlmostEqual(patcher.compute_center_hue(tinted_circle), 271.1, delta=3.0)

        # 3c. 白黒ボタン (🔲) は明暗コントラスト（暗部と明部）を維持していること
        bw_cols = patcher._collect_colr_v1_glyph_colors(
            patched_font["COLR"], palette, cmap[0x1F532]
        )
        self.assertIn("#ffffff", bw_cols)
        bw_non_white = [c for c in bw_cols if not patcher.is_near_white_hex(c)]
        self.assertEqual(len(bw_non_white), 4)

        # 4. 非対象グリフ（共有レイヤー・共有パレットを持つ 📴, 🧡, 🚫, ⚠）が一切変化していないこと
        before_palette = before_font["CPAL"].palettes[0]
        for untouched_cp in (0x1F4F4, 0x1F9E1, 0x1F6AB, 0x26A0):
            gname = cmap[untouched_cp]
            before = patcher._collect_colr_v1_glyph_colors(
                before_font["COLR"], before_palette, gname
            )
            after = patcher._collect_colr_v1_glyph_colors(
                patched_font["COLR"], palette, gname
            )
            self.assertEqual(
                before, after, f"Non-target glyph U+{untouched_cp:04X} was modified!"
            )

        before_font.close()
        patched_font.close()

    def test_source_color_change_raises_error_with_guidance(self):
        font = ttLib.TTFont(SOURCE_EMOJI, recalcBBoxes=False)
        # 変換元フォントの #ff9800 を別色に改変した状況を模擬する
        from fontTools.ttLib.tables.C_P_A_L_ import Color
        palette = font["CPAL"].palettes[0]
        changed = False
        for i, c in enumerate(palette):
            if (c.red, c.green, c.blue) == (0xFF, 0x98, 0x00):
                palette[i] = Color(blue=0x56, green=0x34, red=0x12, alpha=c.alpha)
                changed = True
                break
        self.assertTrue(changed)

        with self.assertRaises(patcher.EmojiColorPatchError) as ctx:
            patcher.apply_emoji_color_patch(
                font, str(ROOT / patcher.DEFAULT_PATCH_CONFIG_PATH)
            )

        msg = str(ctx.exception)
        self.assertIn("U+23F8", msg)
        self.assertIn("emoji-color-patch.json", msg)
        self.assertIn("見直してください", msg)
        font.close()


if __name__ == "__main__":
    unittest.main()

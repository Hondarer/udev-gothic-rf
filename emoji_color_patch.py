#!/usr/bin/env python3
"""絵文字カラーテーマパッチ（COLR v1 + CPAL / OpenType-SVG 両対応）。

Noto Color Emoji 由来の記号系絵文字について、グラデーションや陰影・アクセントを
維持したまま中心色相のみを Windows (Segoe UI Emoji) 系のカラーテーマへ寄せる。
変換元フォントの色が変わった場合はエラーを送出して処理を中止する。
"""

import colorsys
import copy
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from fontTools import ttLib
from fontTools.ttLib.tables.C_P_A_L_ import Color
from fontTools.ttLib.tables.S_V_G_ import SVGDocument

DEFAULT_PATCH_CONFIG_PATH = "doc/emoji-color-patch.json"
DEFAULT_CHROMA_MIN_SAT = 0.15
DEFAULT_CHROMA_MIN_VAL = 0.15


class EmojiColorPatchError(ValueError):
    """変換元フォントの色不一致やパッチ適用エラーを表す例外。"""


def parse_hex_color(hex_color: str) -> Optional[Tuple[int, int, int]]:
    text = hex_color.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", text):
        return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)
    if re.fullmatch(r"#[0-9a-f]{3}", text):
        return (
            int(text[1] * 2, 16),
            int(text[2] * 2, 16),
            int(text[3] * 2, 16),
        )
    return None


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02x}{g:02x}{b:02x}"


def is_chromatic_hex(
    hex_color: str,
    min_sat: float = DEFAULT_CHROMA_MIN_SAT,
    min_val: float = DEFAULT_CHROMA_MIN_VAL,
) -> bool:
    rgb = parse_hex_color(hex_color)
    if rgb is None:
        return False
    r, g, b = rgb
    _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return s >= min_sat and v >= min_val


def compute_center_hue(hex_colors: Iterable[str]) -> float:
    """彩度重み付きの円環平均で中心色相（0..360°）を算出する。"""
    sin_sum = 0.0
    cos_sum = 0.0
    for hx in hex_colors:
        rgb = parse_hex_color(hx)
        if rgb is None:
            continue
        r, g, b = rgb
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if s <= 0.0 or v <= 0.0:
            continue
        rad = h * 2.0 * math.pi
        sin_sum += math.sin(rad) * s
        cos_sum += math.cos(rad) * s
    if sin_sum == 0.0 and cos_sum == 0.0:
        raise EmojiColorPatchError("中心色相を計算できる有彩色が見つかりません。")
    return math.degrees(math.atan2(sin_sum, cos_sum)) % 360.0


def shift_hex_hsv(
    hex_color: str,
    delta_hue_deg: float,
    delta_sat: float = 0.0,
    delta_val: float = 0.0,
) -> str:
    """相対差を維持したまま HSV の中心値をシフトする。"""
    rgb = parse_hex_color(hex_color)
    if rgb is None:
        return hex_color
    r, g, b = rgb
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    new_h = ((h * 360.0 + delta_hue_deg) % 360.0) / 360.0
    new_s = max(0.0, min(1.0, s + delta_sat))
    new_v = max(0.0, min(1.0, v + delta_val))
    nr, ng, nb = colorsys.hsv_to_rgb(new_h, new_s, new_v)
    return rgb_to_hex(
        int(round(nr * 255)),
        int(round(ng * 255)),
        int(round(nb * 255)),
    )


def compute_center_sv(hex_colors: Iterable[str]) -> Tuple[float, float]:
    """有彩色群の平均彩度(S)と平均明度(V)を算出する。"""
    sats: List[float] = []
    vals: List[float] = []
    for hx in hex_colors:
        rgb = parse_hex_color(hx)
        if rgb is None:
            continue
        r, g, b = rgb
        _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        sats.append(s)
        vals.append(v)
    if not sats:
        raise EmojiColorPatchError("中心彩度・明度を計算できる有彩色が見つかりません。")
    return sum(sats) / len(sats), sum(vals) / len(vals)


def is_near_white_hex(hex_color: str, min_val: float = 0.98, max_sat: float = 0.03) -> bool:
    rgb = parse_hex_color(hex_color)
    if rgb is None:
        return False
    r, g, b = rgb
    _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return v >= min_val and s <= max_sat


def filter_target_colors(
    hex_colors: Iterable[str],
    mode: str,
    min_sat: float,
    min_val: float,
    preserve_white: bool = False,
) -> List[str]:
    unique_colors = sorted({c.lower() for c in hex_colors if parse_hex_color(c) is not None})
    if mode == "tint":
        if preserve_white:
            return [c for c in unique_colors if not is_near_white_hex(c)]
        return unique_colors
    return [c for c in unique_colors if is_chromatic_hex(c, min_sat, min_val)]


def build_color_map_for_glyph(
    target_colors: Iterable[str],
    target_hue_deg: float,
    target_saturation: Optional[float] = None,
    target_value: Optional[float] = None,
    mode: str = "chromatic",
) -> Dict[str, str]:
    """対象グリフの色群から中心HSVシフト（またはティント）による色変換マップを生成する。"""
    unique_colors = sorted({c.lower() for c in target_colors})
    center_sat, center_val = compute_center_sv(unique_colors)
    delta_sat = (target_saturation - center_sat) if target_saturation is not None else 0.0
    delta_val = (target_value - center_val) if target_value is not None else 0.0

    if mode == "tint":
        color_map: Dict[str, str] = {}
        new_h = (target_hue_deg % 360.0) / 360.0
        for c in unique_colors:
            rgb = parse_hex_color(c)
            assert rgb is not None
            r, g, b = rgb
            _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            new_s = max(0.0, min(1.0, s + delta_sat))
            new_v = max(0.0, min(1.0, v + delta_val))
            nr, ng, nb = colorsys.hsv_to_rgb(new_h, new_s, new_v)
            color_map[c] = rgb_to_hex(
                int(round(nr * 255)),
                int(round(ng * 255)),
                int(round(nb * 255)),
            )
        return color_map

    center_hue = compute_center_hue(unique_colors)
    delta_hue = target_hue_deg - center_hue
    return {
        c: shift_hex_hsv(c, delta_hue, delta_sat, delta_val) for c in unique_colors
    }


def parse_codepoint(code_str: str) -> int:
    text = code_str.strip().upper()
    if text.startswith("U+"):
        return int(text[2:], 16)
    if text.startswith("0X"):
        return int(text[2:], 16)
    return int(text, 16)


def load_patch_config(patch_path: str = DEFAULT_PATCH_CONFIG_PATH) -> dict:
    path = Path(patch_path)
    if not path.is_file():
        raise EmojiColorPatchError(
            f"カラーパッチ設定ファイルが見つかりません: {path}"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_colr_v1_glyph_colors(colr_table, cpal_palette, glyph_name: str) -> Set[str]:
    table = colr_table.table
    base_glyph_list = getattr(table, "BaseGlyphList", None)
    if base_glyph_list is None:
        return set()
    layer_list = getattr(table, "LayerList", None)
    layer_paints = layer_list.Paint if layer_list is not None else []

    record = next(
        (r for r in base_glyph_list.BaseGlyphPaintRecord if r.BaseGlyph == glyph_name),
        None,
    )
    if record is None:
        return set()

    colors: Set[str] = set()

    def walk(paint, visited: Set[int]):
        if paint is None or id(paint) in visited:
            return
        visited.add(id(paint))
        if hasattr(paint, "PaletteIndex"):
            idx = paint.PaletteIndex
            if 0 <= idx < len(cpal_palette):
                c = cpal_palette[idx]
                if c.alpha > 0:
                    colors.add(rgb_to_hex(c.red, c.green, c.blue))
        color_line = getattr(paint, "ColorLine", None)
        if color_line is not None:
            for stop in color_line.ColorStop:
                idx = stop.PaletteIndex
                if 0 <= idx < len(cpal_palette):
                    c = cpal_palette[idx]
                    if c.alpha > 0:
                        colors.add(rgb_to_hex(c.red, c.green, c.blue))
        if getattr(paint, "Format", None) == 1:
            first = paint.FirstLayerIndex
            for i in range(first, first + paint.NumLayers):
                if i < len(layer_paints):
                    walk(layer_paints[i], visited)
        for attr in ("Paint", "SourcePaint", "BackdropPaint"):
            sub = getattr(paint, attr, None)
            if sub is not None:
                walk(sub, visited)

    walk(record.Paint, set())
    return colors


def _get_or_add_cpal_index(
    cpal_table, rgba_cache: Dict[Tuple[int, int, int, int], int], hex_color: str, alpha: int
) -> int:
    rgb = parse_hex_color(hex_color)
    assert rgb is not None
    r, g, b = rgb
    key = (r, g, b, alpha)
    if key in rgba_cache:
        return rgba_cache[key]
    new_index = len(cpal_table.palettes[0])
    for palette in cpal_table.palettes:
        palette.append(Color(blue=b, green=g, red=r, alpha=alpha))
    cpal_table.numPaletteEntries = len(cpal_table.palettes[0])
    rgba_cache[key] = new_index
    return new_index


def _recolor_colr_v1_glyph(
    colr_table,
    cpal_table,
    rgba_cache: Dict[Tuple[int, int, int, int], int],
    glyph_name: str,
    color_map: Dict[str, str],
) -> int:
    """対象グリフの COLR v1 Paint ツリーを Copy-on-Write でリカラーする。"""
    table = colr_table.table
    base_glyph_list = getattr(table, "BaseGlyphList", None)
    if base_glyph_list is None:
        return 0
    layer_list = getattr(table, "LayerList", None)
    palette = cpal_table.palettes[0]

    record = next(
        (r for r in base_glyph_list.BaseGlyphPaintRecord if r.BaseGlyph == glyph_name),
        None,
    )
    if record is None:
        return 0

    replaced_count = 0

    def clone_and_recolor(paint):
        nonlocal replaced_count
        if paint is None:
            return None
        new_paint = copy.deepcopy(paint)

        if getattr(new_paint, "Format", None) == 1 and layer_list is not None:
            first = new_paint.FirstLayerIndex
            num = new_paint.NumLayers
            cloned_layers = [
                clone_and_recolor(layer_list.Paint[i])
                for i in range(first, first + num)
            ]
            new_first = len(layer_list.Paint)
            layer_list.Paint.extend(cloned_layers)
            layer_list.LayerCount = len(layer_list.Paint)
            new_paint.FirstLayerIndex = new_first

        if hasattr(new_paint, "PaletteIndex"):
            idx = new_paint.PaletteIndex
            if 0 <= idx < len(palette):
                c = palette[idx]
                old_hex = rgb_to_hex(c.red, c.green, c.blue)
                if old_hex in color_map:
                    new_paint.PaletteIndex = _get_or_add_cpal_index(
                        cpal_table, rgba_cache, color_map[old_hex], c.alpha
                    )
                    replaced_count += 1

        color_line = getattr(new_paint, "ColorLine", None)
        if color_line is not None:
            for stop in color_line.ColorStop:
                idx = stop.PaletteIndex
                if 0 <= idx < len(palette):
                    c = palette[idx]
                    old_hex = rgb_to_hex(c.red, c.green, c.blue)
                    if old_hex in color_map:
                        stop.PaletteIndex = _get_or_add_cpal_index(
                            cpal_table, rgba_cache, color_map[old_hex], c.alpha
                        )
                        replaced_count += 1

        for attr in ("Paint", "SourcePaint", "BackdropPaint"):
            sub = getattr(new_paint, attr, None)
            if sub is not None:
                setattr(new_paint, attr, clone_and_recolor(sub))

        return new_paint

    record.Paint = clone_and_recolor(record.Paint)
    return replaced_count


def _extract_svg_glyph_target_colors(
    svg_data: str,
    glyph_id: int,
    mode: str,
    min_sat: float,
    min_val: float,
    preserve_white: bool = False,
) -> Set[str]:
    pattern = re.compile(rf'<g id="glyph{glyph_id}"([^>]*)>(.*?)</g>', re.DOTALL)
    match = pattern.search(svg_data)
    if match is None:
        return set()
    body = match.group(2)
    raw_colors: Set[str] = set()
    for fill_val in re.findall(r'fill="([^"]+)"', body):
        norm = fill_val.strip().lower()
        rgb = parse_hex_color(norm)
        if rgb is not None:
            raw_colors.add(rgb_to_hex(*rgb))
    for grad_id in set(re.findall(r'url\(#([^)]+)\)', body)):
        gm = re.search(
            rf'<(?:linearGradient|radialGradient)\b[^>]*id="{re.escape(grad_id)}"[^>]*>.*?</(?:linearGradient|radialGradient)>',
            svg_data,
            re.DOTALL,
        )
        if gm is not None:
            for stop_val in re.findall(r'stop-color="([^"]+)"', gm.group(0)):
                norm = stop_val.strip().lower()
                rgb = parse_hex_color(norm)
                if rgb is not None:
                    raw_colors.add(rgb_to_hex(*rgb))
    return set(filter_target_colors(raw_colors, mode, min_sat, min_val, preserve_white))


def _extract_svg_glyph_chromatic_colors(
    svg_data: str,
    glyph_id: int,
    min_sat: float,
    min_val: float,
) -> Set[str]:
    return _extract_svg_glyph_target_colors(
        svg_data, glyph_id, "chromatic", min_sat, min_val, preserve_white=False
    )


def _recolor_svg_document(
    svg_data: str,
    glyph_color_maps: Dict[int, Dict[str, str]],
) -> str:
    """SVG ドキュメント内の対象グリフ <g> と参照グラデーションのみをリカラーする。"""
    cloned_gradients: List[str] = []

    for glyph_id, color_map in glyph_color_maps.items():
        group_pattern = re.compile(
            rf'(<g id="glyph{glyph_id}"[^>]*>)(.*?)(</g>)',
            re.DOTALL,
        )
        match = group_pattern.search(svg_data)
        if match is None:
            continue
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)

        def replace_fill(m):
            val = m.group(1)
            rgb = parse_hex_color(val)
            if rgb is None:
                return m.group(0)
            hx = rgb_to_hex(*rgb)
            if hx in color_map:
                return f'fill="{color_map[hx].upper()}"'
            return m.group(0)

        new_body = re.sub(r'fill="([^"]+)"', replace_fill, body)

        # グラデーション参照がある場合は、他グリフへの副作用を避けるため複製して置換する
        grad_ids = sorted(set(re.findall(r'url\(#([^)]+)\)', new_body)))
        for grad_id in grad_ids:
            grad_pattern = re.compile(
                rf'(<(?:linearGradient|radialGradient)\b[^>]*id="{re.escape(grad_id)}"[^>]*>.*?</(?:linearGradient|radialGradient)>)',
                re.DOTALL,
            )
            gm = grad_pattern.search(svg_data)
            if gm is None:
                continue
            new_grad_id = f"{grad_id}_p{glyph_id}"
            grad_xml = gm.group(1)
            grad_xml = re.sub(
                rf'id="{re.escape(grad_id)}"',
                f'id="{new_grad_id}"',
                grad_xml,
                count=1,
            )

            def replace_stop(sm):
                val = sm.group(1)
                rgb = parse_hex_color(val)
                if rgb is None:
                    return sm.group(0)
                hx = rgb_to_hex(*rgb)
                if hx in color_map:
                    return f'stop-color="{color_map[hx].upper()}"'
                return sm.group(0)

            grad_xml = re.sub(r'stop-color="([^"]+)"', replace_stop, grad_xml)
            cloned_gradients.append(grad_xml)
            new_body = new_body.replace(f"url(#{grad_id})", f"url(#{new_grad_id})")

        svg_data = (
            svg_data[: match.start()]
            + open_tag
            + new_body
            + close_tag
            + svg_data[match.end() :]
        )

    if cloned_gradients:
        insertion = "".join(cloned_gradients)
        if "</defs>" in svg_data:
            svg_data = svg_data.replace("</defs>", f"{insertion}</defs>", 1)
        else:
            svg_data = re.sub(
                r"(<svg\b[^>]*>)",
                rf"\1<defs>{insertion}</defs>",
                svg_data,
                count=1,
            )

    return svg_data


def apply_emoji_color_patch(
    font: ttLib.TTFont,
    patch_path: str = DEFAULT_PATCH_CONFIG_PATH,
) -> Dict[str, int]:
    """フォントの COLR/CPAL と SVG テーブルへカラーテーマパッチを適用する。

    変換元フォントの色が期待値と一致しない場合は EmojiColorPatchError を送出し、
    処理を中止する。
    """
    if "COLR" not in font or "CPAL" not in font:
        return {"patched_glyphs": 0}
    if font["COLR"].version != 1:
        raise EmojiColorPatchError(
            f"未対応の COLR バージョンです (version={font['COLR'].version})。COLR v1 が必要です。"
        )

    config = load_patch_config(patch_path)
    min_sat = float(config.get("chromatic_min_saturation", DEFAULT_CHROMA_MIN_SAT))
    min_val = float(config.get("chromatic_min_value", DEFAULT_CHROMA_MIN_VAL))

    cmap = font.getBestCmap() or {}
    colr_table = font["COLR"]
    cpal_table = font["CPAL"]
    palette = cpal_table.palettes[0]

    # 1. 全対象グリフの変換元色を検証し、色変換マップを事前構築する（1件でも不一致なら中止）
    validation_errors: List[str] = []
    glyph_plans: List[Tuple[int, str, int, Dict[str, str]]] = []
    svg_table = font["SVG "] if "SVG " in font else None

    for rule in config.get("rules", []):
        rule_name = rule.get("name", "unnamed")
        mode = rule.get("mode", "chromatic")
        preserve_white = bool(rule.get("preserve_white", False))
        target_hue = float(rule["target_hue"])
        target_sat = (
            float(rule["target_saturation"])
            if rule.get("target_saturation") is not None
            else None
        )
        target_val = (
            float(rule["target_value"])
            if rule.get("target_value") is not None
            else None
        )
        for entry in rule.get("entries", []):
            cp = parse_codepoint(entry["codepoint"])
            expected_colors = sorted({c.lower() for c in entry["expected_source_colors"]})
            glyph_name = cmap.get(cp)
            if glyph_name is None:
                # 収録対象外（例：除外絵文字）の場合はスキップ
                continue

            colr_colors = _collect_colr_v1_glyph_colors(colr_table, palette, glyph_name)
            if not colr_colors:
                # カラー絵文字として収録されていない場合はスキップ
                continue

            actual_target_colors = filter_target_colors(
                colr_colors, mode, min_sat, min_val, preserve_white
            )
            if actual_target_colors != expected_colors:
                missing = sorted(set(expected_colors) - set(actual_target_colors))
                unexpected = sorted(set(actual_target_colors) - set(expected_colors))
                validation_errors.append(
                    f"  - {entry['codepoint']} {chr(cp)} ({glyph_name}, rule={rule_name}): "
                    f"COLR対象色が不一致 expected={expected_colors}, actual={actual_target_colors} "
                    f"(missing={missing}, unexpected={unexpected})"
                )
                continue

            glyph_id = font.getGlyphID(glyph_name)
            if svg_table is not None:
                for doc in svg_table.docList:
                    if doc.startGlyphID <= glyph_id <= doc.endGlyphID:
                        svg_target = _extract_svg_glyph_target_colors(
                            doc.data, glyph_id, mode, min_sat, min_val, preserve_white
                        )
                        unknown_svg = sorted(svg_target - set(expected_colors))
                        if unknown_svg:
                            validation_errors.append(
                                f"  - {entry['codepoint']} {chr(cp)} ({glyph_name}, rule={rule_name}): "
                                f"SVGに想定外の対象色を検出 unexpected_svg={unknown_svg}, "
                                f"expected_subset_of={expected_colors}"
                            )
                        break

            color_map = build_color_map_for_glyph(
                expected_colors,
                target_hue,
                target_saturation=target_sat,
                target_value=target_val,
                mode=mode,
            )
            glyph_plans.append((cp, glyph_name, glyph_id, color_map))

    if validation_errors:
        details = "\n".join(validation_errors)
        raise EmojiColorPatchError(
            "変換元絵文字フォントの色がパッチ定義と一致しません。処理を中止します。\n"
            f"設定ファイル ({patch_path}) のパッチ内容を見直してください。\n"
            f"不一致の詳細:\n{details}"
        )

    # 2. COLR v1 + CPAL へ適用（Copy-on-Write）
    rgba_cache: Dict[Tuple[int, int, int, int], int] = {
        (c.red, c.green, c.blue, c.alpha): i for i, c in enumerate(palette)
    }
    colr_updates = 0
    for _, glyph_name, _, color_map in glyph_plans:
        colr_updates += _recolor_colr_v1_glyph(
            colr_table, cpal_table, rgba_cache, glyph_name, color_map
        )

    # 3. SVG テーブルへ適用
    svg_docs_updated = 0
    if svg_table is not None and glyph_plans:
        gid_to_map = {gid: cmap_dict for _, _, gid, cmap_dict in glyph_plans}
        new_docs = []
        for doc in svg_table.docList:
            doc_targets = {
                gid: gid_to_map[gid]
                for gid in range(doc.startGlyphID, doc.endGlyphID + 1)
                if gid in gid_to_map
            }
            if doc_targets:
                new_data = _recolor_svg_document(doc.data, doc_targets)
                new_docs.append(
                    SVGDocument(
                        new_data,
                        doc.startGlyphID,
                        doc.endGlyphID,
                        compressed=doc.compressed,
                    )
                )
                svg_docs_updated += 1
            else:
                new_docs.append(doc)
        svg_table.docList = new_docs

    return {
        "patched_glyphs": len(glyph_plans),
        "colr_paint_updates": colr_updates,
        "svg_docs_updated": svg_docs_updated,
    }


def main():
    if len(sys.argv) < 3:
        print(
            "Usage: python emoji_color_patch.py <input.ttf> <output.ttf> [patch_config.json]",
            file=sys.stderr,
        )
        sys.exit(1)
    input_path = sys.argv[1]
    output_path = sys.argv[2]
    config_path = sys.argv[3] if len(sys.argv) > 3 else DEFAULT_PATCH_CONFIG_PATH

    font = ttLib.TTFont(input_path, recalcBBoxes=False)
    stats = apply_emoji_color_patch(font, config_path)
    font.save(output_path)
    font.close()
    print(f"Applied emoji color patch: {stats}")


if __name__ == "__main__":
    main()

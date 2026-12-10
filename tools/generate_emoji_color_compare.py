#!/usr/bin/env python3
"""絵文字カラー比較・評価用 HTML (`doc/emoji-color-compare.html`) を生成するツール。

`source/NotoColorEmoji-Regular.ttf` と `doc/emoji-color-patch.json`
（および Windows 環境であれば `C:/Windows/Fonts/seguiemj.ttf`）から直接
スタンドアロン HTML を生成する。中間ファイルは不要。
"""

import argparse
import colorsys
import json
import sys
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fontTools import ttLib
import emoji_color_patch as patcher

DEFAULT_NOTO_PATH = ROOT / "source" / "NotoColorEmoji-Regular.ttf"
DEFAULT_SEGOE_PATH = Path("C:/Windows/Fonts/seguiemj.ttf")
DEFAULT_PATCH_CONFIG = ROOT / patcher.DEFAULT_PATCH_CONFIG_PATH
DEFAULT_OUTPUT_HTML = ROOT / "doc" / "emoji-color-compare.html"

SYMBOL_RANGES: List[Tuple[int, int]] = [
    (0x00A9, 0x00AE),  # © ®
    (0x2000, 0x2BFF),  # Punctuation, arrows, technical, geometric, misc symbols, dingbats
    (0x3030, 0x3299),  # CJK symbols
    (0x1F170, 0x1F251),  # Enclosed alphanumeric / ideographic
    (0x1F500, 0x1F54F),  # Media, arrows, buttons, religious symbols
    (0x1F6AB, 0x1F6C5),  # Transport / map signs
    (0x1F7E0, 0x1F7FF),  # Geometric shapes extended
    (0x1F90D, 0x1F90F),  # Hearts
    (0x1FA75, 0x1FA77),  # Light blue / grey / pink hearts
]


def is_symbol_candidate(cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in SYMBOL_RANGES)


def pick_representative_hex(colors: Set[str]) -> str:
    chrom = sorted(c for c in colors if patcher.is_chromatic_hex(c))
    if chrom:
        center_h = patcher.compute_center_hue(chrom)
        def dist(hx: str) -> float:
            rgb = patcher.parse_hex_color(hx)
            assert rgb is not None
            h, _, _ = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
            d = abs(h * 360.0 - center_h)
            return min(d, 360.0 - d)
        return min(chrom, key=dist)
    non_white = sorted(c for c in colors if not patcher.is_near_white_hex(c))
    if non_white:
        return non_white[len(non_white) // 2]
    return sorted(colors)[0] if colors else "#888888"


def collect_items(
    noto_path: Path,
    patch_config_path: Path,
    segoe_path: Optional[Path],
) -> Tuple[List[dict], List[Tuple[str, str, int]]]:
    config = patcher.load_patch_config(str(patch_config_path))
    noto = ttLib.TTFont(noto_path, recalcBBoxes=False)
    noto_cmap = noto.getBestCmap() or {}
    noto_colr = noto["COLR"]
    noto_pal = noto["CPAL"].palettes[0]
    noto_colr_bases = {
        r.BaseGlyph for r in noto_colr.table.BaseGlyphList.BaseGlyphPaintRecord
    }

    segoe = None
    segoe_cmap: Dict[int, str] = {}
    segoe_colr = None
    segoe_pal = None
    if segoe_path is not None and segoe_path.is_file():
        segoe = ttLib.TTFont(segoe_path, recalcBBoxes=False)
        segoe_cmap = segoe.getBestCmap() or {}
        segoe_colr = segoe["COLR"]
        segoe_pal = segoe["CPAL"].palettes[0]

    cp_to_rule: Dict[int, str] = {}
    rule_meta: List[Tuple[str, str, int]] = []
    patched_cps: Set[int] = set()
    for rule in config.get("rules", []):
        rname = rule["name"]
        rdesc = rule.get("description", rname)
        entries = rule.get("entries", [])
        rule_meta.append((rname, rdesc, len(entries)))
        for ent in entries:
            cp = patcher.parse_codepoint(ent["codepoint"])
            cp_to_rule[cp] = rname
            patched_cps.add(cp)

    candidate_cps = sorted(
        cp
        for cp, gname in noto_cmap.items()
        if gname in noto_colr_bases and (cp in patched_cps or is_symbol_candidate(cp))
    )

    items: List[dict] = []
    for cp in candidate_cps:
        ng = noto_cmap[cp]
        n_cols = patcher._collect_colr_v1_glyph_colors(noto_colr, noto_pal, ng)
        if not n_cols:
            continue
        n_hex = pick_representative_hex(n_cols)

        s_hex = n_hex
        if segoe is not None and cp in segoe_cmap:
            s_cols = patcher._collect_colr_v1_glyph_colors(
                segoe_colr, segoe_pal, segoe_cmap[cp]
            )
            if s_cols:
                s_hex = pick_representative_hex(s_cols)

        rule_name = cp_to_rule.get(cp, "unpatched")
        items.append(
            {
                "cp": cp,
                "code": f"U+{cp:04X}",
                "char": chr(cp),
                "name": unicodedata.name(chr(cp), f"U+{cp:04X}"),
                "group": rule_name,
                "patched": cp in cp_to_rule,
                "notoHex": n_hex,
                "segoeHex": s_hex,
            }
        )

    noto.close()
    if segoe is not None:
        segoe.close()

    items.sort(key=lambda x: (0 if x["patched"] else 1, x["group"], x["cp"]))
    return items, rule_meta


def render_html(items: List[dict], rule_meta: List[Tuple[str, str, int]]) -> str:
    patched_count = sum(1 for x in items if x["patched"])
    unpatched_count = len(items) - patched_count
    rule_options = "\n".join(
        f'      <option value="{rname}">{rname} ({cnt})</option>'
        for rname, _, cnt in rule_meta
    )

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>UDEV Gothic EM vs Segoe UI Emoji 記号カラー比較ツール</title>
<style>
  :root {{ --bg: #1e1e1e; --card: #2a2a2a; --text: #eee; --muted: #aaa; --border: #444; }}
  body {{ font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 16px; }}
  body.light {{ --bg: #f5f5f5; --card: #fff; --text: #222; --muted: #666; --border: #ddd; }}
  h1 {{ font-size: 1.25rem; margin: 0 0 12px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; background: var(--card); padding: 12px; border-radius: 8px; border: 1px solid var(--border); margin-bottom: 14px; }}
  .controls label {{ font-size: 0.85rem; display: flex; align-items: center; gap: 6px; }}
  input[type="text"], select {{ background: var(--bg); color: var(--text); border: 1px solid var(--border); border-radius: 4px; padding: 4px 8px; font-size: 0.85rem; }}
  button {{ background: #0078d4; color: #fff; border: none; border-radius: 4px; padding: 6px 12px; cursor: pointer; font-size: 0.85rem; }}
  button:hover {{ background: #1084d8; }}
  .status {{ font-size: 0.85rem; color: var(--muted); margin-bottom: 10px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(235px, 1fr)); gap: 10px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 10px; display: flex; flex-direction: column; gap: 6px; }}
  .card.is-patched {{ border-color: #1d6f42; }}
  .card-header {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; font-size: 0.78rem; color: var(--muted); }}
  .status-pill {{ font-size: 0.68rem; font-weight: 600; padding: 1px 6px; border-radius: 4px; }}
  .status-pill.patched {{ background: #15803d; color: #fff; }}
  .status-pill.unpatched {{ background: #52525b; color: #e4e4e7; }}
  .rule-label {{ font-size: 0.68rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .pair {{ display: flex; justify-content: space-around; align-items: center; padding: 6px 0; }}
  .sample {{ text-align: center; }}
  .glyph {{ font-size: 44px; line-height: 1.2; height: 54px; display: flex; align-items: center; justify-content: center; }}
  .sample-label {{ font-size: 0.7rem; color: var(--muted); }}
  .name {{ font-size: 0.72rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .swatches {{ display: flex; gap: 3px; align-items: center; font-size: 0.72rem; }}
  .dot {{ width: 12px; height: 12px; border-radius: 3px; display: inline-block; border: 1px solid rgba(128,128,128,0.5); }}
</style>
</head>
<body>
<h1>UDEV Gothic EM vs Segoe UI Emoji 記号カラー比較</h1>
<div class="controls">
  <label>生成フォント名: <input id="genFontName" type="text" value="UDEV Gothic HSRFJPDOCEM" style="width:190px"></label>
  <label>または .ttf 読込: <input id="ttfFile" type="file" accept=".ttf,.otf"></label>
  <label>比較フォント: <input id="winFontName" type="text" value="Segoe UI Emoji" style="width:140px"></label>
  <label>グループ:
    <select id="groupFilter">
      <option value="patched">変換対象すべて ({patched_count})</option>
      <option value="unpatched">未対象すべて ({unpatched_count})</option>
      <option value="all">全記号候補 ({len(items)})</option>
      <optgroup label="ルール別 ({len(rule_meta)} ルール)">
{rule_options}
      </optgroup>
    </select>
  </label>
  <label>検索: <input id="searchBox" type="text" placeholder="U+23F8 / PAUSE / ⏸" style="width:140px"></label>
  <label><input id="useVs16" type="checkbox" checked> U+FE0F (VS16) 付与</label>
  <label><input id="lightMode" type="checkbox"> ライト背景</label>
  <button id="measureBtn">Canvasで実描画色差を計測</button>
</div>
<div class="status" id="status">ヒント: 生成済み .ttf を「.ttf 読込」から選ぶと、システム未インストールでも確実に実描画を比較できます。各カード右上に [変換対象] / [未対象] を表示します。</div>
<div class="grid" id="grid"></div>

<script>
const ITEMS = {json.dumps(items, ensure_ascii=False)};
let loadedCustomFont = null;

document.getElementById("ttfFile").addEventListener("change", async (e) => {{
  const file = e.target.files[0];
  if (!file) return;
  const buf = await file.arrayBuffer();
  const face = new FontFace("LoadedGenFont", buf);
  await face.load();
  document.fonts.add(face);
  loadedCustomFont = "LoadedGenFont";
  document.getElementById("status").textContent = `読み込み完了: ${{file.name}} (FontFace API 経由で描画中)`;
  render();
}});

["genFontName", "winFontName", "groupFilter", "searchBox", "useVs16"].forEach(id => {{
  document.getElementById(id).addEventListener("input", render);
  document.getElementById(id).addEventListener("change", render);
}});
document.getElementById("lightMode").addEventListener("change", (e) => {{
  document.body.classList.toggle("light", e.target.checked);
}});

function getGenFontFamily() {{
  return loadedCustomFont ? `"${{loadedCustomFont}}", sans-serif` : `"${{document.getElementById("genFontName").value}}", sans-serif`;
}}
function getWinFontFamily() {{
  return `"${{document.getElementById("winFontName").value}}", sans-serif`;
}}

function filteredItems() {{
  const g = document.getElementById("groupFilter").value;
  const q = document.getElementById("searchBox").value.trim().toLowerCase();
  let list = ITEMS;
  if (g === "patched") list = list.filter(x => x.patched);
  else if (g === "unpatched") list = list.filter(x => !x.patched);
  else if (g !== "all") list = list.filter(x => x.group === g);
  if (q) {{
    list = list.filter(x =>
      x.code.toLowerCase().includes(q) ||
      x.name.toLowerCase().includes(q) ||
      x.char.includes(q) ||
      x.group.toLowerCase().includes(q)
    );
  }}
  return list;
}}

function render() {{
  const list = filteredItems();
  const vs16 = document.getElementById("useVs16").checked ? "\\uFE0F" : "";
  const genFam = getGenFontFamily();
  const winFam = getWinFontFamily();
  const grid = document.getElementById("grid");
  grid.innerHTML = "";
  for (const it of list) {{
    const txt = it.char + vs16;
    const card = document.createElement("div");
    card.className = "card" + (it.patched ? " is-patched" : "");
    const statusTag = it.patched
      ? `<span class="status-pill patched">変換対象</span>`
      : `<span class="status-pill unpatched">未対象</span>`;
    const ruleLabel = it.patched ? it.group : "-";
    card.innerHTML = `
      <div class="card-header">
        <span>${{it.code}}</span>
        ${{statusTag}}
      </div>
      <div class="rule-label" title="${{ruleLabel}}">ルール: ${{ruleLabel}}</div>
      <div class="pair">
        <div class="sample">
          <div class="glyph" style='font-family: ${{genFam}}'>${{txt}}</div>
          <div class="sample-label">生成フォント</div>
        </div>
        <div class="sample">
          <div class="glyph" style='font-family: ${{winFam}}'>${{txt}}</div>
          <div class="sample-label">Windows標準</div>
        </div>
      </div>
      <div class="swatches">
        <span class="dot" style="background:${{it.notoHex}}"></span><span>${{it.notoHex}}</span>
        <span>→</span>
        <span class="dot" style="background:${{it.segoeHex}}"></span><span>${{it.segoeHex}}</span>
        ${{it.canvasDiff !== undefined ? `<span style="margin-left:auto">ΔRGB:${{it.canvasDiff}}</span>` : ""}}
      </div>
      <div class="name" title="${{it.name}}">${{it.name}}</div>
    `;
    grid.appendChild(card);
  }}
}}

function avgChromaticRGB(ctx, ch, fontFam) {{
  ctx.clearRect(0, 0, 64, 64);
  ctx.font = `44px ${{fontFam}}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(ch, 32, 34);
  const d = ctx.getImageData(0, 0, 64, 64).data;
  let r=0, g=0, b=0, n=0;
  for (let i=0; i<d.length; i+=4) {{
    if (d[i+3] < 128) continue;
    const mx = Math.max(d[i], d[i+1], d[i+2]);
    const mn = Math.min(d[i], d[i+1], d[i+2]);
    if (mx - mn < 25) continue;
    r += d[i]; g += d[i+1]; b += d[i+2]; n++;
  }}
  return n > 10 ? [r/n, g/n, b/n] : null;
}}

document.getElementById("measureBtn").addEventListener("click", () => {{
  const canvas = document.createElement("canvas");
  canvas.width = 64; canvas.height = 64;
  const ctx = canvas.getContext("2d", {{ willReadFrequently: true }});
  const vs16 = document.getElementById("useVs16").checked ? "\\uFE0F" : "";
  const genFam = getGenFontFamily();
  const winFam = getWinFontFamily();
  let measured = 0;
  for (const it of ITEMS) {{
    const a = avgChromaticRGB(ctx, it.char + vs16, genFam);
    const b = avgChromaticRGB(ctx, it.char + vs16, winFam);
    if (a && b) {{
      it.canvasDiff = Math.round(Math.hypot(a[0]-b[0], a[1]-b[1], a[2]-b[2]));
      measured++;
    }} else {{
      it.canvasDiff = 0;
    }}
  }}
  ITEMS.sort((a, b) => (b.canvasDiff || 0) - (a.canvasDiff || 0));
  document.getElementById("status").textContent = `Canvas実測完了 (${{measured}}文字) — 実描画のRGB色差が大きい順にソートしました。`;
  render();
}});

render();
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(
        description="絵文字カラー比較・評価用 HTML (doc/emoji-color-compare.html) を生成する"
    )
    parser.add_argument("--noto", type=Path, default=DEFAULT_NOTO_PATH)
    parser.add_argument("--segoe", type=Path, default=DEFAULT_SEGOE_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_PATCH_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_HTML)
    args = parser.parse_args()

    items, rule_meta = collect_items(args.noto, args.config, args.segoe)
    html = render_html(items, rule_meta)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    patched = sum(1 for x in items if x["patched"])
    print(
        f"Generated {args.output} "
        f"(patched={patched}, unpatched={len(items) - patched}, total={len(items)})"
    )


if __name__ == "__main__":
    main()

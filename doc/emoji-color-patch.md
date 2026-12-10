# 絵文字カラーテーマパッチ (`emoji_color_patch.py`)

## 概要

絵文字対応版（`EM` バリアント）に合成する [Noto Color Emoji](https://github.com/googlefonts/noto-emoji) のうち、Windows 標準絵文字（Segoe UI Emoji）とカラーテーマが大きく異なる記号系グリフ（ボタン・星座・性別／案内記号・UI アクセント・緑系／白黒系記号など）について、ビルド時に色調を Windows 側へ寄せるパッチを適用しています。

- グリフ形状は Noto Color Emoji のまま維持し、色のみを調整します（Segoe UI Emoji のグリフデータは一切使用しません）。
- 単色の塗りつぶしにはせず、各グリフ内の陰影・ハイライト・グラデーションの相対差を維持します。
- DirectWrite / Windows Terminal 向けの **OpenType-SVG (`SVG `)** と、VS Code / Chromium 系向けの **COLR v1 + CPAL** の両方に同一の変換を適用します。

---

## 関連ファイル

| ファイル | 役割 |
| --- | --- |
| `emoji_color_patch.py` | 独立したカラーパッチ処理モジュール（単体 CLI としても実行可能） |
| `doc/emoji-color-patch.json` | 対象コードポイント、目標 HSV、変換元の期待色リストを定義する設定ファイル（30 ルール・204 文字） |
| `fonttools_script.py` | `transplant_emoji_color_tables()` 末尾から `apply_emoji_color_patch()` を呼び出すフック |
| `tests/test_emoji_color_patch.py` | 色変換ロジック、COLR/SVG 両対応、非対象グリフ無影響、元フォント変化検知のユニットテスト |
| `tools/generate_emoji_color_compare.py` | ブラウザ目視評価用の比較 HTML を再生成する自己完結スクリプト |
| `doc/emoji-color-compare.html` | 生成済み TTF と Segoe UI Emoji をブラウザで並べて比較・Canvas 色差計測できる評価ツール |

---

## 変換対象（30 ルール・204 文字）

詳細は [doc/emoji-color-patch.json](emoji-color-patch.json) を参照してください。

| グループ | ルール名 | モード | 目標中心 HSV (`H° / S / V`) | 主な対象文字（文字数） |
| --- | --- | --- | --- | --- |
| オレンジ→青ボタン群 | `orange_to_blue_buttons` | `chromatic` | `210.4 / 0.63 / 0.94` | `⏏` `⏩` `⏪` `⏫` `⏬` `⏭` `⏮` `⏯` `⏸` `⏹` `⏺` `▶` `◀` `🎦` `📶` `🔀` `🔁` `🔂` `🔼` `🔽` (20) |
| 星座記号 | `zodiac_to_purple` | `chromatic` | `259.5 / 0.55 / 0.86` | `♈`〜`♓`, `⛎` (13) |
| 性別・案内記号 | `gender_female_to_pink` | `chromatic` | `322.4 / 0.62 / 0.94` | `♀` (1) |
| 性別・案内記号 | `gender_male_to_blue` | `chromatic` | `210.4 / 0.63 / 0.94` | `♂` (1) |
| 性別・案内記号 | `gender_transgender_and_womens_to_purple` | `chromatic` | `259.5 / 0.55 / 0.86` | `⚧` `🚺` (2) |
| 案内記号ボタン | `sign_buttons_to_blue` | `chromatic` | `210.4 / 0.63 / 0.94` | `Ⓜ` `♿` `🏧` `🚮` `🚰` `🚹` `🚻` `🚼` `🚾` `🛂` `🛃` `🛄` `🛅` (13) |
| ブルーグレー系ボタン記号 | `slate_blue_buttons_to_blue` | `chromatic` | `210.4 / 0.63 / 0.94` | `🔃` `🔄` `↔`〜`⬇`（矢印14種）`ℹ` `🅿` `🆒` `🆓` `🆕` `🆖` `🆗` `🆙` `🈁` `🈂` `🈳` `🔟` `🔠` `🔡` `🔢` `🔣` `🔤` (33) |
| UI アクセント | `ui_accent_to_blue` | `chromatic` | `216.5 / 0.72 / 0.89` | `♾` `⚕` (2) |
| UI アクセント | `ui_accent_to_indigo` | `chromatic` | `254.5 / 0.50 / 0.73` | `☑` `✔` `🔙` `🔚` `🔛` `🔜` `🔝` (7) |
| 緑系記号・図形 | `green_symbols_to_mint` | `chromatic` | `149.0 / 0.50 / 0.81` | `🟢` `❎` `✳` `❇` `🟩` `🈯` `✅` (7) |
| キーボード | `keyboard_to_neutral_gray` | `tint` | `268.8 / 0.11 / 0.75` | `⌨` (1) |
| ダークグレー記号 | `dark_gray_symbols_to_indigo` | `tint` | `254.5 / 0.47 / 0.71` | `™` `✖` `➕` `➖` `➗` `➰` `➿` `〰` `🟰` (9) |
| チェス・トランプ黒記号 | `dark_suit_and_chess_to_indigo` | `tint` | `250.4 / 0.43 / 0.57` | `♟` `♠` `♣` (3) |
| 白系図形 | `white_shapes_to_lavender_white` | `tint` | `271.1 / 0.21 / 0.84` | `▫` `◻` `◽` `⚪` `⬜` (5) |
| 白いハート | `white_heart_to_lavender_white` | `tint` | `271.3 / 0.15 / 0.90` | `🤍` (1) |
| 黒い円 | `black_circle_to_plum_black` | `tint` | `269.7 / 0.25 / 0.35` | `⚫` (1) |
| グレーハート | `gray_heart_to_plum_gray` | `tint` | `269.2 / 0.15 / 0.67` | `🩶` (1) |
| 白黒ボタン | `bw_square_buttons_to_plum_gray` | `tint` | `269.5 / 0.22 / 維持` | `🔘` `🔲` `🔳` (3) |
| 黒系四角図形 | `black_squares_to_plum_black` | `tint` | `266.2 / 0.20 / 0.31` | `▪` `◼` `◾` `⬛` (4) |
| 赤系記号・ボタン・図形 | `red_symbols_to_rose_red` | `chromatic` | `344.0 / 0.72 / 0.93` | `‼` `⁉` `♥` `♦` `⛔` `❌` `❓` `❗` `❣` `❤` `⭕` `㊗` `㊙` `🅰` `🅱` `🅾` `🆎` `🆑` `🆘` `🈲` `🈴` `🈵` `🈹` `🉐` `💔` `💢` `💯` `🔴` `🔺` `🔻` `🟥` (31) |
| オレンジ系ボタン・明るさ記号 | `orange_buttons_to_segoe_orange` | `chromatic` | `24.2 / 0.71 / 0.99` | `✴` `🆚` `🈚` `🈶` `🈷` `🈸` `🈺` `🉑` `🔅` `🔆` (10) |
| 黄色系記号・図形 | `yellow_symbols_to_amber` | `chromatic` | `33.0 / 0.65 / 0.93` | `🔱` `🚸` `🟡` `🟨` (4) |
| オレンジ図形 | `orange_shapes_to_vermilion` | `chromatic` | `11.0 / 0.68 / 0.95` | `🔶` `🔸` `🟠` `🟧` (4) |
| 茶色図形・ハート | `brown_shapes_to_deep_brown` | `chromatic` | `354.0 / 0.41 / 0.54` | `🟤` `🟫` `🤎` (3) |
| 青系図形 | `blue_shapes_to_segoe_blue` | `chromatic` | `215.5 / 0.67 / 0.85` | `🔵` `🔷` `🔹` `🟦` (4) |
| 水色ハート | `light_blue_heart_to_segoe_light_blue` | `chromatic` | `203.4 / 0.63 / 0.90` | `🩵` (1) |
| 青いハート | `blue_heart_to_segoe_blue` | `chromatic` | `220.6 / 0.73 / 0.95` | `💙` (1) |
| 紫系記号・図形 | `purple_symbols_to_segoe_purple` | `chromatic` | `259.5 / 0.55 / 0.86` | `☦` `☪` `☮` `☯` `☸` `⚛` `✝` `✡` `🆔` `💟` `🔯` `🕉` `🕎` `🛐` `🟣` `🟪` `🪯` (17) |
| 紫のハート | `purple_heart_to_segoe_purple` | `chromatic` | `270.6 / 0.74 / 0.92` | `💜` (1) |
| ピンクハート | `pink_heart_to_segoe_pink` | `chromatic` | `330.1 / 0.66 / 0.95` | `🩷` (1) |

---

## 変換方式と副作用防止の仕組み

### 1. 中心 HSV シフトと 2 つのモード

- **`chromatic` モード**:
  - 対象グリフから有彩色（`S >= 0.15` かつ `V >= 0.15`）のみを抽出し、白・黒・グレーのアイコン本体や輪郭は維持します。
  - 有彩色群の彩度重み付き円環平均色相および平均 S/V を求め、目標 HSV との差分だけ各色をシフトすることで、陰影・ハイライト・グラデーションの相対差を維持します。
- **`tint` モード**:
  - 元が無彩色・低彩度の記号向けです。対象色の色相を `target_hue` へ設定し、S/V は中心値からの加算シフトで明暗コントラストを維持します（`target_value: null` の場合は元の明度をそのまま維持）。
  - `preserve_white: true` の場合、白ハイライト（`V >= 0.98, S <= 0.03`）は変換対象から除外します。

### 2. COLR v1 + CPAL と SVG の独立書き換え

- **COLR v1 + CPAL**: 既存の `CPAL` エントリや共有 `LayerList` は非対象グリフ（例：`🧡` や `📴` など）からも参照されているため直接上書きしません。変換後の新色は `CPAL` 末尾へ追記し、対象グリフの `PaintColrLayers` を Copy-on-Write で複製した上で `PaletteIndex` のみを付け替えます。
- **OpenType-SVG**: 対象グリフの `<g id="glyph{gid}">` 内の `fill` のみを置換します。グラデーション参照（`url(#...)`、例：`♂`）を含む場合は、参照先の `<linearGradient>` / `<radialGradient>` を `{gradId}_p{gid}` として複製し、`stop-color` を置換して差し替えます。

---

## 変換元フォント更新時の検知とメンテナンス

`doc/emoji-color-patch.json` の各エントリには、変換元フォント（`source/NotoColorEmoji-Regular.ttf`）で期待される対象色一覧 `expected_source_colors` を記録しています。

ビルド時に以下を事前検証し、1 件でも不一致があれば **`EmojiColorPatchError` を送出して処理を中止**します。

- COLR v1 の対象色集合が `expected_source_colors` と完全一致すること
- SVG の対象グリフに `expected_source_colors` 以外の想定外の色が含まれていないこと

### 変換元フォントを更新してエラーが発生した場合の手順

1. エラーメッセージに表示されたコードポイント・期待色 (`expected`)・実際色 (`actual`) を確認する。
2. 新しい Noto Color Emoji の色構成に合わせて `doc/emoji-color-patch.json` の `expected_source_colors` や対象ルールを見直す。
3. ユニットテストを実行して検証する：
   ```powershell
   python -m unittest tests/test_emoji_color_patch.py -v
   ```
4. 既存の生成済み TTF に対して単体でパッチ適用を試すこともできます：
   ```powershell
   python emoji_color_patch.py input.ttf output.ttf
   ```
5. ブラウザでの目視評価には [doc/emoji-color-compare.html](emoji-color-compare.html) を開いて生成済み `.ttf` を読み込ませます。`doc/emoji-color-patch.json` を変更した場合は以下で比較 HTML を再生成できます：
   ```powershell
   python tools/generate_emoji_color_compare.py
   ```

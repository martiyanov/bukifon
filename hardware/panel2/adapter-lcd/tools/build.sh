#!/bin/bash
# LCD FFC-40 adapter build: generate schematic/docs, ERC, exports, PII sanitation.
# P0 / B-214 (30.12.2026): DO NOT RUN — генератор устарел (старый HotLCD pinout) и
# перезаписал бы канонические docs/49-lcd-adapter.md и README.md. Канон — Newhaven
# NHD-5.0-800480AF-ASXP; переделка адаптера/генератора — B-214 (docs/49, docs/47).
# Guard в tools/gen_lcd_adapter.py заблокирует запуск (код 2).
set -euo pipefail
cd "$(dirname "$0")/.."
KC="${KICAD_CLI:-/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}"
export XDG_CACHE_HOME="${XDG_CACHE_HOME:-/tmp/kicad-cache}"
mkdir -p "$XDG_CACHE_HOME" erc

python3 tools/gen_lcd_adapter.py

echo "== ERC"
"$KC" sch erc -o "erc/LCD-ADAPTER-erc.rpt" "LCD-ADAPTER.kicad_sch" 2>/dev/null >/dev/null || true
grep -E "ERC messages" "erc/LCD-ADAPTER-erc.rpt" || true

echo "== exports"
"$KC" sch export netlist -o "LCD-ADAPTER.net" "LCD-ADAPTER.kicad_sch" 2>/dev/null >/dev/null
"$KC" sch export pdf -o "LCD-ADAPTER.pdf" "LCD-ADAPTER.kicad_sch" 2>/dev/null >/dev/null
"$KC" sch export svg -o "svg" "LCD-ADAPTER.kicad_sch" 2>/dev/null >/dev/null

echo "== PII sanitation"
python3 tools/sanitize_exports.py

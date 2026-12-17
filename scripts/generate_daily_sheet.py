#!/usr/bin/env python3
from __future__ import annotations

"""
Daily Guitar Chord Sheet Generator (Cloud / GitHub Actions + Local)
- Selects 1 classic guitar practice song not yet in data/history.json
- Generates an interactive 5-line staff SVG chord & rhythm chart HTML
- Exports a clean A4 PDF via Chromium / Google Chrome
- Updates data/history.json and rebuilds docs/index.html for GitHub Pages
"""

import argparse
import datetime
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"
SHEETS_DIR = DOCS_DIR / "sheets"
HISTORY_FILE = DATA_DIR / "history.json"
CATALOG_FILE = DATA_DIR / "song_catalog.json"

JST = ZoneInfo("Asia/Tokyo")

SHEET_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__TITLE__ — 五線譜コード譜（コード＆リズム）</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    .sheet-paper { background-color: #ffffff; color: #111827; box-shadow: 0 4px 24px rgba(0, 0, 0, 0.12); }
    .chord-text { font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; font-weight: 700; fill: #111827; }
    .rehearsal-box { fill: #111827; }
    .rehearsal-text { font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; font-weight: 700; fill: #ffffff; }
    .bar-num { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; fill: #6b7280; }
    .staff-line { stroke: #374151; stroke-width: 1; }
    .bar-line { stroke: #111827; stroke-width: 1.4; }
    .bar-line-thick { stroke: #111827; stroke-width: 4; }
    .slash-head { fill: #111827; }
    .rhythm-stem { stroke: #111827; stroke-width: 1.4; }
    .rhythm-beam { fill: #111827; }
    .clef-text { font-family: "Times New Roman", "Apple Symbols", "Segoe UI Symbol", "DejaVu Serif", serif; fill: #111827; }
    .timesig-text { font-family: "Times New Roman", Georgia, "DejaVu Serif", serif; font-weight: 700; fill: #111827; }
    .section-note { font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Noto Sans JP", sans-serif; fill: #4b5563; font-size: 12px; }
    @media print {
      body { background: #ffffff !important; color: #000000 !important; padding: 0 !important; margin: 0 !important; }
      .no-print { display: none !important; }
      .sheet-paper { box-shadow: none !important; border: none !important; padding: 8mm 10mm !important; max-width: 100% !important; margin: 0 !important; }
      .system-block { break-inside: avoid; page-break-inside: avoid; }
      svg { min-width: 0 !important; width: 100% !important; }
    }
  </style>
</head>
<body class="bg-slate-100 text-slate-900 antialiased min-h-screen">
  <div class="max-w-5xl mx-auto px-3 sm:px-6 py-4 space-y-4">
    <div class="no-print bg-white border border-slate-200 rounded-xl p-3 sm:p-4 flex flex-wrap items-center justify-between gap-3 shadow-sm">
      <div class="flex flex-wrap items-center gap-3">
        <a href="../index.html" class="text-xs font-medium text-slate-600 hover:text-slate-900 underline">← 一覧へ</a>
        <div class="h-4 w-px bg-slate-200 hidden sm:block"></div>
        <div class="flex items-center gap-1.5">
          <span class="text-xs font-medium text-slate-500">移調 (Key):</span>
          <button id="btn-down" type="button" class="px-2.5 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer">−1</button>
          <span id="key-badge" class="min-w-[92px] text-center text-xs font-mono font-bold px-2 py-1 rounded-md bg-slate-100 text-slate-900">-</span>
          <button id="btn-up" type="button" class="px-2.5 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold cursor-pointer">+1</button>
          <button id="btn-reset" type="button" class="px-2 py-1 rounded-md text-xs text-slate-500 hover:text-slate-900 underline cursor-pointer">戻す</button>
        </div>
        <div class="h-4 w-px bg-slate-200 hidden sm:block"></div>
        <div class="flex items-center gap-1.5">
          <span class="text-xs font-medium text-slate-500">リズム表記:</span>
          <div class="inline-flex rounded-md border border-slate-300 overflow-hidden text-xs">
            <button id="mode-slash" type="button" class="px-2.5 py-1 font-medium cursor-pointer bg-slate-900 text-white">スラッシュ (4分)</button>
            <button id="mode-8beat" type="button" class="px-2.5 py-1 font-medium cursor-pointer bg-white text-slate-800">8ビート譜</button>
          </div>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <button id="btn-print" type="button" class="px-3.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 cursor-pointer">印刷 / PDF保存</button>
      </div>
    </div>

    <main class="sheet-paper rounded-xl border border-gray-200 px-4 sm:px-8 py-6 sm:py-8">
      <header class="border-b-2 border-gray-900 pb-4 mb-6 flex flex-col sm:flex-row sm:items-end justify-between gap-2">
        <div>
          <p class="text-xs tracking-widest uppercase text-gray-500 font-semibold">Chord Chart / Rhythm Sheet</p>
          <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-gray-900 mt-0.5">__TITLE__</h1>
          <p class="text-sm text-gray-600 mt-1">__ARTIST__</p>
        </div>
        <div class="text-xs sm:text-right text-gray-700 space-y-0.5 font-mono">
          <div><span class="font-semibold">Key:</span> <span id="header-key">__KEY_LABEL__</span></div>
          <div><span class="font-semibold">Time:</span> 4/4 &nbsp;|&nbsp; __TEMPO_FEEL__</div>
          <div id="header-capo" class="text-gray-500">__CAPO_LABEL__</div>
        </div>
      </header>

      <div id="score-root" class="space-y-2 overflow-x-auto"></div>

      <footer class="mt-8 pt-4 border-t border-gray-200 flex flex-col sm:flex-row justify-between gap-2 text-xs text-gray-500">
        <div>※ 練習ポイント：__PRACTICE_POINT__</div>
        <div class="font-mono shrink-0">Generated __DATE__</div>
      </footer>
    </main>
  </div>

  <script>
    const SONG_DATA = __SONG_JSON__;
    const SHARP_NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
    const FLAT_NOTES  = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
    const KEY_SIGS = {
      0:  { name: "C",  type: null, count: 0, useFlat: false },
      1:  { name: "Db", type: "b",  count: 5, useFlat: true  },
      2:  { name: "D",  type: "#",  count: 2, useFlat: false },
      3:  { name: "Eb", type: "b",  count: 3, useFlat: true  },
      4:  { name: "E",  type: "#",  count: 4, useFlat: false },
      5:  { name: "F",  type: "b",  count: 1, useFlat: true  },
      6:  { name: "F#", type: "#",  count: 6, useFlat: false },
      7:  { name: "G",  type: "#",  count: 1, useFlat: false },
      8:  { name: "Ab", type: "b",  count: 4, useFlat: true  },
      9:  { name: "A",  type: "#",  count: 3, useFlat: false },
      10: { name: "Bb", type: "b",  count: 2, useFlat: true  },
      11: { name: "B",  type: "#",  count: 5, useFlat: false }
    };
    const SHARP_POSITIONS = [0, 1.5, -0.5, 1, 2.5, 0.5, 2];
    const FLAT_POSITIONS  = [2, 0.5, 2.5, 1, 3, 1.5, 3.5];

    function noteToPc(note) {
      const m = note.match(/^([A-G])([#b]?)$/);
      if (!m) return -1;
      const base = { C:0, D:2, E:4, F:5, G:7, A:9, B:11 }[m[1]];
      const acc = m[2] === "#" ? 1 : m[2] === "b" ? -1 : 0;
      return (base + acc + 12) % 12;
    }
    function formatAccidental(str) { return str.replace(/#/g, "♯").replace(/b/g, "♭"); }
    function transposeNote(note, semitones, preferFlat) {
      const pc = noteToPc(note);
      if (pc < 0) return note;
      const newPc = (pc + semitones + 120) % 12;
      const useFlat = preferFlat || (semitones === 0 && note.includes("b"));
      return useFlat ? FLAT_NOTES[newPc] : SHARP_NOTES[newPc];
    }
    function transposeChord(symbol, semitones, preferFlat) {
      if (symbol === "N.C.") return "N.C.";
      const parts = symbol.split("/");
      const m = parts[0].match(/^([A-G][#b]?)(.*)$/);
      if (!m) return symbol;
      let res = transposeNote(m[1], semitones, preferFlat) + m[2];
      if (parts[1]) res += "/" + transposeNote(parts[1], semitones, preferFlat);
      return formatAccidental(res);
    }

    const SVG_NS = "http://www.w3.org/2000/svg";
    function el(tag, attrs = {}, text = null) {
      const node = document.createElementNS(SVG_NS, tag);
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
      if (text !== null) node.textContent = text;
      return node;
    }
    function drawSlash(svg, x, staffTop, sp) {
      const cy = staffTop + 2 * sp, dx = 4.2, dy = sp * 0.92, thick = 3.8;
      const pts = `${x - dx},${cy + dy} ${x + dx - thick},${cy - dy} ${x + dx + thick},${cy - dy} ${x - dx + thick * 1.45},${cy + dy}`;
      svg.appendChild(el("polygon", { points: pts, class: "slash-head" }));
    }
    function draw8BeatBar(svg, xStart, barW, staffTop, sp) {
      const padL = 14, padR = 12, usable = barW - padL - padR, cy = staffTop + 2 * sp, stemTop = staffTop + 0.1 * sp;
      for (let beat = 0; beat < 4; beat++) {
        const bx1 = xStart + padL + (beat + 0.12) * (usable / 4);
        const bx2 = xStart + padL + (beat + 0.62) * (usable / 4);
        [bx1, bx2].forEach((nx) => {
          const pts = `${nx - 3.6},${cy + 2.8} ${nx + 3.6},${cy - 2.8} ${nx + 5.2},${cy - 1.2} ${nx - 2.0},${cy + 4.4}`;
          svg.appendChild(el("polygon", { points: pts, class: "slash-head" }));
          svg.appendChild(el("line", { x1: nx + 4.2, y1: cy - 1.8, x2: nx + 4.2, y2: stemTop, class: "rhythm-stem" }));
        });
        svg.appendChild(el("rect", { x: bx1 + 3.5, y: stemTop - 1.5, width: (bx2 - bx1) + 1.4, height: 3.6, class: "rhythm-beam" }));
      }
    }
    function drawWholeSlash(svg, xCenter, staffTop, sp, withFermata) {
      const cy = staffTop + 2 * sp;
      const pts = `${xCenter},${cy - 6} ${xCenter + 7.5},${cy} ${xCenter},${cy + 6} ${xCenter - 7.5},${cy}`;
      svg.appendChild(el("polygon", { points: pts, fill: "#ffffff", stroke: "#111827", "stroke-width": "2" }));
      if (withFermata) {
        const fy = staffTop - 12;
        svg.appendChild(el("path", { d: `M ${xCenter - 10} ${fy} A 10 8 0 0 1 ${xCenter + 10} ${fy}`, fill: "none", stroke: "#111827", "stroke-width": "1.6" }));
        svg.appendChild(el("circle", { cx: xCenter, cy: fy - 1.5, r: 1.8, fill: "#111827" }));
      }
    }
    function drawKeySignature(svg, xStart, staffTop, sp, keyInfo) {
      if (!keyInfo || keyInfo.count === 0) return xStart;
      const positions = keyInfo.type === "#" ? SHARP_POSITIONS : FLAT_POSITIONS;
      const glyph = keyInfo.type === "#" ? "♯" : "♭";
      let x = xStart;
      for (let i = 0; i < keyInfo.count; i++) {
        const y = staffTop + positions[i] * sp + (keyInfo.type === "#" ? 5 : 4);
        svg.appendChild(el("text", { x: x, y: y, "font-size": "15.5", class: "clef-text" }, glyph));
        x += 8.8;
      }
      return x + 4;
    }

    function renderScore(semitones, rhythmMode) {
      const root = document.getElementById("score-root");
      root.innerHTML = "";
      const origPc = SONG_DATA.orig_key_pc;
      const curPc = (origPc + semitones + 120) % 12;
      const keyInfo = KEY_SIGS[curPc];
      const dispKey = formatAccidental(keyInfo.name);
      const capoVal = (12 - ((semitones % 12) + 12) % 12) % 12;
      const diffLabel = semitones === 0 ? "原曲" : (semitones < 0 ? `Capo ${capoVal}` : `+${semitones}`);

      document.getElementById("key-badge").textContent = `${dispKey} (${diffLabel})`;
      document.getElementById("header-key").textContent = `${dispKey} Major` + (semitones === 0 ? " (Original)" : ` (Play ${dispKey})`);
      document.getElementById("header-capo").textContent = semitones === 0
        ? "Capo: 0 (Open)"
        : `原曲キー（${formatAccidental(KEY_SIGS[origPc].name)}）で弾く場合: Capo ${capoVal} (Play ${dispKey})`;

      const systems = [];
      let barCounter = 1;
      SONG_DATA.sections.forEach((sec) => {
        let i = 0;
        while (i < sec.bars.length) {
          const remaining = sec.bars.length - i;
          let take = 4;
          if (remaining === 5) take = 5;
          else if (remaining === 6) take = 3;
          else if (remaining < 4) take = remaining;
          const slice = sec.bars.slice(i, i + take).map((b, idx) => ({
            ...b,
            barNum: barCounter++,
            sectionMark: (i === 0 && idx === 0) ? sec.mark : null,
            sectionSubtitle: (i === 0 && idx === 0) ? sec.subtitle : null
          }));
          systems.push(slice);
          i += take;
        }
      });

      const W = 900, sp = 10, staffHeight = 4 * sp, leftMargin = 10, rightMargin = 12;
      systems.forEach((bars, sysIdx) => {
        const hasMark = Boolean(bars[0].sectionMark);
        const topOffset = hasMark ? 58 : 42;
        const svgH = topOffset + staffHeight + 22;
        const wrapper = document.createElement("div");
        wrapper.className = "system-block w-full";
        const svg = el("svg", { viewBox: `0 0 ${W} ${svgH}`, class: "w-full h-auto block min-w-[640px]" });
        const staffTop = topOffset, staffBottom = staffTop + staffHeight;

        if (hasMark) {
          const markText = bars[0].sectionMark;
          const boxW = Math.max(28, markText.length * 10 + 14);
          svg.appendChild(el("rect", { x: leftMargin, y: 4, width: boxW, height: 20, rx: 3, class: "rehearsal-box" }));
          svg.appendChild(el("text", { x: leftMargin + boxW / 2, y: 18, "text-anchor": "middle", "font-size": "12", class: "rehearsal-text" }, markText));
          if (bars[0].sectionSubtitle) svg.appendChild(el("text", { x: leftMargin + boxW + 8, y: 18, class: "section-note" }, bars[0].sectionSubtitle));
        }

        for (let l = 0; l < 5; l++) {
          const y = staffTop + l * sp;
          svg.appendChild(el("line", { x1: leftMargin, y1: y, x2: W - rightMargin, y2: y, class: "staff-line" }));
        }
        svg.appendChild(el("line", { x1: leftMargin, y1: staffTop, x2: leftMargin, y2: staffBottom, class: "bar-line" }));
        svg.appendChild(el("text", { x: leftMargin + 2, y: staffTop - 5, class: "bar-num" }, String(bars[0].barNum)));
        svg.appendChild(el("text", { x: leftMargin + 4, y: staffTop + 36, "font-size": "48", class: "clef-text" }, "𝄞"));

        let cursorX = drawKeySignature(svg, leftMargin + 35, staffTop, sp, keyInfo);
        if (sysIdx === 0) {
          svg.appendChild(el("text", { x: cursorX + 3, y: staffTop + 18, "font-size": "22", class: "timesig-text" }, "4"));
          svg.appendChild(el("text", { x: cursorX + 3, y: staffTop + 37, "font-size": "22", class: "timesig-text" }, "4"));
          cursorX += 22;
        } else {
          cursorX += 6;
        }

        const totalBarsW = (W - rightMargin) - cursorX;
        const barW = totalBarsW / bars.length;

        bars.forEach((bar, bIdx) => {
          const bx = cursorX + bIdx * barW, bxEnd = bx + barW;
          if (bar.repeatStart) {
            const rx = bx + 2;
            svg.appendChild(el("line", { x1: rx, y1: staffTop, x2: rx, y2: staffBottom, class: "bar-line-thick" }));
            svg.appendChild(el("line", { x1: rx + 5.5, y1: staffTop, x2: rx + 5.5, y2: staffBottom, class: "bar-line" }));
            svg.appendChild(el("circle", { cx: rx + 10, cy: staffTop + 1.5 * sp, r: 2, fill: "#111827" }));
            svg.appendChild(el("circle", { cx: rx + 10, cy: staffTop + 2.5 * sp, r: 2, fill: "#111827" }));
          }
          const padL = bar.repeatStart ? 20 : 11, padR = bar.repeatEnd ? 18 : 10, usableW = barW - padL - padR;
          bar.chords.forEach((ch) => {
            const cx = bx + padL + (ch.beat / 4) * usableW;
            const label = transposeChord(ch.symbol, semitones, keyInfo.useFlat);
            svg.appendChild(el("text", { x: cx, y: staffTop - 12, "font-size": label.length >= 6 ? "14" : "15.5", class: "chord-text" }, label));
          });
          if (bar.finalBar) {
            drawWholeSlash(svg, bx + barW * 0.45, staffTop, sp, bar.fermata);
          } else if (rhythmMode === "8beat") {
            draw8BeatBar(svg, bx + (bar.repeatStart ? 10 : 0), barW - (bar.repeatStart ? 10 : 0) - (bar.repeatEnd ? 10 : 0), staffTop, sp);
          } else {
            for (let beat = 0; beat < 4; beat++) drawSlash(svg, bx + padL + (beat + 0.35) * (usableW / 4), staffTop, sp);
          }
          if (bar.finalBar) {
            svg.appendChild(el("line", { x1: bxEnd - 6, y1: staffTop, x2: bxEnd - 6, y2: staffBottom, class: "bar-line" }));
            svg.appendChild(el("line", { x1: bxEnd - 1.5, y1: staffTop, x2: bxEnd - 1.5, y2: staffBottom, class: "bar-line-thick" }));
          } else if (bar.repeatEnd) {
            svg.appendChild(el("circle", { cx: bxEnd - 11, cy: staffTop + 1.5 * sp, r: 2, fill: "#111827" }));
            svg.appendChild(el("circle", { cx: bxEnd - 11, cy: staffTop + 2.5 * sp, r: 2, fill: "#111827" }));
            svg.appendChild(el("line", { x1: bxEnd - 6.5, y1: staffTop, x2: bxEnd - 6.5, y2: staffBottom, class: "bar-line" }));
            svg.appendChild(el("line", { x1: bxEnd - 1.5, y1: staffTop, x2: bxEnd - 1.5, y2: staffBottom, class: "bar-line-thick" }));
            if (bar.repeatLabel) svg.appendChild(el("text", { x: bxEnd - 12, y: staffTop - 12, "text-anchor": "end", "font-size": "13", "font-weight": "700", fill: "#b91c1c" }, bar.repeatLabel));
          } else if (bar.doubleBar) {
            svg.appendChild(el("line", { x1: bxEnd - 4.5, y1: staffTop, x2: bxEnd - 4.5, y2: staffBottom, class: "bar-line" }));
            svg.appendChild(el("line", { x1: bxEnd, y1: staffTop, x2: bxEnd, y2: staffBottom, class: "bar-line" }));
          } else {
            svg.appendChild(el("line", { x1: bxEnd, y1: staffTop, x2: bxEnd, y2: staffBottom, class: "bar-line" }));
          }
        });
        wrapper.appendChild(svg);
        root.appendChild(wrapper);
      });
    }

    let currentTranspose = SONG_DATA.default_transpose || 0;
    let currentRhythmMode = "slash";
    function updateModeButtons() {
      const btnSlash = document.getElementById("mode-slash");
      const btn8 = document.getElementById("mode-8beat");
      btnSlash.className = currentRhythmMode === "slash" ? "px-2.5 py-1 font-medium cursor-pointer bg-slate-900 text-white" : "px-2.5 py-1 font-medium cursor-pointer bg-white text-slate-800";
      btn8.className = currentRhythmMode === "8beat" ? "px-2.5 py-1 font-medium cursor-pointer bg-slate-900 text-white" : "px-2.5 py-1 font-medium cursor-pointer bg-white text-slate-800";
    }
    document.getElementById("btn-down").addEventListener("click", () => { if (currentTranspose > -6) { currentTranspose--; renderScore(currentTranspose, currentRhythmMode); } });
    document.getElementById("btn-up").addEventListener("click", () => { if (currentTranspose < 6) { currentTranspose++; renderScore(currentTranspose, currentRhythmMode); } });
    document.getElementById("btn-reset").addEventListener("click", () => { currentTranspose = SONG_DATA.default_transpose || 0; renderScore(currentTranspose, currentRhythmMode); });
    document.getElementById("mode-slash").addEventListener("click", () => { currentRhythmMode = "slash"; updateModeButtons(); renderScore(currentTranspose, currentRhythmMode); });
    document.getElementById("mode-8beat").addEventListener("click", () => { currentRhythmMode = "8beat"; updateModeButtons(); renderScore(currentTranspose, currentRhythmMode); });
    document.getElementById("btn-print").addEventListener("click", () => window.print());
    renderScore(currentTranspose, currentRhythmMode);
  </script>
</body>
</html>
"""


def find_chrome_binary() -> str | None:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    chrome = find_chrome_binary()
    if chrome:
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            f"file://{html_path.resolve()}",
        ]
        subprocess.run(cmd, check=True)
        return

    # Fallback: Playwright Chromium
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{html_path.resolve()}", wait_until="networkidle")
        page.pdf(path=str(pdf_path), format="A4", print_background=True)
        browser.close()


def render_html(song: dict, today: str) -> str:
    tempo_feel = f'<span class="font-semibold">Tempo:</span> ♩ = {song["bpm"]} ({html.escape(song["feel"])})' if song.get("bpm") else f'<span class="font-semibold">Feel:</span> {html.escape(song["feel"])}'
    out = SHEET_HTML_TEMPLATE
    out = out.replace("__TITLE__", html.escape(song["title"]))
    out = out.replace("__ARTIST__", html.escape(song["artist"]))
    out = out.replace("__KEY_LABEL__", html.escape(song["key_label"]))
    out = out.replace("__TEMPO_FEEL__", tempo_feel)
    out = out.replace("__CAPO_LABEL__", html.escape(song["capo_label"]))
    out = out.replace("__PRACTICE_POINT__", html.escape(song["practice_point"]))
    out = out.replace("__DATE__", today)
    out = out.replace("__SONG_JSON__", json.dumps(song, ensure_ascii=False))
    return out


def rebuild_index(history: dict) -> None:
    songs = history.get("songs", [])
    cards = []
    for s in songs:
        bpm_str = f" / ♩={s['bpm']}" if s.get("bpm") else ""
        meta = f"{s['key']} / {s['capo']}{bpm_str}"
        cards.append(
            f"""      <article class="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-sm">
        <div class="space-y-1">
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-xs font-mono text-slate-500">{html.escape(s['date'])}</span>
            <span class="text-xs font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700">{html.escape(meta)}</span>
          </div>
          <h2 class="text-lg font-bold text-slate-900">{html.escape(s['title'])} <span class="text-sm font-normal text-slate-600">— {html.escape(s['artist'])}</span></h2>
          <p class="text-xs text-slate-600">練習ポイント：{html.escape(s['practice_point'])}</p>
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <a href="./{html.escape(s['html'])}" class="px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800">五線譜 (HTML)</a>
          <a href="./{html.escape(s['pdf'])}" class="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50">印刷用 PDF</a>
        </div>
      </article>"""
        )

    index_html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Daily Guitar Chord Sheets — 練習曲アーカイブ</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-50 text-slate-900 antialiased min-h-screen">
  <div class="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
    <header class="border-b border-slate-200 pb-5 flex flex-col sm:flex-row sm:items-end justify-between gap-2">
      <div>
        <p class="text-xs font-semibold uppercase tracking-widest text-slate-500">Daily Guitar Practice Archive</p>
        <h1 class="text-2xl sm:text-3xl font-bold text-slate-900 mt-1">ギター練習曲 五線譜コード譜一覧</h1>
      </div>
      <div class="text-xs text-slate-500 font-mono">全 {len(songs)} 曲収録 / 毎日 8:00 JST クラウド自動生成</div>
    </header>
    <div class="grid grid-cols-1 gap-3">
{chr(10).join(cards)}
    </div>
  </div>
</body>
</html>
"""
    (DOCS_DIR / "index.html").write_text(index_html, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Generate even if today already has a song")
    args = parser.parse_args()

    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.datetime.now(JST).strftime("%Y-%m-%d")

    history = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else {"songs": []}
    catalog = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))

    existing_slugs = {s.get("slug") for s in history["songs"]}
    already_today = any(s.get("date") == today and s.get("auto_generated") for s in history["songs"])

    if already_today and not args.force:
        print(f"[SKIP] Daily sheet for {today} already exists.")
        rebuild_index(history)
        return 0

    next_song = None
    for candidate in catalog.get("songs", []):
        if candidate["slug"] not in existing_slugs:
            next_song = candidate
            break

    if not next_song:
        print("[INFO] All built-in catalog songs have been generated. Please replenish song_catalog.json.")
        rebuild_index(history)
        return 0

    base_name = f"{today}_{next_song['slug']}"
    html_path = SHEETS_DIR / f"{base_name}.html"
    pdf_path = SHEETS_DIR / f"{base_name}.pdf"

    html_content = render_html(next_song, today)
    html_path.write_text(html_content, encoding="utf-8")
    render_pdf(html_path, pdf_path)

    entry = {
        "date": today,
        "slug": next_song["slug"],
        "title": next_song["title"],
        "artist": next_song["artist"],
        "key": next_song["key_label"],
        "capo": next_song["capo_label"],
        "bpm": next_song.get("bpm"),
        "practice_point": next_song["practice_point"],
        "html": f"sheets/{base_name}.html",
        "pdf": f"sheets/{base_name}.pdf",
        "auto_generated": True,
    }
    history["songs"].insert(0, entry)
    HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rebuild_index(history)

    print(f"[OK] Generated {next_song['title']} ({next_song['artist']}) -> {html_path.name} & {pdf_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

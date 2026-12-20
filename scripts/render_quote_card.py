#!/usr/bin/env python3
"""
render_quote_card.py — Render crisp, high-contrast social image cards for X
(Twitter) post attachments using Pillow.

Zero network. Zero API keys. Only dependency: Pillow.

Card types
----------
* quote    — big quote / insight card with label pill, author, handle, footer
* compare  — before-vs-after comparison card (two panels)
* terminal — terminal window / command / code snippet card

Sizes
-----
* landscape : 1200 x 675   (X in-feed summary card ratio ~16:9)
* portrait  : 1080 x 1350  (4:5, takes more vertical room in the timeline)

Themes
------
* light, dark, terminal (terminal = dark code-editor look; light terminal also supported)

Fonts
-----
Automatically discovers system fonts (Linux / macOS / Windows) and picks a
Latin font, a CJK font, a monospace font and an emoji font. Mixed Chinese +
English text is laid out run-by-run with real per-script fallback, wrapped by
display width (CJK = 2 columns), and auto-shrunk to fit with zero clipping.

Usage
-----
    python scripts/render_quote_card.py --spec examples/card-quote.json -o out/quote.png
    python scripts/render_quote_card.py --type quote --theme dark --size landscape \
        --text "免费的不一定差，能跑通、能复现的，才叫工具。" --author "9527" --handle "@fgnb_666" \
        -o out/quote.png
    python scripts/render_quote_card.py --type compare --theme light --size portrait \
        --title "同一段草稿，改前 vs 改后" --before "在当今这个快节奏的时代…" --after "昨晚 11 点…" \
        --before-label "BEFORE · AI 味 88" --after-label "AFTER · AI 味 0" -o out/compare.png
    python scripts/render_quote_card.py --type terminal --theme terminal \
        --code "python scripts/humanize_audit.py draft.md" --title "bash" -o out/terminal.png
    python scripts/render_quote_card.py --show-fonts
    python scripts/render_quote_card.py --list-themes

Exit codes: 0 success, 2 bad input / usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    print("[render_quote_card] ERROR: Pillow is not installed. Run: bash scripts/install.sh", file=sys.stderr)
    raise SystemExit(2)

VERSION = "1.0.0"

SIZES = {"landscape": (1200, 675), "portrait": (1080, 1350)}

THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg_top": "#0B1220",
        "bg_bottom": "#131E33",
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "accent": "#1D9BF0",
        "panel": "#101A2B",
        "border": "#243247",
        "before": "#F87171",
        "after": "#34D399",
    },
    "light": {
        "bg_top": "#F9FAFC",
        "bg_bottom": "#E8EEF7",
        "text": "#0F172A",
        "muted": "#5B6B82",
        "accent": "#1D9BF0",
        "panel": "#FFFFFF",
        "border": "#D5DEEA",
        "before": "#DC2626",
        "after": "#059669",
    },
    "terminal": {
        "bg_top": "#070B11",
        "bg_bottom": "#0C121B",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "accent": "#3FB950",
        "panel": "#0D1117",
        "border": "#30363D",
        "before": "#F85149",
        "after": "#3FB950",
    },
}

TERMINAL_STYLES: Dict[str, Dict[str, str]] = {
    "terminal": {
        "card": "#0D1117",
        "chrome": "#161B22",
        "border": "#30363D",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "accent": "#3FB950",
        "success": "#3FB950",
        "warning": "#F85149",
        "comment": "#8B949E",
        "bg_top": "#070B11",
        "bg_bottom": "#0C121B",
    },
    "dark": {
        "card": "#101826",
        "chrome": "#182233",
        "border": "#2A3A52",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "accent": "#3FB950",
        "success": "#34D399",
        "warning": "#F87171",
        "comment": "#94A3B8",
        "bg_top": "#0B1220",
        "bg_bottom": "#131E33",
    },
    "light": {
        "card": "#FFFFFF",
        "chrome": "#EDF1F6",
        "border": "#D5DEEA",
        "text": "#111827",
        "muted": "#6B7280",
        "accent": "#15803D",
        "success": "#059669",
        "warning": "#DC2626",
        "comment": "#6B7280",
        "bg_top": "#F3F5F9",
        "bg_bottom": "#E3E9F1",
    },
}


# --------------------------------------------------------------------------- #
# Font discovery
# --------------------------------------------------------------------------- #
def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


FONT_DIRS = [
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path.home() / ".fonts",
    Path.home() / ".local/share/fonts",
    Path("/System/Library/Fonts"),
    Path("/System/Library/Fonts/Supplemental"),
    Path("/Library/Fonts"),
    Path.home() / "Library/Fonts",
    Path("C:/Windows/Fonts"),
    Path(os.environ.get("LOCALAPPDATA", "C:/Users/Public")) / "Microsoft/Windows/Fonts",
]

ROLE_PREFS: Dict[str, List[str]] = {
    "latin": [
        "inter", "sfprodisplay", "sfprotext", "helveticaneue", "helvetica", "arial",
        "dejavusans", "liberationsans", "notosans", "freesans",
    ],
    "latin_bold": [
        "inter", "sfprodisplay", "helveticaneue", "arial", "dejavusans",
        "liberationsans", "notosans", "freesans",
    ],
    "cjk": [
        "pingfangsc", "pingfang", "hiraginosansgb", "hiragino",
        "notosanscjksc", "notosanssc", "sourcehansanssc", "sourcehansans",
        "microsoftyahei", "msyh", "notosanscjk", "notosansjp", "notosanstc",
        "wenquanyizenhei", "wqyzenhei", "simhei", "stheiti", "heiti", "droidsansfallback",
    ],
    "cjk_bold": [
        "pingfangsc", "pingfang", "hiraginosansgb", "notosanscjksc", "notosanssc",
        "sourcehansans", "microsoftyahei", "msyh", "notosanscjk", "wenquanyizenhei",
        "wqyzenhei", "simhei", "stheiti",
    ],
    "cjk_serif": [
        "notoserifcjksc", "notoserifsc", "notoserifcjk", "sourcehanserif",
        "songti", "stsong", "simsun",
    ],
    "cjk_mono": [
        "notosansmonocjksc", "notosansmonosc", "sourcehansansmono",
        "notosansmonocjk", "wenquanyizenheimono",
    ],
    "mono": [
        "jetbrainsmono", "sfmono", "menlo", "cascadia", "consolas",
        "dejavusansmono", "liberationmono", "notosansmono", "freemono", "couriernew",
    ],
    "emoji": ["notocoloremoji", "applecoloremoji", "segoeuimeojibd", "segoeuiemoji"],
}

BOLD_MARKERS = ("bold", "semibold", "heavy", "black", "extrabold", "demibold")
REGULAR_EXCLUDE = ("bold", "italic", "oblique", "heavy", "black", "light", "thin", "semibold")

DISCOVERED: List[Tuple[str, str]] = []  # (normalized stem, path)
RESOLVED_ROLES: Dict[str, Optional[str]] = {}


def discover_font_files(extra_dirs: Optional[List[str]] = None) -> List[Tuple[str, str]]:
    """Return [(normalized_stem, path)] for every font file we can find."""
    global DISCOVERED
    dirs: List[Path] = []
    env = os.environ.get("X_CREATOR_KIT_FONT_DIRS", "")
    for d in env.split(os.pathsep):
        if d:
            dirs.append(Path(d))
    if extra_dirs:
        dirs.extend(Path(d) for d in extra_dirs)
    dirs.extend(FONT_DIRS)
    found: List[Tuple[str, str]] = []
    seen_paths = set()
    for d in dirs:
        try:
            if not d.exists():
                continue
            for p in sorted(d.rglob("*")):
                if p.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                    continue
                key = str(p)
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                stem = _norm(p.stem)
                # also index the font family prefix before a hyphen/style suffix
                found.append((stem, key))
        except Exception:
            continue
    DISCOVERED = found
    return found


def _find_font(prefs: List[str], want_bold: Optional[bool] = None) -> Optional[str]:
    """Pick a font path from DISCOVERED by normalized stem preference order.

    want_bold=True  -> require a bold-ish style marker
    want_bold=False -> prefer non-bold, non-italic
    want_bold=None  -> any style
    """
    for pref in prefs:
        p = _norm(pref)
        if not p:
            continue
        # pass 1: exact-ish matching with style filter
        for want in ([True] if want_bold else [False, None] if want_bold is False else [None]):
            for stem, path in DISCOVERED:
                if p not in stem:
                    continue
                is_bold = any(m in stem for m in BOLD_MARKERS)
                is_regular_ish = not any(m in stem for m in REGULAR_EXCLUDE)
                if want is True and not is_bold:
                    continue
                if want is False and not is_regular_ish:
                    continue
                return path
    return None


def resolve_roles(overrides: Optional[Dict[str, str]] = None) -> Dict[str, Optional[str]]:
    """Resolve the fonts for each role once (cached in RESOLVED_ROLES)."""
    global RESOLVED_ROLES
    if RESOLVED_ROLES and not overrides:
        return RESOLVED_ROLES
    roles: Dict[str, Optional[str]] = {}
    for role, prefs in ROLE_PREFS.items():
        if role in ("latin", "cjk", "mono"):
            roles[role] = _find_font(prefs, want_bold=False)
        elif role in ("latin_bold", "cjk_bold"):
            roles[role] = _find_font(prefs, want_bold=True)
        elif role == "cjk_serif":
            roles[role] = _find_font(prefs, want_bold=False)
        elif role == "cjk_mono":
            roles[role] = _find_font(prefs, want_bold=False)
        elif role == "emoji":
            roles[role] = _find_font(prefs, want_bold=None)
    # sensible fallbacks
    if not roles.get("latin"):
        roles["latin"] = roles.get("mono") or roles.get("cjk")
    if not roles.get("latin_bold"):
        roles["latin_bold"] = roles.get("latin")
    if not roles.get("cjk"):
        roles["cjk"] = roles.get("latin")
    if not roles.get("mono"):
        roles["mono"] = roles.get("latin")
    if not roles.get("cjk_mono"):
        roles["cjk_mono"] = roles.get("cjk")
    if overrides:
        for k, v in overrides.items():
            if v and k in roles:
                roles[k] = v
    if not overrides:
        RESOLVED_ROLES = roles
    return roles


def show_fonts() -> str:
    discover_font_files()
    roles = resolve_roles()
    lines = [f"Discovered {len(DISCOVERED)} font files."]
    for role in ("latin", "latin_bold", "cjk", "cjk_bold", "cjk_serif", "cjk_mono", "mono", "emoji"):
        lines.append(f"  {role:<11} -> {roles.get(role) or '(none)'}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# FontKit — a font set bound to a size + style, with per-script fallback
# --------------------------------------------------------------------------- #
EMOJI_RANGES = (
    (0x1F000, 0x1FAFF),
    (0x2600, 0x27BF),
    (0x2B00, 0x2BFF),
    (0xFE00, 0xFE0F),
)


def is_emoji_char(ch: str) -> bool:
    cp = ord(ch)
    if ch in "✨✅❌⭐❗❓‼️":
        return True
    for lo, hi in EMOJI_RANGES:
        if lo <= cp <= hi:
            return cp not in (0xFE00, 0xFE0F)
    return False


def is_cjk_char(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x3400 <= cp <= 0x4DBF
        or 0x4E00 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0x3040 <= cp <= 0x30FF
        or 0xAC00 <= cp <= 0xD7AF
        or 0x3000 <= cp <= 0x303F
        or 0xFF00 <= cp <= 0xFFEF
    )


def char_kind(ch: str) -> str:
    if is_emoji_char(ch):
        return "emoji"
    if is_cjk_char(ch):
        return "cjk"
    return "latin"


def split_runs(text: str) -> List[Tuple[str, str]]:
    runs: List[List[str]] = []
    for ch in text:
        kind = char_kind(ch)
        if runs and runs[-1][0] == kind:
            runs[-1][1] += ch
        else:
            runs.append([kind, ch])
    return [(k, t) for k, t in runs]


_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}
_EMOJI_CACHE: Dict[Tuple[str, int], Optional[Image.Image]] = {}


def load_font(path: Optional[str], size: int) -> ImageFont.FreeTypeFont:
    if path:
        key = (path, size)
        if key in _FONT_CACHE:
            return _FONT_CACHE[key]
        try:
            f = ImageFont.truetype(path, size)
            _FONT_CACHE[key] = f
            return f
        except Exception:
            pass
    # last-resort builtin
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except Exception:
        try:
            return ImageFont.load_default(size=size)
        except Exception:
            return ImageFont.load_default()


class FontKit:
    """Fonts for one size: latin, cjk, mono-aware latin, plus synthetic bold info."""

    def __init__(
        self,
        size: int,
        bold: bool = False,
        mono: bool = False,
        serif_cjk: bool = False,
        roles: Optional[Dict[str, Optional[str]]] = None,
        emoji_enabled: bool = True,
    ):
        self.size = int(size)
        self.bold = bold
        self.mono = mono
        r = roles or resolve_roles()
        self.roles = r

        if mono:
            latin_path = r.get("mono")
            cjk_path = r.get("cjk_mono") or r.get("cjk")
        else:
            latin_path = r.get("latin_bold") if bold else r.get("latin")
            if bold and not latin_path:
                latin_path = r.get("latin")
            cjk_path = r.get("cjk_bold") if bold else (r.get("cjk_serif") if serif_cjk else r.get("cjk"))
            if bold and not cjk_path:
                cjk_path = r.get("cjk")
            if not cjk_path:
                cjk_path = r.get("cjk")

        self.latin_path = latin_path
        self.cjk_path = cjk_path
        self.fonts: Dict[str, ImageFont.FreeTypeFont] = {
            "latin": load_font(latin_path, self.size),
            "cjk": load_font(cjk_path, self.size),
        }

        # Synthesize bold when we only found a regular face.
        self.strokes: Dict[str, int] = {"latin": 0, "cjk": 0}
        if bold:
            latin_bold_file = bool(latin_path and any(m in _norm(Path(latin_path).stem) for m in BOLD_MARKERS))
            if not latin_bold_file:
                self.strokes["latin"] = max(1, round(self.size * 0.022))
            cjk_bold_file = bool(cjk_path and any(m in _norm(Path(cjk_path).stem) for m in BOLD_MARKERS))
            if not cjk_bold_file:
                self.strokes["cjk"] = max(1, round(self.size * 0.026)) if not mono else max(1, round(self.size * 0.018))

        a1, d1 = self.fonts["latin"].getmetrics()
        a2, d2 = self.fonts["cjk"].getmetrics()
        self.ascent = max(a1, a2)
        self.descent = max(d1, d2)

        self.emoji_path = r.get("emoji") if emoji_enabled else None
        self.emoji_px = max(12, round(self.size * 1.08))

    def emoji_tile(self, ch: str) -> Optional[Image.Image]:
        if not self.emoji_path:
            return None
        return get_emoji_tile(self.emoji_path, ch, self.emoji_px)


def get_emoji_tile(emoji_path: str, ch: str, target_px: int) -> Optional[Image.Image]:
    key = (ch, target_px)
    if key in _EMOJI_CACHE:
        return _EMOJI_CACHE[key]
    font = None
    for sz in (109, 160, 128, 64, target_px):
        try:
            font = ImageFont.truetype(emoji_path, sz)
            break
        except Exception:
            continue
    if font is None:
        _EMOJI_CACHE[key] = None
        return None
    try:
        canvas = Image.new("RGBA", (font.size * 2 + 40, font.size * 2 + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        d.text((10, 10), ch, font=font, embedded_color=True)
        bbox = canvas.getbbox()
        if not bbox:
            _EMOJI_CACHE[key] = None
            return None
        crop = canvas.crop(bbox)
        scale = target_px / crop.height
        tile = crop.resize((max(1, round(crop.width * scale)), target_px), Image.LANCZOS)
        _EMOJI_CACHE[key] = tile
        return tile
    except Exception:
        _EMOJI_CACHE[key] = None
        return None


def measure_text(text: str, kit: FontKit) -> float:
    w = 0.0
    for kind, chunk in split_runs(text):
        if kind == "emoji":
            w += kit.emoji_px * len(chunk)
        else:
            w += kit.fonts[kind].getlength(chunk)
    return w


NO_LINE_START = set("，。！？、；：”’）》】〉…,.!?;:)]}%")


def tokenize(text: str, mono: bool = False) -> List[str]:
    tokens: List[str] = []
    buf = ""

    def flush() -> None:
        nonlocal buf
        if not buf:
            return
        if mono:
            tokens.extend(re.findall(r"\s+|\S+", buf))
        else:
            tokens.extend(re.findall(r"\S+\s*|\s+", buf))
        buf = ""

    for ch in text:
        if ch in ("\ufe0f", "\u200d"):
            continue
        if is_emoji_char(ch):
            flush()
            tokens.append(ch)
        elif is_cjk_char(ch):
            flush()
            if ch in NO_LINE_START and tokens and not tokens[-1].isspace():
                tokens[-1] += ch
            else:
                tokens.append(ch)
        else:
            buf += ch
    flush()
    return tokens


def wrap_tokens(tokens: List[str], max_width: float, kit: FontKit, preserve_indent: bool = False) -> List[Tuple[str, float]]:
    """Greedy wrap tokens to max_width. Returns [(line_text, width), ...]."""
    atoms: List[str] = []
    for tok in tokens:
        if tok.isspace() or measure_text(tok, kit) <= max_width:
            atoms.append(tok)
        else:
            # break a long word / URL into single characters
            for ch in tok:
                atoms.append(ch)

    lines: List[Tuple[str, float]] = []
    cur: List[str] = []
    cur_w = 0.0
    for a in atoms:
        if a.isspace():
            if not cur:
                if preserve_indent and not lines:
                    cur.append(a)
                    cur_w += measure_text(a, kit)
                continue
            cur.append(a)
            cur_w += measure_text(a, kit)
            continue
        aw = measure_text(a, kit)
        if cur and cur_w + aw > max_width and not a.isspace():
            while cur and cur[-1].isspace():
                cur_w -= measure_text(cur[-1], kit)
                cur.pop()
            if cur:
                t = "".join(cur)
                lines.append((t, measure_text(t, kit)))
            cur = []
            cur_w = 0.0
        cur.append(a)
        cur_w += aw
    if cur:
        while cur and cur[-1].isspace():
            cur.pop()
        if cur:
            t = "".join(cur)
            lines.append((t, measure_text(t, kit)))
    return lines


def layout_text(
    text: str,
    max_width: float,
    kit: FontKit,
    line_spacing: float = 1.16,
    para_gap_ratio: float = 0.5,
    mono: bool = False,
) -> Dict[str, Any]:
    line_height = max(1, round((kit.ascent + kit.descent) * line_spacing))
    para_gap = round(line_height * para_gap_ratio)
    lines: List[Dict[str, Any]] = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append({"text": "", "width": 0.0, "gap": round(line_height * 0.55), "blank": True})
            continue
        tokens = tokenize(para, mono=mono)
        wrapped = wrap_tokens(tokens, max_width, kit, preserve_indent=mono)
        if not wrapped:
            continue
        for li, (ltext, lw) in enumerate(wrapped):
            gap = para_gap if (li == 0 and lines and not lines[-1]["blank"]) else 0
            lines.append({"text": ltext, "width": lw, "gap": gap, "blank": False})
    while lines and lines[0]["blank"]:
        lines.pop(0)
    while lines and lines[-1]["blank"]:
        lines.pop()
    total = 0
    for ln in lines:
        total += ln["gap"] + (0 if ln["blank"] else line_height)
    max_w = max((ln["width"] for ln in lines), default=0.0)
    return {
        "lines": lines,
        "total_height": total,
        "line_height": line_height,
        "max_width": max_w,
        "font_size": kit.size,
        "ascent": kit.ascent,
        "descent": kit.descent,
    }


def draw_layout(
    base: Image.Image,
    layout: Dict[str, Any],
    x: float,
    y_top: float,
    kit: FontKit,
    color: Tuple[int, int, int] | str,
    box_width: Optional[float] = None,
    align: str = "left",
) -> float:
    """Draw a layout dict onto an RGBA image. Returns the bottom y."""
    draw = ImageDraw.Draw(base)
    lh = layout["line_height"]
    y = y_top
    for ln in layout["lines"]:
        y += ln["gap"]
        if ln["blank"]:
            continue
        baseline = y + kit.ascent
        if align == "center" and box_width is not None:
            cur_x = x + (box_width - ln["width"]) / 2
        elif align == "right" and box_width is not None:
            cur_x = x + (box_width - ln["width"])
        else:
            cur_x = x
        for kind, chunk in split_runs(ln["text"]):
            if kind == "emoji":
                for ch in chunk:
                    tile = kit.emoji_tile(ch)
                    if tile is not None:
                        base.paste(tile, (int(round(cur_x)), int(round(baseline - tile.height + kit.descent * 0.15))), tile)
                        cur_x += kit.emoji_px
                    else:
                        f = kit.fonts["cjk"]
                        draw.text((cur_x, baseline), ch, font=f, fill=color, anchor="ls")
                        cur_x += f.getlength(ch)
            else:
                f = kit.fonts[kind]
                stroke = kit.strokes.get(kind, 0)
                if stroke:
                    draw.text((cur_x, baseline), chunk, font=f, fill=color, anchor="ls", stroke_width=stroke, stroke_fill=color)
                else:
                    draw.text((cur_x, baseline), chunk, font=f, fill=color, anchor="ls")
                cur_x += f.getlength(chunk)
        y += lh
    return y_top + layout["total_height"]


def draw_single_line(
    base: Image.Image,
    text: str,
    x: float,
    y_center: float,
    kit: FontKit,
    color: Tuple[int, int, int] | str,
    align: str = "left",
    right_x: Optional[float] = None,
) -> float:
    """Draw one line (never wraps) vertically centered at y_center. Returns line width."""
    layout = layout_text(text, 100000, kit)
    if not layout["lines"]:
        return 0.0
    lh = layout["line_height"]
    width = layout["max_width"]
    if align == "right" and right_x is not None:
        x = right_x - width
    elif align == "center":
        x = x - width / 2
    draw_layout(base, layout, x, y_center - lh / 2, kit, color)
    return width


def draw_pill(
    base: Image.Image,
    x: float,
    y: float,
    text: str,
    kit: FontKit,
    bg: Tuple[int, int, int] | str,
    fg: Tuple[int, int, int] | str,
    pad_x: int = 18,
    height: int = 40,
) -> float:
    draw = ImageDraw.Draw(base)
    layout = layout_text(text, 100000, kit)
    tw = layout["max_width"] if layout["lines"] else 0
    w = tw + pad_x * 2
    draw.rounded_rectangle([x, y, x + w, y + height], radius=height / 2, fill=bg)
    # center vertically using a one-line layout
    lh = layout["line_height"]
    draw_layout(base, layout, x + pad_x, y + (height - lh) / 2, kit, fg)
    return w


# --------------------------------------------------------------------------- #
# Colors & backgrounds
# --------------------------------------------------------------------------- #
def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def blend(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return tuple(round(a + (b - a) * t) for a, b in zip(c1, c2))  # type: ignore[return-value]


def contrast_fg(bg: Tuple[int, int, int]) -> Tuple[int, int, int]:
    r, g, b = bg
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
    return (10, 15, 25) if lum > 0.62 else (255, 255, 255)


def gradient_image(size: Tuple[int, int], top: str, bottom: str) -> Image.Image:
    w, h = size
    strip = Image.new("RGBA", (1, h))
    px = strip.load()
    t = hex_to_rgb(top)
    b = hex_to_rgb(bottom)
    for y in range(h):
        f = y / max(1, h - 1)
        px[0, y] = (*blend(t, b, f), 255)
    return strip.resize((w, h), Image.BILINEAR)


def hex_rgb(h: Optional[str], fallback: str) -> Tuple[int, int, int]:
    return hex_to_rgb(h) if h else hex_to_rgb(fallback)


# --------------------------------------------------------------------------- #
# Card 1 — Quote / insight
# --------------------------------------------------------------------------- #
def render_quote(spec: Dict[str, Any], W: int, H: int, roles: Dict[str, Optional[str]]) -> Dict[str, Any]:
    portrait = H > W
    theme = THEMES.get(spec.get("theme", "dark"), THEMES["dark"])
    bg_top = spec.get("bg_top") or theme["bg_top"]
    bg_bottom = spec.get("bg_bottom") or theme["bg_bottom"]
    text_color = hex_rgb(spec.get("text_color"), theme["text"])
    muted = hex_to_rgb(theme["muted"])
    accent = hex_rgb(spec.get("accent"), theme["accent"])
    base = gradient_image((W, H), bg_top, bg_bottom)

    text = str(spec.get("text", "")).strip()
    label = str(spec.get("label", "") or "").strip()
    author = str(spec.get("author", "") or "").strip()
    handle = str(spec.get("handle", "") or "").strip()
    footer = str(spec.get("footer", "") or "").strip()
    watermark = str(spec.get("watermark", "") or "").strip()

    pad = 72 if portrait else 64
    inner_w = W - 2 * pad

    # --- Decorative giant quote mark (behind text) ---
    if spec.get("quote_mark", True):
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        qkit = FontKit(int((220 if portrait else 190)), bold=True, roles=roles, emoji_enabled=False)
        qm_font = qkit.fonts["cjk"]
        qm = "“"
        try:
            qw = qm_font.getlength(qm)
            od.text((W - pad - qw + 10, pad + (30 if portrait else 10)), qm, font=qm_font, fill=(*accent, 46))
            base = Image.alpha_composite(base, overlay)
        except Exception:
            pass

    # --- Top label pill ---
    top_y = pad
    if label:
        lkit = FontKit(22, bold=True, roles=roles)
        draw_pill(base, pad, top_y, label.upper() if label.isascii() else label, lkit, accent, contrast_fg(accent), pad_x=18, height=42)

    # --- Bottom attribution zone ---
    has_attr = bool(author or handle)
    footer_reserve = 96 if has_attr else 64
    q_top = pad + (68 if label else 16) + (20 if portrait else 8)
    q_bottom = H - pad - footer_reserve
    region_h = q_bottom - q_top

    bar_x = pad
    bar_w = 8 if not portrait else 10
    text_x = pad + bar_w + 34
    text_w = W - pad - text_x
    if text_w < 200:
        text_w = inner_w

    # --- Auto-fit quote text ---
    max_size = 84 if portrait else 72
    min_size = 22
    bold_quote = len(text) <= 90
    chosen = None
    fit = False
    for size in range(max_size, min_size - 1, -2):
        kit = FontKit(size, bold=bold_quote, roles=roles)
        lay = layout_text(text, text_w, kit, line_spacing=1.2, para_gap_ratio=0.45)
        if lay["total_height"] <= region_h and lay["max_width"] <= text_w + 1:
            chosen = (kit, lay)
            fit = True
            break
    if chosen is None:
        kit = FontKit(min_size, bold=bold_quote, roles=roles)
        lay = layout_text(text, text_w, kit, line_spacing=1.2, para_gap_ratio=0.45)
        chosen = (kit, lay)
        fit = False
    kit, lay = chosen

    # Accent bar hugs the quote text block
    draw = ImageDraw.Draw(base)
    y_top = q_top + max(0, (region_h - lay["total_height"]) / 2)
    bar_top = max(q_top + 4, y_top - 4)
    bar_bottom = min(q_bottom - 4, y_top + lay["total_height"] + 4)
    draw.rounded_rectangle([bar_x, bar_top, bar_x + bar_w, bar_bottom], radius=bar_w / 2, fill=accent)

    draw_layout(base, lay, text_x, y_top, kit, text_color)

    # --- Bottom attribution / footer ---
    bottom_center = H - pad - 30
    footer_text = footer or watermark
    if has_attr:
        avatar_d = 60 if not portrait else 66
        ax = pad
        ay = bottom_center - avatar_d / 2
        draw.ellipse([ax, ay, ax + avatar_d, ay + avatar_d], fill=accent)
        initial = (author or handle.lstrip("@") or "X")[0].upper()
        ikit = FontKit(int(avatar_d * 0.46), bold=True, roles=roles)
        draw_single_line(base, initial, ax + avatar_d / 2, bottom_center - 1, ikit, contrast_fg(accent), align="center")
        tx = ax + avatar_d + 18
        if author and handle:
            draw_single_line(base, author, tx, bottom_center - 14, FontKit(25, bold=True, roles=roles), text_color)
            draw_single_line(base, handle, tx, bottom_center + 14, FontKit(20, roles=roles), muted)
        elif author:
            draw_single_line(base, author, tx, bottom_center, FontKit(25, bold=True, roles=roles), text_color)
        else:
            draw_single_line(base, handle, tx, bottom_center, FontKit(23, bold=True, roles=roles), text_color)
        if footer_text:
            draw_single_line(base, footer_text, 0, bottom_center, FontKit(20, roles=roles), muted, align="right", right_x=W - pad)
    elif footer_text:
        draw_single_line(base, footer_text, pad, bottom_center, FontKit(22, roles=roles), muted)

    return {"base": base, "fit": fit, "font_size": kit.size, "text_lines": len(lay["lines"]), "warnings": ([] if fit else ["quote text did not fit even at min font size"])}


# --------------------------------------------------------------------------- #
# Card 2 — Before / After compare
# --------------------------------------------------------------------------- #
def render_compare(spec: Dict[str, Any], W: int, H: int, roles: Dict[str, Optional[str]]) -> Dict[str, Any]:
    portrait = H > W
    theme = THEMES.get(spec.get("theme", "light"), THEMES["light"])
    base = gradient_image((W, H), spec.get("bg_top") or theme["bg_top"], spec.get("bg_bottom") or theme["bg_bottom"])
    text_color = hex_to_rgb(theme["text"])
    muted = hex_to_rgb(theme["muted"])
    accent = hex_rgb(spec.get("accent"), theme["accent"])
    before_c = hex_rgb(spec.get("before_color"), theme["before"])
    after_c = hex_rgb(spec.get("after_color"), theme["after"])
    panel_bg = hex_to_rgb(theme["panel"])
    border_c = hex_to_rgb(theme["border"])

    title = str(spec.get("title", "") or "").strip()
    label = str(spec.get("label", "") or "").strip()
    before_label = str(spec.get("before_label", "") or "BEFORE").strip()
    after_label = str(spec.get("after_label", "") or "AFTER").strip()
    before = str(spec.get("before", "") or "").strip()
    after = str(spec.get("after", "") or "").strip()
    footer = str(spec.get("footer", "") or spec.get("watermark", "") or "").strip()

    pad = 68 if portrait else 58
    inner_w = W - 2 * pad
    warnings: List[str] = []

    # --- Header ---
    header_h = 0
    top = pad
    if title:
        tkit = FontKit(40 if not portrait else 46, bold=True, roles=roles)
        tlayout = layout_text(title, inner_w, tkit, line_spacing=1.15)
        draw_layout(base, tlayout, pad, top, tkit, text_color)
        header_h = tlayout["total_height"] + 22
    if label:
        lkit = FontKit(20, bold=True, roles=roles)
        if title:
            draw_single_line(base, label, 0, top + 22, lkit, muted, align="right", right_x=W - pad)
        else:
            draw_pill(base, pad, top, label, lkit, accent, contrast_fg(accent), pad_x=16, height=38)
            header_h = 38 + 20

    footer_h = 54 if footer else 0
    panels_top = pad + header_h
    panels_bottom = H - pad - footer_h
    gap = 26

    if portrait:
        panel_w = inner_w
        panel_h = (panels_bottom - panels_top - gap) / 2
        panels = [
            (pad, panels_top, pad + panel_w, panels_top + panel_h, "before", before_label, before, before_c),
            (pad, panels_top + panel_h + gap, pad + panel_w, panels_bottom, "after", after_label, after, after_c),
        ]
    else:
        panel_w = (inner_w - gap) / 2
        panel_h = panels_bottom - panels_top
        panels = [
            (pad, panels_top, pad + panel_w, panels_bottom, "before", before_label, before, before_c),
            (pad + panel_w + gap, panels_top, W - pad, panels_bottom, "after", after_label, after, after_c),
        ]

    draw = ImageDraw.Draw(base)
    sizes_used = []
    for (x0, y0, x1, y1, kind, plabel, ptext, pcolor) in panels:
        radius = 26
        filled = blend(panel_bg, pcolor, 0.06 if theme is THEMES["light"] else 0.07)
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=filled, outline=pcolor, width=2)

        ipad = 30 if not portrait else 36
        plkit = FontKit(21, bold=True, roles=roles)
        # pill width capped
        pill_w = measure_text(plabel, plkit) + 36
        draw_pill(base, x0 + ipad, y0 + 26, plabel, plkit, pcolor, contrast_fg(pcolor), pad_x=18, height=42)

        content_x = x0 + ipad
        content_w = (x1 - x0) - ipad * 2
        content_top = y0 + 26 + 42 + 22
        content_bottom = y1 - ipad
        content_h = content_bottom - content_top

        max_size = 38 if not portrait else 40
        min_size = 15
        chosen = None
        fit = False
        for size in range(max_size, min_size - 1, -1):
            kit = FontKit(size, bold=False, roles=roles)
            lay = layout_text(ptext, content_w, kit, line_spacing=1.24, para_gap_ratio=0.45)
            if lay["total_height"] <= content_h and lay["max_width"] <= content_w + 1:
                chosen = (kit, lay)
                fit = True
                break
        if chosen is None:
            kit = FontKit(min_size, bold=False, roles=roles)
            lay = layout_text(ptext, content_w, kit, line_spacing=1.24, para_gap_ratio=0.45)
            chosen = (kit, lay)
            fit = False
            warnings.append(f"{kind} text did not fit even at min font size")
        kit, lay = chosen
        sizes_used.append(kit.size)
        ty = content_top + max(0, (content_h - lay["total_height"]) / 2)
        draw_layout(base, lay, content_x, ty, kit, text_color)

        # subtle "before" / "after" divider accent at panel bottom
        # (kept minimal to avoid clutter)

    if footer:
        draw_single_line(base, footer, 0, H - pad + 12, FontKit(20, roles=roles), muted, align="right", right_x=W - pad)

    return {"base": base, "fit": not warnings, "font_size": min(sizes_used) if sizes_used else 0, "text_lines": 0, "warnings": warnings}


# --------------------------------------------------------------------------- #
# Card 3 — Terminal / code snippet
# --------------------------------------------------------------------------- #
def _classify_terminal_line(line: Any, default_prompt: str) -> Tuple[str, str]:
    if isinstance(line, dict):
        kind = str(line.get("kind", "output")).lower()
        text = str(line.get("text", ""))
        if kind in ("cmd", "command", "prompt"):
            kind = "command"
        if kind == "command":
            text = re.sub(r"^(\$|>|❯)\s+", "", text)
        return kind, text
    text = str(line)
    s = text.strip()
    if s.startswith("$ ") or s.startswith("> ") or s.startswith("❯ "):
        return "command", re.sub(r"^(\$|>|❯)\s+", "", text)
    if s.startswith("#"):
        return "comment", text
    if s.startswith(("✓", "→", "✔", "PASS", "OK ")):
        return "success", text
    if s.startswith(("✗", "✘", "!", "ERROR", "Error", "FAIL")) or "ERROR" in s or "Traceback" in s:
        return "warning", text
    return "output", text


def render_terminal(spec: Dict[str, Any], W: int, H: int, roles: Dict[str, Optional[str]]) -> Dict[str, Any]:
    portrait = H > W
    style_key = spec.get("theme", "terminal")
    style = TERMINAL_STYLES.get(style_key, TERMINAL_STYLES["terminal"])
    base = gradient_image((W, H), style["bg_top"], style["bg_bottom"])

    text_color = hex_to_rgb(style["text"])
    muted = hex_to_rgb(style["muted"])
    accent = hex_rgb(spec.get("accent"), style["accent"])
    success_c = hex_to_rgb(style["success"])
    warning_c = hex_to_rgb(style["warning"])
    comment_c = hex_to_rgb(style["comment"])
    card_c = hex_to_rgb(style["card"])
    chrome_c = hex_to_rgb(style["chrome"])
    border_c = hex_to_rgb(style["border"])

    title = str(spec.get("title", "") or "").strip()
    footer = str(spec.get("footer", "") or spec.get("caption", "") or "").strip()
    prompt = str(spec.get("prompt", "$") or "$").strip() or "$"

    raw_lines: List[Any] = []
    if spec.get("lines"):
        raw_lines = list(spec["lines"])
    elif spec.get("code") is not None:
        raw_lines = str(spec["code"]).split("\n")
    elif spec.get("text"):
        raw_lines = str(spec["text"]).split("\n")
    # trim leading/trailing blank strings
    while raw_lines and isinstance(raw_lines[0], str) and not raw_lines[0].strip():
        raw_lines.pop(0)
    while raw_lines and isinstance(raw_lines[-1], str) and not raw_lines[-1].strip():
        raw_lines.pop()

    parsed: List[Tuple[str, str]] = [_classify_terminal_line(l, prompt) for l in raw_lines] or [("output", "")]

    margin = 54 if portrait else 38
    footer_reserve = 46 if footer else 0
    wx0, wy0 = margin, margin
    wx1, wy1 = W - margin, H - margin - footer_reserve
    win_w, win_h = wx1 - wx0, wy1 - wy0
    chrome_h = 56

    draw = ImageDraw.Draw(base)
    draw.rounded_rectangle([wx0, wy0, wx1, wy1], radius=20, fill=card_c, outline=border_c, width=2)
    # chrome bar: rounded top
    draw.rounded_rectangle([wx0, wy0, wx1, wy0 + chrome_h + 18], radius=20, fill=chrome_c)
    draw.rectangle([wx0 + 2, wy0 + chrome_h, wx1 - 2, wy0 + chrome_h + 20], fill=chrome_c)
    draw.line([wx0 + 1, wy0 + chrome_h, wx1 - 1, wy0 + chrome_h], fill=border_c, width=1)

    # traffic lights
    dot_r = 7
    dot_y = wy0 + chrome_h / 2
    for i, col in enumerate(("#FF5F56", "#FFBD2E", "#27C93F")):
        cx = wx0 + 30 + i * 24
        draw.ellipse([cx - dot_r, dot_y - dot_r, cx + dot_r, dot_y + dot_r], fill=hex_to_rgb(col))
    if title:
        tkit = FontKit(21, bold=False, mono=True, roles=roles)
        draw_single_line(base, title, wx0 + win_w / 2, dot_y, tkit, muted, align="center")

    body_x = wx0 + (36 if not portrait else 40)
    body_y = wy0 + chrome_h + 28
    body_w = win_w - (72 if not portrait else 80)
    body_h = wy1 - body_y - 26

    # --- auto-fit monospace font ---
    warnings: List[str] = []
    start_size = 38 if portrait else 33
    min_size = 13

    def build_terminal_layout(size: int) -> Tuple[FontKit, List[Dict[str, Any]], int]:
        kit = FontKit(size, bold=False, mono=True, roles=roles)
        line_h = max(1, round((kit.ascent + kit.descent) * 1.42))
        prompt_w = measure_text(prompt + " ", kit)
        out_lines: List[Dict[str, Any]] = []
        total_h = 0
        for kind, ltext in parsed:
            if not ltext.strip():
                out_lines.append({"text": "", "kind": "blank", "prompt": False, "gap": round(line_h * 0.62), "width": 0})
                total_h += round(line_h * 0.62)
                continue
            prefix_w = prompt_w if kind == "command" else 0
            avail = max(40, body_w - prefix_w)
            tokens = tokenize(ltext, mono=True)
            wrapped = wrap_tokens(tokens, avail, kit, preserve_indent=True)
            if not wrapped:
                continue
            for i, (wtext, wwidth) in enumerate(wrapped):
                out_lines.append(
                    {
                        "text": wtext,
                        "kind": kind,
                        "prompt": (kind == "command" and i == 0),
                        "gap": 0,
                        "width": wwidth + prefix_w,
                        "prefix_w": prefix_w if (i == 0 or kind == "command") else 0,
                    }
                )
                total_h += line_h
        return kit, out_lines, total_h

    chosen = None
    fit = False
    for size in range(start_size, min_size - 1, -1):
        kit, tlines, total_h = build_terminal_layout(size)
        line_h = max(1, round((kit.ascent + kit.descent) * 1.42))
        max_line_w = max((l["width"] for l in tlines), default=0)
        if total_h <= body_h and max_line_w <= body_w + 1:
            chosen = (kit, tlines, total_h, line_h)
            fit = True
            break
    if chosen is None:
        kit, tlines, total_h = build_terminal_layout(min_size)
        line_h = max(1, round((kit.ascent + kit.descent) * 1.42))
        chosen = (kit, tlines, total_h, line_h)
        fit = False
        warnings.append("terminal content did not fit even at min font size")
    kit, tlines, total_h, line_h = chosen

    y = body_y
    prompt_w = measure_text(prompt + " ", kit)
    kind_colors = {
        "command": text_color,
        "output": text_color,
        "comment": comment_c,
        "success": success_c,
        "warning": warning_c,
    }
    for ln in tlines:
        if ln["kind"] == "blank":
            y += ln["gap"]
            continue
        baseline = y + kit.ascent
        if ln.get("prompt"):
            draw.text((body_x, baseline), prompt, font=kit.fonts["latin"], fill=accent, anchor="ls")
        tx = body_x + (prompt_w if ln.get("prompt") else ln.get("prefix_w", 0) if ln["kind"] == "command" else 0)
        col = kind_colors.get(ln["kind"], text_color)
        draw_layout(
            base,
            {
                "lines": [{"text": ln["text"], "width": ln["width"], "gap": 0, "blank": False}],
                "total_height": line_h,
                "line_height": line_h,
                "max_width": ln["width"],
                "font_size": kit.size,
                "ascent": kit.ascent,
                "descent": kit.descent,
            },
            tx,
            y,
            kit,
            col,
        )
        y += line_h

    if footer:
        draw_single_line(base, footer, 0, H - margin + 6, FontKit(20, bold=False, mono=True, roles=roles), muted, align="right", right_x=W - margin)

    return {"base": base, "fit": fit, "font_size": kit.size, "text_lines": len(tlines), "warnings": warnings}


# --------------------------------------------------------------------------- #
# Spec handling & CLI
# --------------------------------------------------------------------------- #
def normalize_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    s = dict(spec)
    s.setdefault("type", "quote")
    s.setdefault("theme", "dark")
    s.setdefault("size", "landscape")
    if s["type"] == "terminal" and "theme" not in spec:
        s["theme"] = "terminal"
    if s["size"] not in SIZES:
        raise ValueError(f"unknown size '{s['size']}' (choose from {', '.join(SIZES)})")
    if s["type"] not in ("quote", "compare", "terminal"):
        raise ValueError(f"unknown type '{s['type']}' (choose from quote, compare, terminal)")
    if s["theme"] not in THEMES:
        raise ValueError(f"unknown theme '{s['theme']}' (choose from {', '.join(THEMES)})")
    if s["type"] == "quote" and not str(s.get("text", "")).strip():
        raise ValueError("quote card requires 'text'")
    if s["type"] == "compare" and (not str(s.get("before", "")).strip() or not str(s.get("after", "")).strip()):
        raise ValueError("compare card requires both 'before' and 'after'")
    if s["type"] == "terminal" and not (s.get("code") or s.get("lines") or s.get("text")):
        raise ValueError("terminal card requires 'code' (string) or 'lines' (array)")
    return s


def render(spec: Dict[str, Any], output: Optional[str] = None) -> Dict[str, Any]:
    s = normalize_spec(spec)
    W, H = SIZES[s["size"]]
    discover_font_files()
    overrides = {}
    for k in ("latin", "latin_bold", "cjk", "cjk_bold", "cjk_serif", "cjk_mono", "mono", "emoji"):
        if s.get("font") and k == "latin":
            overrides["latin"] = s["font"]
        if s.get("font_bold") and k == "latin_bold":
            overrides["latin_bold"] = s["font_bold"]
        if s.get("cjk_font") and k in ("cjk", "cjk_bold"):
            overrides[k] = s["cjk_font"]
        if s.get("mono_font") and k in ("mono",):
            overrides[k] = s["mono_font"]
    roles = resolve_roles(overrides or None)

    kind = s["type"]
    if kind == "quote":
        res = render_quote(s, W, H, roles)
    elif kind == "compare":
        res = render_compare(s, W, H, roles)
    else:
        res = render_terminal(s, W, H, roles)

    base: Image.Image = res.pop("base")

    # subtle inner border for polish? keep clean, convert to RGB
    final = base.convert("RGB")
    summary = {
        "ok": bool(res.get("fit", True)),
        "output": None,
        "type": kind,
        "theme": s["theme"],
        "size": s["size"],
        "width": W,
        "height": H,
        "font_size": res.get("font_size"),
        "text_lines": res.get("text_lines"),
        "fit": res.get("fit", True),
        "warnings": res.get("warnings", []),
        "fonts": {
            "latin": roles.get("latin"),
            "latin_bold": roles.get("latin_bold"),
            "cjk": roles.get("cjk"),
            "cjk_mono": roles.get("cjk_mono"),
            "mono": roles.get("mono"),
            "emoji": roles.get("emoji"),
        },
    }
    if output:
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.suffix.lower() in (".jpg", ".jpeg"):
            final.save(out_path, quality=95, subsampling=0)
        else:
            final.save(out_path, optimize=True)
        summary["output"] = str(out_path)
    return summary, final


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="render_quote_card.py",
        description="Render quote / compare / terminal social cards for X post attachments (1200x675 or 1080x1350, light/dark/terminal themes, CJK + English font fallback).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python scripts/render_quote_card.py --spec examples/card-quote.json -o out/card-quote.png
  python scripts/render_quote_card.py --type quote --theme dark --size landscape \\
      --text "免费的不一定差，能跑通、能复现的，才叫工具。" --author 9527 --handle @fgnb_666 -o out/quote.png
  python scripts/render_quote_card.py --type compare --theme light --size portrait \\
      --title "同一段草稿，改前 vs 改后" --before "在当今这个快节奏的时代…" --after "昨晚 11 点…" \\
      --before-label "BEFORE · AI 味 88" --after-label "AFTER · AI 味 0" -o out/compare.png
  python scripts/render_quote_card.py --type terminal --theme terminal \\
      --code "python scripts/humanize_audit.py draft.md" --title bash -o out/terminal.png
  python scripts/render_quote_card.py --show-fonts
  python scripts/render_quote_card.py --list-themes

Font discovery order: $X_CREATOR_KIT_FONT_DIRS, ~/.fonts, ~/.local/share/fonts, /usr/share/fonts,
/usr/local/share/fonts, /System/Library/Fonts, /Library/Fonts, ~/Library/Fonts, C:/Windows/Fonts.
Override with --font / --font-bold / --cjk-font / --mono-font.""",
    )
    p.add_argument("--spec", help="Path to a JSON card spec (see examples/card-*.json)")
    p.add_argument("--type", choices=["quote", "compare", "terminal"], help="Card type (default: quote)")
    p.add_argument("--theme", choices=["light", "dark", "terminal"], help="Color theme (default: dark; terminal defaults to terminal)")
    p.add_argument("--size", choices=["landscape", "portrait"], help="Card size: landscape=1200x675, portrait=1080x1350")
    p.add_argument("-o", "--output", help="Output image path (.png or .jpg)")
    p.add_argument("--text", help="Quote text (type=quote) or fallback text (terminal)")
    p.add_argument("--label", help="Small label pill (e.g. INSIGHT / 核心观点)")
    p.add_argument("--title", help="Title (compare) or window title (terminal)")
    p.add_argument("--author", help="Author name (quote)")
    p.add_argument("--handle", help="Author handle, e.g. @fgnb_666 (quote)")
    p.add_argument("--footer", help="Footer text (URL / repo / caption)")
    p.add_argument("--watermark", help="Watermark text when footer is absent")
    p.add_argument("--accent", help="Accent color hex, e.g. #1D9BF0")
    p.add_argument("--before", help="Before text (compare)")
    p.add_argument("--after", help="After text (compare)")
    p.add_argument("--before-label", dest="before_label", help="Before pill label (compare)")
    p.add_argument("--after-label", dest="after_label", help="After pill label (compare)")
    p.add_argument("--code", help="Terminal code/command text (lines separated by \\n)")
    p.add_argument("--code-file", dest="code_file", help="Read terminal code text from a file")
    p.add_argument("--prompt", help="Terminal prompt symbol (default: $)")
    p.add_argument("--caption", help="Terminal footer caption")
    p.add_argument("--font", help="Override Latin regular font path")
    p.add_argument("--font-bold", dest="font_bold", help="Override Latin bold font path")
    p.add_argument("--cjk-font", dest="cjk_font", help="Override CJK font path")
    p.add_argument("--mono-font", dest="mono_font", help="Override monospace font path")
    p.add_argument("--json", dest="json_path", metavar="PATH", help="Also write render summary JSON to PATH")
    p.add_argument("--show-fonts", action="store_true", help="Print discovered fonts and resolved roles, then exit")
    p.add_argument("--list-themes", action="store_true", help="Print available themes/sizes/card types, then exit")
    p.add_argument("--version", action="version", version=f"x-creator-kit render_quote_card {VERSION}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.show_fonts:
        print(show_fonts())
        return 0
    if args.list_themes:
        print("Card types : quote, compare, terminal")
        print("Sizes      : landscape (1200x675), portrait (1080x1350)")
        print("Themes     : light, dark, terminal")
        return 0

    spec: Dict[str, Any] = {}
    if args.spec:
        sp = Path(args.spec)
        if not sp.exists():
            print(f"[render_quote_card] ERROR: spec file not found: {sp}", file=sys.stderr)
            return 2
        try:
            spec = json.loads(sp.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[render_quote_card] ERROR: invalid spec JSON: {exc}", file=sys.stderr)
            return 2
        if not isinstance(spec, dict):
            print("[render_quote_card] ERROR: spec JSON must be an object", file=sys.stderr)
            return 2

    # CLI flags override spec values when provided
    overrides = {
        "type": args.type,
        "theme": args.theme,
        "size": args.size,
        "text": args.text,
        "label": args.label,
        "title": args.title,
        "author": args.author,
        "handle": args.handle,
        "footer": args.footer,
        "watermark": args.watermark,
        "accent": args.accent,
        "before": args.before,
        "after": args.after,
        "before_label": args.before_label,
        "after_label": args.after_label,
        "code": args.code,
        "prompt": args.prompt,
        "caption": args.caption,
        "font": args.font,
        "font_bold": args.font_bold,
        "cjk_font": args.cjk_font,
        "mono_font": args.mono_font,
    }
    for k, v in overrides.items():
        if v is not None:
            spec[k] = v
    if args.code_file:
        cf = Path(args.code_file)
        if not cf.exists():
            print(f"[render_quote_card] ERROR: code file not found: {cf}", file=sys.stderr)
            return 2
        spec["code"] = cf.read_text(encoding="utf-8")
        spec.pop("lines", None)

    if not spec:
        parser.print_help()
        return 2
    if not args.output and not spec.get("output"):
        print("[render_quote_card] ERROR: missing -o/--output (or 'output' in spec)", file=sys.stderr)
        return 2
    output = args.output or spec.get("output")

    try:
        summary, _img = render(spec, output)
    except ValueError as exc:
        print(f"[render_quote_card] ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[render_quote_card] ERROR: render failed: {exc}", file=sys.stderr)
        return 2

    if args.json_path:
        jp = Path(args.json_path)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False))
    if summary["warnings"]:
        for w in summary["warnings"]:
            print(f"[render_quote_card] WARNING: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

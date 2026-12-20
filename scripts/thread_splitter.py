#!/usr/bin/env python3
"""
thread_splitter.py — Turn a long article or rough notes into an
algorithm-friendly X (Twitter) publishing plan.

Zero network. Zero API keys. Python standard library only.

Two output options
------------------
Option A · standard  (free account, Standard Post + link-in-reply)
    1 punchy Hook main post that accurately counts CJK weighted characters
    under X's 280 rule (CJK = 2, emoji = 2, every URL = 23, Latin = 1) and
    keeps external links OUT of the main post body, followed by a clean
    numbered reply chain. All links go into the final reply.

Option B · long      (X Premium Long Post)
    A structured long-form layout with scannable spacing, wrapped lines,
    section markers, CTA and a reply-hook question (limit 25,000 weighted chars).

Usage
-----
    python scripts/thread_splitter.py article.md
    python scripts/thread_splitter.py article.md --mode both -o out/plan
    python scripts/thread_splitter.py notes.txt --mode standard --hook "我花了 3 个晚上…"
    python scripts/thread_splitter.py article.md --mode long --json out/plan.json --report out/plan.md
    cat article.md | python scripts/thread_splitter.py - --mode standard

Exit codes: 0 success, 2 bad input / usage error.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "1.0.0"

X_FREE_LIMIT = 280
X_URL_WEIGHT = 23
X_LONG_LIMIT = 25000

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
KANA_HANGUL_RE = re.compile(r"[\u3040-\u30ff\uac00-\ud7af]")
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B50\u2705\u274C\u2757\u2753\u203C\u2049]")
URL_RE = re.compile(r"https?://[^\s<>\"'）)\]】]+|www\.[^\s<>\"'）)\]】]+")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
SENT_SPLIT_ZH = re.compile(r"(?<=[。！？!?…；;])")
SENT_SPLIT_EN = re.compile(r"(?<=[.!?])\s+")


# --------------------------------------------------------------------------- #
# Character / weight helpers
# --------------------------------------------------------------------------- #
def char_weight(ch: str) -> int:
    cp = ord(ch)
    if CJK_RE.match(ch) or KANA_HANGUL_RE.match(ch):
        return 2
    if 0x3000 <= cp <= 0x303F or 0xFF00 <= cp <= 0xFFEF:
        return 2
    if EMOJI_RE.match(ch) or 0x1F000 <= cp <= 0x1FAFF:
        return 2
    return 1


def x_weighted_len(text: str) -> int:
    """Accurate approximation of X's weighted character count.

    * CJK / full-width / emoji -> 2
    * every URL -> 23 (t.co)
    * everything else -> 1
    """
    urls = URL_RE.findall(text)
    stripped = URL_RE.sub("", text)
    return sum(char_weight(ch) for ch in stripped) + X_URL_WEIGHT * len(urls)


def display_width(text: str) -> int:
    w = 0
    for ch in text:
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            w += 2
        else:
            w += 1
    return w


def detect_language(text: str) -> str:
    cjk = len(CJK_RE.findall(text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk == 0:
        return "en"
    if latin == 0:
        return "zh"
    return "zh" if cjk * 2 >= latin else "en"


def split_sentences(text: str, lang: str) -> List[str]:
    parts = SENT_SPLIT_ZH.split(text) if lang == "zh" else SENT_SPLIT_EN.split(text)
    return [p.strip() for p in parts if p and p.strip()]


def join_sentences(sents: List[str], lang: str) -> str:
    sep = "" if lang == "zh" else " "
    return sep.join(s.strip() for s in sents if s.strip())


def truncate_to_weight(text: str, limit: int) -> str:
    """Trim text at a sentence/word boundary so x_weighted_len(text) <= limit."""
    if x_weighted_len(text) <= limit:
        return text
    # 1. Try sentence boundary
    lang = detect_language(text)
    sents = split_sentences(text, lang)
    acc: List[str] = []
    for s in sents:
        candidate = join_sentences(acc + [s], lang)
        if x_weighted_len(candidate) <= limit:
            acc.append(s)
        else:
            break
    if acc:
        return join_sentences(acc, lang)
    # 2. Try word boundary (English) / character boundary
    if lang == "en":
        words = text.split()
        out: List[str] = []
        for w in words:
            candidate = " ".join(out + [w])
            if x_weighted_len(candidate + "…") <= limit:
                out.append(w)
            else:
                break
        if out:
            return " ".join(out) + "…"
    # 3. Character boundary (CJK)
    out_chars: List[str] = []
    used = 0
    for ch in text:
        w = char_weight(ch)
        if used + w + 2 > limit:  # reserve for ellipsis
            break
        out_chars.append(ch)
        used += w
    return "".join(out_chars).rstrip("，,、；; ") + "…"


def hard_split_text(text: str, limit: int) -> List[str]:
    """Split one over-long block into pieces each <= limit weighted chars."""
    if x_weighted_len(text) <= limit:
        return [text]
    lang = detect_language(text)
    seps = ["；", "，", ",", ";", " ", "：", ":"]
    pieces: List[str] = []
    remaining = text
    while remaining:
        if x_weighted_len(remaining) <= limit:
            pieces.append(remaining)
            break
        # binary search the max prefix fitting the limit
        lo, hi = 1, len(remaining)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if x_weighted_len(remaining[:mid]) <= limit:
                lo = mid
            else:
                hi = mid - 1
        cut = lo
        # try to back up to a natural separator within the last 30%
        window_start = max(1, int(cut * 0.65))
        best = cut
        for i in range(cut, window_start, -1):
            if remaining[i - 1] in seps or remaining[i:i + 1] in seps:
                best = i
                break
        piece = remaining[:best].rstrip()
        if not piece:  # pathological single wide char
            piece = remaining[:1]
        pieces.append(piece)
        remaining = remaining[len(piece):].lstrip()
    return [p for p in pieces if p]


# --------------------------------------------------------------------------- #
# Markdown-ish parsing
# --------------------------------------------------------------------------- #
@dataclass
class Block:
    kind: str  # heading | paragraph | bullets | code
    text: str  # cleaned text (for bullets: lines joined by \n without marker)
    level: int = 0
    raw_lines: List[str] = field(default_factory=list)


def clean_inline_markdown(s: str) -> str:
    s = MD_LINK_RE.sub(r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"__([^_]+)__", r"\1", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"\1", s)
    s = re.sub(r"~~([^~]+)~~", r"\1", s)
    return s.strip()


def extract_links(text: str) -> List[str]:
    links: List[str] = []
    for m in MD_LINK_RE.finditer(text):
        links.append(m.group(2))
    remainder = MD_LINK_RE.sub("", text)
    for m in URL_RE.finditer(remainder):
        links.append(m.group(0).rstrip(".,;:!?，。；："))
    # dedupe preserving order
    seen = set()
    out = []
    for l in links:
        if l not in seen:
            seen.add(l)
            out.append(l)
    return out


def parse_document(text: str, title_override: Optional[str] = None) -> Tuple[Optional[str], List[Dict[str, Any]], List[Block]]:
    """Parse markdown/text into sections with blocks.

    Returns (title, sections, all_blocks_without_title). Each section is
    {"heading": Optional[str], "blocks": [Block, ...]}.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    raw_blocks: List[Tuple[str, List[str]]] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        # fenced code block
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fence = stripped[:3]
            code_lines: List[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith(fence):
                code_lines.append(lines[i].rstrip())
                i += 1
            i += 1  # skip closing fence
            raw_blocks.append(("code", code_lines))
            continue
        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            raw_blocks.append(("heading", [m.group(2).strip()]))
            i += 1
            continue
        # bullet list (collect consecutive bullet lines)
        if re.match(r"^([-*•+]|\d{1,2}[.、)])\s+\S", stripped):
            bullets: List[str] = []
            while i < n and re.match(r"^([-*•+]|\d{1,2}[.、)])\s+\S", lines[i].strip()):
                item = lines[i].strip()
                m_num = re.match(r"^(\d{1,2})[.、)]\s+(.*)$", item)
                if m_num:
                    bullets.append(f"{m_num.group(1)}. {m_num.group(2)}")
                else:
                    bullets.append("• " + re.sub(r"^[-*•+]\s+", "", item))
                i += 1
            raw_blocks.append(("bullets", bullets))
            continue
        # paragraph: gather until blank / heading / bullet / fence
        para: List[str] = []
        while i < n:
            cur = lines[i].strip()
            if not cur:
                break
            if re.match(r"^(#{1,6})\s+", cur) or cur.startswith("```") or cur.startswith("~~~"):
                break
            if re.match(r"^([-*•+]|\d{1,2}[.、)])\s+\S", cur):
                break
            para.append(cur)
            i += 1
        raw_blocks.append(("paragraph", para))

    # First heading becomes the title unless overridden.
    title = title_override
    blocks: List[Block] = []
    first_heading_idx = None
    for idx, (kind, payload) in enumerate(raw_blocks):
        if kind == "heading":
            first_heading_idx = idx
            break
    for idx, (kind, payload) in enumerate(raw_blocks):
        if kind == "heading":
            txt = clean_inline_markdown(payload[0])
            if idx == first_heading_idx and title_override is None:
                title = txt
                continue
            blocks.append(Block(kind="heading", text=txt, level=2, raw_lines=payload))
        elif kind == "paragraph":
            joined = "\n".join(clean_inline_markdown(p) for p in payload if p.strip())
            if joined.strip():
                blocks.append(Block(kind="paragraph", text=joined, raw_lines=payload))
        elif kind == "bullets":
            cleaned = [clean_inline_markdown(b) for b in payload if b.strip()]
            if cleaned:
                blocks.append(Block(kind="bullets", text="\n".join(cleaned), raw_lines=payload))
        elif kind == "code":
            blocks.append(Block(kind="code", text="\n".join(payload).rstrip(), raw_lines=payload))

    # Build sections
    sections: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for b in blocks:
        if b.kind == "heading":
            current = {"heading": b.text, "blocks": []}
            sections.append(current)
        else:
            if current is None:
                current = {"heading": None, "blocks": []}
                sections.append(current)
            current["blocks"].append(b)
    return title, sections, blocks


# --------------------------------------------------------------------------- #
# Wrapping & layout
# --------------------------------------------------------------------------- #
def wrap_display(text: str, cols: int) -> List[str]:
    """Wrap text to a display-column width (CJK glyph = 2 columns)."""
    if cols <= 8:
        cols = 8
    out_lines: List[str] = []
    for raw_para in text.split("\n"):
        para = raw_para.strip()
        if not para:
            out_lines.append("")
            continue
        if display_width(para) <= cols:
            out_lines.append(para)
            continue
        # tokenize: CJK char = token, Latin/number run + trailing spaces = token
        tokens: List[str] = []
        buf = ""
        for ch in para:
            if char_weight(ch) == 2 and not ch.isascii():
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
            else:
                buf += ch
                if ch == " ":
                    tokens.append(buf)
                    buf = ""
        if buf:
            tokens.append(buf)
        line = ""
        for tok in tokens:
            if display_width(line + tok) <= cols or not line:
                line += tok
            else:
                out_lines.append(line.rstrip())
                line = tok.lstrip()
                # token itself longer than cols -> hard chop
                while display_width(line) > cols:
                    cut = 0
                    w = 0
                    for c in line:
                        cw = 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
                        if w + cw > cols:
                            break
                        w += cw
                        cut += 1
                    if cut == 0:
                        cut = 1
                    out_lines.append(line[:cut])
                    line = line[cut:]
        if line.strip():
            out_lines.append(line.rstrip())
    return out_lines


def wrap_text_block(text: str, cols: int) -> str:
    return "\n".join(wrap_display(text, cols))


# --------------------------------------------------------------------------- #
# Hook handling
# --------------------------------------------------------------------------- #
def analyze_hook(hook: str, lang: str) -> Dict[str, Any]:
    w = x_weighted_len(hook)
    checks: List[str] = []
    score = 100
    has_number = bool(re.search(r"\d|[一二三四五六七八九十百千万亿]+[个天次年月倍分秒种步条篇套]", hook))
    has_question = ("？" in hook) or ("?" in hook)
    has_url = bool(URL_RE.search(hook))
    if not has_number:
        score -= 15
        checks.append("加一个具体数字（3 天、12 个文件、0 成本）会让钩子更可信")
    if w > 240:
        score -= 15
        checks.append("主帖钩子偏长（>240 加权字符），刷到时会被截断，建议压到 2 行内")
    if w < 40:
        score -= 10
        checks.append("钩子偏短，信息量不够：补上「做了什么 + 结果/反差」")
    if has_question:
        score += 0
    if has_url:
        score -= 20
        checks.append("主帖里带外链会被限流：链接挪到最后一条回复")
    if re.match(r"^(在当今|随着|随着.{0,6}的发展|In today|As we|With the)", hook, re.IGNORECASE):
        score -= 15
        checks.append("开头是宏大的套话开场，换成具体场景/结果")
    return {
        "weighted_chars": w,
        "limit": X_FREE_LIMIT,
        "fits_main_post": w <= X_FREE_LIMIT,
        "has_number": has_number,
        "has_question": has_question,
        "has_url": has_url,
        "score": max(0, min(100, score)),
        "tips": checks,
    }


def build_reply_hooks(lang: str, topic: str = "") -> List[str]:
    if lang == "zh":
        return [
            "你现在卡在哪一步？评论区说一下，我一条条回。",
            "如果是你，会先试哪一个？回我一句。",
            "有不同做法吗？甩在评论区，我去试。",
        ]
    return [
        "Where are you stuck right now? Drop it in the replies and I'll answer each one.",
        "Which one would you try first? Tell me below.",
        "Got a better way? Put it in the replies — I'll test it.",
    ]


# --------------------------------------------------------------------------- #
# Option A — Standard post + reply chain
# --------------------------------------------------------------------------- #
@dataclass
class ThreadItem:
    text: str
    start_new: bool  # start a new paragraph/block inside a post
    force_new_post: bool = False  # heading always starts a fresh post


def _tidy_after_link_removal(text: str) -> str:
    """Clean up dangling labels/punctuation left after a URL is stripped."""
    s = re.sub(r"[ \t]{2,}", " ", text)
    s = re.sub(r"[（(]\s*[）)]", "", s)
    # dangling line like "项目地址：" / "Link:"
    s = re.sub(r"(?im)^\s*(项目地址|地址|链接|仓库地址|仓库|原文|传送门|Link|Repo|URL)\s*[：:]\s*$", "", s)
    s = re.sub(r"(?i)(项目地址|地址|链接|仓库地址|仓库|原文|传送门|Link|Repo|URL)\s*[：:]\s*$", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def block_to_items(blocks: List[Block], lang: str, link_strategy: str) -> Tuple[List[ThreadItem], List[str]]:
    """Convert content blocks to packing items. Returns (items, removed_inline_links)."""
    items: List[ThreadItem] = []
    removed_links: List[str] = []
    for b in blocks:
        if b.kind == "heading":
            items.append(ThreadItem(text=f"▍{b.text}", start_new=True, force_new_post=True))
        elif b.kind == "paragraph":
            text = b.text
            if link_strategy != "inline":
                for u in extract_links(text):
                    removed_links.append(u)
                text = MD_LINK_RE.sub(r"\1", text)
                text = URL_RE.sub("", text)
                text = _tidy_after_link_removal(text)
            if not text:
                continue
            sents = split_sentences(text, lang)
            for k, s in enumerate(sents):
                if not s.strip():
                    continue
                items.append(ThreadItem(text=s.strip(), start_new=(k == 0)))
        elif b.kind == "bullets":
            for line in b.text.split("\n"):
                text = line
                if link_strategy != "inline":
                    for u in extract_links(text):
                        removed_links.append(u)
                    text = MD_LINK_RE.sub(r"\1", text)
                    text = URL_RE.sub("", text)
                    text = _tidy_after_link_removal(text)
                if text:
                    if not (text.startswith("• ") or re.match(r"^\d{1,2}\. ", text)):
                        text = "• " + text
                    items.append(ThreadItem(text=text, start_new=True))
        elif b.kind == "code":
            code = b.text.strip("\n")
            if link_strategy != "inline":
                for u in extract_links(code):
                    removed_links.append(u)
                code = URL_RE.sub("", code).rstrip()
            if code:
                lines = code.split("\n")
                max_cols = 80
                wrapped = []
                for ln in lines:
                    if display_width(ln) <= max_cols:
                        wrapped.append(ln)
                    else:
                        wrapped.extend(wrap_display(ln, max_cols))
                items.append(ThreadItem(text="\n".join(wrapped), start_new=True))
    return items, removed_links


def pack_items(items: List[ThreadItem], limit: int, lang: str) -> List[str]:
    joiner = "" if lang == "zh" else " "
    posts: List[str] = []
    cur = ""
    for item in items:
        # over-long item -> split
        if x_weighted_len(item.text) > limit:
            pieces = hard_split_text(item.text, limit)
        else:
            pieces = [item.text]
        for pi, piece in enumerate(pieces):
            start_new = item.start_new if pi == 0 else False
            force_new = item.force_new_post and pi == 0
            if not cur:
                cur = piece
                continue
            sep = "\n\n" if start_new else joiner
            candidate = cur + sep + piece
            if force_new or x_weighted_len(candidate) > limit:
                posts.append(cur.strip())
                cur = piece
            else:
                cur = candidate
    if cur.strip():
        posts.append(cur.strip())
    return posts


def build_standard(
    title: Optional[str],
    blocks: List[Block],
    doc_links: List[str],
    lang: str,
    hook_override: Optional[str],
    cta: str,
    reply_hook: str,
    link_strategy: str,
    numbering: bool,
    max_replies: int,
) -> Dict[str, Any]:
    warnings: List[str] = []
    links: List[str] = list(doc_links)

    # ---- Hook + remaining content blocks ----
    warnings: List[str] = []
    links: List[str] = list(doc_links)
    hook_source = "custom"
    content_blocks: List[Block] = list(blocks)

    def _strip_links_for_hook(txt: str) -> str:
        if link_strategy == "last-reply":
            for u in extract_links(txt):
                if u not in links:
                    links.append(u)
            txt = MD_LINK_RE.sub(r"\1", txt)
            txt = URL_RE.sub("", txt)
        return re.sub(r"[ \t]{2,}", " ", txt).strip()

    if hook_override:
        hook = hook_override.strip()
        if link_strategy == "last-reply":
            hook = _strip_links_for_hook(hook)
        if x_weighted_len(hook) > X_FREE_LIMIT:
            original_hook = hook
            hook = truncate_to_weight(hook, X_FREE_LIMIT)
            leftover = original_hook[len(hook.rstrip("…")):].strip()
            warnings.append("自定义钩子超过 280 加权字符，已截断；剩余部分放进回复链。")
            if leftover:
                content_blocks.insert(0, Block(kind="paragraph", text=leftover))
    else:
        first_idx = None
        for idx, b in enumerate(blocks):
            if b.kind == "paragraph":
                first_idx = idx
                break
        if first_idx is None:
            for idx, b in enumerate(blocks):
                if b.kind in ("bullets", "code", "heading"):
                    first_idx = idx
                    break
                    
        if first_idx is None:
            raise ValueError("document has no content to use as a hook; pass --hook")
        b = blocks[first_idx]
        if b.kind == "heading":
            hook_full = f"▍{b.text}"
        elif b.kind == "bullets":
            hook_full = re.sub(r"^(• |\d{1,2}\. )", "", b.text.split("\n")[0])
        else:
            hook_full = b.text
        hook_source = "first-paragraph" if b.kind == "paragraph" else f"first-{b.kind}"
        hook_full = _strip_links_for_hook(hook_full)
        if not hook_full:
            hook_full = ""
        leftover = ""
        if x_weighted_len(hook_full) > X_FREE_LIMIT:
            trimmed = truncate_to_weight(hook_full, X_FREE_LIMIT)
            leftover = hook_full[len(trimmed.rstrip("…")):].strip()
            hook = trimmed
            warnings.append("首段超过 280 加权字符，已按句子边界截断为主帖；剩余内容放进回复链。")
        else:
            hook = hook_full
        content_blocks = blocks[:first_idx] + blocks[first_idx + 1:]
        if leftover:
            content_blocks.insert(first_idx, Block(kind="paragraph", text=leftover))

    if not hook.strip():
        raise ValueError("hook is empty; pass --hook or check the first paragraph")

    # ---- Content items + link extraction ----
    items, removed_links = block_to_items(content_blocks, lang, link_strategy)
    for u in removed_links:
        if u not in links:
            links.append(u)

    content_limit = X_FREE_LIMIT - (6 if numbering else 0)
    content_posts = pack_items(items, content_limit, lang)

    # If non-hook content is empty and hook fits, single post.
    replies: List[Dict[str, Any]] = []
    if content_posts and numbering and len(content_posts) > 1:
        total = len(content_posts)
        numbered = []
        for i, p in enumerate(content_posts, start=1):
            prefix = f"{i}/{total} "
            cand = prefix + p
            if x_weighted_len(cand) > X_FREE_LIMIT:
                p = truncate_to_weight(p, X_FREE_LIMIT - x_weighted_len(prefix))
                cand = prefix + p
            numbered.append(cand)
        content_posts = numbered

    for p in content_posts:
        replies.append(
            {
                "role": "content",
                "text": p,
                "weighted_chars": x_weighted_len(p),
                "limit": X_FREE_LIMIT,
                "ok": x_weighted_len(p) <= X_FREE_LIMIT,
                "has_url": bool(URL_RE.search(p)),
            }
        )

    # ---- Decide where links live ----
    main_text = hook
    links_in_main = False
    if link_strategy == "main-post" and links:
        cand = hook + "\n\n" + "\n".join(links)
        if x_weighted_len(cand) <= X_FREE_LIMIT:
            main_text = cand
            links_in_main = True
            warnings.append("你把外链放在了主帖（--link-strategy main-post）：X 会降低带外链主帖的推荐量，免费号更建议 last-reply。")
        else:
            warnings.append("外链放进主帖会超过 280 加权字符，已改为放进最后一条回复。")
    elif link_strategy == "inline":
        warnings.append("你选择了 --link-strategy inline：外链会留在正文里，主帖曝光可能被限流。")
    links_in_reply = bool(links) and not links_in_main and link_strategy == "last-reply"

    # ---- Final CTA / link reply ----
    last_text_parts: List[str] = []
    if cta:
        last_text_parts.append(cta.strip())
    if links_in_reply:
        last_text_parts.append("\n".join(links))
    if reply_hook:
        last_text_parts.append(reply_hook.strip())
    if last_text_parts:
        final_text = "\n\n".join(part for part in last_text_parts if part)
        if links_in_reply:
            role = "cta+link"
        elif cta:
            role = "cta"
        else:
            role = "reply-hook"
        replies.append(
            {
                "role": role,
                "text": final_text,
                "weighted_chars": x_weighted_len(final_text),
                "limit": X_FREE_LIMIT,
                "ok": x_weighted_len(final_text) <= X_FREE_LIMIT,
                "has_url": bool(URL_RE.search(final_text)),
            }
        )

    main_post = {
        "index": 0,
        "role": "hook",
        "text": main_text,
        "weighted_chars": x_weighted_len(main_text),
        "limit": X_FREE_LIMIT,
        "ok": x_weighted_len(main_text) <= X_FREE_LIMIT,
        "has_url": bool(URL_RE.search(main_text)),
    }
    if main_post["has_url"] and link_strategy != "main-post":
        warnings.append("主帖仍然含有链接：X 对带外链主帖会降低推荐，建议把链接挪到最后一条回复。")
    if not main_post["ok"]:
        main_post["text"] = truncate_to_weight(main_post["text"], X_FREE_LIMIT)
        main_post["weighted_chars"] = x_weighted_len(main_post["text"])
        main_post["ok"] = True

    for i, r in enumerate(replies, start=1):
        r["index"] = i

    # Chain length check
    if len(replies) > max_replies:
        warnings.append(
            f"回复链有 {len(replies)} 条，超过 --max-replies {max_replies}：建议删减内容，或改用 Option B（X Premium 长文）。"
        )
    for r in replies:
        if not r["ok"]:
            warnings.append(f"第 {r['index']} 条回复 {r['weighted_chars']} 加权字符，超过 {X_FREE_LIMIT}，请手动缩短。")

    # Hook analysis against the main post text (without links if moved)
    hook_info = analyze_hook(main_post["text"], lang)
    hook_info["source"] = hook_source

    copy_paste = [main_post["text"]] + [r["text"] for r in replies]

    return {
        "strategy": "free-account · standard post + reply chain (link-in-reply)",
        "link_strategy": link_strategy,
        "hook": hook_info,
        "main_post": main_post,
        "replies": replies,
        "total_posts": 1 + len(replies),
        "all_posts_ok": main_post["ok"] and all(r["ok"] for r in replies),
        "max_replies": max_replies,
        "over_max_replies": len(replies) > max_replies,
        "links": links,
        "copy_paste": copy_paste,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- #
# Option B — X Premium Long Post
# --------------------------------------------------------------------------- #
def build_long(
    title: Optional[str],
    blocks: List[Block],
    links: List[str],
    lang: str,
    cta: str,
    reply_hook: str,
    wrap_cols: int,
) -> Dict[str, Any]:
    warnings: List[str] = []
    parts: List[str] = []
    if title:
        parts.append(title.strip())
    for b in blocks:
        if b.kind == "heading":
            parts.append("▍" + wrap_text_block(b.text, wrap_cols))
        elif b.kind == "paragraph":
            parts.append(wrap_text_block(b.text, wrap_cols))
        elif b.kind == "bullets":
            bullet_txt = "\n".join(line for line in b.text.split("\n") if line.strip())
            parts.append(wrap_text_block(bullet_txt, wrap_cols))
        elif b.kind == "code":
            code_lines = []
            for line in b.text.split("\n"):
                code_lines.append("  " + line if line.strip() else "")
            parts.append("\n".join(code_lines))
    body = "\n\n".join(p for p in parts if p.strip())

    tail_parts: List[str] = []
    if cta:
        tail_parts.append(wrap_text_block(cta.strip(), wrap_cols))
    # Only append links that are not already present in the body.
    missing_links = [u for u in links if u not in body]
    if missing_links:
        tail_parts.append("\n".join(missing_links))
    if reply_hook:
        tail_parts.append(wrap_text_block(reply_hook.strip(), wrap_cols))
    if tail_parts:
        body = body + "\n\n" + "\n\n".join(tail_parts)

    w = x_weighted_len(body)
    if w > X_LONG_LIMIT:
        warnings.append(f"长文 {w} 加权字符，超过 X Premium 上限 {X_LONG_LIMIT}，需要删减。")
    line_list = body.split("\n")
    nonempty_lines = [l for l in line_list if l.strip()]
    max_line_w = max((display_width(l) for l in nonempty_lines), default=0)
    chars = len(body)
    # rough reading speed: 350 CJK chars/min or 220 English words/min
    if lang == "zh":
        est_sec = int(math.ceil(len(CJK_RE.findall(body)) / 350 * 60))
    else:
        est_sec = int(math.ceil(len(re.findall(r"[A-Za-z]+", body)) / 220 * 60))
    hooks = build_reply_hooks(lang)

    return {
        "strategy": "x-premium · long post",
        "text": body,
        "weighted_chars": w,
        "limit": X_LONG_LIMIT,
        "ok": w <= X_LONG_LIMIT,
        "chars": chars,
        "lines": len(line_list),
        "nonempty_lines": len(nonempty_lines),
        "max_line_columns": max_line_w,
        "wrap_columns": wrap_cols,
        "est_read_seconds": max(1, est_sec),
        "cta": cta,
        "reply_hook": reply_hook,
        "reply_hook_candidates": hooks,
        "links": links,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def render_markdown(plan: Dict[str, Any]) -> str:
    lines: List[str] = []
    st = plan["input_stats"]
    lines.append("# X Publishing Plan · 发布方案")
    lines.append("")
    lines.append(f"- **来源 / Source:** `{plan['source']}`")
    lines.append(f"- **标题 / Title:** {plan['title'] or '（无）'}")
    lines.append(f"- **语言 / Language:** {plan['language']}")
    lines.append(
        f"- **输入 / Input:** {st['chars']} 字符 · X 加权 {st['weighted_chars']} · "
        f"段落 {st['paragraphs']} · 小节 {st['sections']} · 链接 {len(plan['links'])}"
    )
    lines.append(f"- **模式 / Mode:** {plan['mode']}")
    if plan["links"]:
        lines.append("- **检测到的链接 / Links:** " + " · ".join(f"`{u}`" for u in plan["links"]))
    lines.append("")

    opts = plan["options"]

    if opts.get("standard"):
        s = opts["standard"]
        h = s["hook"]
        lines.append("## Option A · 免费号标准帖 + 链接放回复（Standard Post + Link-in-Reply）")
        lines.append("")
        lines.append(
            f"**钩子评分** {h['score']}/100 · 主帖 {s['main_post']['weighted_chars']}/280 加权字符 · "
            f"共 {s['total_posts']} 条 · 全部合规：{'✅ 是' if s['all_posts_ok'] else '❌ 否'}"
        )
        if h["tips"]:
            for tip in h["tips"]:
                lines.append(f"- ⚠️ {tip}")
        lines.append("")
        lines.append("### 主帖 · Hook（外链不进主帖）")
        lines.append("")
        lines.append(f"`{s['main_post']['weighted_chars']}/{X_FREE_LIMIT}` 加权字符 · 含链接：{'是' if s['main_post']['has_url'] else '否'}")
        lines.append("")
        lines.append("```text")
        lines.append(s["main_post"]["text"])
        lines.append("```")
        lines.append("")
        lines.append("### 回复链 · Reply chain")
        lines.append("")
        for r in s["replies"]:
            tag = {"content": "正文", "cta+link": "链接 + CTA", "cta": "CTA", "reply-hook": "互动提问"}.get(r["role"], r["role"])
            ok = "✅" if r["ok"] else "❌"
            lines.append(f"#### 回复 {r['index']}/{len(s['replies'])} · {tag} · {r['weighted_chars']}/{X_FREE_LIMIT} {ok}")
            lines.append("")
            lines.append("```text")
            lines.append(r["text"])
            lines.append("```")
            lines.append("")
        if s["warnings"]:
            lines.append("**Option A 提醒：**")
            for wmsg in s["warnings"]:
                lines.append(f"- {wmsg}")
            lines.append("")

    if opts.get("long"):
        l = opts["long"]
        lines.append("## Option B · X Premium 长文（Long Post）")
        lines.append("")
        lines.append(
            f"`{l['weighted_chars']}/{X_LONG_LIMIT}` 加权字符 · {l['chars']} 字符 · {l['nonempty_lines']} 行 · "
            f"最长行 {l['max_line_columns']} 列（换行宽度 {l['wrap_columns']}） · 约 {l['est_read_seconds']} 秒读完"
        )
        lines.append("")
        lines.append("```text")
        lines.append(l["text"])
        lines.append("```")
        lines.append("")
        lines.append("**回复钩子候选（发完后自己秒回一条，拉互动）：**")
        lines.append("")
        for i, cand in enumerate(l["reply_hook_candidates"], start=1):
            lines.append(f"{i}. {cand}")
        lines.append("")
        if l["warnings"]:
            lines.append("**Option B 提醒：**")
            for wmsg in l["warnings"]:
                lines.append(f"- {wmsg}")
            lines.append("")

    lines.append("## 发布前检查清单 · Pre-flight checklist")
    lines.append("")
    checks = [
        "主帖没有外链（链接在最后一条回复），且加权字符 ≤ 280",
        "第一条回复自己抢沙发：补一句图/链接/补充说明，别让回复区空着",
        "每条回复都以一个完整意思结尾，不靠下一条续命",
        "发完 5 分钟内回复前几条评论，帮算法判定互动",
        "用 render_quote_card.py 配一张 1200×675 卡片图，附件比纯文字更抓眼",
    ]
    for c in checks:
        lines.append(f"- [ ] {c}")
    lines.append("")

    if plan["warnings"]:
        lines.append("## 总提醒 · Warnings")
        lines.append("")
        for wmsg in plan["warnings"]:
            lines.append(f"- {wmsg}")
        lines.append("")
    return "\n".join(lines)


def render_text_summary(plan: Dict[str, Any]) -> str:
    out = [f"X Publishing Plan · {plan['source']} · {plan['language']} · mode={plan['mode']}"]
    s = plan["options"].get("standard")
    if s:
        out.append(
            f"  [standard] main={s['main_post']['weighted_chars']}/280 chars, replies={len(s['replies'])}, "
            f"all_ok={s['all_posts_ok']}, links={len(s['links'])}"
        )
        for i, post in enumerate(s["copy_paste"]):
            label = "MAIN" if i == 0 else f"REPLY {i}"
            out.append(f"  --- {label} ({x_weighted_len(post)}/280) ---")
            out.append("  " + post.replace("\n", "\n  "))
    l = plan["options"].get("long")
    if l:
        out.append(
            f"  [long] {l['weighted_chars']}/{l['limit']} weighted chars, {l['nonempty_lines']} lines, "
            f"~{l['est_read_seconds']}s read"
        )
        out.append("  " + l["text"].replace("\n", "\n  "))
    if plan["warnings"]:
        out.append("  warnings:")
        for w in plan["warnings"]:
            out.append(f"    - {w}")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Plan assembly
# --------------------------------------------------------------------------- #
def build_plan(
    text: str,
    source: str,
    mode: str,
    lang: str,
    title_override: Optional[str],
    hook: Optional[str],
    cta: str,
    reply_hook: Optional[str],
    extra_links: List[str],
    link_strategy: str,
    numbering: bool,
    max_replies: int,
    wrap_cols: int,
) -> Dict[str, Any]:
    if not text.strip():
        raise ValueError("input is empty")
    language = detect_language(text) if lang == "auto" else lang
    title, sections, blocks = parse_document(text, title_override)
    doc_links = extract_links(text)
    for u in extra_links:
        if u not in doc_links:
            doc_links.append(u)

    # Default reply hook (auto) returns the first candidate; explicit "" disables it.
    hooks = build_reply_hooks(language)
    if reply_hook is None:
        effective_reply_hook = hooks[0]
    else:
        effective_reply_hook = reply_hook

    warnings: List[str] = []
    options: Dict[str, Any] = {"standard": None, "long": None}

    if mode in ("standard", "both"):
        standard = build_standard(
            title=title,
            blocks=blocks,
            doc_links=doc_links,
            lang=language,
            hook_override=hook,
            cta=cta,
            reply_hook=effective_reply_hook,
            link_strategy=link_strategy,
            numbering=numbering,
            max_replies=max_replies,
        )
        options["standard"] = standard
        warnings.extend(standard.get("warnings", []))
        # Links discovered while stripping the hook/body
        doc_links = standard.get("links", doc_links)

    if mode in ("long", "both"):
        long_post = build_long(
            title=title,
            blocks=blocks,
            links=doc_links,
            lang=language,
            cta=cta,
            reply_hook=effective_reply_hook,
            wrap_cols=wrap_cols,
        )
        options["long"] = long_post
        warnings.extend(long_post.get("warnings", []))

    warnings = list(dict.fromkeys(warnings))
    total_weight = x_weighted_len(text)
    paragraphs = len([b for b in blocks if b.kind == "paragraph"])
    return {
        "tool": "thread_splitter",
        "version": VERSION,
        "source": source,
        "mode": mode,
        "language": language,
        "title": title,
        "input_stats": {
            "chars": len(text),
            "weighted_chars": total_weight,
            "paragraphs": paragraphs,
            "sections": len(sections) + (1 if title else 0),
            "blocks": len(blocks),
            "links": len(doc_links),
        },
        "weights": {
            "free_limit": X_FREE_LIMIT,
            "long_limit": X_LONG_LIMIT,
            "cjk_weight": 2,
            "emoji_weight": 2,
            "url_weight": X_URL_WEIGHT,
        },
        "links": doc_links,
        "options": options,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="thread_splitter.py",
        description="Split an article/notes into an X publishing plan: Option A free-account thread (280 weighted chars, link-in-reply) and Option B X Premium long post.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python scripts/thread_splitter.py examples/article-zh.md
  python scripts/thread_splitter.py examples/article-zh.md --mode both -o out/plan
  python scripts/thread_splitter.py notes.txt --mode standard --hook "3 个晚上，我把…"
  python scripts/thread_splitter.py article.md --mode long --wrap-columns 60 --cta "关注我，持续更新开源 Skill"
  cat article.md | python scripts/thread_splitter.py - --mode standard --link https://github.com/liufeng233/x-creator-kit

X weighted rule: CJK/full-width/emoji = 2, URL = 23, everything else = 1.
Free account limit = 280 per post; X Premium long post limit = 25,000.""",
    )
    p.add_argument("article", nargs="?", help="Path to the article/notes file (UTF-8), or '-' for stdin")
    p.add_argument("--text", help="Pass article text directly")
    p.add_argument("--mode", choices=["standard", "long", "both"], default="both", help="Which option(s) to build (default: both)")
    p.add_argument("--lang", choices=["auto", "zh", "en"], default="auto")
    p.add_argument("--title", help="Override the title (otherwise first # heading or none)")
    p.add_argument("--hook", help="Custom hook text for the main post (Option A)")
    p.add_argument("--cta", default="", help="Call-to-action line to append at the end")
    p.add_argument("--reply-hook", default=None, metavar="TEXT", help="Closing question for replies (default: auto; pass '' to disable)")
    p.add_argument("--link", action="append", default=[], metavar="URL", help="Extra link to include (repeatable)")
    p.add_argument(
        "--link-strategy",
        choices=["last-reply", "main-post", "inline"],
        default="last-reply",
        help="Where external links go (default: last-reply, keeps the main post clean)",
    )
    p.add_argument("--numbering", choices=["on", "off"], default="on", help="Number reply-chain posts like '1/5' (default: on)")
    p.add_argument("--max-replies", type=int, default=10, help="Warn when the reply chain exceeds N replies (default: 10)")
    p.add_argument("--wrap-columns", type=int, default=60, help="Long post line width in display columns (CJK=2), default 60")
    p.add_argument("--count", metavar="TEXT", help="Just count X weighted characters for TEXT (or '@file') and exit")
    p.add_argument("-o", "--out", metavar="PREFIX", help="Write PREFIX.json and PREFIX.md")
    p.add_argument("--json", dest="json_path", metavar="PATH", help="Write plan JSON to PATH")
    p.add_argument("--report", dest="report_path", metavar="PATH", help="Write Markdown plan to PATH")
    p.add_argument("--format", choices=["markdown", "json", "text"], default="markdown", help="Stdout format when no -o/--report")
    p.add_argument("--version", action="version", version=f"x-creator-kit thread_splitter {VERSION}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.count is not None:
        txt = args.count
        if txt.startswith("@"):
            cp = Path(txt[1:])
            if not cp.exists():
                print(f"[thread_splitter] ERROR: file not found: {cp}", file=sys.stderr)
                return 2
            txt = cp.read_text(encoding="utf-8", errors="replace")
        w = x_weighted_len(txt)
        info = {
            "weighted_chars": w,
            "free_limit": X_FREE_LIMIT,
            "fits_single_post": w <= X_FREE_LIMIT,
            "over_by": max(0, w - X_FREE_LIMIT),
            "chars": len(txt),
            "cjk_chars": len(CJK_RE.findall(txt)),
            "urls": len(URL_RE.findall(txt)),
            "emojis": len(EMOJI_RE.findall(txt)),
        }
        print(json.dumps(info, ensure_ascii=False))
        return 0

    if args.text is not None:
        text = args.text
        source = "<--text>"
    elif args.article:
        if args.article == "-":
            text = sys.stdin.read()
            source = "<stdin>"
        else:
            path = Path(args.article)
            if not path.exists():
                print(f"[thread_splitter] ERROR: file not found: {path}", file=sys.stderr)
                return 2
            text = path.read_text(encoding="utf-8", errors="replace")
            source = str(path)
    else:
        parser.print_help()
        return 2

    try:
        plan = build_plan(
            text=text,
            source=source,
            mode=args.mode,
            lang=args.lang,
            title_override=args.title,
            hook=args.hook,
            cta=args.cta,
            reply_hook=args.reply_hook,
            extra_links=args.link,
            link_strategy=args.link_strategy,
            numbering=(args.numbering == "on"),
            max_replies=args.max_replies,
            wrap_cols=args.wrap_columns,
        )
    except ValueError as exc:
        print(f"[thread_splitter] ERROR: {exc}", file=sys.stderr)
        return 2

    wrote_any = False
    if args.out:
        prefix = Path(args.out)
        prefix.parent.mkdir(parents=True, exist_ok=True)
        json_path = prefix.with_suffix(".json")
        md_path = prefix.with_suffix(".md")
        json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        md_path.write_text(render_markdown(plan), encoding="utf-8")
        wrote_any = True
        print(f"[thread_splitter] wrote {json_path}")
        print(f"[thread_splitter] wrote {md_path}")
        print(render_text_summary(plan) if args.format == "text" else "")
        # Short summary line
        opts = plan["options"]
        bits = []
        if opts.get("standard"):
            s = opts["standard"]
            bits.append(f"Option A: {s['total_posts']} posts, main {s['main_post']['weighted_chars']}/280, all_ok={s['all_posts_ok']}")
        if opts.get("long"):
            l = opts["long"]
            bits.append(f"Option B: {l['weighted_chars']}/{l['limit']} weighted chars, {l['nonempty_lines']} lines")
        print("[thread_splitter] " + " | ".join(bits))
    if args.json_path:
        jp = Path(args.json_path)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[thread_splitter] wrote {jp}")
        wrote_any = True
    if args.report_path:
        rp = Path(args.report_path)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(render_markdown(plan), encoding="utf-8")
        print(f"[thread_splitter] wrote {rp}")
        wrote_any = True

    if not wrote_any or (args.out and args.format == "text"):
        if args.format == "json":
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        elif args.format == "text":
            print(render_text_summary(plan))
        else:
            print(render_markdown(plan))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
humanize_audit.py — Audit a Chinese or English X (Twitter) draft for
"AI writing slop" and output a concrete score plus line-by-line rewrites.

Zero network. Zero API keys. Python standard library only.

What it checks
--------------
1. filler            hollow corporate / LLM filler phrases (赋能, 抓手, 值得一提的是,
                     delve into, leverage, in today's fast-paced world, ...)
2. forced_list       robotic "1. 2. 3." / "首先…其次…最后" / "First… Second… Third…"
3. moralizing_ending preachy wrap-up ("总而言之", "希望这篇文章能帮到你",
                     "In conclusion", "Remember that…")
4. repetitive_opener the same sentence opener (我们… / 这… / The…) repeated
5. emoji_cliche      cliché emoji spray (🚀✨🔥💡👇✅📌🎯)
6. binary_contrast   "不是…而是…" / "not just X, but Y" (a classic LLM tic)
7. hedging           stacked vague qualifiers (在一定程度上, arguably, to some extent…)
8. em_dash_overuse   too many — / ——
9. uniform_rhythm    low burstiness: every sentence nearly the same length
10. long_sentence    sentences too long for X skim-reading
11. hashtag_overuse  hashtag stuffing
12. exclamation      exclamation-mark spam

Usage
-----
    python scripts/humanize_audit.py draft.md
    python scripts/humanize_audit.py draft.txt --json out/audit.json --report out/report.md
    python scripts/humanize_audit.py --text "不得不说，这款工具赋能了..." --lang zh
    cat draft.md | python scripts/humanize_audit.py -
    python scripts/humanize_audit.py draft.md --fail-score 35   # CI gate

Exit codes: 0 = below threshold (or disabled), 1 = score >= --fail-score,
            2 = bad input / usage error.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

VERSION = "1.0.0"

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
KANA_HANGUL_RE = re.compile(r"[\u3040-\u30ff\uac00-\ud7af]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B50\u2705\u274C\u2757\u2753\u203C\u2049\uFE0F]"
)
HASHTAG_RE = re.compile(r"(?<![\w&])#[A-Za-z0-9_\u4e00-\u9fff]+")
URL_RE = re.compile(r"https?://\S+|www\.\S+")

CLICHE_EMOJI = set("🚀✨🔥💡👇✅📌🎯💪🌟⭐😱🤯👀💯🙌👉❗️‼️💥🎉🤑📈📉🧠💎")


# --------------------------------------------------------------------------- #
# Data structures
# --------------------------------------------------------------------------- #
@dataclass
class Rule:
    id: str
    category: str
    pattern: re.Pattern
    weight: int
    suggestion: str
    lang: str = "both"  # zh | en | both
    replacement: Optional[str] = None  # literal / regex replacement text, None = manual rewrite


@dataclass
class Hit:
    line: int  # 1-based line number (0 = document level, attached to nearest line)
    category: str
    rule: str
    match: str
    weight: int
    count: int
    suggestion: str
    replacement: Optional[str] = None
    column: int = 0
    snippet: str = ""


@dataclass
class AuditResult:
    language: str
    score: int
    grade: str
    grade_label: str
    hits: List[Hit] = field(default_factory=list)
    categories: List[Dict[str, Any]] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    line_rewrites: List[Dict[str, Any]] = field(default_factory=list)
    checklist: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Rule definitions
# --------------------------------------------------------------------------- #
def _r(
    rule_id: str,
    category: str,
    pattern: str,
    weight: int,
    suggestion: str,
    lang: str = "both",
    replacement: Optional[str] = None,
    flags: int = 0,
) -> Rule:
    return Rule(
        id=rule_id,
        category=category,
        pattern=re.compile(pattern, flags),
        weight=weight,
        suggestion=suggestion,
        lang=lang,
        replacement=replacement,
    )


# --- 1. Filler phrases ------------------------------------------------------ #
# Literal Chinese fillers with a direct plain-language replacement.
ZH_FILLER_REPLACE: List[Tuple[str, str, str, str]] = [
    # (rule_id, pattern, replacement, suggestion)
    ("zh_filler_ning", r"赋能", "帮助", "“赋能”太空，换成具体动词（帮 / 让…能 / 省下…）"),
    ("zh_filler_zhuashou", r"抓手", "方法", "“抓手”是汇报腔，换成“方法 / 入口 / 先做哪一步”"),
    ("zh_filler_bihuan", r"闭环", "流程", "“闭环”太虚，直接写完整流程是什么"),
    ("zh_filler_zhiyide", r"值得一提的是[，,：:]?\s*", "", "删掉，直接说事"),
    ("zh_filler_zongshang", r"综上所述[，,：:]?\s*", "所以 ", "换成人话“所以”"),
    ("zh_filler_zongeryan", r"总而言之[，,：:]?\s*", "总之 ", "如果非要总结，用“总之”即可"),
    ("zh_filler_zhongsuozhouzhi", r"众所周知[，,：:]?\s*", "", "删掉，读者知道的事不用铺垫"),
    ("zh_filler_xianer", r"显而易见[，,：:]?\s*", "", "删掉或换成“很明显”"),
    ("zh_filler_bukefouren", r"不可否认[，,：:]?\s*", "", "删掉：先承认再转折的套路很 AI"),
    ("zh_filler_haowuyiwen", r"毫无疑问[，,：:]?\s*", "", "删掉"),
    ("zh_filler_xuyao", r"需要指出的是[，,：:]?\s*", "", "删掉"),
    ("zh_filler_zhidezhuyi", r"值得注意的是[，,：:]?\s*", "", "删掉"),
    ("zh_filler_bunanfaxian", r"不难(发现|看出)[，,：:]?\s*", "", "删掉"),
    ("zh_filler_youci", r"由此可见[，,：:]?\s*", "所以 ", "换成人话“所以”"),
    ("zh_filler_qingkuai", r"在这个?快节奏的?时代[，,：:]?\s*", "", "删掉“快节奏时代”开场，直接抛结论"),
    ("zh_filler_dangjin", r"在当今.{0,8}(时代|社会|世界)[，,：:]?\s*", "", "删掉宏大开场，直接说事"),
    ("zh_filler_suizhe", r"随着.{1,14}(的)?(发展|进步|普及|兴起)[，,：:]?\s*", "", "改成具体变化：谁在用什么、发生了什么"),
    ("zh_filler_rangwomenyiqi", r"让我们一起[^。！？!?\n]{0,24}[！!。]?", "", "删掉口号式句子"),
    ("zh_filler_shenru", r"深入探讨", "聊聊", "“深入探讨”改口语（聊聊 / 讲讲 / 拆一下）"),
    ("zh_filler_quanfangwei", r"全方位(地)?", "全面", "删掉“全方位”，说清楚覆盖了什么"),
    ("zh_filler_duoweidu", r"多维度(地)?", "从多个角度", "换成具体角度"),
    ("zh_filler_zhuli", r"助力", "帮助", "用“帮”"),
    ("zh_filler_dazao", r"打造", "做", "用“做 / 做出”"),
    ("zh_filler_zhangxian", r"彰显", "显出", "用“显出 / 看得出”"),
    ("zh_filler_huanfa", r"焕发(出)?", "", "删掉"),
    ("zh_filler_yongbao", r"拥抱变化", "", "删掉"),
    ("zh_filler_poju", r"破局", "找到突破口", "换成具体做法"),
    ("zh_filler_shengeng", r"深耕", "做了很久", "用“做了很久 / 一直在做”"),
    ("zh_filler_diceng", r"底层逻辑", "道理", "换成“原因 / 道理”"),
    ("zh_filler_keli", r"颗粒度", "细节", "换成“细节”"),
    ("zh_filler_zuhequan", r"组合拳", "一套做法", "换成具体是哪几招"),
    ("zh_filler_shengtaiwei", r"生态位", "位置", "换成“位置 / 生态里的角色”"),
    ("zh_filler_xinzhi", r"用户心智", "用户印象", "换成“用户印象”"),
    ("zh_filler_lianshu", r"赋能?链路", "流程", "换成“流程”"),
    ("zh_filler_duiqi", r"对齐一下|对齐", "对一下", "换成“对一下”"),
    ("zh_filler_chendian", r"沉淀", "积累", "换成“积累 / 攒”"),
    ("zh_filler_dafa", r"打法", "做法", "换成“做法”"),
    ("zh_filler_ganhuo", r"干货满满[，,！!]?", "", "删掉，用内容本身证明"),
    ("zh_filler_zhongyaoyiyi", r"具有(重要|深远)(的)?(意义|影响)", "有用", "说清楚对谁有什么用"),
    ("zh_filler_zhiguanzhongyao", r"起到了至关重要的作用", "很关键", "换成具体作用"),
    ("zh_filler_xinpianzhang", r"(开启|翻开)(了)?新的?篇章|注入(了)?新的?活力", "有了新进展", "换成具体进展"),
    ("zh_filler_zhide_yilai", r"提供了新的思路", "给了个思路", "换成具体思路"),
    ("zh_filler_bubian", r"等等等等|不一而足", "等等", "删掉堆砌"),
    ("zh_filler_meiliao", r"话不多说[，,！!]?\s*", "", "删掉口播开场"),
    ("zh_filler_jintianwomentl", r"今天(我们)?就来(聊聊|看看|讲讲)[，,：:]?\s*", "", "直接开始，不用报幕"),
    ("zh_filler_dangxia", r"在这个(内卷|焦虑|信息爆炸|流量至上)的?时代[，,：:]?\s*", "", "删掉"),
    ("zh_filler_xiwang", r"希望(这篇|本文|这个)?(文章|分享|内容)?(能够|能|可以)?对(你|大家)(有所)?帮助[。！!]?", "", "删掉；换成一句提问或具体行动"),
    ("zh_filler_yuan", r"愿你我在|愿你我|与君共勉|共勉[！!]?", "", "删掉升华结尾"),
    ("zh_filler_weilaikeqi", r"未来可期|拭目以待", "", "删掉"),
    ("zh_filler_zuihouwoxiang", r"最后我想说[，,：:]?\s*", "", "删掉，或者直接说那句最重要的话"),
    ("zh_filler_jizhu", r"请?记住这一点[，,：:]?\s*", "", "直接说结论"),
    ("zh_filler_shidai", r"时代在(发展|进步)[，,]?\s*社会在(进步|发展)[。！!]?", "", "删掉"),
    ("zh_filler_zhiai", r"在这个AI(横飞|盛行|爆发的)?的?时代[，,：:]?\s*", "", "删掉"),
]

EN_FILLER_REPLACE: List[Tuple[str, str, str, str]] = [
    ("en_filler_delve", r"\bdelv(e|es|ed|ing) into\b", "dig into", "“delve into” → “dig into / look at”"),
    ("en_filler_fastpaced", r"\bin today'?s (fast[- ]paced|digital|modern|ever[- ]evolving)[^,.:;!?]{0,30}[,.]?\s*", "", "Delete the grand opening; start with the point"),
    ("en_filler_importantnote", r"\bit(?:'s| is) (?:important|worth) (?:to note|noting)(?: that)?\b[,]?\s*", "", "Delete — just say the thing"),
    ("en_filler_leverage", r"\bleverag(e|es|ed|ing)\b", "use", "“leverage” → “use”"),
    ("en_filler_seamless", r"\bseamless(ly)?\b", "smooth", "“seamless” → “smooth / works without fuss”"),
    ("en_filler_robust", r"\brobust\b", "solid", "“robust” → “solid / reliable”"),
    ("en_filler_unlock", r"\bunlock (the power of|your potential|new)\b", "open up", "“unlock …” → say what it lets you do"),
    ("en_filler_gamechanger", r"\bgame[- ]changer\b", "big deal", "“game-changer” → say what actually changed"),
    ("en_filler_elevate", r"\belevat(e|es|ed|ing) (your|the|our)\b", "improve", "“elevate” → “improve”"),
    ("en_filler_tapestry", r"\btapestry\b", "", "Delete “tapestry” and name the things"),
    ("en_filler_testament", r"\ba testament to\b", "shows", "“a testament to” → “shows”"),
    ("en_filler_inconclusion", r"\bin conclusion\b[,]?\s*", "So ", "“In conclusion” → “So / In short” or delete"),
    ("en_filler_furthermore", r"\b(furthermore|moreover|additionally)\b[,]?", "also", "Use plain “also / and”"),
    ("en_filler_navigate", r"\bnavigat(e|ing|ed) the (complex|digital|evolving|landscape)\b", "find your way", "Say what you actually do"),
    ("en_filler_harness", r"\bharness(ing)? the power of\b", "use", "Use “use”"),
    ("en_filler_atendoftheday", r"\bat the end of the day\b[,]?", "in the end", "Use “in the end” or cut it"),
    ("en_filler_goeswithout", r"\bit goes without saying( that)?\b[,]?\s*", "", "Delete"),
    ("en_filler_divein", r"\b(let'?s|let us) (dive in|unpack|explore|delve)\b[.!:]?\s*", "", "Delete the announcer line; start with the content"),
    ("en_filler_buckleup", r"\bbuckle up\b[,!.]?\s*", "", "Delete"),
    ("en_filler_embark", r"\bembark(ing)? on (a |your )?journey\b", "start", "Use “start”"),
    ("en_filler_cuttingedge", r"\b(cutting[- ]edge|state[- ]of[- ]the[- ]art)\b", "latest", "Use “latest / new”"),
    ("en_filler_paradigm", r"\bparadigm shift\b", "big change", "Use “big change”"),
    ("en_filler_synergy", r"\bsynerg(y|ies|istic)\b", "", "Rewrite concretely"),
    ("en_filler_holistic", r"\bholistic\b", "complete", "Use “complete / whole”"),
    ("en_filler_actionable", r"\bactionable insights?\b", "concrete tips", "Use “concrete tips”"),
    ("en_filler_everevolving", r"\bever[- ]evolving\b", "changing", "Use “changing”"),
    ("en_filler_landscape", r"\b(the )?landscape of\b", "the field of", "Say the field plainly"),
    ("en_filler_realm", r"\bin the realm of\b", "in", "Delete"),
    ("en_filler_empower", r"\bempower(s|ed|ing)?\b", "help", "“empower” → “help”"),
    ("en_filler_foster", r"\bfoster(s|ed|ing)?\b", "build", "“foster” → “build”"),
    ("en_filler_streamline", r"\bstreamlin(e|es|ed|ing)\b", "simplify", "“streamline” → “simplify”"),
    ("en_filler_utilize", r"\butiliz(e|es|ed|ing)\b", "use", "Use “use”"),
    ("en_filler_commence", r"\bcommence[sd]?\b", "start", "Use “start”"),
    ("en_filler_endeavor", r"\bendeavo(u)?r(s|ed|ing)?\b", "try", "Use “try”"),
    ("en_filler_facilitate", r"\bfacilitat(e|es|ed|ing)\b", "help", "Use “help”"),
    ("en_filler_inorderto", r"\bin order to\b", "to", "Use “to”"),
    ("en_filler_dueto", r"\bdue to the fact that\b", "because", "Use “because”"),
    ("en_filler_myriad", r"\b(a )?(myriad|plethora) of\b", "many", "Use “many”"),
    ("en_filler_thatbeingsaid", r"\b(with )?that being said\b[,]?", "still", "Use “still / even so”"),
    ("en_filler_withoutfurther", r"\bwithout further ado\b[,]?\s*", "", "Delete"),
    ("en_filler_nextlevel", r"\b(take|taking) it to the next level\b", "improve", "Say what improved"),
    ("en_filler_deepdive", r"\bdeep dive\b", "close look", "Use “close look”"),
    ("en_filler_faceit", r"\blet'?s face it\b[,]?\s*", "", "Delete"),
    ("en_filler_whatif", r"\bwhat if I told you\b[,]?\s*", "", "Delete — ask the real question"),
    ("en_filler_imagine", r"\bimagine a world where\b", "Right now,", "Cut the hypothetical; state the fact"),
    ("en_filler_wrapup", r"\b(to wrap up|in summary|to sum up|all in all)\b[,]?", "In short", "Keep one short wrap-up or ask a question instead"),
    ("en_filler_rememberthat", r"\bremember( that)?[,:]?\s+", "", "Say the point directly"),
    ("en_filler_takeaway", r"\bthe (key )?takeaway is( that)?\b[,:]?", "The point:", "Use “The point:” or just state it"),
    ("en_filler_worldwhere", r"\bin a world where\b[^.!?\n]{0,60}[,.]?", "", "Delete the setup; state the point"),
    ("en_filler_joinme", r"\bjoin me (as|on) (we|this)\b", "", "Delete the announcer line"),
    ("en_filler_clickbelow", r"\b(click|check out) the link (below|in bio)\b", "link is in the reply", "Say exactly where the link is"),
]

MORALIZING_PATTERNS = [
    (r"^(总之|总而言之|综上|说到底|归根结底|最重要的是|请记住|记住[：:]|愿你|希望(这篇|本文|这个)|让我们一起|共勉|未来可期|最后我想说|你值得)", "zh", "删掉升华/说教结尾，换成一句具体的提问让读者评论"),
    (r"^(in conclusion|to wrap up|in summary|to sum up|all in all|ultimately|at the end of the day|remember|the takeaway|in a world where|hope this helps|let'?s all)", "en", "Cut the moralizing wrap-up; end with a concrete question or next action"),
]

FORCED_LIST_PATTERNS = [
    (r"(首先|第一)[，,、：:].{0,80}(其次|第二)[，,、：:].{0,80}(再次|第三|最后|最终)[，,、：:]", "zh",
     "“首先…其次…再次…最后”太像作文模板：用 3 个短段落直说，或把序号删掉"),
    (r"(首先|第一)[，,、：:]", "zh", "删掉“首先/其次”这类连接词，让内容自己转折"),
    (r"(其一|其二|其三)[，,、：:]", "zh", "“其一/其二/其三”是论文腔，换成人话分点或段落"),
    (r"^(first(ly)?|second(ly)?|third(ly)?|finally)[,:]?\s+", "en",
     "Drop “Firstly/Secondly/Finally”; let the ideas connect naturally"),
]

HEDGING_PATTERNS = [
    (r"在?一定程度上|在?某种程度上|从某种意义上(说|讲)?|相对来说|总体上来说|一般而言", "zh", 4,
     "模糊限定词堆多了显得空：去掉，直接给判断或数字"),
    (r"\b(to some extent|in many ways|arguably|it could be argued|generally speaking|somewhat|more or less|as it were|in a sense)\b", "en", 4,
     "Stacked hedges make you sound unsure — cut them or give a concrete claim"),
]

BINARY_CONTRAST_PATTERNS = [
    (r"不是.{1,22}而是|不仅仅?是.{1,24}更是|不只(是)?.{1,22}(还|更)是", "zh", 8,
     "“不是…而是… / 不仅是…更是…”是典型 AI 对仗，拆成两句直说"),
    (r"\bnot (just|only|merely) [^.!?\n]{1,40}\b(but|it'?s|it is)\b|\bnot only\b[^.!?\n]{1,40}\bbut also\b", "en", 8,
     "“not just X, but Y / not only … but also” is an LLM hallmark — say it in two plain sentences"),
]


def build_rules() -> List[Rule]:
    rules: List[Rule] = []
    for rid, pat, repl, sugg in ZH_FILLER_REPLACE:
        rules.append(_r(rid, "filler", pat, 4, sugg, lang="zh", replacement=repl))
    for rid, pat, repl, sugg in EN_FILLER_REPLACE:
        rules.append(_r(rid, "filler", pat, 4, sugg, lang="en", replacement=repl, flags=re.IGNORECASE))
    return rules


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def detect_language(text: str) -> str:
    cjk = len(CJK_RE.findall(text))
    latin_letters = len(re.findall(r"[A-Za-z]", text))
    if cjk == 0:
        return "en"
    if latin_letters == 0:
        return "zh"
    # One CJK glyph carries roughly as much text as ~2 Latin letters.
    return "zh" if cjk * 2 >= latin_letters else "en"


def x_weighted_len(text: str) -> int:
    """Approximate X's weighted character count.

    * CJK (Chinese/Japanese/Korean) and full-width characters count 2
    * Emoji count 2
    * Every URL counts 23 (t.co wrap)
    * Everything else counts 1
    """
    urls = URL_RE.findall(text)
    stripped = URL_RE.sub("", text)
    weight = 0
    for ch in stripped:
        cp = ord(ch)
        if CJK_RE.match(ch) or KANA_HANGUL_RE.match(ch):
            weight += 2
        elif 0x3000 <= cp <= 0x303F or 0xFF00 <= cp <= 0xFFEF:  # CJK punctuation / full-width
            weight += 2
        elif EMOJI_RE.match(ch) or 0x1F000 <= cp <= 0x1FAFF:
            weight += 2
        else:
            weight += 1
    weight += 23 * len(urls)
    return weight


def split_sentences(text: str, lang: str) -> List[str]:
    if lang == "zh":
        parts = re.split(r"(?<=[。！？!?…；;])|\n+", text)
    else:
        parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def sentence_units(sentence: str) -> int:
    """Rough reading-length units: each CJK char or Latin word = 1."""
    return len(CJK_RE.findall(sentence)) + len(LATIN_WORD_RE.findall(sentence))


def opener_of(sentence: str, lang: str) -> str:
    s = sentence.strip().lstrip("\"'“”‘’([{（【")
    if not s:
        return ""
    if lang == "zh":
        cjk = "".join(CJK_RE.findall(s))
        if len(cjk) < 2:
            return ""
        return cjk[:2]
    words = LATIN_WORD_RE.findall(s.lower())
    if not words:
        return ""
    return words[0]


def build_known_rule_map(rules: List[Rule]) -> Dict[str, Rule]:
    return {r.id: r for r in rules}


def apply_cleanup(line: str) -> str:
    s = line
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"[，,]{2,}", "，", s)
    s = re.sub(r"，\s*([。！？!?；;])", r"\1", s)
    s = re.sub(r"([。！？!?])，", r"\1", s)
    s = re.sub(r"([。！？!?])[。！？!?，,]+", r"\1", s)
    s = re.sub(r"([！!])\1+", r"\1", s)
    s = re.sub(r"^[，,、：:；;\s]+", "", s)
    s = re.sub(r"，\s*$", "，", s)
    s = re.sub(r"（\s*）|\(\s*\)", "", s)
    s = re.sub(r"  +", " ", s)
    s = re.sub(r"\s+([，。！？；：、])", r"\1", s)
    s = re.sub(r"([，。！？；：、])\s+", r"\1", s)
    # Drop a stray ASCII space between two CJK characters (e.g. "总之 不是…").
    s = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", s)
    return s.strip()


def snippet_of(line: str, max_len: int = 110) -> str:
    s = line.strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 1].rstrip() + "…"


def code_line_set(lines: List[str]) -> set:
    """Return 1-based line numbers that are inside fenced code blocks."""
    inside = False
    result = set()
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            inside = not inside
            result.add(i)
            continue
        if inside:
            result.add(i)
    return result


# --------------------------------------------------------------------------- #
# Core audit
# --------------------------------------------------------------------------- #
MAX_POINTS = {
    "filler": 26,
    "forced_list": 16,
    "moralizing_ending": 18,
    "repetitive_opener": 12,
    "emoji_cliche": 12,
    "binary_contrast": 12,
    "hedging": 8,
    "em_dash_overuse": 8,
    "uniform_rhythm": 10,
    "long_sentence": 10,
    "hashtag_overuse": 6,
    "exclamation": 4,
}

CATEGORY_LABELS = {
    "filler": "空话 / 套话填充",
    "forced_list": "机械列表结构",
    "moralizing_ending": "说教式结尾",
    "repetitive_opener": "句首重复",
    "emoji_cliche": "套路 emoji",
    "binary_contrast": "AI 对仗句式",
    "hedging": "模糊限定词",
    "em_dash_overuse": "破折号滥用",
    "uniform_rhythm": "句长过于均匀",
    "long_sentence": "句子过长",
    "hashtag_overuse": "标签堆砌",
    "exclamation": "感叹号泛滥",
}

CATEGORY_FIX = {
    "filler": "把空话换成具体动作、数字或例子（谁 / 做了什么 / 结果多少）",
    "forced_list": "把作文式“首先…其次…最后”改成自然段落或直接分点，删掉连接词",
    "moralizing_ending": "删掉升华/说教结尾，换成一句具体的提问或下一步行动",
    "repetitive_opener": "换几种句首：直接用动词、数字或一个画面开头",
    "emoji_cliche": "全篇最多留 1 个 emoji，最好一个不留",
    "binary_contrast": "少用“不是…而是… / not just X but Y”，直接陈述结论",
    "hedging": "删掉“一定程度上 / arguably”等缓冲词，给明确判断",
    "em_dash_overuse": "破折号全篇最多留 1 个，其余换成逗号或句号",
    "uniform_rhythm": "故意插入 2–4 个字的短句制造节奏：长句—短句—长句",
    "long_sentence": "一句话只放一个意思；超过 40 个中文字/25 个英文词就拆开",
    "hashtag_overuse": "正文标签最多留 1–2 个，其余删掉",
    "exclamation": "感叹号最多 1 个，把情绪交给具体事实",
}


def audit_text(text: str, lang: str = "auto") -> AuditResult:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ValueError("input text is empty")

    language = detect_language(text) if lang == "auto" else lang
    lines = text.split("\n")
    fenced = code_line_set(lines)
    rules = build_rules()
    hits: List[Hit] = []

    # ---- 1. Filler & contrast phrase hits (line by line) ---- #
    for idx, line in enumerate(lines, start=1):
        if idx in fenced or not line.strip():
            continue
        # Skip markdown headings? Still audit headings for filler but skip pure URL lines.
        for rule in rules:
            if rule.lang != "both" and rule.lang != language:
                continue
            matches = list(rule.pattern.finditer(line))
            if not matches:
                continue
            for m in matches:
                matched = m.group(0).strip()
                if not matched:
                    continue
                hits.append(
                    Hit(
                        line=idx,
                        column=m.start() + 1,
                        category=rule.category,
                        rule=rule.id,
                        match=matched,
                        weight=rule.weight,
                        count=1,
                        suggestion=rule.suggestion,
                        replacement=rule.replacement,
                        snippet=snippet_of(line),
                    )
                )

    # ---- 2. Binary contrast patterns ---- #
    for pat, plang, weight, sugg in BINARY_CONTRAST_PATTERNS:
        if plang not in (language, "both"):
            continue
        rx = re.compile(pat, re.IGNORECASE if plang == "en" else 0)
        for idx, line in enumerate(lines, start=1):
            if idx in fenced or not line.strip():
                continue
            for m in rx.finditer(line):
                hits.append(
                    Hit(
                        line=idx,
                        column=m.start() + 1,
                        category="binary_contrast",
                        rule="binary_contrast_" + plang,
                        match=m.group(0).strip(),
                        weight=weight,
                        count=1,
                        suggestion=sugg,
                        snippet=snippet_of(line),
                    )
                )

    # ---- 3. Forced list structures ---- #
    # 3a. inline "首先…其次…再次/最后" or "First… Second… Third…"
    for pat, plang, sugg in FORCED_LIST_PATTERNS:
        if plang not in (language, "both"):
            continue
        rx = re.compile(pat, re.IGNORECASE if plang == "en" else 0)
        for idx, line in enumerate(lines, start=1):
            if idx in fenced or not line.strip():
                continue
            for m in rx.finditer(line):
                hits.append(
                    Hit(
                        line=idx,
                        column=m.start() + 1,
                        category="forced_list",
                        rule="forced_list_inline_" + plang,
                        match=m.group(0).strip()[:60],
                        weight=10 if "首先" in pat else 4,
                        count=1,
                        suggestion=sugg,
                        snippet=snippet_of(line),
                    )
                )

    # 3b. vertical numbered list run (1. 2. 3. ...) of >= 3 consecutive items
    num_item = re.compile(r"^\s*(?:(\d{1,2})[.、)]|[-*•])\s+\S")
    run_start = None
    run_items: List[int] = []
    for idx, line in enumerate(lines, start=1):
        is_item = idx not in fenced and bool(num_item.match(line))
        if is_item:
            if run_start is None:
                run_start = idx
            run_items.append(idx)
        else:
            if run_start is not None and len(run_items) >= 3:
                item_lines = [lines[i - 1].strip() for i in run_items[:5]]
                lengths = [sentence_units(x) for x in item_lines]
                uniform = max(lengths) > 0 and (max(lengths) - min(lengths)) <= 3
                if uniform:
                    hits.append(
                        Hit(
                            line=run_start,
                            category="forced_list",
                            rule="forced_list_vertical",
                            match=f"{len(run_items)} 条等长列表",
                            weight=12,
                            count=1,
                            suggestion="连续 3 条以上、长度几乎一样的编号列表很像 AI 模板：删掉编号改成自然段落，或只保留最关键的 1–2 条",
                            snippet=snippet_of(lines[run_start - 1]),
                        )
                    )
            run_start = None
            run_items = []
    if run_start is not None and len(run_items) >= 3:
        item_lines = [lines[i - 1].strip() for i in run_items[:5]]
        lengths = [sentence_units(x) for x in item_lines]
        if max(lengths) > 0 and (max(lengths) - min(lengths)) <= 3:
            hits.append(
                Hit(
                    line=run_start,
                    category="forced_list",
                    rule="forced_list_vertical",
                    match=f"{len(run_items)} 条等长列表",
                    weight=12,
                    count=1,
                    suggestion="连续 3 条以上、长度几乎一样的编号列表很像 AI 模板：删掉编号改成自然段落，或只保留最关键的 1–2 条",
                    snippet=snippet_of(lines[run_start - 1]),
                )
            )

    # ---- 4. Moralizing ending (last meaningful lines) ---- #
    nonempty = [(i, l.strip()) for i, l in enumerate(lines, start=1) if l.strip() and i not in fenced]
    tail = nonempty[-2:] if len(nonempty) >= 2 else nonempty
    for pat, plang, sugg in MORALIZING_PATTERNS:
        if plang != language:
            continue
        rx = re.compile(pat, re.IGNORECASE)
        for idx, line in tail:
            if rx.search(line):
                hits.append(
                    Hit(
                        line=idx,
                        category="moralizing_ending",
                        rule="moralizing_" + plang,
                        match=snippet_of(line, 40),
                        weight=15,
                        count=1,
                        suggestion=sugg,
                        snippet=snippet_of(line),
                    )
                )
    # Inline "hope this helps" anywhere
    hope_rx = re.compile(r"希望(这篇|本文|这个)?(文章|分享|内容)?(能|可以)?对(你|大家)(有所)?帮助", re.IGNORECASE)
    for idx, line in nonempty:
        if language == "zh" and hope_rx.search(line):
            if not any(h.category == "moralizing_ending" and h.line == idx for h in hits):
                hits.append(
                    Hit(
                        line=idx,
                        category="moralizing_ending",
                        rule="moralizing_hope",
                        match=hope_rx.search(line).group(0),
                        weight=12,
                        count=1,
                        suggestion="删掉“希望对你有帮助”，换成一句让读者回复的提问",
                        snippet=snippet_of(line),
                    )
                )

    # ---- 5. Repetitive sentence openers ---- #
    prose_lines = [l for i, l in enumerate(lines, start=1) if i not in fenced and l.strip()]
    prose = "\n".join(prose_lines)
    sentences = split_sentences(prose, language)
    meaningful = [s for s in sentences if sentence_units(s) >= 4]
    opener_map: Dict[str, List[str]] = {}
    for s in meaningful:
        op = opener_of(s, language)
        if op:
            opener_map.setdefault(op, []).append(s)
    for op, sents in opener_map.items():
        if len(sents) >= 4 or (len(sents) >= 3 and len(sents) / max(1, len(meaningful)) >= 0.25):
            # find a line containing the first sentence
            first = sents[0][:24]
            line_no = 0
            for i, l in enumerate(lines, start=1):
                if first and first[:12] in l:
                    line_no = i
                    break
            hits.append(
                Hit(
                    line=line_no,
                    category="repetitive_opener",
                    rule="repetitive_opener",
                    match=f"句首 “{op}” 出现 {len(sents)} 次",
                    weight=6,
                    count=len(sents),
                    suggestion=f"“{op}”开头连用 {len(sents)} 次，换几种开头：动词、数字、场景或对话",
                    snippet=snippet_of(" / ".join(sents[:3]), 110),
                )
            )

    # ---- 6. Cliché emoji ---- #
    emoji_hits_line: Dict[int, List[str]] = {}
    for idx, line in enumerate(lines, start=1):
        if idx in fenced:
            continue
        for ch in line:
            if ch in CLICHE_EMOJI:
                emoji_hits_line.setdefault(idx, []).append(ch)
    total_cliche_emoji = sum(len(v) for v in emoji_hits_line.values())
    if total_cliche_emoji:
        first_line = min(emoji_hits_line)
        chars = "".join(emoji_hits_line[first_line])
        hits.append(
            Hit(
                line=first_line,
                category="emoji_cliche",
                rule="emoji_cliche",
                match=chars,
                weight=3 if total_cliche_emoji <= 3 else 4,
                count=total_cliche_emoji,
                suggestion="🚀✨🔥💡👇✅📌 这类“AI 模板 emoji”全篇最多留 1 个，最好一个不留",
                snippet=snippet_of(lines[first_line - 1]),
            )
        )

    # ---- 7. Hedging density ---- #
    for pat, plang, weight, sugg in HEDGING_PATTERNS:
        if plang not in (language, "both"):
            continue
        rx = re.compile(pat, re.IGNORECASE)
        all_hits: List[Tuple[int, str]] = []
        for idx, line in enumerate(lines, start=1):
            if idx in fenced or not line.strip():
                continue
            for m in rx.finditer(line):
                all_hits.append((idx, m.group(0).strip()))
        if len(all_hits) >= 2:
            first_idx, first_match = all_hits[0]
            hits.append(
                Hit(
                    line=first_idx,
                    category="hedging",
                    rule="hedging",
                    match="、".join(h[1] for h in all_hits[:4]),
                    weight=weight,
                    count=len(all_hits),
                    suggestion=sugg,
                    snippet=snippet_of(lines[first_idx - 1]),
                )
            )

    # ---- 8. Em dash overuse ---- #
    dash_count = 0
    dash_first_line = 0
    total_chars = len(text)
    for idx, line in enumerate(lines, start=1):
        if idx in fenced:
            continue
        c = line.count("——") if language == "zh" else len(re.findall(r"—|--", line))
        if language == "zh":
            c += len(re.findall(r"(?<!—)—(?!—)", line))
        if c and not dash_first_line:
            dash_first_line = idx
        dash_count += c
    if dash_count >= 3 or (dash_count >= 2 and total_chars < 220):
        hits.append(
            Hit(
                line=dash_first_line,
                category="em_dash_overuse",
                rule="em_dash_overuse",
                match=f"破折号 {dash_count} 处",
                weight=6,
                count=dash_count,
                suggestion="破折号全篇最多留 1 个（英文里的 — 是 LLM 最明显的指纹之一），其余改成逗号或句号",
                snippet=snippet_of(lines[dash_first_line - 1]) if dash_first_line else "",
            )
        )

    # ---- 9. Uniform rhythm (low burstiness) ---- #
    sent_units = [sentence_units(s) for s in meaningful]
    if len(sent_units) >= 6:
        mean = statistics.mean(sent_units)
        stdev = statistics.pstdev(sent_units) if len(sent_units) > 1 else 0.0
        cv = (stdev / mean) if mean else 0.0
        if cv < 0.30:
            hits.append(
                Hit(
                    line=0,
                    category="uniform_rhythm",
                    rule="uniform_rhythm",
                    match=f"句长变异系数 {cv:.2f}（平均 {mean:.1f}，标准差 {stdev:.1f}）",
                    weight=8,
                    count=1,
                    suggestion="每句长度都差不多，读起来像念稿：故意加 2–4 个字的短句（“真的。”“就这。”）打乱节奏",
                    snippet="",
                )
            )

    # ---- 10. Long sentences ---- #
    long_limit = 42 if language == "zh" else 26
    long_count = 0
    long_first_line = 0
    long_examples: List[str] = []
    for idx, line in enumerate(lines, start=1):
        if idx in fenced or not line.strip():
            continue
        for s in split_sentences(line, language):
            if sentence_units(s) > long_limit:
                long_count += 1
                if not long_first_line:
                    long_first_line = idx
                long_examples.append(snippet_of(s, 60))
    if long_count:
        hits.append(
            Hit(
                line=long_first_line,
                category="long_sentence",
                rule="long_sentence",
                match=f"{long_count} 句超过 {long_limit} 单位",
                weight=3,
                count=long_count,
                suggestion=f"X 上没人耐心读长句：一句只放一个意思，超过 {long_limit} 字/词就拆成两句",
                snippet=" ｜ ".join(long_examples[:2]),
            )
        )

    # ---- 11. Hashtag overuse ---- #
    tags = HASHTAG_RE.findall(text)
    if len(tags) >= 4:
        hits.append(
            Hit(
                line=0,
                category="hashtag_overuse",
                rule="hashtag_overuse",
                match=f"{len(tags)} 个标签",
                weight=4,
                count=len(tags),
                suggestion="正文标签最多 1–2 个；堆多了像营销号，还会稀释正文",
                snippet=" ".join(tags[:8]),
            )
        )

    # ---- 12. Exclamation spam ---- #
    excl = len(re.findall(r"[！!]", text))
    if excl >= 3 and excl / max(1, total_chars) >= 0.008:
        hits.append(
            Hit(
                line=0,
                category="exclamation",
                rule="exclamation",
                match=f"{excl} 个感叹号",
                weight=3,
                count=excl,
                suggestion="感叹号最多 1 个，把情绪交给具体事实和数字",
                snippet="",
            )
        )

    # ---- Score aggregation ---- #
    by_cat: Dict[str, List[Hit]] = {}
    for h in hits:
        by_cat.setdefault(h.category, []).append(h)
    cat_points: Dict[str, int] = {}
    for cat, cat_hits in by_cat.items():
        raw = sum(h.weight * h.count for h in cat_hits)
        cat_points[cat] = min(MAX_POINTS.get(cat, 20), raw)

    total = sum(cat_points.values())
    if not hits:
        score = 0
    else:
        # Scale gently so a single stray "leverage" doesn't blow up the score.
        score = min(100, int(round(total)))
    if score == 0 and hits:
        score = 1

    if score == 0:
        grade, grade_label = "clean", "干净 · 像真人写的"
    elif score < 15:
        grade, grade_label = "light", "轻微 AI 味 · 小修即可"
    elif score < 35:
        grade, grade_label = "moderate", "中等 AI 味 · 建议按行修改"
    elif score < 60:
        grade, grade_label = "heavy", "重度 AI 味 · 需要重写"
    else:
        grade, grade_label = "severe", "爆表 AI 味 · 必须重写"

    categories = [
        {
            "id": cat,
            "label": CATEGORY_LABELS.get(cat, cat),
            "hits": len(by_cat[cat]),
            "points": cat_points[cat],
            "fix": CATEGORY_FIX.get(cat, ""),
        }
        for cat in sorted(by_cat, key=lambda c: -cat_points[c])
    ]

    # ---- Stats ---- #
    emoji_total = len([c for c in text if EMOJI_RE.match(c)])
    stats = {
        "lines": len(lines),
        "chars": len(text.replace("\n", "")),
        "cjk_chars": len(CJK_RE.findall(text)),
        "latin_words": len(LATIN_WORD_RE.findall(text)),
        "x_weighted_chars": x_weighted_len(text),
        "x_free_post_limit": 280,
        "x_weighted_over_280": x_weighted_len(text) > 280,
        "sentences": len(meaningful),
        "avg_sentence_units": round(statistics.mean(sent_units), 1) if sent_units else 0.0,
        "sentence_stdev": round(statistics.pstdev(sent_units), 2) if len(sent_units) > 1 else 0.0,
        "burstiness_cv": round((statistics.pstdev(sent_units) / statistics.mean(sent_units)), 2)
        if len(sent_units) > 1 and statistics.mean(sent_units)
        else 0.0,
        "emojis": emoji_total,
        "cliche_emojis": total_cliche_emoji,
        "hashtags": len(tags),
        "exclamations": excl,
        "em_dashes": dash_count,
        "urls": len(URL_RE.findall(text)),
    }

    # ---- Line-by-line rewrites ---- #
    line_hits: Dict[int, List[Hit]] = {}
    for h in hits:
        if h.line > 0:
            line_hits.setdefault(h.line, []).append(h)

    rule_map = build_known_rule_map(rules)
    line_rewrites: List[Dict[str, Any]] = []
    for ln in sorted(line_hits):
        original = lines[ln - 1]
        if ln in fenced:
            continue
        rewritten = original
        manual_notes: List[str] = []
        seen_rules = set()
        for h in line_hits[ln]:
            if h.rule in seen_rules:
                continue
            seen_rules.add(h.rule)
            rule = rule_map.get(h.rule)
            if rule is not None and rule.replacement is not None:
                # Regex-based substitution handles every occurrence on the line
                # (literal Chinese patterns are valid regexes too).
                rewritten = rule.pattern.sub(rule.replacement, rewritten)
            else:
                manual_notes.append(h.suggestion)
        rewritten = apply_cleanup(rewritten)
        # If a replacement removed a leading "It's important to note..." and left a lowercase word, re-capitalize.
        o_stripped = original.lstrip()
        r_stripped = rewritten.lstrip()
        if o_stripped[:1].isupper() and r_stripped[:1].islower() and o_stripped[:1].isascii():
            idx0 = rewritten.find(r_stripped[0])
            if idx0 >= 0:
                rewritten = rewritten[:idx0] + rewritten[idx0].upper() + rewritten[idx0 + 1:]
        line_rewrites.append(
            {
                "line": ln,
                "original": original.strip(),
                "suggested": rewritten if rewritten.strip() else "（整句删掉）",
                "changed": rewritten.strip() != original.strip(),
                "notes": list(dict.fromkeys(manual_notes)),
                "categories": sorted({h.category for h in line_hits[ln]}),
            }
        )

    # ---- Checklist ---- #
    checklist = []
    for c in categories:
        fix = c["fix"]
        if fix:
            checklist.append(f"[{c['label']}] {fix}")
    if score == 0:
        checklist.append("没有发现明显 AI 味：发布前通读一遍，确认有具体的人、事、数字即可")

    result = AuditResult(
        language=language,
        score=score,
        grade=grade,
        grade_label=grade_label,
        hits=hits,
        categories=categories,
        stats=stats,
        line_rewrites=line_rewrites,
        checklist=checklist,
    )
    return result


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def render_markdown(result: AuditResult, source: str, threshold: int) -> str:
    s = result.stats
    passed = threshold <= 0 or result.score < threshold
    out: List[str] = []
    out.append("# Humanize Audit Report · AI 味体检报告")
    out.append("")
    out.append(f"- **来源 / Source:** `{source}`")
    out.append(f"- **语言 / Language:** {result.language}")
    out.append(f"- **Slop score（AI 味评分）:** **{result.score} / 100** — {result.grade_label}")
    out.append(f"- **阈值 / Threshold:** {threshold if threshold > 0 else 'disabled'} → {'✅ PASS' if passed else '❌ FAIL'}")
    out.append(
        f"- **字数 / Stats:** {s['chars']} 字符（CJK {s['cjk_chars']} · EN words {s['latin_words']}）"
        f" · X 加权 {s['x_weighted_chars']}（免费单帖上限 {s['x_free_post_limit']}）"
        f" · 句数 {s['sentences']} · 平均句长 {s['avg_sentence_units']} · 节奏变异系数 {s['burstiness_cv']}"
    )
    out.append("")
    if result.grade == "clean":
        out.append("**结论：** 读起来像真人写的，没有明显 AI 套话。可以直接发。")
    elif result.grade in ("light", "moderate"):
        out.append("**结论：** 有 AI 套话痕迹，按下面的逐行建议改一遍再发。")
    else:
        out.append("**结论：** AI 味很重，建议按类别重写，而不是只替换几个词。")

    if result.categories:
        out.append("")
        out.append("## 分类得分 · Category breakdown")
        out.append("")
        out.append("| 类别 | 命中 | 扣分 | 怎么改 |")
        out.append("|------|-----:|-----:|--------|")
        for c in result.categories:
            out.append(f"| {c['label']} (`{c['id']}`) | {c['hits']} | -{c['points']} | {c['fix']} |")

    if result.line_rewrites:
        out.append("")
        out.append("## 逐行修改建议 · Line-by-line rewrites")
        out.append("")
        for rw in result.line_rewrites:
            out.append(f"### 第 {rw['line']} 行 · {', '.join(rw['categories'])}")
            out.append("")
            out.append(f"- 原文：`{rw['original']}`")
            out.append(f"- 建议：`{rw['suggested']}`")
            for note in rw["notes"]:
                out.append(f"- 提示：{note}")
            out.append("")

    if result.hits:
        out.append("")
        out.append("## 命中明细 · All hits")
        out.append("")
        out.append("| 行 | 类别 | 命中内容 | 权重 | 建议 |")
        out.append("|---:|------|----------|-----:|------|")
        for h in sorted(result.hits, key=lambda x: (x.line, x.category)):
            loc = str(h.line) if h.line else "全文"
            match = h.match.replace("|", "\\|").replace("\n", " ")
            sugg = h.suggestion.replace("|", "\\|")
            weight = f"-{h.weight}×{h.count}" if h.count > 1 else f"-{h.weight}"
            out.append(f"| {loc} | {CATEGORY_LABELS.get(h.category, h.category)} | `{match}` | {weight} | {sugg} |")

    out.append("")
    out.append("## 修改清单 · Checklist")
    out.append("")
    for item in result.checklist:
        out.append(f"- {item}")
    out.append("")
    return "\n".join(out)


def render_text(result: AuditResult, source: str, threshold: int) -> str:
    s = result.stats
    lines = [
        f"Humanize Audit · {source}",
        f"  language : {result.language}",
        f"  score    : {result.score}/100  ({result.grade_label})",
        f"  stats    : {s['chars']} chars · CJK {s['cjk_chars']} · X-weight {s['x_weighted_chars']}/280 · "
        f"sents {s['sentences']} · avg {s['avg_sentence_units']} · CV {s['burstiness_cv']}",
    ]
    if result.categories:
        lines.append("  categories:")
        for c in result.categories:
            lines.append(f"    - {c['id']:<18} hits={c['hits']:<2} -{c['points']:<2} {c['label']}")
    if result.line_rewrites:
        lines.append("  rewrites:")
        for rw in result.line_rewrites:
            lines.append(f"    L{rw['line']}: {rw['original']}")
            lines.append(f"      -> {rw['suggested']}")
    return "\n".join(lines)


def result_to_dict(result: AuditResult, source: str, threshold: int) -> Dict[str, Any]:
    passed = threshold <= 0 or result.score < threshold
    return {
        "tool": "humanize_audit",
        "version": VERSION,
        "source": source,
        "language": result.language,
        "score": result.score,
        "max_score": 100,
        "grade": result.grade,
        "grade_label": result.grade_label,
        "threshold": threshold,
        "passed": passed,
        "stats": result.stats,
        "categories": result.categories,
        "hits": [
            {
                "line": h.line,
                "column": h.column,
                "category": h.category,
                "category_label": CATEGORY_LABELS.get(h.category, h.category),
                "rule": h.rule,
                "match": h.match,
                "weight": h.weight,
                "count": h.count,
                "deduction": min(
                    MAX_POINTS.get(h.category, 20),
                    h.weight * h.count,
                ),
                "suggestion": h.suggestion,
                "snippet": h.snippet,
            }
            for h in result.hits
        ],
        "line_rewrites": result.line_rewrites,
        "checklist": result.checklist,
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="humanize_audit.py",
        description="Audit a Chinese/English X draft for AI writing slop, output score + line rewrites.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python scripts/humanize_audit.py examples/slop-draft-zh.md
  python scripts/humanize_audit.py draft.md --json out/audit.json --report out/report.md
  python scripts/humanize_audit.py --text "总而言之，这款工具赋能了…" --lang zh
  cat draft.md | python scripts/humanize_audit.py -
  python scripts/humanize_audit.py draft.md --fail-score 35   # CI gate, exit 1 if score >= 35

Exit codes: 0 pass, 1 score >= --fail-score, 2 usage/input error.""",
    )
    p.add_argument("draft", nargs="?", help="Path to the draft file (UTF-8), or '-' for stdin")
    p.add_argument("--text", help="Pass draft text directly on the command line")
    p.add_argument("--lang", choices=["auto", "zh", "en"], default="auto", help="Draft language (default: auto)")
    p.add_argument("--format", choices=["markdown", "text", "json"], default="markdown", help="Stdout format")
    p.add_argument("--json", dest="json_path", metavar="PATH", help="Also write the full JSON result to PATH")
    p.add_argument("--report", dest="report_path", metavar="PATH", help="Also write the Markdown report to PATH")
    p.add_argument(
        "--fail-score",
        type=int,
        default=35,
        metavar="N",
        help="Exit with code 1 when the slop score >= N (default: 35; 0 disables the gate)",
    )
    p.add_argument("--version", action="version", version=f"x-creator-kit humanize_audit {VERSION}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.text is not None:
        text = args.text
        source = "<--text>"
    elif args.draft:
        if args.draft == "-":
            text = sys.stdin.read()
            source = "<stdin>"
        else:
            path = Path(args.draft)
            if not path.exists():
                print(f"[humanize_audit] ERROR: file not found: {path}", file=sys.stderr)
                return 2
            text = path.read_text(encoding="utf-8", errors="replace")
            source = str(path)
    else:
        parser.print_help()
        return 2

    if not text.strip():
        print("[humanize_audit] ERROR: draft is empty.", file=sys.stderr)
        return 2

    try:
        result = audit_text(text, args.lang)
    except ValueError as exc:
        print(f"[humanize_audit] ERROR: {exc}", file=sys.stderr)
        return 2

    payload = result_to_dict(result, source, args.fail_score)

    if args.json_path:
        jp = Path(args.json_path)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.report_path:
        rp = Path(args.report_path)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(render_markdown(result, source, args.fail_score), encoding="utf-8")

    if args.format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif args.format == "text":
        print(render_text(result, source, args.fail_score))
    else:
        print(render_markdown(result, source, args.fail_score))

    if args.fail_score > 0 and result.score >= args.fail_score:
        print(
            f"\n[humanize_audit] FAIL: slop score {result.score} >= threshold {args.fail_score}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

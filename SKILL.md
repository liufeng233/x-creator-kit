---
name: x-creator-kit
description: Turn a rough draft or long article into an algorithm-friendly X (Twitter) post package — audit and rewrite AI-slop prose (CJK + English), split into a free-account thread with accurate 280 weighted-char counting and link-in-reply, or an X Premium long post, and render quote / before-after / terminal image cards with Pillow (1200x675 or 1080x1350, light/dark/terminal themes). Use when the user wants to post, thread, or polish content for X/Twitter.
---

# X Creator Kit

A three-tool kit for shipping sharper X (Twitter) posts:

**audit the draft → split it into the right post format → render an attachment card → pre-flight check**.

Everything runs locally, offline, with zero API keys. Two scripts are pure Python
standard library; the card renderer needs only Pillow.

Relative paths in every command below are relative to the skill folder (the folder
containing this `SKILL.md`). If you installed with `bash scripts/install.sh`, run scripts
with `.venv/bin/python` (or activate the venv first).

**Non-negotiable rules**

1. Never invent statistics, results, handles, or quotes the user did not provide. If a
   number is missing, ask or leave a clear placeholder like `[填数字]`.
2. The 280 limit is **weighted characters**, not raw characters: CJK / full-width / emoji
   = 2, every URL = 23, everything else = 1. Never let a free-account main post exceed
   280 weighted chars, and keep external links **out of the main post** (put them in the
   last reply) unless the user explicitly asks otherwise.
3. A slop score ≥ 35 is a rewrite signal, not a suggestion. Never present a draft as
   "humanized" while the audit still reports heavy filler — show the diff instead.
4. When a card is rendered, the script must report `"fit": true`. Inspect the PNG before
   delivering it; if anything is clipped or tofu boxes appear, fix the font/spec and
   re-render.
5. You write *proposals*; publishing to X is the user's action unless they explicitly
   handed you an account tool. Hand back copy-paste blocks and file paths.

---

## 0. Prerequisites and quick check

```bash
bash scripts/install.sh          # creates ./.venv, installs Pillow, smoke-tests all three scripts
source .venv/bin/activate        # optional: or call .venv/bin/python directly
python scripts/humanize_audit.py --help
python scripts/thread_splitter.py --help
python scripts/render_quote_card.py --help
python scripts/render_quote_card.py --show-fonts
```

Requirements handled by `install.sh`: **Python 3.9+** and the Python package in
`scripts/requirements.txt` (`Pillow>=10.0.0`). No network access is needed at runtime.
`install.sh` also prints which system fonts were discovered for the card renderer.

| File | Role |
|------|------|
| `scripts/humanize_audit.py` | Audit a Chinese/English draft for 12 classes of AI slop; score + line rewrites (Markdown / text / JSON) |
| `scripts/thread_splitter.py` | Build Option A (free-account thread, 280 weighted chars, link-in-reply) and/or Option B (X Premium long post) |
| `scripts/render_quote_card.py` | Render `quote` / `compare` / `terminal` cards: 1200×675 or 1080×1350, `light` / `dark` / `terminal` themes |
| `scripts/install.sh` | One-command environment bootstrap + smoke test |
| `scripts/requirements.txt` | `Pillow>=10.0.0` |
| `references/x-writing-playbook.md` | Hooks, thread structure, 12 slop rules, card specs, pre-flight checklist (Chinese) |
| `examples/slop-draft-zh.md` | Deliberately robotic Chinese+English draft (audit should FAIL) |
| `examples/clean-draft-en.md` | Clean human English draft (audit should PASS) |
| `examples/article-zh.md` / `article-en.md` | Sample articles for `thread_splitter.py` |
| `examples/card-quote.json` / `card-compare.json` / `card-terminal.json` | Complete card specs |
| `examples/cards/*.png` | Reference renders showing the expected visual quality |

---

## Stage 1 — Audit & humanize the draft

**Goal:** find AI-writing tells, replace hollow phrasing with concrete facts, and prove
the fix with a score.

```bash
# Human-readable Markdown report on stdout
python scripts/humanize_audit.py draft.md

# Save both machine + human reports
python scripts/humanize_audit.py draft.md --json out/audit.json --report out/report.md

# Inline text or stdin
python scripts/humanize_audit.py --text "总而言之，这款工具赋能了…" --lang zh
cat draft.md | python scripts/humanize_audit.py - --fail-score 35
```

### What it checks (12 categories)

| Category | Examples it flags |
|----------|-------------------|
| `filler` | 赋能 / 抓手 / 闭环 / 值得一提的是 / 综上所述 / 打造 / 助力；delve into / leverage / robust / seamless / in today's fast-paced world / it's important to note |
| `forced_list` | 首先…其次…再次…最后；其一/其二/其三；3+ equal-length numbered items；Firstly / Secondly / Finally |
| `moralizing_ending` | 总而言之 / 未来可期 / 希望对你有所帮助 / 共勉；In conclusion / Remember that / Hope this helps |
| `repetitive_opener` | the same sentence opener repeated 3–4+ times (我们… / 这… / The…) |
| `emoji_cliche` | 🚀✨🔥💡👇✅📌🎯 sprays |
| `binary_contrast` | 不是…而是… / 不仅是…更是… / not just X, but Y |
| `hedging` | 在一定程度上 / 某种程度上 / arguably / to some extent |
| `em_dash_overuse` | 3+ — / —— |
| `uniform_rhythm` | sentence-length coefficient of variation < 0.30 (robotic cadence) |
| `long_sentence` | > 42 units (CJK) / > 26 words (EN) |
| `hashtag_overuse` | 4+ hashtags |
| `exclamation` | 3+ exclamation marks |

### Outputs & scoring

- **Score 0–100** with per-category caps so one repeated word cannot dominate:
  0–14 `clean`, 15–34 `light`, 35–59 `moderate`, 60–79 `heavy`, 80–100 `severe`.
- **Exit codes:** `0` below threshold, `1` score ≥ `--fail-score` (default 35),
  `2` usage/input error. Pass `--fail-score 0` to disable the CI gate.
- **JSON** (`--json`): `score`, `grade`, `passed`, `stats` (chars, `x_weighted_chars`,
  `x_free_post_limit: 280`, `burstiness_cv`, emojis, hashtags…), `categories[]`,
  `hits[]` (line, column, rule, match, weight, suggestion, snippet), `line_rewrites[]`
  (`original`, `suggested`, `notes`), `checklist[]`.
- **Markdown report** (`--report`): score header, category table, line-by-line
  original→suggested rewrites, full hit table, checklist.

### Agent workflow after the audit

1. Read `line_rewrites` and `hits`. Rewrite manually where `notes` say the structure
   itself is the problem (forced lists, moralizing ending, uniform rhythm) — a
   find-replace is not enough.
2. Replace every hollow phrase with something concrete: who / what / number / result.
   Pull facts only from the user's draft or ask for them.
3. Add burstiness: at least one 2–4 character short sentence per ~5 sentences.
4. Delete the wrap-up sermon and end with a concrete question or next action.
5. Re-run the audit on the rewritten draft and show the before/after score.
   **Pass condition:** score < 35 (ideally 0) and no `moralizing_ending`.

---

## Stage 2 — Turn it into an X publishing plan

**Goal:** produce either a free-account thread (Option A) and/or an X Premium long post
(Option B), with every post inside the limit.

```bash
# Both options -> out/plan.md (human) + out/plan.json (machine)
python scripts/thread_splitter.py article.md --mode both -o out/plan

# Option A only, custom hook
python scripts/thread_splitter.py article.md --mode standard \
  --hook "3 个晚上，4 个原创 Skill，0 个付费 API。" -o out/plan

# Option B only, custom CTA + reply hook
python scripts/thread_splitter.py article.md --mode long \
  --cta "关注我，持续更新原创 Skill 包。" \
  --reply-hook "你最想先试哪一个？" -o out/plan

# Count X weighted characters for any text
python scripts/thread_splitter.py --count "你好，X 280 加权字符！https://example.com"
python scripts/thread_splitter.py --count @draft.md
```

### The weighted-char rule implemented by the script

- CJK (Chinese / Japanese / Korean), full-width punctuation, emoji → **2**
- Any URL (`http…`, `www…`) → **23** regardless of length
- Everything else → **1**
- Free-account post limit: **280**; X Premium long post limit: **25,000**

### Option A — standard post + reply chain (free account)

- **Main post** = first paragraph (or `--hook`), URLs stripped and moved to links,
  truncated at a sentence boundary if over 280. No external link in the body.
- **Replies** = remaining blocks, split on sentence boundaries and packed under
  `280 − 6` weighted chars (reserving room for the `1/N` prefix).
  Headings become `▍Heading`; bullets keep `•` / `1.` markers; inline URLs are removed
  (with a `(link in last reply)` placeholder where a sentence would otherwise break) and
  collected for the final reply.
- **Final reply** = CTA (optional) + one link per line + reply-hook question.
- Numbering `1/N` is on by default (`--numbering on|off`).
- `--link-strategy last-reply` (default) keeps links out of the main post;
  `main-post` appends links to the main post if they fit (and warns about reach loss);
  `inline` leaves URLs in the body (warned).
- `--max-replies` (default 10) adds a warning when the chain is longer.

`out/plan.json` → `options.standard`:

```json
{
  "strategy": "free-account · standard post + reply chain (link-in-reply)",
  "hook": {"score": 100, "weighted_chars": 69, "fits_main_post": true, "has_number": true, "tips": []},
  "main_post": {"index": 0, "role": "hook", "text": "…", "weighted_chars": 69, "limit": 280, "ok": true, "has_url": false},
  "replies": [{"index": 1, "role": "content", "text": "1/8 …", "weighted_chars": 162, "limit": 280, "ok": true}],
  "total_posts": 10,
  "all_posts_ok": true,
  "links": ["https://…"],
  "copy_paste": ["main post…", "reply 1…", "reply 2…"],
  "warnings": []
}
```

**Pass condition:** `main_post.has_url == false`, `main_post.weighted_chars <= 280`,
`all_posts_ok == true`, and every reply `ok == true`. Deliver `copy_paste` in order.

### Option B — X Premium long post

- Structured layout: title line, paragraphs wrapped to `--wrap-columns 60` display
  columns (CJK = 2), `▍` section markers, blank-line rhythm, bullets, CTA + reply hook.
- Only appends links that are not already present in the body (no duplicate URL).
- Reports `weighted_chars` (vs 25,000), `nonempty_lines`, `max_line_columns`,
  `est_read_seconds`, `reply_hook`, and three `reply_hook_candidates`.

`out/plan.json` → `options.long`:

```json
{
  "strategy": "x-premium · long post",
  "text": "…",
  "weighted_chars": 1606, "limit": 25000, "ok": true,
  "chars": 1116, "lines": 35, "max_line_columns": 60,
  "est_read_seconds": 83,
  "cta": "…", "reply_hook": "…",
  "reply_hook_candidates": ["…", "…", "…"],
  "links": ["https://…"]
}
```

**Pass condition:** `ok == true`, `max_line_columns <= wrap_columns + ~2`, and the
reply-hook is a real question.

### Planning guidance for the Agent

- Default to **Option A** unless the user has X Premium or explicitly asks for a long
  post. Show both when `--mode both` is used, and recommend A for free accounts, B for
  tutorials/checklists.
- Keep the first paragraph of the article as the hook. If it is weak (no number, no
  tension), propose 2–3 hook variants with `--hook` and pick the best; record why.
- If the chain exceeds `--max-replies`, cut repetition rather than raising the limit.
- Check the final reply: one link per line, then the question.

---

## Stage 3 — Render the image card

**Goal:** a high-contrast 1200×675 or 1080×1350 PNG that stops the scroll, with zero
clipping and correct CJK + English glyphs.

```bash
# From a JSON spec (recommended; see examples/card-*.json)
python scripts/render_quote_card.py --spec examples/card-quote.json -o out/card-quote.png

# Quick one-off flags
python scripts/render_quote_card.py --type quote --theme dark --size landscape \
  --label "核心观点" --text "免费的不一定差。能跑通、能复现、装完就能用的，才叫工具。" \
  --author "9527" --handle "@fgnb_666" --footer "github.com/liufeng233/x-creator-kit" \
  -o out/quote.png

python scripts/render_quote_card.py --type compare --theme light --size portrait \
  --title "同一段草稿，改前 vs 改后" \
  --before-label "BEFORE · AI 味 88" --after-label "AFTER · AI 味 0" \
  --before "在当今这个快节奏的时代……" --after "昨晚 11 点……" -o out/compare.png

python scripts/render_quote_card.py --type terminal --theme terminal --size landscape \
  --title "bash" --code '$ python scripts/humanize_audit.py draft.md
Slop score: 88/100 — 爆表 AI 味 · 必须重写
→ 已生成 8 条逐行改写建议' --footer "github.com/liufeng233/x-creator-kit" -o out/terminal.png

python scripts/render_quote_card.py --show-fonts     # what fonts were found
python scripts/render_quote_card.py --list-themes    # types / sizes / themes
```

### Sizes & themes

| Option | Values |
|--------|--------|
| `--size landscape` | 1200 × 675 (16:9) |
| `--size portrait` | 1080 × 1350 (4:5) |
| `--theme light` | light gradient background, dark text, blue accent |
| `--theme dark` | deep navy gradient, white text |
| `--theme terminal` | code-editor look for the `terminal` type (light/dark also supported) |

### Card types and spec fields

**`quote`** — label pill, giant quote mark, accent bar, quote text, author avatar +
handle, footer/watermark.
Fields: `text` (required), `label`, `author`, `handle`, `footer`, `watermark`,
`accent` (`#1D9BF0`), `quote_mark` (bool, default true).

**`compare`** — title, two panels side-by-side (landscape) or stacked (portrait),
red `BEFORE` panel / green `AFTER` panel, optional top-right label, footer.
Fields: `before` (required), `after` (required), `title`, `label`, `before_label`,
`after_label`, `before_color`, `after_color`, `footer`/`watermark`.

**`terminal`** — window with red/yellow/green traffic lights, title bar, monospace body.
Fields: `code` (string with `\n`) or `lines` (array of strings or
`{"text": "...", "kind": "command|output|comment|success|warning"}`), `title`,
`prompt` (default `$`), `caption`/`footer`.
Auto-coloring for plain `code`: lines starting with `$ ` / `> ` → command (green prompt),
`#` → comment, `✓`/`→`/`PASS` → success (green), `✗`/`!`/`ERROR`/`FAIL` → warning (red).

Common fields: `type`, `theme`, `size`, `accent`, `font`, `font_bold`, `cjk_font`,
`mono_font`, `output`. CLI flags override spec values.
A minimal example spec:

```json
{
  "type": "quote",
  "theme": "dark",
  "size": "landscape",
  "label": "核心观点",
  "text": "免费的不一定差。能跑通、能复现、装完就能用的，才叫工具。",
  "author": "9527",
  "handle": "@fgnb_666",
  "footer": "github.com/liufeng233/x-creator-kit",
  "output": "out/card-quote.png"
}
```

### How fonts work (and how to fix them)

`render_quote_card.py` discovers fonts in `$X_CREATOR_KIT_FONT_DIRS`, `~/.fonts`,
`~/.local/share/fonts`, `/usr/share/fonts`, `/usr/local/share/fonts`,
`/System/Library/Fonts`, `/Library/Fonts`, `~/Library/Fonts`, `C:/Windows/Fonts`.
It resolves roles in this priority order:

- **latin**: Inter → SF Pro → Helvetica Neue → Arial → DejaVu Sans → Liberation Sans → Noto Sans
- **cjk**: PingFang → Hiragino Sans GB → Noto Sans CJK SC → Source Han Sans → Microsoft YaHei → Noto Sans CJK → WenQuanYi Zen Hei → SimHei
- **mono**: JetBrains Mono → SF Mono → Menlo → Cascadia → Consolas → DejaVu Sans Mono → Liberation Mono
- **emoji**: Noto Color Emoji → Apple Color Emoji → Segoe UI Emoji

Text is split into script runs per character, so mixed Chinese + English + emoji on the
same line each use the right font. When no bold CJK face exists, bold is synthesized
with a subtle stroke. Override any role with `--font`, `--font-bold`, `--cjk-font`,
`--mono-font`.

### Output & verification

The script prints a JSON summary:

```json
{"ok": true, "output": "out/card-quote.png", "type": "quote", "theme": "dark",
 "size": "landscape", "width": 1200, "height": 675, "font_size": 72,
 "text_lines": 2, "fit": true, "warnings": [],
 "fonts": {"latin": "…", "cjk": "…", "mono": "…", "emoji": "…"}}
```

**Pass condition:** `"fit": true` and `"warnings": []`. Then open the PNG (read the
image file) and check visually:

- no text touches the card edge; accent bar hugs the text block;
- Chinese glyphs are real characters (no □ tofu), Latin/CJK baselines align;
- emoji render in color (or are removed if no emoji font exists);
- compare panels have equal heights and labels fit inside their pills;
- terminal lines are monospace, wrapped, colored by kind, and not cut off.

Record the final image path and the summary JSON for the user.

---

## Stage 4 — Assemble the final post package

Deliver to the user, in this order:

1. **Draft verdict** — before/after slop score and the 3 biggest fixes.
2. **Publishing plan** — `out/plan.md` (+ `out/plan.json`), with copy-paste blocks:
   for Option A list main post then replies in order; for Option B one long-post block.
3. **Attachment card** — path to the PNG (+ specs to tweak it).
4. **Pre-flight checklist** — every box below must be true or explicitly waived:

| Check | How it is verified |
|-------|--------------------|
| Slop score < 35 | `humanize_audit.py` exit code 0 |
| Main post ≤ 280 weighted chars | `options.standard.main_post.weighted_chars <= 280` |
| No URL in main post | `main_post.has_url == false` (when link-in-reply) |
| All replies ≤ 280 | `all_posts_ok == true` |
| Long post ≤ 25,000 | `options.long.ok == true` |
| Card fits & verified | `"fit": true` + visual inspection |
| Facts are the user's own | no invented numbers/quotes/handles |

5. **Publishing is the user's step** unless they gave you an X posting tool; hand over
   copy-paste text and file paths.

---

## Full reference workflow (free account, Chinese)

```bash
# 0. environment
bash scripts/install.sh && source .venv/bin/activate

# 1. audit the draft
python scripts/humanize_audit.py draft.md --report out/report.md --json out/audit.json
#    -> score 88 FAIL; rewrite per line_rewrites, then re-run until score < 35

# 2. split into thread + long post
python scripts/thread_splitter.py final.md --mode both -o out/plan

# 3. make a card
python scripts/render_quote_card.py --spec examples/card-quote.json -o out/card-quote.png
python scripts/render_quote_card.py --type compare --theme light \
  --title "改前 vs 改后" --before "$(sed -n 3p draft.md)" --after "$(sed -n 1p final.md)" \
  -o out/card-compare.png

# 4. deliver out/plan.md, the PNG, and the checklist
```

Full English workflow: same commands with `examples/article-en.md` and
`examples/clean-draft-en.md`.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `Pillow is not installed` | ran with system python instead of venv | `bash scripts/install.sh` then `source .venv/bin/activate` |
| `--show-fonts` shows `(none)` for cjk | no CJK font on the machine | install Noto Sans CJK / WenQuanYi, or point `X_CREATOR_KIT_FONT_DIRS` at a folder with `.ttf`/`.otf`; or pass `--cjk-font /path/font.ttf` |
| Chinese shows as □ boxes | a Latin-only font was forced via `--cjk-font` | use a real CJK font; verify with `--show-fonts` |
| Emoji not colored / missing | no color emoji font (Noto Color Emoji / Apple Color Emoji) | install one or remove emoji from the card text |
| Card says `"fit": false` | text too long even at min font size | shorten the text (≤ 60 CJK chars for quote), or use `--size portrait`, or let the script shrink further by editing the spec text |
| Main post is over 280 | custom `--hook` too long | script auto-truncates at a sentence boundary and moves the rest to replies; check `warnings` |
| Links still in main post | used `--link-strategy main-post` or `inline` | use the default `--link-strategy last-reply` |
| Chain is 14 replies | article too long for a thread | trim repetition or switch to `--mode long` (Premium) |
| `thread_splitter.py --count` differs from X | X rounds URLs / emoji slightly differently on some clients | weighted model here matches X's documented rule (CJK 2, URL 23); keep 5–10 chars of safety margin |
| Audit flags a legitimate phrase | e.g. the user really wants “总之” | edit the text or ignore that single low-weight hit; the score cap prevents false alarms |

---

## Output formats at a glance

| Script | `--format` / files | Exit codes |
|--------|--------------------|------------|
| `humanize_audit.py` | stdout `markdown` (default) / `text` / `json`; `--json PATH`; `--report PATH` | 0 pass · 1 score ≥ `--fail-score` · 2 error |
| `thread_splitter.py` | stdout `markdown` / `json` / `text`; `-o PREFIX` → `PREFIX.json` + `PREFIX.md`; `--json PATH`; `--report PATH`; `--count TEXT` | 0 ok · 2 error |
| `render_quote_card.py` | image `.png` / `.jpg`; stdout JSON summary; `--json PATH`; `--spec JSON`; `--show-fonts`; `--list-themes` | 0 ok · 2 error |

License: MIT. See `LICENSE`. More writing guidance (in Chinese): `references/x-writing-playbook.md`.

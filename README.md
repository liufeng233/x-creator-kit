# x-creator-kit — X 创作者三件套

写了一条 X 帖子，发出去没人看？草稿一读就是 AI 味？长文拆成线程不是超字数、就是链接把主帖限流？
想配张图，还得打开设计软件调半天？

这个 Skill 把「写 X 帖子」拆成一条能自动跑的流水线：

**AI 味体检改写 → 拆成标准帖线程 / Premium 长文 → 渲染配图卡片 → 发布前逐项过检**

零付费 API Key、零网络依赖，装完就能用；两个脚本纯 Python 标准库，卡片渲染只依赖 Pillow。

---

## 它解决什么

- 草稿一眼 AI 味：`赋能 / 抓手 / 闭环 / 值得一提的是 / 总而言之`、`delve into / leverage / in today's fast-paced world`
- 不知道 X 的 **280 加权字符**怎么算（中文算 2、链接算 23），手数老是超
- 外链放在主帖里被限流，又不知道回复链该怎么拆
- 蓝 V / Premium 长文排版挤成一团，手机上根本读不下去
- 做张金句卡 / 改前改后对比卡 / 终端结果卡，要开设计软件
- 做完不确定能不能发，缺一份可执行的发布前检查清单
- 中英混排的卡片图经常出现方块字（□）或文字被裁切

## 效果预览

全部由 `scripts/render_quote_card.py` 实测生成（源码见 `examples/card-*.json`）：

| 引用卡 · dark · 1200×675 | 引用卡 · light · 1080×1350 |
|---|---|
| ![quote dark](examples/cards/quote-dark.png) | ![quote light portrait](examples/cards/quote-light-portrait.png) |

| 改前 vs 改后 · light · 1200×675 | 改前 vs 改后 · dark · 1080×1350 |
|---|---|
| ![compare light](examples/cards/compare-light.png) | ![compare dark portrait](examples/cards/compare-dark-portrait.png) |

| 终端卡 · terminal · 1200×675 | 终端卡 · light · 1080×1350 |
|---|---|
| ![terminal dark](examples/cards/terminal-dark.png) | ![terminal light portrait](examples/cards/terminal-light-portrait.png) |

## 安装

把下面这句发给你的 Agent（Claude Code / Codex / Antigravity 等支持 Skill 的工具）：

```text
帮我安装这个 Skill：https://github.com/liufeng233/x-creator-kit
装到你的 skills 目录，装完告诉我它会在什么情况下被触发，并跑一遍 scripts/install.sh。
```

或手动克隆到 skills 目录（文件夹名必须与 Skill 名一致），然后重启工具让它重新扫描：

```bash
git clone https://github.com/liufeng233/x-creator-kit \
  ~/.agents/skills/x-creator-kit
cd ~/.agents/skills/x-creator-kit
bash scripts/install.sh
```

`install.sh` 会检查：

1. `python3`（≥ 3.9）
2. 在仓库内创建 `.venv` 并安装 `scripts/requirements.txt`：仅 `Pillow>=10.0.0`
3. 验证 `PIL` 导入并打印版本
4. 冒烟测试三个脚本的 `--help`，并打印 `render_quote_card.py --show-fonts` 找到的系统中英文字体

装完后用 venv 里的 Python 运行脚本即可：

```bash
source .venv/bin/activate          # 或者直接写 .venv/bin/python
python scripts/humanize_audit.py --help
python scripts/thread_splitter.py --help
python scripts/render_quote_card.py --help
```

> 说明：`install.sh --system-pip` 用 `pip --user` 安装；`--skip-python-deps` 跳过依赖安装。
> `humanize_audit.py` 与 `thread_splitter.py` 是纯标准库，甚至不装 Pillow 也能跑。

---

## 三个脚本，复制即用

### 1) `humanize_audit.py` — AI 味体检 + 逐行改写

按 12 类规则扫描中文 / 英文草稿，输出 0–100 的 Slop score、分类扣分、逐行「原文 → 建议改写」和修改清单。

```bash
# 终端报告
python scripts/humanize_audit.py examples/slop-draft-zh.md

# 同时导出 JSON + Markdown 报告
python scripts/humanize_audit.py draft.md --json out/audit.json --report out/report.md

# 直接传文本 / 管道
python scripts/humanize_audit.py --text "总而言之，这款工具赋能了所有创作者。" --lang zh
cat draft.md | python scripts/humanize_audit.py - --fail-score 35

# 干净的草稿（0 分，退出码 0）
python scripts/humanize_audit.py examples/clean-draft-en.md
```

12 类规则：

| # | 类别 | 抓什么 |
|---|------|--------|
| 1 | `filler` 空话填充 | 赋能、抓手、闭环、值得一提的是、打造、助力；delve into、leverage、robust、seamless、in today's fast-paced world… |
| 2 | `forced_list` 机械列表 | 首先…其次…再次…最后、其一/其二/其三、3 条以上等长编号列表、Firstly/Secondly/Finally |
| 3 | `moralizing_ending` 说教结尾 | 总而言之、未来可期、希望对你有所帮助、共勉；In conclusion、Remember that、Hope this helps |
| 4 | `repetitive_opener` 句首重复 | 连续 3–4 句同一种开头（我们… / 这… / The…） |
| 5 | `emoji_cliche` 套路 emoji | 🚀✨🔥💡👇✅📌🎯 喷洒 |
| 6 | `binary_contrast` AI 对仗 | 不是…而是…、不仅是…更是…、not just X, but Y |
| 7 | `hedging` 模糊限定 | 在一定程度上、某种程度上、arguably、to some extent |
| 8 | `em_dash_overuse` 破折号滥用 | 3 处以上 —— / — |
| 9 | `uniform_rhythm` 句长均匀 | 句长变异系数 < 0.30，像念稿 |
| 10 | `long_sentence` 句子过长 | 中文 > 42 字 / 英文 > 26 词 |
| 11 | `hashtag_overuse` 标签堆砌 | 4 个以上 #tag |
| 12 | `exclamation` 感叹号泛滥 | 3 个以上 ！/ ! |

评分分档：`0–14 clean` · `15–34 light` · `35–59 moderate` · `60–79 heavy` · `80–100 severe`。
`--fail-score 35`（默认）时分数 ≥ 阈值退出码为 1，可直接当 CI 门禁；`--fail-score 0` 关闭。

**实测**：`examples/slop-draft-zh.md` → **88 / 100（severe）**，命中 32 处、8 行给出逐行改写；
`examples/clean-draft-en.md` → **0 / 100（clean）**。

输出文件：

- `out/audit.json`：`score / grade / passed / stats / categories[] / hits[] / line_rewrites[] / checklist[]`
- `out/report.md`：人读报告（分类表、逐行改写、命中明细、修改清单）

---

### 2) `thread_splitter.py` — 长文拆成 X 发布方案

一条命令同时给出两种方案：

- **Option A · 免费号标准帖 + 链接放回复（Link-in-Reply）**
  - 1 条钩子主帖（按 X 加权规则精确计算：**中文/全角/emoji = 2，任意 URL = 23，其余 = 1**，上限 **280**）
  - 外链自动从主帖和正文里挪走，清理悬空的「项目地址：」，统一放进最后一条回复
  - 正文自动按句子边界 + 段落切成编号回复链（`1/N`、`2/N`…），每条都 ≤ 280
  - 最后一条回复 = CTA + 链接（一行一个）+ 互动提问
- **Option B · X Premium 长文（Long Post）**
  - 标题 + `▍小节` + 按显示宽度换行（默认 60 列 ≈ 30 个汉字）+ 空行节奏 + 列表
  - 自动统计加权字符（上限 25,000）、行数、预计阅读秒数
  - 结尾附 CTA + 回复钩子（并给 3 条候选）

```bash
# 两种方案一起出：out/plan.md（人读）+ out/plan.json（Agent 读）
python scripts/thread_splitter.py examples/article-zh.md --mode both -o out/plan

# 只要 Option A，自定义钩子
python scripts/thread_splitter.py article.md --mode standard \
  --hook "3 个晚上，4 个原创 Skill，0 个付费 API。" -o out/plan

# 只要 Option B（长文），自定义 CTA 和结尾提问
python scripts/thread_splitter.py article.md --mode long \
  --cta "关注我，持续更新开源 Skill 包。" \
  --reply-hook "你最想先试哪一个？" -o out/plan

# 直接在终端看（markdown / text / json）
python scripts/thread_splitter.py examples/article-en.md --mode standard --format text

# 只算一段文字的 X 加权字符
python scripts/thread_splitter.py --count "你好，X 280 加权字符！https://github.com/liufeng233/x-creator-kit"
# -> {"weighted_chars": 50, "free_limit": 280, "fits_single_post": true, ...}
```

常用参数：

| 参数 | 默认 | 说明 |
|------|------|------|
| `--mode standard\|long\|both` | `both` | 生成哪些方案 |
| `--hook TEXT` | 首段 | 自定义主帖钩子 |
| `--cta TEXT` | 空 | 结尾 CTA |
| `--reply-hook TEXT` | 自动生成 | 结尾互动提问；传 `''` 可关闭 |
| `--link URL` | 空 | 追加链接（可重复） |
| `--link-strategy last-reply\|main-post\|inline` | `last-reply` | 外链放哪；默认放最后一条回复，主帖不带链 |
| `--numbering on\|off` | `on` | 回复编号 `1/N` |
| `--max-replies N` | `10` | 超过则提醒改用长文或删减 |
| `--wrap-columns N` | `60` | 长文换行宽度（显示列，中文=2） |
| `--title TEXT` | 首个标题 | 覆盖标题 |
| `-o PREFIX` | — | 输出 `PREFIX.md` + `PREFIX.json` |
| `--format markdown\|json\|text` | `markdown` | 终端输出格式 |

**实测**（`examples/article-zh.md`，1045 字符）：

- Option A：主帖 **69 / 280** 加权字符、无外链、8 条正文回复 + 1 条链接回复，全部 ✅
- Option B：**1606 / 25000** 加权字符、35 行、最长行 60 列、约 83 秒读完

`plan.json` 关键字段：

```json
{
  "options": {
    "standard": {
      "hook": {"score": 100, "tips": []},
      "main_post": {"text": "…", "weighted_chars": 69, "limit": 280, "ok": true, "has_url": false},
      "replies": [{"index": 1, "role": "content", "text": "1/8 …", "weighted_chars": 162, "ok": true}],
      "all_posts_ok": true,
      "copy_paste": ["主帖", "回复 1", "回复 2", "…"]
    },
    "long": {
      "text": "…", "weighted_chars": 1606, "limit": 25000, "ok": true,
      "est_read_seconds": 83, "reply_hook_candidates": ["…", "…", "…"]
    }
  },
  "warnings": []
}
```

---

### 3) `render_quote_card.py` — 用 Pillow 渲染 X 配图卡片

- 两种尺寸：**1200×675**（`landscape`）/ **1080×1350**（`portrait`）
- 三种版式：**`quote`** 金句引用卡、**`compare`** 改前 vs 改后对比卡、**`terminal`** 终端命令/代码卡
- 三种主题：`light` / `dark` / `terminal`
- 中英混排**逐字字体回退**：中文 CJK 字体、英文 Latin 字体、代码 Mono 字体、emoji 彩色字体
- 按显示宽度换行（中文=2 列）+ **自动缩字号**直到放进安全区，保证不裁切、不重叠
- 自动按底色亮度选黑/白前景色；作者头像、标签 pill、强调色侧条、底部水印/仓库地址

```bash
# 用 JSON 规格文件（推荐，examples/ 里有三种版式模板）
python scripts/render_quote_card.py --spec examples/card-quote.json -o out/quote.png
python scripts/render_quote_card.py --spec examples/card-compare.json -o out/compare.png
python scripts/render_quote_card.py --spec examples/card-terminal.json -o out/terminal.png

# 或者全部用命令行参数
python scripts/render_quote_card.py --type quote --theme dark --size portrait \
  --label "核心观点" --text "免费的不一定差。能跑通、能复现、装完就能用的，才叫工具。" \
  --author "9527" --handle "@fgnb_666" --footer "github.com/liufeng233/x-creator-kit" \
  -o out/quote.png

python scripts/render_quote_card.py --type compare --theme light --size landscape \
  --title "同一段草稿，改前 vs 改后" --label "humanize_audit.py" \
  --before-label "BEFORE · AI 味 88" --after-label "AFTER · AI 味 0" \
  --before "在当今这个快节奏的时代……" --after "昨晚 11 点……" \
  -o out/compare.png

python scripts/render_quote_card.py --type terminal --theme terminal --size landscape \
  --title "bash" --code '$ python scripts/humanize_audit.py draft.md
Slop score: 88/100 — 爆表 AI 味 · 必须重写
→ 已生成 8 条逐行改写建议' --footer "github.com/liufeng233/x-creator-kit" -o out/terminal.png

# 查看本机字体解析结果 / 可用主题
python scripts/render_quote_card.py --show-fonts
python scripts/render_quote_card.py --list-themes
```

`card-quote.json` 示例（全部字段见 `SKILL.md`）：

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

terminal 卡片的自动着色：`$ ` / `> ` 开头 → 命令（绿色提示符），`#` → 注释灰，`✓` / `→` / `PASS` → 成功绿，
`✗` / `!` / `ERROR` / `FAIL` → 警告红。也可以在 `lines` 数组里显式写
`{"text": "...", "kind": "command|output|comment|success|warning"}`。

运行成功会打印一段 JSON 摘要：

```json
{"ok": true, "output": "out/quote.png", "type": "quote", "theme": "dark",
 "size": "landscape", "width": 1200, "height": 675, "font_size": 72,
 "text_lines": 2, "fit": true, "warnings": [],
 "fonts": {"latin": "…", "cjk": "…", "mono": "…", "emoji": "…"}}
```

`"fit": true` 表示文字已完整放进安全区；`--json PATH` 可把摘要另存为文件。

#### 字体说明

脚本会自动扫描 Linux / macOS / Windows 的常见字体目录，并按优先级给每个角色挑字体：

- Latin：Inter → SF Pro → Helvetica Neue → Arial → DejaVu Sans → Liberation Sans → Noto Sans
- CJK：PingFang → Hiragino Sans GB → Noto Sans CJK SC → Source Han Sans → Microsoft YaHei → Noto Sans CJK → WenQuanYi Zen Hei → SimHei
- Mono：JetBrains Mono → SF Mono → Menlo → Cascadia → Consolas → DejaVu Sans Mono → Liberation Mono
- Emoji：Noto Color Emoji → Apple Color Emoji → Segoe UI Emoji

没有粗体 CJK 字重时用细描边模拟加粗。想用自己的字体：

```bash
python scripts/render_quote_card.py --spec examples/card-quote.json \
  --cjk-font /path/to/NotoSansSC-Bold.otf --mono-font /path/to/JetBrainsMono-Regular.ttf \
  -o out/quote.png
# 或者把字体目录放进环境变量
X_CREATOR_KIT_FONT_DIRS=/path/to/fonts python scripts/render_quote_card.py --show-fonts
```

---

## 完整工作流（Agent 照做即可）

```bash
bash scripts/install.sh && source .venv/bin/activate

# 1) 体检草稿：88 分不过 → 按逐行改写修到 < 35
python scripts/humanize_audit.py examples/slop-draft-zh.md --report out/report.md --json out/audit.json

# 2) 拆成 X 发布方案
python scripts/thread_splitter.py examples/article-zh.md --mode both -o out/plan

# 3) 渲染配图卡片
python scripts/render_quote_card.py --spec examples/card-compare.json -o out/compare.png

# 4) 交付 out/plan.md + out/compare.png + 发布前检查清单
```

更详细的写作打法（钩子公式、线程结构、12 类 AI 味对照表、卡片规范）见
[`references/x-writing-playbook.md`](references/x-writing-playbook.md)。

## 仓库结构

```text
x-creator-kit/
├── SKILL.md                          # Agent 指令（英文，含完整流程与过检条件）
├── README.md                         # 本文件
├── LICENSE                           # MIT
├── references/
│   └── x-writing-playbook.md         # X 写作手册（中文）
├── scripts/
│   ├── install.sh                    # 一键环境初始化 + 冒烟测试
│   ├── requirements.txt              # 仅 Pillow
│   ├── humanize_audit.py             # AI 味体检 + 逐行改写
│   ├── thread_splitter.py            # 标准帖线程 / Premium 长文
│   └── render_quote_card.py          # 引用 / 对比 / 终端 卡片渲染
└── examples/
    ├── slop-draft-zh.md              # 故意写得很 AI 的中文草稿（体检 88 分）
    ├── clean-draft-en.md             # 干净的人类英文草稿（体检 0 分）
    ├── article-zh.md / article-en.md # 长文拆分示例
    ├── card-quote.json / card-compare.json / card-terminal.json
    └── cards/*.png                   # 6 张预览图
```

## 已实测

- `scripts/install.sh` 在全新 `.venv` 中创建环境、安装 Pillow 13.0.0、三脚本 `--help` 与字体探测全部通过
- `humanize_audit.py`：中文 AI 味草稿 **88/100（退出码 1）**、英文 AI 味草稿 **82/100（退出码 1）**、干净英文草稿 **0/100（退出码 0）**；JSON / Markdown / stdin / `--text` 均正常
- `thread_splitter.py`：中英文长文 `standard` 与 `long` 双模式、`--count`、stdin、自定义 hook/CTA/link、`--max-replies` 提醒均正常
- `render_quote_card.py`：`quote` / `compare` / `terminal` × `light` / `dark` / `terminal` × `landscape` / `portrait` 共 6 张样图全部 `"fit": true`，人工目检无文字裁切、无重叠、中英混排与彩色 emoji 正常

## License

MIT © 2026 liufeng233 — 见 [LICENSE](LICENSE)。

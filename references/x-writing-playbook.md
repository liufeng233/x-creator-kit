# X 创作手册 · X Writing Playbook

写给用 `x-creator-kit` 的创作者：不发水帖、不碰限流、用最少的字换最多的停留。
本手册里的每条规则，都能在本仓库的脚本里找到对应实现：

| 规则 | 对应脚本 / 参数 |
|------|-----------------|
| 280 加权字符精确计算 | `thread_splitter.py`（Option A）、`thread_splitter.py --count` |
| 外链不进主帖（link-in-reply） | `thread_splitter.py --link-strategy last-reply`（默认） |
| X Premium 长文排版 | `thread_splitter.py --mode long` |
| 去 AI 味 12 类体检 + 逐行改写 | `humanize_audit.py` |
| 引用 / 对比 / 终端 卡片图 | `render_quote_card.py` |

---

## 1. X 的计数规则（先算清楚再写）

X 的 280 上限不是“280 个字符”，而是**加权字符（weighted characters）**：

| 内容 | 权重 |
|------|------|
| 中文 / 日文 / 韩文 / 全角标点 | **2** / 字 |
| Emoji | **2** / 个 |
| 任意 URL（`http…` / `www…`） | **23**（不论实际多长，统一按 t.co 算） |
| 英文、数字、半角符号、空格、换行 | **1** / 字 |

记两个常用换算：

- 纯中文免费单帖 ≈ **140 个汉字**（含标点，标点也按 2 算）。
- 一条链接 = **23**，相当于 11 个汉字；主帖放外链不仅占字数，还会被平台降低推荐量。

**快捷计算**：

```bash
python scripts/thread_splitter.py --count "直接把要发的文字放这里"
# 或者从文件读：
python scripts/thread_splitter.py --count @draft.md
```

> 其他账号类型：免费号单帖 280；蓝 V / Premium 可发长文（Long Post），上限 25,000 加权字符。
> 本手册的 Option A 面向免费号，Option B 面向 Premium 长文。

---

## 2. 钩子（Hook）写作公式

主帖只有 1–2 行的展示空间，**前 3 行决定读者点不点“显示更多”**。

### 6 个可复制的钩子公式

1. **具体时间 + 结果**：`昨晚 11 点，我把第 4 个 Skill 推上了 GitHub。零 API Key，装上就能跑。`
2. **数字反差**：`4 个脚本，12 个文件，0 个付费 API。`
3. **反常识**：`免费的不一定差。能跑通、能复现、装完就能用的，才叫工具。`
4. **痛点直击**：`大多数“AI 效率帖”，点进去都是付费 API 和半成品。`
5. **过程 + 悬念**：`我花了 3 个晚上踩完这 5 个坑，第 3 个最坑。`
6. **提问 / 挑战**：`你写的 Skill，别人装完真的能直接用吗？`

### 钩子自检（`thread_splitter.py` 会自动打分）

- [ ] 有具体数字（3 个晚上 / 12 个文件 / 0 成本）
- [ ] 有结果或反差，不是“今天来聊聊…”
- [ ] 没有外链（链接挪到最后一条回复）
- [ ] 没有宏大开场（`在当今这个快节奏的时代…`、`随着 AI 的发展…`、`In today's fast-paced world…`）
- [ ] 主帖加权 ≤ 280，真实输入后一般控制在 2 行以内
- [ ] 读一遍：像不像你平时说话？

---

## 3. Option A · 免费号标准帖 + 回复链（Link-in-Reply）

### 为什么要把链接放进回复

- 带外链的主帖在推荐流里会被压低触达；
- 把外链放在**最后一条回复**，既保留主页点击路径，又不拖累主帖分发；
- 回复链每多一条，就多一次被单独推荐、被点赞、被收藏的机会。

### 帖子结构模板（中文示例，约 6–10 条）

```text
[主帖 · Hook]   昨晚 11 点，我把第 4 个 Skill 推上了 GitHub。零 API Key，装上就能跑。
   ↓
[回复 1]        1/N 起因/冲突：为什么做这件事，别人是怎么做的，哪里不对。
   ↓
[回复 2–4]      2/N … 干货：每段只讲一个点；小节用 ▍标题 起头；列表用 1. 2. 3.
   ↓
[回复 5–7]      5/N … 证据：脚本名、实测数据、踩坑与修复，具体到可复现。
   ↓
[回复 8]        8/N 下一步 / 结论：一句就够，不升华、不喊口号。
   ↓
[最后一条]      链接（一行一个）+ CTA + 互动提问
```

### 规则

1. **主帖不放 URL**（`--link-strategy last-reply` 默认已处理；正文里的 URL 会被自动挪走并清理悬空文字如“项目地址：”）。
2. **编号回复**用 `1/N` 开头（`--numbering on` 默认开启），读者知道还剩几条。
3. **一条回复只讲一个意思**，说完就断，别靠下一条“续命”。
4. **每条回复单独可读**：会被单独截图、单独转发。
5. **回复链长度**：6–10 条最佳；超过 `--max-replies`（默认 10）会提示改用长文或删减。
6. **发完自己抢一楼**：补一句图、链接或补充，别让回复区空着。

### 命令

```bash
python scripts/thread_splitter.py article.md --mode standard -o out/plan
# 自定义钩子 + 追加 CTA：
python scripts/thread_splitter.py article.md --mode standard \
  --hook "3 个晚上，4 个原创 Skill，0 个付费 API。" \
  --cta "关注我，下个包做视频二创流水线。" -o out/plan
```

---

## 4. Option B · X Premium 长文（Long Post）

Premium 长文适合**教程、清单、复盘**这类一次讲透的内容，但仍要按“刷手机的人”来排版。

### 排版规范（`--mode long` 自动完成）

- 每行宽度：`--wrap-columns 60`（CJK 算 2 列 ≈ 30 个汉字），手机上不挤；
- 小节标题用 `▍标题`，前后留空行；
- 段落之间空一行；列表一项一行，不塞满；
- 开头第一段就是钩子，不要目录、不要“本文将介绍…”；
- 结尾：`CTA` + 一条互动提问（`--reply-hook`，默认自动生成，也可自定义）；
- 上限 25,000 加权字符，脚本会统计 `weighted_chars` 与预计阅读秒数。

### 命令

```bash
python scripts/thread_splitter.py article.md --mode long \
  --cta "关注 @fgnb_666，持续更新原创 Skill 包。" -o out/plan
# 两种方案一起出：
python scripts/thread_splitter.py article.md --mode both -o out/plan
```

输出 `out/plan.md`（人读）与 `out/plan.json`（Agent 读）。`plan.md` 里的每个 ```text 代码块都能直接复制粘贴。

---

## 5. 去 AI 味 12 类规则（`humanize_audit.py` 检查项）

| # | 类别 | 典型命中 | 为什么像 AI | 怎么改 |
|---|------|----------|-------------|--------|
| 1 | 空话 / 套话填充 `filler` | 赋能、抓手、闭环、值得一提的是、总而言之、delve into、leverage、in today's fast-paced world、it's important to note | 模板化高频词，没有信息量 | 换成具体动作、数字、名字 |
| 2 | 机械列表 `forced_list` | 首先…其次…再次…最后；1. 2. 3. 等长列表；Firstly/Secondly/Finally | 作文模板 | 删连接词，改自然段落或只留 1–2 条 |
| 3 | 说教式结尾 `moralizing_ending` | 总而言之、未来可期、希望对你有所帮助、共勉；In conclusion、Remember that、Hope this helps | 升华/说教 | 删掉，换成一句具体提问 |
| 4 | 句首重复 `repetitive_opener` | 连续 4 句“我们…/这…/The…” | 句式雷同 | 穿插动词开头、数字开头、对话开头 |
| 5 | 套路 emoji `emoji_cliche` | 🚀✨🔥💡👇✅📌🎯 | 营销号/AI 模板 | 全篇最多留 1 个，最好 0 个 |
| 6 | AI 对仗 `binary_contrast` | 不是…而是…；不仅是…更是…；not just X, but Y | LLM 最爱的句式 | 拆成两句直说 |
| 7 | 模糊限定 `hedging` | 在一定程度上、某种程度上、arguably、to some extent | 不敢下判断 | 删掉，直接给结论 |
| 8 | 破折号滥用 `em_dash_overuse` | 3 处以上 —— / — | 英文 AI 文最明显指纹 | 全篇 ≤ 1 个，改逗号/句号 |
| 9 | 句长均匀 `uniform_rhythm` | 每句都差不多长（变异系数 < 0.30） | 没有呼吸感 | 插 2–4 字短句：“真的。”“就这。” |
| 10 | 句子过长 `long_sentence` | 中文 > 42 字 / 英文 > 26 词 | 手机读不下去 | 一句只放一个意思 |
| 11 | 标签堆砌 `hashtag_overuse` | ≥ 4 个 #tag | 营销号 | 正文最多 1–2 个 |
| 12 | 感叹号泛滥 `exclamation` | 3 个以上 ！/ ! | 用力过猛 | 最多 1 个，情绪交给事实 |

### 评分与阈值

- 0–14：干净（clean）· 15–34：轻微（light）· 35–59：中等（moderate）· 60–79：重度（heavy）· 80–100：爆表（severe）
- `--fail-score 35`（默认）：分数 ≥ 阈值时退出码为 1，方便当 CI 门禁；`--fail-score 0` 关闭门禁。
- 按类别封顶扣分（如 `filler` 最多扣 26），避免一个词重复十次把分数刷爆。

### 改前 vs 改后

```text
❌ 在当今这个快节奏的时代，AI 工具已经成为了每个创作者的必备神器！值得一提的是，
   这款开源工具赋能了无数独立开发者，真正实现了内容生产到流量变现的完整闭环。
✅ 昨晚 11 点，我把第 4 个 Skill 推上了 GitHub。零 API Key，装上就能跑。
```

```text
❌ In conclusion, at the end of the day, it goes without saying that this robust
   toolkit leverages cutting-edge technology to unlock your potential.
✅ Four scripts, 12 files, zero API keys. Writing the install script took longer
   than the scripts themselves.
```

### 命令

```bash
python scripts/humanize_audit.py draft.md                          # 终端看报告
python scripts/humanize_audit.py draft.md --json out/audit.json --report out/report.md
python scripts/humanize_audit.py --text "总而言之，这款工具赋能了…" --lang zh
cat draft.md | python scripts/humanize_audit.py - --fail-score 35
```

---

## 6. 配图卡片规范（`render_quote_card.py`）

### 尺寸

| 名称 | 像素 | 比例 | 适合 |
|------|------|------|------|
| `landscape` | 1200 × 675 | 16:9 | 引用卡、对比卡、终端卡；在信息流里显示为横向大图 |
| `portrait` | 1080 × 1350 | 4:5 | 竖屏占位更大，适合金句卡、长对比 |

### 三种版式 × 三种主题

- `quote`：标签 pill + 大号金句 + 作者/头像 + 页脚；
- `compare`：左右（竖屏为上下）双面板，`BEFORE` / `AFTER` 双色描边，适合“改前 vs 改后”“旧方法 vs 新方法”；
- `terminal`：带红黄绿窗口点的终端卡片，命令 + 输出 + 注释着色，适合展示 CLI 结果 / 代码片段；
- 主题：`dark`、`light`、`terminal`（暗色终端；`light` 主题的 terminal 会变成白底代码卡）。

### 排版规则（脚本自动执行）

1. **中英混排逐字回退**：中文用 CJK 字体、英文用 Latin 字体、等宽场景用 Mono 字体、emoji 用彩色 emoji 字体；
2. **按显示宽度换行**：CJK 记 2 列、英文记 1 列；
3. **自动缩字号**：从最大字号往下试，直到整段文字放进安全区，保证不裁切、不重叠；
4. **对比度**：深色底配浅字，浅色底配深字，标签文字根据底色亮度自动选黑/白；
5. **一条帖最多 1 张图**：图是让人停下来的理由，不是第二篇文章。卡片文字建议 ≤ 60 个汉字。

### 命令

```bash
python scripts/render_quote_card.py --spec examples/card-quote.json -o out/quote.png
python scripts/render_quote_card.py --type compare --theme light --size portrait \
  --title "同一段草稿，改前 vs 改后" \
  --before "在当今这个快节奏的时代…" --after "昨晚 11 点…" \
  --before-label "BEFORE · AI 味 88" --after-label "AFTER · AI 味 0" \
  -o out/compare.png
python scripts/render_quote_card.py --type terminal --theme terminal \
  --code '$ python scripts/humanize_audit.py draft.md' --title "bash" -o out/terminal.png
python scripts/render_quote_card.py --show-fonts     # 查看找到的字体与角色映射
```

---

## 7. 发布前检查清单

- [ ] `humanize_audit.py draft.md` 分数 < 35（越接近 0 越好）
- [ ] 主帖没有外链，加权字符 ≤ 280
- [ ] 钩子有数字/结果/反差，2 行以内
- [ ] 回复链每一条都单独可读，编号连续
- [ ] 最后一条回复有链接 + CTA + 互动提问
- [ ] 配图 1200×675 或 1080×1350，文字没被裁切（`"fit": true`）
- [ ] 发布后 5 分钟内回复前几条评论，自己抢一楼补图/链接
- [ ] 蓝 V / Premium 账号可再考虑长文版本（Option B）

---

## 8. 一页速查

```bash
# 1) 体检
python scripts/humanize_audit.py draft.md --report out/report.md --json out/audit.json
# 2) 拆帖
python scripts/thread_splitter.py draft.md --mode both -o out/plan
# 3) 数加权字符
python scripts/thread_splitter.py --count @draft.md
# 4) 出卡片
python scripts/render_quote_card.py --spec examples/card-quote.json -o out/quote.png
```

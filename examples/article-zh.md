# 我花了 3 个晚上，把 GitHub 免费项目封装成了 4 个原创 Skill 包

昨晚 11 点，我把第 4 个 Skill 推上了 GitHub。零 API Key，装上就能跑。

做这件事的起因很简单：我刷到一堆“AI 效率神器”帖子，点进去全是付费 API 和半成品。于是我反过来做——只挑免费、可靠的开源项目，封装成 Agent 装上就能用的 Skill 包。

## 4 个包分别解决什么

1. video-remix-pipeline：拆解爆款参考片的镜头节奏，再用你自己的素材混剪成片（配音 + BGM 自动闪避 + 字幕）。
2. doc-image-batch：PDF/Office 批量转 Markdown、批量去背裁切拼图。
3. web-game-starter：零依赖网页小游戏模板，一键换皮调参 + 本地自检。
4. x-creator-kit：写 X 帖子的三件套——AI 味体检、长文拆线程、文字卡片渲染。

每个包都按同一个结构写：MIT 协议、中文 README、英文 SKILL.md、scripts/、examples/，而且每个脚本我都在本地实测跑通过。

## 为什么你装上就能用

大部分“开源 Skill”只给一份提示词，没有脚本、没有测试、没有安装说明。我的做法是把每一步都写成可运行的脚本：输入什么、输出什么、过检条件是什么，都写在 SKILL.md 里，Agent 照着做就行。

比如 x-creator-kit 里的 humanize_audit.py：把中文或英文草稿丢进去，它会按“空话填充 / 机械列表 / 说教结尾 / emoji 套话”等 12 类规则打分，并给出逐行改写建议。

再比如 thread_splitter.py：一条长文，自动拆成“1 条钩子主帖 + 编号回复链”，严格按 X 的 280 加权字符规则计算（中文算 2，链接算 23），外链自动挪到最后一条回复。

还有 render_quote_card.py：用 Pillow 渲染 1200×675 或 1080×1350 的卡片图，支持 light / dark / terminal 三种主题和“引用 / 对比 / 终端代码”三种版式。

## 下一步

接下来我会继续补：视频二创、文档批处理、小游戏、选题监控，每个都按同一标准做。

项目地址：https://github.com/liufeng233/x-creator-kit

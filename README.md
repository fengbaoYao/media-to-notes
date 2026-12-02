# Media to Notes

一套跑在自己设备上的本地音视频图文笔记方案：

- **轻量版（Agent Skill，13 KB）**：位于 [`skill/media-to-notes/`](skill/media-to-notes/)，可直接发一句话装进 Claude Code、Codex、WorkBuddy 等本地 AI Agent，按「Step 0 分流 → 本地优先转写 → 停稳抽帧 → 防脑补留白与扩展隔离 → 落盘自检」流程跑单条音视频或已有逐字稿。
- **完整版（NAS 离线管线）**：位于 [`nas-pipeline/`](nas-pipeline/)，用于绿联/Debian NAS 纯 CPU（`faster-whisper` + `CTranslate2 int8`）夜间离线批量转写与图文整理，音频不出本机、全程零云端转写费。已包含完整脱敏生产脚本、`install.sh`、`retarget.sh`、`fetch-models.sh`、`smoke-test.sh`、`verify-package.sh`、`requirements.txt` 与 `.env.example` / `rclone.conf.example`。
- **完整实测样例（35 集深度学习合集）**：位于 [`examples/deep-learning-35ep/`](examples/deep-learning-35ep/)，收录 35 集完整 Markdown 笔记、课程目录、823 张板书/原视频截图及 SVG/PNG 学习路径图。

---

## 目录结构

```text
media-to-notes/
├── skill/
│   └── media-to-notes/          # 13 KB Agent Skill（SKILL.md + references/）
├── dist/
│   └── media-to-notes-skill.zip # 一键安装压缩包（与 skill/media-to-notes/ 内容一致）
├── nas-pipeline/                # NAS 纯 CPU 离线批处理管线（完整脱敏源码与一键还原脚本）
└── examples/
    └── deep-learning-35ep/      # 35 集深度学习课程实测完整产物（15.3 小时课程整理成果）
```

---

## 一句话安装轻量版 Agent Skill

把下面这段话直接发给你的本地 Agent（Claude Code、Codex 或 WorkBuddy），它会自动拉取完整的 `media-to-notes` 技能目录并安装到你的本地技能库：

```text
请帮我安装 Media to Notes 这个 Agent Skill。

源码：https://github.com/fengbaoYao/media-to-notes/tree/main/skill/media-to-notes
压缩包：https://github.com/fengbaoYao/media-to-notes/raw/main/dist/media-to-notes-skill.zip

请下载整个 media-to-notes 目录（保留 SKILL.md 与 references/ 结构），安装到当前 Agent 的 skills 目录（Codex 常见路径：~/.codex/skills/；Claude Code：~/.claude/skills/；其他 Agent 按各自约定），然后刷新或重启技能列表。安装完成后，用它把我给出的视频、音频、播客、会议录音或已有逐字稿，整理成可阅读的 Markdown 笔记。
```

或直接终端一键安装（以 Codex / Claude Code 为例）：

```bash
curl -fsSL https://github.com/fengbaoYao/media-to-notes/raw/main/dist/media-to-notes-skill.zip -o /tmp/m2n.zip \
  && unzip -o /tmp/m2n.zip -d ~/.codex/skills/ \
  && rm -f /tmp/m2n.zip
```

> 说明：该轻量版 Skill 本身零脚本依赖，只定义受控工作流与防幻觉边界；下载、转写与看图能力依赖你当前宿主环境（如 `ffmpeg`、`faster-whisper`、多模态识图能力），缺失时会自动提示并降级为纯文本结构化处理。

---

## 核心机制概览

1. **Step 0 先分流，按需硬停**：先确认要「纯逐字稿（校对完直接硬停）」「完整可读笔记（非摘要）」「带板书详细教程」「三段式笔记」还是「会议纪要」。
2. **音文彻底拆开**：转写走本地离线推理，大模型只接触纯文本（专有名词只修不改，禁删减、禁擅自摘要）。
3. **停稳清晰抽帧**：先定位画面停稳静止段，再结合语义转折点与多模态看图确认非讲师正脸/糊片，时间区间防重后贴在对应段落下方。
4. **把“防幻觉”做成结构边界**：
   - 未明确说话人、负责人或期限一律标注 `〔未明确〕`；
   - 外部联网补充统一放入独立 `> **扩展**` 引用框并附来源；
   - 交付前自动校验图片相对路径、时间码与 LaTeX 公式反斜杠完整性，并在文末标注人工精校边界声明。

---

## 完整实测样例（免安装直接预览）

- 课程目录：[00_课程目录.md](<examples/deep-learning-35ep/00_课程目录.md>)
- 学习路径总图：[学习图导览](<examples/deep-learning-35ep/学习图/README.md>)
- 单集代表样例：
  - 第 12 集（16:48 · 9 节 + 14 张原视频截图）：[12_归一化：Transformer 用了都说好的训练技巧_1440p.md](<examples/deep-learning-35ep/12_归一化：Transformer 用了都说好的训练技巧_1440p.md>)
  - 第 27 集（34 分钟 · 17 节 + 32 张板书截图）：[27_Transformer 注意力究竟在做什么_1440p.md](<examples/deep-learning-35ep/27_Transformer 注意力究竟在做什么_1440p.md>)
  - 第 32 集（Mini-Transformer 实战 · 50 张原视频截图）：[32_一小时彻底掌握 Transformer_1440p.md](<examples/deep-learning-35ep/32_一小时彻底掌握 Transformer 学完理论，手搓一个 Mini-Tranformer 实现英译_1440p.md>)

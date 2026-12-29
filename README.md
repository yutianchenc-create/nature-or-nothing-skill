# Nature or Nothing 模仿技能 (`nature-or-nothing-skill`)

[![CI](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/ci.yml)
[![Deploy GitHub Pages](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/pages.yml/badge.svg)](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-e8cfa0.svg)](./LICENSE)

> 面向 AI Agent 与视频创作者的**企业级品牌 / 校徽渐进光绘宣传片**制作技能（Skill）与开源 Python 渲染管线。
> 深度融合 **奔驰《Nature or Nothing》** 自然几何美学、**奥迪豪车商业片**液态白金与钻石星芒质感，以及抖音爆款高校校徽渐进构筑工艺。

**[在线交互式展示页（GitHub Pages）](https://yutianchenc-create.github.io/nature-or-nothing-skill/)** · [English README](./README.en.md) · [Agent Skill 规范 (`SKILL.md`)](./SKILL.md) · [完整踩坑复盘与电影镜头指南](./docs/workflow-and-pitfalls.md)

---

## 核心特性

- **100% 官方正版标识零畸变**：绝不让 AI 幻觉生成假 Logo 或乱码文字，通过超采样与极坐标/投影算法将官方 RGBA 徽标无损拆解为独立环层、独立元素掩码与亚像素有序矢量轮廓路径。
- **音频先行（Beat-First）毫秒卡点**：自动解析 BGM 响度包络，精准定位节拍网格、静音屏息低谷与最强副歌爆发点。
- **珠宝级极细双端光丝**：亚像素反走样解析矢量细线（`4.2px / 1.9px / 3.2px / 1.5px`），支持由圆顶/圆底向两侧对称双端生长、珍珠光点星尘拖尾、融合瞬间绽放四角香槟钻石十字星芒。
- **让静态电影图「活」起来的程序化 VFX**：
  - 烟雨江南三层景深斜落细雨丝 + 河面椭圆雨滴落水涟漪 + 水面轻雾；
  - 实时水面折射涟漪、俯拍径向扩散水波、有机多频运河微光、丁达尔体积光束、日冕脉动；
  - 实时 3D 球面法线光照（支持月相暗影实时扫过 3D 陨石坑）。
- **实景化形凝结非圆形笔画**：通过 `Scene-to-Stroke` 光丝抽离与矢量激光描摹，让三道运河收缩为竖笔、拱廊光束塌缩为斜笔、实拍石刻文字腾空飞入徽标，彻底打破“风景只能凑圆圈”的局限。
- **电影级镜头语言与合成工程**：克制缓推缓拉（Dolly Push-Pull）、入镜光学移焦（Rack Focus）、边缘浅景深柔焦、4 帧诗意光影叠化、35mm 微胶片颗粒、单通道统一泛光（提速 3× 无脏边）、加窗无接缝星芒、以及「16 帧快检 → FFmpeg 管道直出 → 反向解码验收」工程闭环。

---

## 快速安装（作为 AI Agent Skill 使用）

### Claude Code / Codex / Antigravity / OpenClaw
一键脚本安装或直接克隆到你的 Skills 目录即可自动发现 `SKILL.md`：

```powershell
# Windows PowerShell 一键安装（支持 -Target gemini|codex|claude|all）
irm https://raw.githubusercontent.com/yutianchenc-create/nature-or-nothing-skill/main/install.ps1 | iex
```

```bash
# macOS / Linux 一键安装
curl -fsSL https://raw.githubusercontent.com/yutianchenc-create/nature-or-nothing-skill/main/install.sh | bash

# 或手动克隆到对应 skills 目录
git clone https://github.com/yutianchenc-create/nature-or-nothing-skill.git ~/.gemini/config/skills/nature-or-nothing-skill
git clone https://github.com/yutianchenc-create/nature-or-nothing-skill.git ~/.codex/skills/nature-or-nothing-skill
```

### 安装 Python 依赖
```bash
pip install -r requirements.txt
```
（需本机 PATH 中已安装 `ffmpeg` 与 `ffprobe`。）

---

## 命令行快速上手

```bash
# 1. 环境自检
python scripts/nature_or_nothing_pipeline.py doctor

# 2. 分析 BGM 节拍、静音呼吸与副歌高潮点
python scripts/nature_or_nothing_pipeline.py analyze-bgm path/to/bgm.wav --out work/beats.json

# 3. 无损拆解官方圆形 RGBA 校徽 / 品牌徽标
python scripts/nature_or_nothing_pipeline.py decompose-emblem path/to/official_logo.png work/emblem

# 4. 标定场景圆心与半径，确保 1:1 严丝合缝配准
python scripts/nature_or_nothing_pipeline.py calibrate-plate path/to/scene.jpg work/calib.jpg --fx 0.50 --fy 0.50 --r1 0.275

# 5. 快速渲染 16 帧全片质检拼图（约 15 秒）
python scripts/nature_or_nothing_pipeline.py preview examples/sample_storyboard.json work/preview.jpg

# 6. 管道直出 16:9 高码率 H.264 成片（CRF 14）并自动反向解码验片
python scripts/nature_or_nothing_pipeline.py render examples/sample_storyboard.json deliver/master.mp4 --crf 14
python scripts/nature_or_nothing_pipeline.py verify deliver/master.mp4 work/final_qc.jpg
```

---

## 目录结构

```text
nature-or-nothing-skill/
├── .github/workflows/
│   ├── ci.yml                           # GitHub Actions 自动环境校验与端到端测试
│   └── pages.yml                        # GitHub Pages 自动构建部署
├── site/
│   └── index.html                       # 交互式实时光绘展示页（GitHub Pages）
├── install.ps1 / install.sh             # Windows / macOS / Linux 一键安装脚本
├── SKILL.md                             # Agent 技能主规范（标准 YAML Frontmatter）
├── README.md                            # 中文说明文档
├── README.en.md                         # English documentation
├── LICENSE                              # MIT License
├── requirements.txt                     # Python 依赖清单
├── docs/
│   └── workflow-and-pitfalls.md         # 奔驰/奥迪镜头语言、美学法则与实战避坑复盘
├── examples/
│   └── sample_storyboard.json           # 通用 36 秒四幕分镜配置模板
├── scripts/
│   └── nature_or_nothing_pipeline.py    # 全流程命令行引擎与可复用 VFX 原语库
└── tests/
    └── test_pipeline.py                 # 端到端合成测试（无需任何受版权保护素材）
```

## 运行单元测试

```bash
python -m unittest discover -s tests -v
```

## 开源与版权声明

本仓库代码与文档采用 **MIT License** 开源，仓库内**不包含任何受版权保护的第三方高校影像、校徽源文件或商业音乐**；使用者在制作具体品牌或高校宣传片时，请自行准备并确认相关标识、实拍素材与配乐的使用授权。

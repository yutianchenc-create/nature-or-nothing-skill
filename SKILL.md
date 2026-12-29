---
name: nature-or-nothing-skill
description: >-
  Use this skill when the user asks to create a luxury brand or university emblem
  promotional video inspired by Mercedes-Benz "Nature or Nothing", Audi luxury
  commercials, or viral Douyin progressive emblem-construction videos (such as
  @Crc. Beihang / Tianjin University star-trail openers). Covers beat-first audio
  analysis, zero-hallucination official logo/emblem decomposition, 1:1 scene-to-ring
  geometric registration, living-cinema procedural VFX, ultra-slim dual-tip hairline
  tracing, physical scene-to-stroke morphing, and preview-first visual QC.
---

# Nature or Nothing 模仿技能（品牌 / 校徽电影级渐进光绘宣传片工作流）

将任意高校校徽、企业徽标或圆形品牌标识，制作成对标 **奔驰《Nature or Nothing》**、**奥迪顶级豪车商业广告** 与抖音爆款渐进光绘视频的 **电影级品牌宣传大片**——用自然几何、地标建筑与实时光效一步步构筑真实零畸变的官方标识。

## 不可违背的六大审美与工程铁律

1. **官方标识零幻觉（严禁 AI 直接生字/生校徽）**：绝不让生图/生视频模型直接生成校徽或品牌文字。必须从官方高清 RGBA 源图超采样至 2K，按色相、极坐标半径与像素投影谷值**程序化无损拆解**为独立图层掩码与亚像素矢量轮廓路径，保证 100% 零畸变。
2. **绝不用不透明白底贴片盖住实景建筑**：在任何实景地标或风景镜头之上，标识必须保持**镂空透底的纯白/液态白金发光形态**，让建筑通透呼吸；全彩实色徽章只能在纯净暗黑深空或丝绸棚拍落版空间中蜕变亮相。
3. **极细双端光丝优于粗重白圈**：勾勒期摒弃笨重厚白环，优先采用亚像素反走样解析矢量细线（外主环 `~4px`、辅环 `~1.9px`、内环 `~3.2px / 1.5px`），由顶/底端向左右**对称双端延展**并配精致珍珠光点与星尘拖尾，在重拍合拢处绽放奥迪/奔驰级**四角香槟钻石十字星芒**。
4. **校徽锚点稳如磐石，镜头推拉克制高级**：背景可配合温和的缓推缓拉（Dolly Push-Pull）、入镜 `0.24s` 光学移焦（Rack Focus）、边缘浅景深柔焦与 4 帧光影叠化，但**严禁让校徽主体跟着镜头剧烈狂缩狂放或高频抖动**。
5. **实景不仅构成圆圈，更要化形为非圆形笔画**：避免所有镜头都在重复“找圆形”。通过**实景轮廓抽丝凝结（Scene-to-Stroke Convergence）**与**实拍铭文飞字**，让运河水脉收缩为竖笔、红砖拱廊双侧光束塌缩为斜笔、石刻与门柱真实文字沿贝塞尔轨迹腾空入徽。
6. **音频先行 + 预览先行 + 反向解码双验收**：
   - 先做 BGM 节拍与停顿分析，将悬念闭环、屏息黑场（`0.12–0.16s`）与副歌爆发毫秒对齐；
   - 前 `30%–35%` 时长坚持纯几何零文字慢燃悬念，全片冷暖色调平滑统一（绝不在冷蓝宇宙与蓝调水乡之间硬插违和暖色或平淡白天混凝土屋顶航拍）；
   - 任何修改必须先跑 **16 帧拼图快检（15 秒出图）**，全量渲染后必须用 `ffprobe` + **反向解码抽帧**确认零黑帧、零字幕穿帮、零矩形星芒边、零缺字方块。

## 标准五步制作流程

### 第 1 步：环境自检与音频节拍分析（Beat-First）

优先调用 [scripts/nature_or_nothing_pipeline.py](./scripts/nature_or_nothing_pipeline.py)：

```bash
# 1. 环境自检（Python、OpenCV、NumPy、Pillow、SciPy、FFmpeg/ffprobe）
python scripts/nature_or_nothing_pipeline.py doctor

# 2. 提取 BGM 毫秒级节拍网格、静音呼吸低谷与最强副歌爆发点
python scripts/nature_or_nothing_pipeline.py analyze-bgm bgm.wav --out work/beats.json
```

拿到 `beats.json` 后，按音乐能量曲线划分四幕：
- **第一幕（0%–35%）**：宇宙/自然几何纯圆悬念（零文字），用极细双端光丝勾出内外同心环；
- **第二幕（35%–55%）**：实景化形凝结核心非圆形图形/文字笔画（配矢量激光描摹）；
- **第三幕（55%–63%）**：实景石刻/标志物飞字 + 旋转星轨蓄势 + `0.16s` 纯黑屏息；
- **第四幕（63%–100%）**：副歌最强拍轰然炸裂于核心地标（纯镂空白徽 + 彩虹色散冲击波 + 迸射星尘）→ 切入纯净黑曜丝绸深空蜕变为官方 3D 浮雕全彩徽章 + 双轨彗星 + 品牌落版。

### 第 2 步：官方标识无损拆解与多源素材标定

```bash
# 3. 将任意圆形官方 RGBA 校徽/Logo 超采样至 2K 并无损拆解环/内部元素与矢量路径
python scripts/nature_or_nothing_pipeline.py decompose-emblem official_emblem.png work/emblem

# 4. 为每张 AI 电影静帧或 4K 实拍关键帧输出圆心/半径校准标尺图
python scripts/nature_or_nothing_pipeline.py calibrate-plate scene_bridge.jpg work/calib_bridge.jpg \
  --fx 0.500 --fy 0.516 --r1 0.275
```

- 生成定制暗黑电影 AI 静帧时，提示词必须明确：**ARRI Alexa 电影质感、严格居中对称、指定圆形构图占比、零文字/零 Logo/零水印**。
- 实拍素材若底部有硬字幕，务必通过 `safe_bot`（如 `0.84`）在裁切配准前干净去除。

### 第 3 步：组装「活画面」分镜配置与程序化 VFX

参考 [examples/sample_storyboard.json](./examples/sample_storyboard.json) 配置镜头清单，对静态电影母版按场景物理特性启用 Living-Cinema 着色器（内置于 `scripts/nature_or_nothing_pipeline.py`）：
- `bridge_rain`：实时水面折射涟漪 + 三层景深斜落细雨丝 + 河面椭圆雨滴落水涟漪 + 轻烟薄雾（烟雨江南质感）；
- `radial_ripples`：俯拍荷塘/水面实时径向扩散同心波纹；
- `canal_flow`：有机多频水流微光（杜绝规则正弦条纹）；
- `god_rays`：体积丁达尔光束 + 漂浮尘芒；
- `eclipse_corona`：日冕熔金脉动 + 海面波光；
- `silk_wave`：黑曜丝绸流光波纹（落版专用）。

### 第 4 步：16 帧快检迭代（Preview-First）

```bash
# 5. 快速输出 16 帧全片关键帧拼图（约 15 秒），逐帧目视核验构图、对位与色阶
python scripts/nature_or_nothing_pipeline.py preview storyboard.json work/preview_16x9.jpg
```

用多模态读图工具逐格检查：
1. 圆形主体与双端光丝是否 1:1 严丝合缝；
2. 实景化形光丝汇合瞬间是否过曝糊字；
3. 前后镜头冷暖色调是否自然连贯；
4. 落版中英文字体是否完整无缺字方块、星芒是否无矩形边界接缝。

### 第 5 步：管道直出高码率母版 & 反向解码质检

```bash
# 6. 逐帧通过 stdin 管道喂给 FFmpeg 直出高码率 H.264 MP4（无中间图片磁盘占用）
python scripts/nature_or_nothing_pipeline.py render storyboard.json deliver/master_16x9.mp4 --crf 14

# 7. ffprobe 元数据校验 + 从成品 MP4 反向解码抽帧生成最终质检表
python scripts/nature_or_nothing_pipeline.py verify deliver/master_16x9.mp4 work/final_qc.jpg
```

## 延伸技术文档与范例
- 电影级镜头语言、奔驰/奥迪审美法则与完整踩坑复盘见 [docs/workflow-and-pitfalls.md](./docs/workflow-and-pitfalls.md)。
- 通用 36 秒四幕分镜 JSON 模板见 [examples/sample_storyboard.json](./examples/sample_storyboard.json)。
- 进阶升维路线：若目标场景需要更强 3D 空间穿梭感，可将本工作流的节拍表与无损拆解图层直接接入 **WebGL / Three.js / GLSL Shader（无头 Chrome 逐帧渲染）** 与 2.5D 深度图视差引擎。

# Nature or Nothing Imitation Skill (`nature-or-nothing-skill`)

[![CI](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/ci.yml)
[![Deploy GitHub Pages](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/pages.yml/badge.svg)](https://github.com/yutianchenc-create/nature-or-nothing-skill/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-e8cfa0.svg)](./LICENSE)

> An open-source AI Agent Skill (`SKILL.md`) and procedural Python cinema pipeline for creating **luxury brand & university emblem promotional videos** inspired by **Mercedes-Benz *Nature or Nothing***, **Audi luxury automotive commercials**, and viral progressive emblem-construction videos.

**[Live Interactive Showcase (GitHub Pages)](https://yutianchenc-create.github.io/nature-or-nothing-skill/)** · [中文文档](./README.md) · [Agent Skill Spec (`SKILL.md`)](./SKILL.md) · [Cinematography & Pitfalls Guide](./docs/workflow-and-pitfalls.md)

---

## Key Capabilities

- **Zero-Hallucination Official Emblem Decomposition**: Never asks generative AI to hallucinate logos or typography. Supersamples authentic RGBA emblems to 2K and surgically decomposes concentric rings, inner regions, and ordered sub-pixel vector contours (`emblem_paths.pkl`).
- **Beat-First Audio Analysis**: Extracts exact BPM pulse grids, dramatic silence/breath dips, and climax chorus peaks from any BGM track before editing begins.
- **Jewelry-Grade Dual-Tip Vector Hairlines**: Renders analytic anti-aliased ultra-slim concentric hairlines (`4.2px / 1.9px / 3.2px / 1.5px`) expanding symmetrically from both ends with pearlescent stardust wakes and 4-point Audi/Mercedes champagne diamond cross-glints on fusion.
- **Living Cinema Procedural VFX**: Turns high-resolution cinema stills into living shots via multi-depth slanted rain streaks + elliptical water splash rings + mist, live water refraction ripples, radial pond wave shaders, organic canal shimmer, volumetric God Rays, solar corona pulsation, and real-time 3D bump-mapped phase-shifting spheres.
- **Physical Scene-to-Stroke Morphing**: Breaks beyond "finding circles in nature" by igniting real scene contours (parallel canals, vaulted arch sunbeams, foliage canopies, open books) and smoothly converging them into non-circular emblem strokes alongside live vector laser tracing.
- **Cinema Lens Craft & Preview-First QC**: Rock-steady emblem anchor with subtle background dolly push-pull, optical entry rack-focus, shallow-DoF peripheral bokeh, 4-frame luminous optical dissolves, 35mm micro-grain, unified single-pass bloom, windowed zero-seam flares, 16-frame preview grids, direct stdin `ffmpeg` encoding, and decoded-frame verification.

---

## Installation

### As an AI Agent Skill (Antigravity / Claude Code / Codex)
```powershell
# Windows PowerShell one-liner
irm https://raw.githubusercontent.com/yutianchenc-create/nature-or-nothing-skill/main/install.ps1 | iex
```

```bash
# macOS / Linux one-liner
curl -fsSL https://raw.githubusercontent.com/yutianchenc-create/nature-or-nothing-skill/main/install.sh | bash

# Or clone manually
git clone https://github.com/yutianchenc-create/nature-or-nothing-skill.git ~/.gemini/config/skills/nature-or-nothing-skill
```

### Python Requirements
```bash
pip install -r requirements.txt
```
Requires `ffmpeg` and `ffprobe` on `PATH`.

---

## Quick Start CLI

```bash
python scripts/nature_or_nothing_pipeline.py doctor
python scripts/nature_or_nothing_pipeline.py analyze-bgm bgm.wav --out work/beats.json
python scripts/nature_or_nothing_pipeline.py decompose-emblem official_emblem.png work/emblem
python scripts/nature_or_nothing_pipeline.py calibrate-plate scene.jpg work/calib.jpg --fx 0.50 --fy 0.50 --r1 0.275
python scripts/nature_or_nothing_pipeline.py preview examples/sample_storyboard.json work/preview.jpg
python scripts/nature_or_nothing_pipeline.py render examples/sample_storyboard.json deliver/master.mp4 --crf 14
python scripts/nature_or_nothing_pipeline.py verify deliver/master.mp4 work/final_qc.jpg
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## License & Rights Notice

Released under the **MIT License**. This repository contains **no copyrighted third-party logos, campus footage, or commercial audio**; users must supply and clear rights for their own brand emblems, footage, and music.

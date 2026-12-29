import json
import math
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nature_or_nothing_pipeline as nop


def make_synthetic_emblem(path: Path) -> None:
    s = 512
    img = np.zeros((s, s, 4), dtype=np.uint8)
    c = s // 2
    cv2.circle(img, (c, c), 240, (40, 40, 200, 255), 14, cv2.LINE_AA)
    cv2.circle(img, (c, c), 156, (40, 40, 200, 255), 10, cv2.LINE_AA)
    cv2.circle(img, (c, c), 200, (30, 30, 30, 255), 16, cv2.LINE_AA)
    cv2.line(img, (c - 60, c - 40), (c + 60, c - 40), (20, 20, 20, 255), 12, cv2.LINE_AA)
    cv2.line(img, (c, c - 70), (c - 50, c + 65), (20, 20, 20, 255), 12, cv2.LINE_AA)
    cv2.line(img, (c, c - 70), (c + 50, c + 65), (20, 20, 20, 255), 12, cv2.LINE_AA)
    cv2.imwrite(str(path), img)


def make_synthetic_bgm(path: Path, duration: float = 4.0, sr: int = 24000) -> None:
    n = int(duration * sr)
    t = np.arange(n, dtype=np.float32) / sr
    sig = np.sin(2.0 * np.pi * 220.0 * t) * 0.12
    for bt in (0.5, 1.0, 1.5, 2.5, 3.0, 3.5):
        env = np.exp(-np.maximum(0.0, t - bt) * 18.0) * (t >= bt)
        amp = 0.65 if abs(bt - 3.0) < 0.05 else 0.30
        sig += amp * np.sin(2.0 * np.pi * 80.0 * t) * env
    # Breath dip around 2.0s
    sig *= 1.0 - 0.85 * np.exp(-((t - 2.0) / 0.12) ** 2)
    pcm = np.clip(sig * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def make_synthetic_plate(path: Path, color: tuple) -> None:
    im = np.zeros((360, 640, 3), dtype=np.uint8)
    im[:] = color
    cv2.circle(im, (320, 180), 96, (210, 225, 240), 3, cv2.LINE_AA)
    cv2.imwrite(str(path), im)


class TestNatureOrNothingPipeline(unittest.TestCase):
    def test_vfx_primitives_zero_seam_and_bounds(self):
        canvas = np.full((240, 320, 3), 0.05, dtype=np.float32)
        acc = np.zeros((240, 320), dtype=np.float32)
        tips = nop.stamp_dual_hairline_ring(acc, 160.0, 120.0, 72.0, 4.0, -90.0, 110.0, 1.0)
        self.assertEqual(len(tips), 2)
        nop.composite_liquid_platinum_emblem(canvas, acc, glow_mul=0.35, shadow_mul=0.35, sheen_p=0.5)
        nop.add_pearl_tip(canvas, tips[0][0], tips[0][1], strength=1.0, t=1.2)
        nop.add_audi_diamond_glint(canvas, 160.0, 48.0, strength=1.1, t=1.2)
        nop.draw_arc_stardust_wake(canvas, 160.0, 120.0, 72.0, -90.0, 110.0, t=1.2)
        out = nop.apply_jiangnan_rain_and_splashes(canvas.copy(), 125.0, t=1.5)
        out = nop.apply_radial_pond_ripples(out, 160.0, 120.0, 72.0, t=1.5)
        out = nop.apply_cinema_lens_dof(out, 160.0, 120.0, 72.0, rack_p=0.4)
        self.assertEqual(out.shape, (240, 320, 3))
        self.assertTrue(np.isfinite(out).all())

    def test_end_to_end_cli_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            emb_png = root / "logo.png"
            bgm_wav = root / "bgm.wav"
            plate_jpg = root / "plate.jpg"
            make_synthetic_emblem(emb_png)
            make_synthetic_bgm(bgm_wav)
            make_synthetic_plate(plate_jpg, (45, 35, 28))

            # 1) analyze-bgm
            beats_json = root / "beats.json"
            self.assertEqual(nop.main(["analyze-bgm", str(bgm_wav), "--out", str(beats_json)]), 0)
            beats = json.loads(beats_json.read_text(encoding="utf-8"))
            self.assertGreater(beats["duration_s"], 3.9)
            self.assertGreaterEqual(len(beats["beat_times_s"]), 3)

            # 2) decompose-emblem
            emb_dir = root / "emblem"
            self.assertEqual(nop.main(["decompose-emblem", str(emb_png), str(emb_dir)]), 0)
            self.assertTrue((emb_dir / "emblem_medallion_2k.png").is_file())
            self.assertTrue((emb_dir / "emblem_paths.pkl").is_file())
            self.assertTrue((emb_dir / "decompose_qc.jpg").is_file())

            # 3) calibrate-plate
            calib_jpg = root / "calib.jpg"
            self.assertEqual(
                nop.main(["calibrate-plate", str(plate_jpg), str(calib_jpg), "--fx", "0.5", "--fy", "0.5", "--r1", "0.27"]),
                0,
            )
            self.assertTrue(calib_jpg.is_file())

            # 4) preview + render + verify (fast 2-second 640x360 synthetic cut!)
            sb = {
                "width": 640,
                "height": 360,
                "fps": 10,
                "duration": 2.0,
                "base_radius": 96.0,
                "finale_radius": 78.0,
                "bgm_path": str(bgm_wav),
                "emblem_dir": str(emb_dir),
                "finale_title": "TEST BRAND",
                "finale_subtitle": "NATURE OR NOTHING",
                "ring_lock_times": {
                    "outer_start": 0.1,
                    "outer_lock": 0.7,
                    "outer_thin_lock": 0.9,
                    "inner_lock": 1.1,
                    "climax": 1.3,
                    "color_morph_start": 1.5,
                    "color_morph_end": 1.7,
                    "finale_start": 1.7,
                },
                "shots": [
                    {"t0": 0.0, "t1": 0.9, "type": "image", "src": str(plate_jpg), "vfx": ["water_ripples", "jiangnan_rain"], "dof": True},
                    {"t0": 0.9, "t1": 1.5, "type": "image", "src": str(plate_jpg), "vfx": ["god_rays"], "morph_style": "arch_converge"},
                    {"t0": 1.5, "t1": 2.0, "type": "studio_finale", "vfx": ["twin_comets"]},
                ],
            }
            sb_path = root / "storyboard.json"
            sb_path.write_text(json.dumps(sb), encoding="utf-8")

            preview_jpg = root / "preview.jpg"
            self.assertEqual(nop.main(["preview", str(sb_path), str(preview_jpg)]), 0)
            self.assertTrue(preview_jpg.is_file())

            if shutil.which("ffmpeg") and shutil.which("ffprobe"):
                out_mp4 = root / "out.mp4"
                qc_jpg = root / "qc.jpg"
                self.assertEqual(nop.main(["render", str(sb_path), str(out_mp4), "--preset", "ultrafast"]), 0)
                self.assertTrue(out_mp4.is_file())
                self.assertEqual(nop.main(["verify", str(out_mp4), str(qc_jpg)]), 0)
                self.assertTrue(qc_jpg.is_file())


if __name__ == "__main__":
    unittest.main()

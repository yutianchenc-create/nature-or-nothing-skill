#!/usr/bin/env python3
"""
Nature or Nothing Imitation Skill — Generic Brand/Emblem Cinema Pipeline.

Subcommands:
  doctor            Verify Python packages (cv2, numpy, scipy, PIL) and FFmpeg/ffprobe.
  analyze-bgm       Extract beat timestamps, silence/breath dips, and chorus peak from BGM.
  decompose-emblem  Supersample an RGBA circular emblem to 2K, decompose ring/inner masks & vector paths.
  calibrate-plate   Draw normalized crosshair & concentric circle calibration guides on an image/frame.
  preview           Render a fast 16-frame visual QC contact sheet from a storyboard JSON.
  render            Pipe raw frames directly into FFmpeg (H.264 High + AAC) from a storyboard JSON.
  verify            Probe final MP4 with ffprobe and decode a multi-frame QC verification sheet.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import pickle
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# Math & Easing Helpers
# ---------------------------------------------------------------------------
def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else (b if x > b else x)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def inv_lerp(a: float, b: float, x: float) -> float:
    return clamp((x - a) / max(1e-6, b - a))


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_cubic(t: float) -> float:
    t = clamp(t)
    return t ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1.0 - ((-2 * t + 2) ** 3) / 2.0


def ease_out_quart(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 4


def eval_silky_zoom(mode: str, u: float, z0: float, z1: float) -> float:
    """Restrained Mercedes/Audi dolly push-pull breathing (zero jarring jitter)."""
    u = clamp(u)
    if mode == "push_pull":
        peak = max(z0, z1) + 0.085
        if u < 0.55:
            return lerp(z0, peak, ease_in_out_cubic(u / 0.55))
        return lerp(peak, z1, ease_in_out_cubic((u - 0.55) / 0.45))
    if mode == "pull_push":
        trough = min(z0, z1) - 0.055
        if u < 0.45:
            return lerp(z0, trough, ease_in_out_cubic(u / 0.45))
        return lerp(trough, z1, ease_in_out_cubic((u - 0.45) / 0.55))
    return lerp(z0, z1, ease_in_out_cubic(u))


# ---------------------------------------------------------------------------
# Reusable Living-Cinema VFX Primitives
# ---------------------------------------------------------------------------
def apply_water_ripples(img_f32: np.ndarray, waterline_y: float, t: float) -> np.ndarray:
    """Live horizontal water-reflection ripple refraction below waterline_y."""
    H, W = img_f32.shape[:2]
    wy = int(clamp(waterline_y, H * 0.20, H * 0.88))
    sub = img_f32[wy:, :]
    sh, sw = sub.shape[:2]
    if sh < 12:
        return img_f32
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    depth = np.clip(yy / max(1.0, sh * 0.6), 0.0, 1.0)
    wave_x = (
        np.sin(yy * 0.14 - t * 3.8 + xx * 0.012) * 2.1
        + np.sin(yy * 0.29 + t * 2.6 - xx * 0.018) * 1.1
    ) * (0.25 + 0.75 * depth)
    map_x = np.clip(xx + wave_x, 0.0, sw - 1.0).astype(np.float32)
    map_y = np.clip(yy + np.cos(yy * 0.18 - t * 3.1) * 0.65 * depth, 0.0, sh - 1.0).astype(np.float32)
    img_f32[wy:, :] = cv2.remap(sub, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    glint = np.power(np.clip(np.sin(yy * 0.22 - t * 4.2 + xx * 0.008), 0.0, 1.0), 10.0) * 0.045 * depth
    img_f32[wy:, :, 0] += glint * 1.15
    img_f32[wy:, :, 1] += glint * 1.05
    img_f32[wy:, :, 2] += glint * 0.92
    return np.clip(img_f32, 0.0, 1.0)


def apply_jiangnan_rain_and_splashes(
    img_f32: np.ndarray, waterline_y: float, t: float, intensity: float = 1.0
) -> np.ndarray:
    """Multi-depth slanted silver rain threads, expanding elliptical splash rings, and drifting canal mist."""
    H, W = img_f32.shape[:2]
    wy = int(clamp(waterline_y, H * 0.20, H * 0.88))
    rain_sharp = np.zeros((H, W), dtype=np.uint8)
    rain_soft = np.zeros((H, W), dtype=np.uint8)

    for i in range(110):
        sx = ((i * 7919 + 104729) % 10000) / 10000.0
        sy = ((i * 3571 + 42197) % 10000) / 10000.0
        y_n = (sy + t * (0.62 + (i % 7) * 0.055)) % 1.15 - 0.08
        x_n = (sx - y_n * 0.105) % 1.0
        x0, y0 = int(x_n * W), int(y_n * H)
        ln = 24 + (i % 5) * 7
        cv2.line(rain_sharp, (x0, y0), (x0 - int(ln * 0.13), y0 + ln), 92, 1, cv2.LINE_AA)

    for i in range(68):
        sx = ((i * 6271 + 88211) % 10000) / 10000.0
        sy = ((i * 2903 + 19333) % 10000) / 10000.0
        y_n = (sy + t * (0.92 + (i % 6) * 0.08)) % 1.18 - 0.10
        x_n = (sx - y_n * 0.12) % 1.0
        x0, y0 = int(x_n * W), int(y_n * H)
        ln = 42 + (i % 4) * 14
        cv2.line(rain_sharp, (x0, y0), (x0 - int(ln * 0.135), y0 + ln), 148, 1, cv2.LINE_AA)

    for i in range(24):
        sx = ((i * 4421 + 55109) % 10000) / 10000.0
        sy = ((i * 1997 + 77317) % 10000) / 10000.0
        y_n = (sy + t * (1.38 + (i % 4) * 0.14)) % 1.25 - 0.12
        x_n = (sx - y_n * 0.14) % 1.0
        x0, y0 = int(x_n * W), int(y_n * H)
        ln = 68 + (i % 3) * 22
        cv2.line(rain_soft, (x0, y0), (x0 - int(ln * 0.14), y0 + ln), 115, 2, cv2.LINE_AA)

    splash_layer = np.zeros((H, W), dtype=np.uint8)
    for i in range(28):
        period = 0.85 + (i % 5) * 0.17
        phase = ((t + i * 0.237) % period) / period
        cid = int((t + i * 0.237) / period)
        rx_n = ((i * 4999 + cid * 7907 + 31337) % 10000) / 10000.0
        ry_n = ((i * 2237 + cid * 4129 + 12345) % 10000) / 10000.0
        px = int(W * (0.06 + 0.88 * rx_n))
        py = int(wy + 16 + max(4, H - wy - 36) * (ry_n ** 1.15))
        depth_sc = 0.45 + 0.85 * ((py - wy) / max(1.0, float(H - wy)))
        rad_x = int(round((5.0 + 34.0 * ease_out_cubic(phase)) * depth_sc))
        rad_y = max(2, int(round(rad_x * 0.27)))
        al = int(round(((1.0 - phase) ** 1.7) * 165.0 * intensity))
        if al > 4 and rad_x > 3:
            cv2.ellipse(splash_layer, (px, py), (rad_x, rad_y), 0.0, 0.0, 360.0, al, 1, cv2.LINE_AA)
            if phase < 0.22:
                cv2.circle(splash_layer, (px, py - int(3 * depth_sc)), max(1, int(2 * depth_sc)), min(255, int(al * 1.4)), -1, cv2.LINE_AA)

    rs = (rain_sharp.astype(np.float32) / 255.0) * 0.58 * intensity
    rb = cv2.GaussianBlur(rain_soft.astype(np.float32) / 255.0, (0, 0), 2.2) * 0.42 * intensity
    sp = (splash_layer.astype(np.float32) / 255.0) * 0.68 * intensity
    tot = rs + rb + sp + cv2.GaussianBlur(sp, (0, 0), 2.2) * 0.45
    img_f32[..., 0] += tot * 1.06
    img_f32[..., 1] += tot * 0.98
    img_f32[..., 2] += tot * 0.90

    yy_m = np.arange(H, dtype=np.float32)[:, None]
    xx_m = np.arange(W, dtype=np.float32)[None, :]
    mist = (
        np.exp(-((yy_m - wy) / (H * 0.14)) ** 2)
        * (0.55 + 0.45 * np.sin(xx_m * 0.0032 - t * 0.45) * np.cos(xx_m * 0.0019 + t * 0.28))
        * 0.055
        * intensity
    )
    img_f32[..., 0] += mist * 1.08
    img_f32[..., 1] += mist * 1.00
    img_f32[..., 2] += mist * 0.92
    return np.clip(img_f32, 0.0, 1.0)


def apply_radial_pond_ripples(img_f32: np.ndarray, cx: float, cy: float, R: float, t: float) -> np.ndarray:
    """Expanding concentric radial water-wave refraction shader for top-down pond plates."""
    H, W = img_f32.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    r = np.hypot(dx, dy)
    inv_r = 1.0 / np.maximum(r, 1.0)
    env = np.clip(r / max(1.0, R * 0.25), 0.0, 1.0) * np.exp(-np.maximum(0.0, r - R * 1.35) / max(1.0, R * 0.85))
    disp = (np.sin(r * 0.082 - t * 5.8) * 2.4 + np.sin(r * 0.145 - t * 8.4) * 1.0) * env
    map_x = np.clip(xx + dx * inv_r * disp, 0.0, W - 1.0).astype(np.float32)
    map_y = np.clip(yy + dy * inv_r * disp, 0.0, H - 1.0).astype(np.float32)
    out = cv2.remap(img_f32, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    crest = np.power(np.clip(np.sin(r * 0.082 - t * 5.8 + 0.6), 0.0, 1.0), 10.0) * env * 0.075
    gl = crest * np.clip(0.35 - dy * inv_r * 0.65, 0.08, 1.0)
    out[..., 0] += gl * 0.88
    out[..., 1] += gl * 0.96
    out[..., 2] += gl * 1.02
    return np.clip(out, 0.0, 1.0)


def apply_volumetric_god_rays(
    img_f32: np.ndarray, origin_xy: Tuple[float, float], t: float, strength: float = 0.22, warm: bool = True
) -> np.ndarray:
    """Sweeping volumetric sunbeams emanating from origin_xy."""
    H, W = img_f32.shape[:2]
    ox, oy = origin_xy
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - ox, yy - oy
    ang = np.arctan2(dy, dx)
    dist = np.hypot(dx, dy) / float(W)
    rays = (
        np.power(np.clip(np.sin(ang * 9.0 + t * 0.55) * 0.5 + 0.5, 0, 1), 3.2) * 0.65
        + np.power(np.clip(np.sin(ang * 15.0 - t * 0.35 + 1.2) * 0.5 + 0.5, 0, 1), 4.0) * 0.35
    )
    beam = rays * np.exp(-dist * 1.75) * np.clip(dist * 5.0, 0.0, 1.0) * strength
    if warm:
        img_f32[..., 0] += beam * 0.42
        img_f32[..., 1] += beam * 0.78
        img_f32[..., 2] += beam * 1.05
    else:
        img_f32[..., 0] += beam * 1.05
        img_f32[..., 1] += beam * 0.88
        img_f32[..., 2] += beam * 0.62
    return np.clip(img_f32, 0.0, 1.0)


def apply_cinema_lens_dof(img_f32: np.ndarray, cx: float, cy: float, R: float, rack_p: float) -> np.ndarray:
    """Silky entry rack-focus pull + subtle shallow-DoF anamorphic peripheral lens softness."""
    H, W = img_f32.shape[:2]
    if rack_p > 0.02:
        sig = 3.0 * (rack_p ** 1.6)
        if sig >= 0.35:
            img_f32 = cv2.GaussianBlur(img_f32, (0, 0), sig)
    lo = cv2.resize(img_f32, (max(4, W // 2), max(4, H // 2)), interpolation=cv2.INTER_AREA)
    bokeh = cv2.resize(cv2.GaussianBlur(lo, (0, 0), 2.4), (W, H), interpolation=cv2.INTER_LINEAR)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.hypot((xx - cx) / max(1.0, R * 1.48), (yy - cy) / max(1.0, R * 1.38))
    dof_w = np.clip((r - 1.0) / 0.85, 0.0, 0.52)[..., None]
    return img_f32 * (1.0 - dof_w) + bokeh * dof_w


def stamp_dual_hairline_ring(
    white_acc: np.ndarray,
    cx: float,
    cy: float,
    rad_px: float,
    stroke_px: float,
    origin_deg: float,
    half_sweep_deg: float,
    alpha_mul: float = 1.0,
) -> List[Tuple[float, float]]:
    """
    Jewelry-grade ultra-slim dual-tip analytic anti-aliased vector hairline ring.
    Grows symmetrically in BOTH directions from origin_deg until fusing at half_sweep_deg >= 179.5.
    """
    if half_sweep_deg <= 0.2 or alpha_mul <= 0.002:
        return []
    H, W = white_acc.shape
    half_w = stroke_px * 0.5
    pad = int(math.ceil(rad_px + half_w + 6))
    ix, iy = int(round(cx)), int(round(cy))
    x0, x1 = max(0, ix - pad), min(W, ix + pad + 1)
    y0, y1 = max(0, iy - pad), min(H, iy + pad + 1)
    if x0 >= x1 or y0 >= y1:
        return []

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    dist = np.hypot(dx, dy)
    radial_a = np.clip((half_w + 0.65 - np.abs(dist - rad_px)) / 1.3, 0.0, 1.0)

    if half_sweep_deg < 179.5:
        ang = np.degrees(np.arctan2(dy, dx))
        diff = np.abs(((ang - origin_deg + 180.0) % 360.0) - 180.0)
        ang_a = np.clip((half_sweep_deg + 0.55 - diff) / 1.1, 0.0, 1.0)
        mask = radial_a * ang_a * alpha_mul
        a1 = math.radians(origin_deg - half_sweep_deg)
        a2 = math.radians(origin_deg + half_sweep_deg)
        tips = [
            (cx + math.cos(a1) * rad_px, cy + math.sin(a1) * rad_px),
            (cx + math.cos(a2) * rad_px, cy + math.sin(a2) * rad_px),
        ]
    else:
        mask = radial_a * alpha_mul
        tips = []

    np.maximum(white_acc[y0:y1, x0:x1], mask, out=white_acc[y0:y1, x0:x1])
    return tips


def add_pearl_tip(img_f32: np.ndarray, x: float, y: float, strength: float = 1.0, t: float = 0.0) -> None:
    """Delicate glowing pearl-dot tip with micro 4-point diamond star rays (zero ROI box seam)."""
    if strength <= 0.01:
        return
    H, W = img_f32.shape[:2]
    rad = 56
    ix, iy = int(round(x)), int(round(y))
    x0, x1 = max(0, ix - rad), min(W, ix + rad + 1)
    y0, y1 = max(0, iy - rad), min(H, iy + rad + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = xx - x, yy - y
    r = np.hypot(dx, dy)
    s = strength * (0.88 + 0.12 * math.sin(t * 24.0 + x * 0.05))
    win = np.clip(1.0 - (r / float(rad)) ** 2, 0.0, 1.0) ** 1.6
    core = np.exp(-(r / 4.2) ** 2) * 1.65 * s * win
    halo = np.exp(-(r / 17.0) ** 1.5) * 0.50 * s * win
    ray_h = np.exp(-np.abs(dy) / 1.35) * np.exp(-np.abs(dx) / 36.0) * 0.72 * s * win
    ray_v = np.exp(-np.abs(dx) / 1.35) * np.exp(-np.abs(dy) / 36.0) * 0.72 * s * win
    wc = core + ray_h + ray_v
    img_f32[y0:y1, x0:x1, 0] += wc * 0.92 + halo * 0.78
    img_f32[y0:y1, x0:x1, 1] += wc * 0.98 + halo * 0.90
    img_f32[y0:y1, x0:x1, 2] += wc * 1.02 + halo * 1.06


def add_audi_diamond_glint(
    img_f32: np.ndarray,
    x: float,
    y: float,
    strength: float = 1.0,
    t: float = 0.0,
    anamorphic_wide: bool = False,
) -> None:
    """Signature Audi/Mercedes 4-point champagne-gold diamond cross-star lens flare (windowed zero-seam)."""
    if strength <= 0.01:
        return
    H, W = img_f32.shape[:2]
    rad_x = int(round((340 if anamorphic_wide else 255) * clamp(strength, 0.45, 1.55)))
    rad_y = int(round((195 if anamorphic_wide else 240) * clamp(strength, 0.45, 1.55)))
    ix, iy = int(round(x)), int(round(y))
    x0, x1 = max(0, ix - rad_x), min(W, ix + rad_x + 1)
    y0, y1 = max(0, iy - rad_y), min(H, iy + rad_y + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = xx - x, yy - y
    r = np.hypot(dx, dy)
    s = strength * (0.90 + 0.10 * math.sin(t * 26.0 + x * 0.04))
    win = np.power(
        np.clip(1.0 - (dx / max(1.0, float(rad_x))) ** 2, 0.0, 1.0)
        * np.clip(1.0 - (dy / max(1.0, float(rad_y))) ** 2, 0.0, 1.0),
        1.6,
    )
    core = np.exp(-(r / 11.5) ** 2) * 2.10 * win
    mid = np.exp(-(r / 42.0) ** 1.55) * 0.85 * win
    wide = np.exp(-(r / 102.0) ** 1.35) * 0.28 * win
    hx_len = 250.0 if anamorphic_wide else 170.0
    vy_len = 165.0
    beam_h = np.exp(-np.abs(dy) / 1.85) * np.exp(-np.abs(dx) / hx_len) * (1.42 if anamorphic_wide else 1.25) * win
    beam_v = np.exp(-np.abs(dx) / 1.85) * np.exp(-np.abs(dy) / vy_len) * 1.18 * win
    bloom_h = np.exp(-np.abs(dy) / 7.5) * np.exp(-np.abs(dx) / (hx_len * 0.72)) * 0.32 * win
    bloom_v = np.exp(-np.abs(dx) / 7.5) * np.exp(-np.abs(dy) / (vy_len * 0.72)) * 0.28 * win
    d1, d2 = (dx + dy) * 0.7071, (dx - dy) * 0.7071
    diag = (
        np.exp(-np.abs(d1) / 1.7) * np.exp(-np.abs(d2) / 38.0)
        + np.exp(-np.abs(d2) / 1.7) * np.exp(-np.abs(d1) / 38.0)
    ) * 0.34 * win

    wh = (core + beam_h + beam_v) * s
    ch = (mid + wide + bloom_h + bloom_v + diag) * s
    img_f32[y0:y1, x0:x1, 0] += wh * 0.86 + ch * 0.44
    img_f32[y0:y1, x0:x1, 1] += wh * 0.96 + ch * 0.84
    img_f32[y0:y1, x0:x1, 2] += wh * 1.04 + ch * 1.12


def draw_arc_stardust_wake(
    img_f32: np.ndarray,
    cx: float,
    cy: float,
    rad_px: float,
    origin_deg: float,
    half_sweep_deg: float,
    t: float,
    strength: float = 1.0,
) -> None:
    """Micro-stardust sparkles trailing softly behind both moving hairline tips."""
    if strength <= 0.02 or half_sweep_deg < 4.0 or half_sweep_deg >= 179.5:
        return
    H, W = img_f32.shape[:2]
    layer = np.zeros((H, W, 3), dtype=np.uint8)
    for side in (-1.0, 1.0):
        for k in range(1, 14):
            lag = k * 2.1 + math.sin(t * 7.0 + k * 1.9 + side) * 0.8
            if lag > half_sweep_deg:
                continue
            a = math.radians(origin_deg + side * (half_sweep_deg - lag))
            r_off = math.sin(k * 3.7 + side * 2.1 + t * 2.0) * (1.5 + k * 0.85)
            px = int(round(cx + math.cos(a) * (rad_px + r_off)))
            py = int(round(cy + math.sin(a) * (rad_px + r_off)))
            if 0 <= px < W and 0 <= py < H:
                tw = (1.0 - k / 15.0) ** 1.4 * (0.45 + 0.55 * math.sin(t * 14.0 + k * 2.7)) * strength
                col = (
                    (int(255 * tw), int(218 * tw), int(155 * tw))
                    if k % 3 == 0
                    else (int(150 * tw), int(215 * tw), int(255 * tw))
                )
                cv2.circle(layer, (px, py), 1 if k > 6 else 2, col, -1, cv2.LINE_AA)
    lf = layer.astype(np.float32) / 255.0
    img_f32[:] += lf * 0.90 + cv2.GaussianBlur(lf, (0, 0), 3.0) * 0.75


def draw_scene_morph_ribbons(
    dst_f32: np.ndarray,
    ribbons: Sequence[Tuple[np.ndarray, np.ndarray]],
    p: float,
    warm_bgr: Tuple[float, float, float] = (0.76, 0.92, 1.12),
) -> List[Tuple[float, float, float]]:
    """Ignite slim silk light lines on physical scene geometry and pull them smoothly into emblem strokes."""
    if p <= 0.005 or p >= 0.995:
        return []
    H, W = dst_f32.shape[:2]
    ign = ease_out_cubic(inv_lerp(0.00, 0.26, p))
    pull = ease_in_out_cubic(inv_lerp(0.22, 0.86, p))
    fade = 1.0 - ease_in_cubic(inv_lerp(0.76, 1.00, p))
    alpha = ign * fade
    if alpha <= 0.01:
        return []

    layer = np.zeros((H, W), dtype=np.uint8)
    tips: List[Tuple[float, float, float]] = []
    for src_pts, dst_pts in ribbons:
        cur = src_pts * (1.0 - pull) + dst_pts * pull
        cur_draw = cur[: max(2, int(round(len(cur) * clamp(p / 0.28))))] if p < 0.30 else cur
        pts_i = np.round(cur_draw).astype(np.int32).reshape(-1, 1, 2)
        lw = max(2, int(round(lerp(3.8, 1.8, pull))))
        cv2.polylines(layer, [pts_i], False, int(255 * alpha), lw, cv2.LINE_AA)
        if len(cur_draw) >= 2:
            if p < 0.38:
                tips.append((float(cur_draw[-1, 0]), float(cur_draw[-1, 1]), alpha * 0.44))
            elif p < 0.65:
                mid_i = len(cur_draw) // 2
                tips.append((float(cur_draw[mid_i, 0]), float(cur_draw[mid_i, 1]), alpha * 0.20))

    lf = layer.astype(np.float32) / 255.0
    k_rim = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    dst_f32[:] *= 1.0 - (np.clip(cv2.dilate(lf, k_rim) - lf, 0.0, 1.0) * 0.42)[..., None]
    gl = cv2.GaussianBlur(lf, (0, 0), 3.2) * 0.52 + cv2.GaussianBlur(lf, (0, 0), 10.0) * 0.24
    dst_f32[..., 0] += gl * warm_bgr[0]
    dst_f32[..., 1] += gl * warm_bgr[1]
    dst_f32[..., 2] += gl * warm_bgr[2]
    a = np.clip(lf * 0.94, 0.0, 1.0)[..., None]
    dst_f32[:] = dst_f32 * (1.0 - a) + 1.0 * a
    return tips


def composite_liquid_platinum_emblem(
    dst_f32: np.ndarray,
    white_acc_f32: np.ndarray,
    glow_mul: float = 0.34,
    shadow_mul: float = 0.38,
    sheen_p: float = -1.0,
) -> None:
    """Single-pass sculptural 1px dark rim + tight half-res optical bloom + champagne metallic sheen."""
    ys, xs = np.where(white_acc_f32 > 0.004)
    if len(xs) == 0:
        return
    H, W = dst_f32.shape[:2]
    pad = 38
    x0, x1 = max(0, int(xs.min()) - pad), min(W, int(xs.max()) + pad + 1)
    y0, y1 = max(0, int(ys.min()) - pad), min(H, int(ys.max()) + pad + 1)
    sub = white_acc_f32[y0:y1, x0:x1]

    if shadow_mul > 0.01:
        k_rim = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        rim_outline = np.clip(cv2.dilate(sub, k_rim) - sub, 0.0, 1.0)
        soft_shd = np.clip(cv2.GaussianBlur(sub, (0, 0), 5.5) * (shadow_mul * 0.78), 0.0, 0.44)
        dark = np.clip(np.maximum(rim_outline * 0.52, soft_shd), 0.0, 0.58)
        dst_f32[y0:y1, x0:x1] *= 1.0 - dark[..., None]

    if glow_mul > 0.01:
        sh, sw = sub.shape
        g1 = cv2.GaussianBlur(sub, (0, 0), 3.2) * glow_mul
        sub_lo = cv2.resize(sub, (max(4, sw // 2), max(4, sh // 2)), interpolation=cv2.INTER_AREA)
        g2 = cv2.resize(cv2.GaussianBlur(sub_lo, (0, 0), 6.0) * (glow_mul * 0.36), (sw, sh), interpolation=cv2.INTER_LINEAR)
        gl = g1 + g2
        dst_f32[y0:y1, x0:x1, 0] += gl * 0.72
        dst_f32[y0:y1, x0:x1, 1] += gl * 0.88
        dst_f32[y0:y1, x0:x1, 2] += gl * 1.04

    a = np.clip(sub, 0.0, 1.0)[..., None]
    if -0.25 <= sheen_p <= 1.25:
        sh, sw = sub.shape
        yy_s, xx_s = np.mgrid[0:sh, 0:sw].astype(np.float32)
        u_diag = (xx_s / max(1.0, float(sw)) + yy_s / max(1.0, float(sh))) * 0.5
        band = np.exp(-((u_diag - sheen_p) / 0.14) ** 2) * 0.35
        core = np.ones((sh, sw, 3), dtype=np.float32)
        core[..., 0] = 1.0 - band * 0.42
        core[..., 1] = 1.0 - band * 0.10
        core[..., 2] = 1.0 + band * 0.25
        dst_f32[y0:y1, x0:x1] = dst_f32[y0:y1, x0:x1] * (1.0 - a) + core * a
    else:
        dst_f32[y0:y1, x0:x1] = dst_f32[y0:y1, x0:x1] * (1.0 - a) + 1.0 * a


def place_and_grade(
    frame_bgr: np.ndarray,
    W: int,
    H: int,
    fx: float,
    fy: float,
    zoom: float,
    grade: str,
    safe_bot: float = 1.0,
    target_xy: Optional[Tuple[float, float]] = None,
    target_R: Optional[float] = None,
    match_r_h: float = 0.0,
    ring_ratio: float = 1.0,
    sharpen: bool = True,
) -> Tuple[np.ndarray, Tuple[float, float, float, int, int]]:
    """Precision 1:1 landmark registration & filmic luxury split-tone grading."""
    fh, fw = frame_bgr.shape[:2]
    eff_h = int(round(fh * safe_bot))
    src = frame_bgr[:eff_h, :] if eff_h < fh else frame_bgr
    sh, sw = src.shape[:2]

    tx = W * 0.5 if target_xy is None else float(target_xy[0])
    ty = H * 0.5 if target_xy is None else float(target_xy[1])
    sx_pt, sy_pt = fx * fw, min(float(sh - 2), fy * fh)

    min_s = max(
        tx / max(1.0, sx_pt),
        (W - tx) / max(1.0, sw - sx_pt),
        ty / max(1.0, sy_pt),
        (H - ty) / max(1.0, sh - sy_pt),
    )
    if match_r_h > 0.0 and target_R is not None:
        scale = max(((target_R * ring_ratio) / (match_r_h * fh)) * zoom, min_s * 1.001)
    else:
        scale = max(W / float(sw), H / float(sh)) * zoom

    bx = min(0.0, max(W - scale * sw, tx - scale * sx_pt))
    by = min(0.0, max(H - scale * sh, ty - scale * sy_pt))
    M = np.array([[scale, 0.0, bx], [0.0, scale, by]], dtype=np.float32)
    flags = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LANCZOS4
    out = cv2.warpAffine(src, M, (W, H), flags=flags, borderMode=cv2.BORDER_REPLICATE).astype(np.float32) / 255.0

    if sharpen:
        out = np.clip(out + 0.25 * (out - cv2.GaussianBlur(out, (0, 0), 1.0)), 0.0, 1.0)

    if grade == "cool":
        out = np.clip((out - 0.02) * 1.10, 0, 1) * np.array([0.98, 0.94, 0.86], dtype=np.float32)
    elif grade == "golden":
        out = np.clip((out - 0.02) * 1.09, 0, 1) * np.array([0.82, 0.93, 1.06], dtype=np.float32)
    elif grade == "heritage":
        out = np.power(np.clip((out - 0.03) * 1.06, 0, 1), 1.24) * np.array([0.74, 0.80, 0.90], dtype=np.float32)
    elif grade == "climax":
        out = np.power(np.clip((out - 0.03) * 1.10, 0, 1), 1.25) * np.array([0.80, 0.86, 0.98], dtype=np.float32)
        yy_n = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
        sky_scrim = np.clip((0.52 - yy_n) / 0.42, 0.0, 1.0)
        dusk = np.array([0.62, 0.56, 0.52], dtype=np.float32)[None, None, :]
        out = out * (1.0 - sky_scrim * (1.0 - dusk))
    else:
        out = np.clip((out - 0.02) * 1.06, 0, 1) * 0.94

    return np.clip(out, 0.0, 1.0), (scale, bx, by, fw, fh)


# ---------------------------------------------------------------------------
# Subcommand 1: doctor
# ---------------------------------------------------------------------------
def cmd_doctor(_args: argparse.Namespace) -> int:
    ok = True
    for mod in ("cv2", "numpy", "scipy", "PIL"):
        try:
            m = importlib.import_module(mod)
            print(f"[OK] python module {mod}: {getattr(m, '__version__', 'installed')}")
        except Exception as exc:
            print(f"[MISSING] python module {mod}: {exc}")
            ok = False
    for exe in ("ffmpeg", "ffprobe"):
        path = shutil.which(exe)
        if path:
            print(f"[OK] {exe}: {path}")
        else:
            print(f"[MISSING] {exe} not found on PATH")
            ok = False
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# Subcommand 2: analyze-bgm
# ---------------------------------------------------------------------------
def _load_audio_mono(audio_path: Path, sr: int = 22050) -> Tuple[np.ndarray, int]:
    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            orig_sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sw == 4:
            arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        else:
            arr = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        return arr, orig_sr
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(audio_path),
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1",
    ]
    out = subprocess.check_output(cmd)
    return np.frombuffer(out, dtype=np.float32), sr


def cmd_analyze_bgm(args: argparse.Namespace) -> int:
    audio_path = Path(args.input)
    samples, sr = _load_audio_mono(audio_path)
    duration = len(samples) / float(sr)

    hop = max(64, int(sr * 0.02))  # 20ms resolution
    win = max(128, int(sr * 0.04))
    n_frames = max(1, (len(samples) - win) // hop + 1)
    rms = np.zeros(n_frames, dtype=np.float32)
    for i in range(n_frames):
        seg = samples[i * hop : i * hop + win]
        rms[i] = float(np.sqrt(np.mean(seg * seg) + 1e-12))

    times = np.arange(n_frames, dtype=np.float32) * (hop / float(sr))
    db = 20.0 * np.log10(np.maximum(rms, 1e-6))

    # Onset flux (positive energy jumps) for beat candidates
    flux = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
    thresh = float(np.mean(flux) + 1.2 * np.std(flux))
    min_gap = max(1, int(0.32 / (hop / float(sr))))
    beats: List[float] = []
    last_i = -min_gap
    for i in range(1, n_frames - 1):
        if flux[i] > thresh and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and (i - last_i) >= min_gap:
            beats.append(round(float(times[i]), 3))
            last_i = i

    # Detect silence/breath dips (local RMS minima at least 8 dB below global median)
    med_db = float(np.median(db))
    smooth_db = np.convolve(db, np.ones(11, dtype=np.float32) / 11.0, mode="same")
    dips: List[Dict[str, float]] = []
    for i in range(15, n_frames - 15, 10):
        if smooth_db[i] < med_db - 6.0 and smooth_db[i] == np.min(smooth_db[max(0, i - 15) : min(n_frames, i + 16)]):
            dips.append({"time_s": round(float(times[i]), 3), "db": round(float(smooth_db[i]), 2)})

    # Strongest chorus climax (highest smoothed loudness window in second half, or overall)
    half_idx = int(n_frames * 0.40)
    climax_i = half_idx + int(np.argmax(smooth_db[half_idx:])) if half_idx < n_frames else int(np.argmax(smooth_db))
    est_bpm = 0.0
    if len(beats) >= 3:
        diffs = np.diff(beats)
        valid = diffs[(diffs >= 0.30) & (diffs <= 1.20)]
        if len(valid):
            est_bpm = round(60.0 / float(np.median(valid)), 2)

    report = {
        "input": str(audio_path),
        "sample_rate": sr,
        "duration_s": round(duration, 3),
        "estimated_bpm": est_bpm,
        "median_db": round(med_db, 2),
        "climax_peak": {"time_s": round(float(times[climax_i]), 3), "db": round(float(smooth_db[climax_i]), 2)},
        "breath_dips": dips[:10],
        "beat_times_s": beats,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[analyze-bgm] duration={duration:.2f}s bpm~{est_bpm} climax={report['climax_peak']['time_s']}s beats={len(beats)} -> {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 3: decompose-emblem
# ---------------------------------------------------------------------------
def _resample_polyline(pts: np.ndarray, step: float = 4.0) -> np.ndarray:
    pts = np.asarray(pts, dtype=np.float32)
    if len(pts) < 2:
        return pts
    diffs = np.diff(pts, axis=0)
    lens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(lens)])
    total = float(cum[-1])
    if total < step:
        return pts
    s_new = np.linspace(0.0, total, max(4, int(round(total / step)) + 1), dtype=np.float32)
    return np.stack([np.interp(s_new, cum, pts[:, 0]), np.interp(s_new, cum, pts[:, 1])], axis=1)


def cmd_decompose_emblem(args: argparse.Namespace) -> int:
    src_path = Path(args.input)
    out_dir = Path(args.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)

    logo = cv2.imread(str(src_path), cv2.IMREAD_UNCHANGED)
    if logo is None or logo.ndim != 3 or logo.shape[2] != 4:
        raise RuntimeError(f"Expected 4-channel RGBA PNG emblem: {src_path}")

    S = 2048
    logo2k = cv2.resize(logo, (S, S), interpolation=cv2.INTER_LANCZOS4)
    a = logo2k[..., 3]
    solid = a > 96
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    dist = np.hypot(xx - S * 0.5, yy - S * 0.5) / (S * 0.5)  # normalized radius 0..1.41

    # Detect outer ring band, middle annulus (motto/text), and inner core automatically
    m_outer_ring = solid & (dist >= 0.87) & (dist <= 1.02)
    m_annulus = solid & (dist >= 0.67) & (dist < 0.87)
    m_inner_ring = solid & (dist >= 0.56) & (dist < 0.67)
    m_core = solid & (dist < 0.56)

    # Porcelain studio medallion (ivory face + subtle top-left bevel) & pure white mask
    med = np.zeros((S, S, 4), dtype=np.uint8)
    disc_mask = np.clip((0.992 - dist) * (S * 0.35) + 0.5, 0.0, 1.0)
    rad_g = np.clip(np.hypot(xx - S * 0.44, yy - S * 0.42) / 1150.0, 0.0, 1.0)
    bg_r = np.clip(255.0 - rad_g * 14.0, 232, 255)
    bg_g = np.clip(254.0 - rad_g * 17.0, 228, 255)
    bg_b = np.clip(251.0 - rad_g * 22.0, 222, 255)
    la = a.astype(np.float32) / 255.0
    med[..., 0] = np.clip(bg_b * (1.0 - la) + logo2k[..., 0] * la, 0, 255).astype(np.uint8)
    med[..., 1] = np.clip(bg_g * (1.0 - la) + logo2k[..., 1] * la, 0, 255).astype(np.uint8)
    med[..., 2] = np.clip(bg_r * (1.0 - la) + logo2k[..., 2] * la, 0, 255).astype(np.uint8)
    med[..., 3] = np.clip(np.maximum(disc_mask * 255.0, a), 0, 255).astype(np.uint8)

    white_2k = np.zeros((S, S, 4), dtype=np.uint8)
    white_2k[..., :3] = 255
    white_2k[..., 3] = a

    cv2.imwrite(str(out_dir / "emblem_medallion_2k.png"), med)
    cv2.imwrite(str(out_dir / "emblem_white_2k.png"), white_2k)

    layers = {
        "outer_ring": m_outer_ring,
        "annulus": m_annulus,
        "inner_ring": m_inner_ring,
        "core": m_core,
    }
    paths: Dict[str, List[np.ndarray]] = {}
    meta: Dict[str, Any] = {"size": S, "layers": {}}

    qc = np.zeros((1024, 1024, 3), dtype=np.uint8)
    colors = {
        "outer_ring": (255, 255, 255),
        "annulus": (160, 230, 255),
        "inner_ring": (255, 210, 130),
        "core": (140, 255, 190),
    }
    for name, mask_b in layers.items():
        m_u8 = np.where(mask_b, a, 0).astype(np.uint8)
        cv2.imwrite(str(out_dir / f"mask_{name}.png"), m_u8)
        contours, _ = cv2.findContours((m_u8 > 64).astype(np.uint8) * 255, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        polys: List[np.ndarray] = []
        for c in contours:
            if len(c) < 6:
                continue
            pts = np.vstack([c[:, 0, :].astype(np.float32), c[0:1, 0, :].astype(np.float32)])
            rs = _resample_polyline(pts, step=4.5)
            if len(rs) >= 4:
                polys.append(rs)
                cv2.polylines(qc, [(rs * 0.5).astype(np.int32).reshape(-1, 1, 2)], False, colors[name], 1, cv2.LINE_AA)
        paths[name] = polys
        ys_m, xs_m = np.where(m_u8 > 32)
        if len(xs_m):
            r_mean = float(np.mean(dist[m_u8 > 32]))
            meta["layers"][name] = {
                "bbox": [int(xs_m.min()), int(ys_m.min()), int(xs_m.max() - xs_m.min() + 1), int(ys_m.max() - ys_m.min() + 1)],
                "mean_r_norm": round(r_mean, 4),
                "contours": len(polys),
            }
        else:
            meta["layers"][name] = {"bbox": [0, 0, 0, 0], "mean_r_norm": 0.0, "contours": 0}

    with open(out_dir / "emblem_paths.pkl", "wb") as f:
        pickle.dump(paths, f)
    (out_dir / "emblem_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    cv2.imwrite(str(out_dir / "decompose_qc.jpg"), qc, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"[decompose-emblem] Saved 2K plates, 4 masks, vector paths & QC -> {out_dir}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 4: calibrate-plate
# ---------------------------------------------------------------------------
def cmd_calibrate_plate(args: argparse.Namespace) -> int:
    src = Path(args.input)
    if src.suffix.lower() in (".mp4", ".mov", ".mkv", ".avi"):
        cap = cv2.VideoCapture(str(src))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(max(0, args.frame), max(0, n - 1)))
        ok, im = cap.read()
        cap.release()
        if not ok or im is None:
            raise RuntimeError(f"Could not read frame {args.frame} from {src}")
    else:
        im = cv2.imread(str(src), cv2.IMREAD_COLOR)
        if im is None:
            raise RuntimeError(f"Could not read image {src}")

    h, w = im.shape[:2]
    vis = im.copy()
    for x in np.linspace(0.1, 0.9, 9):
        cv2.line(vis, (int(w * x), 0), (int(w * x), h), (0, 210, 0), 1)
        cv2.putText(vis, f"{x:.1f}", (int(w * x) + 3, 24), 0, 0.65, (0, 255, 0), 2)
    for y in np.linspace(0.1, 0.9, 9):
        cv2.line(vis, (0, int(h * y)), (w, int(h * y)), (0, 210, 0), 1)
        cv2.putText(vis, f"{y:.1f}", (6, int(h * y) - 4), 0, 0.65, (0, 255, 0), 2)

    cx, cy = int(round(w * args.fx)), int(round(h * args.fy))
    cv2.line(vis, (cx - 24, cy), (cx + 24, cy), (0, 255, 255), 2)
    cv2.line(vis, (cx, cy - 24), (cx, cy + 24), (0, 255, 255), 2)
    if args.r1 > 0:
        cv2.circle(vis, (cx, cy), int(round(h * args.r1)), (0, 255, 255), 3, cv2.LINE_AA)
    if args.r2 > 0:
        cv2.circle(vis, (cx, cy), int(round(h * args.r2)), (255, 0, 255), 3, cv2.LINE_AA)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), cv2.resize(vis, (min(1280, w), int(round(min(1280, w) * h / w))), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"[calibrate-plate] ({w}x{h}) fx={args.fx} fy={args.fy} r1={args.r1} r2={args.r2} -> {out}")
    return 0


# ---------------------------------------------------------------------------
# Generic Storyboard Renderer (preview & render)
# ---------------------------------------------------------------------------
class GenericStoryboardRenderer:
    def __init__(self, cfg: Dict[str, Any], base_dir: Path):
        self.cfg = cfg
        self.base_dir = base_dir
        self.W = int(cfg.get("width", 1920))
        self.H = int(cfg.get("height", 1080))
        self.fps = int(cfg.get("fps", 25))
        self.duration = float(cfg.get("duration", 16.0))
        self.total_frames = int(round(self.fps * self.duration))
        self.base_R = float(cfg.get("base_radius", self.H * 0.28))
        self.fin_R = float(cfg.get("finale_radius", self.H * 0.21))
        self.fin_cy = self.H * float(cfg.get("finale_cy_ratio", 0.365))
        self.shots = cfg["shots"]
        self.locks = cfg.get("ring_lock_times", {})

        emb_dir = self._resolve(cfg["emblem_dir"])
        self.med_2k = cv2.imread(str(emb_dir / "emblem_medallion_2k.png"), cv2.IMREAD_UNCHANGED)
        self.core_mask = cv2.imread(str(emb_dir / "mask_core.png"), cv2.IMREAD_GRAYSCALE)
        self.annulus_mask = cv2.imread(str(emb_dir / "mask_annulus.png"), cv2.IMREAD_GRAYSCALE)
        assert self.med_2k is not None, f"Missing emblem_medallion_2k.png in {emb_dir}"

        self.images: Dict[str, np.ndarray] = {}
        for sh in self.shots:
            s = sh.get("src")
            if s and sh.get("type", "image") == "image":
                p = self._resolve(s)
                im = cv2.imread(str(p), cv2.IMREAD_COLOR)
                if im is None:
                    raise RuntimeError(f"Missing plate image: {p}")
                self.images[s] = im

        yy, xx = np.mgrid[0 : self.H, 0 : self.W].astype(np.float32)
        self.xx, self.yy = xx, yy
        r_vig = np.hypot((xx - self.W * 0.5) / (self.W * 0.58), (yy - self.H * 0.5) / (self.H * 0.58))
        self.vig = np.clip(1.0 - 0.48 * np.power(np.clip(r_vig - 0.50, 0.0, 1.5), 1.6), 0.28, 1.0)[..., None]

        rng = np.random.default_rng(2026)
        max_r = math.hypot(self.W, self.H) * 0.60
        self.trails = [
            (
                self.base_R * 0.90 + (rng.random() ** 0.85) * (max_r - self.base_R * 0.90),
                rng.random() * 6.28,
                0.22 + rng.random() * 0.55,
                (1.5 + rng.random() * 2.5),
                1 if rng.random() < 0.65 else 2,
                0.30 + rng.random() * 0.65,
            )
            for _ in range(160)
        ]
        self.embers = [
            (rng.random() * 2 * math.pi, 160.0 + rng.random() * 540.0, 1.4 + rng.random() * 2.8)
            for _ in range(90)
        ]
        self.finale_text = self._build_finale_text(
            str(cfg.get("finale_title", "")), str(cfg.get("finale_subtitle", ""))
        )

    def _resolve(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else (self.base_dir / p)

    def _build_finale_text(self, title: str, subtitle: str) -> np.ndarray:
        im = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        font_candidates = [
            r"C:\Windows\Fonts\STZHONGS.TTF",
            r"C:\Windows\Fonts\georgia.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        ]
        fp = next((p for p in font_candidates if os.path.exists(p)), None)
        f1 = ImageFont.truetype(fp, int(self.H * 0.038)) if fp else ImageFont.load_default()
        f2 = ImageFont.truetype(fp, int(self.H * 0.019)) if fp else ImageFont.load_default()
        for txt, fnt, y_r, fill in [
            (title, f1, 0.72, (255, 248, 236, 255)),
            (subtitle, f2, 0.79, (232, 202, 166, 230)),
        ]:
            if not txt:
                continue
            bb = draw.textbbox((0, 0), txt, font=fnt)
            tw = bb[2] - bb[0]
            draw.text(((self.W - tw) * 0.5, int(self.H * y_r)), txt, font=fnt, fill=fill)
        return cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)

    def _render_bg(self, sh: Dict[str, Any], t: float, cx: float, cy: float, R: float) -> np.ndarray:
        t0, t1 = float(sh["t0"]), float(sh["t1"])
        u = clamp((t - t0) / max(1e-6, t1 - t0))
        if sh.get("type") == "studio_finale":
            r = np.hypot((self.xx - cx) / (self.W * 0.45), (self.yy - cy) / (self.W * 0.45))
            glow = np.exp(-(r ** 1.6) * 3.0)
            img = np.zeros((self.H, self.W, 3), dtype=np.float32)
            img[..., 0] = 0.02 + glow * 0.08
            img[..., 1] = 0.015 + glow * 0.03
            img[..., 2] = 0.03 + glow * 0.24
            return np.clip(img, 0.0, 1.0)

        zoom = eval_silky_zoom(sh.get("zoom_mode", "linear"), u, float(sh.get("z0", 1.0)), float(sh.get("z1", 1.04)))
        img, xform = place_and_grade(
            self.images[sh["src"]],
            self.W,
            self.H,
            float(sh.get("fx", 0.5)),
            float(sh.get("fy", 0.5)),
            zoom,
            str(sh.get("grade", "cool")),
            safe_bot=float(sh.get("safe_bot", 1.0)),
            target_xy=(cx, cy),
            target_R=R,
            match_r_h=float(sh.get("match_r_h", 0.0)),
            ring_ratio=float(sh.get("ring_ratio", 1.0)),
        )
        vfx = set(sh.get("vfx", []))
        if "star_trails" in vfx:
            layer = np.zeros((self.H, self.W, 3), dtype=np.uint8)
            for rr, a0, alen, spd, lw, al in self.trails:
                ad = math.degrees(a0 + t * spd)
                c = (int(240 * al), int(215 * al), int(180 * al))
                cv2.ellipse(layer, (int(cx), int(cy)), (int(rr), int(rr)), 0.0, ad, ad + math.degrees(alen), c, lw, cv2.LINE_AA)
            img = np.clip(img + (layer.astype(np.float32) / 255.0) * 0.55, 0.0, 1.0)
        if "water_ripples" in vfx:
            wy = float(sh.get("waterline_norm", 0.52)) * xform[4] * xform[0] + xform[2]
            img = apply_water_ripples(img, wy, t)
        if "jiangnan_rain" in vfx:
            wy = float(sh.get("waterline_norm", 0.52)) * xform[4] * xform[0] + xform[2]
            img = apply_jiangnan_rain_and_splashes(img, wy, t, intensity=1.0)
        if "radial_ripples" in vfx:
            img = apply_radial_pond_ripples(img, cx, cy, R, t)
        if "god_rays" in vfx:
            img = apply_volumetric_god_rays(img, (cx, cy - R * 0.25), t, strength=0.22, warm=True)
        if sh.get("dof", False):
            rack_p = 1.0 - ease_out_cubic(inv_lerp(t0, t0 + 0.24, t))
            img = apply_cinema_lens_dof(img, cx, cy, R, rack_p)
        return np.clip(img * self.vig, 0.0, 1.0)

    def render_frame(self, frame_idx: int) -> np.ndarray:
        t = frame_idx / float(self.fps)
        shot_idx = len(self.shots) - 1
        for i, sh in enumerate(self.shots):
            if float(sh["t0"]) <= t < float(sh["t1"]):
                shot_idx = i
                break
        sh = self.shots[shot_idx]

        t_os = float(self.locks.get("outer_start", 0.5))
        t_ol = float(self.locks.get("outer_lock", self.duration * 0.32))
        t_otl = float(self.locks.get("outer_thin_lock", self.duration * 0.42))
        t_il = float(self.locks.get("inner_lock", self.duration * 0.55))
        t_clx = float(self.locks.get("climax", self.duration * 0.68))
        t_cs = float(self.locks.get("color_morph_start", self.duration * 0.76))
        t_ce = float(self.locks.get("color_morph_end", self.duration * 0.84))
        t_fs = float(self.locks.get("finale_start", self.duration * 0.85))

        fin_b = ease_in_out_cubic(inv_lerp(t_fs, t_fs + 1.0, t))
        cx = self.W * 0.5
        cy = lerp(self.H * 0.5, self.fin_cy, fin_b)
        R = lerp(self.base_R, self.fin_R, fin_b)

        img = self._render_bg(sh, t, cx, cy, R)
        # 4-frame luminous optical dissolve between poetic shots
        if shot_idx > 0 and (t - float(sh["t0"])) < 0.16 and abs(float(sh["t0"]) - t_clx) > 0.05:
            prev = self.shots[shot_idx - 1]
            dw = ease_in_out_cubic((t - float(sh["t0"])) / 0.16)
            img = self._render_bg(prev, float(prev["t1"]) - 0.001, cx, cy, R) * (1.0 - dw) + img * dw

        color_mix = ease_in_out_cubic(inv_lerp(t_cs, t_ce, t))
        if t >= t_os and color_mix < 0.999:
            sa = 1.0 - color_mix * 0.95
            white_acc = np.zeros((self.H, self.W), dtype=np.float32)
            pearl_tips: List[Tuple[float, float, float]] = []

            h_out = lerp(0.0, 180.0, inv_lerp(t_os, t_ol, t))
            for pt in stamp_dual_hairline_ring(white_acc, cx, cy, R * 0.972, 4.2, -90.0, h_out, sa):
                pearl_tips.append((pt[0], pt[1], 1.15 * sa))
            draw_arc_stardust_wake(img, cx, cy, R * 0.972, -90.0, h_out, t, strength=0.85 * sa)

            if t >= t_ol:
                h_ot = lerp(0.0, 180.0, ease_out_cubic(inv_lerp(t_ol, t_otl, t)))
                for pt in stamp_dual_hairline_ring(white_acc, cx, cy, R * 0.916, 1.9, 90.0, h_ot, sa):
                    pearl_tips.append((pt[0], pt[1], 0.90 * sa))

            if t >= t_otl:
                h_in = lerp(0.0, 180.0, ease_out_cubic(inv_lerp(t_otl, t_il, t)))
                for pt in stamp_dual_hairline_ring(white_acc, cx, cy, R * 0.654, 3.2, -90.0, h_in, sa):
                    pearl_tips.append((pt[0], pt[1], 1.00 * sa))
                stamp_dual_hairline_ring(white_acc, cx, cy, R * 0.596, 1.5, 90.0, h_in, sa)

            # Optional physical scene-to-stroke convergence demo
            if sh.get("morph_style") == "arch_converge":
                mp = inv_lerp(float(sh["t0"]), float(sh["t0"]) + 1.0, t)
                ts = np.linspace(0.0, 1.0, 20, dtype=np.float32)
                ribbons = [
                    (
                        np.stack([lerp(cx, self.W * 0.28, ts), lerp(cy - R * 0.4, self.H * 0.88, ts)], axis=1),
                        np.stack([cx - R * 0.22 * ts, cy - R * 0.25 + R * 0.50 * ts], axis=1),
                    ),
                    (
                        np.stack([lerp(cx, self.W * 0.72, ts), lerp(cy - R * 0.4, self.H * 0.88, ts)], axis=1),
                        np.stack([cx + R * 0.22 * ts, cy - R * 0.25 + R * 0.50 * ts], axis=1),
                    ),
                ]
                draw_scene_morph_ribbons(img, ribbons, mp)

            # Reveal official core & annulus masks cleanly
            diam = max(16, int(round(R * 2.0 / 2.0) * 2))
            ex0, ey0 = int(round(cx - diam * 0.5)), int(round(cy - diam * 0.5))
            for mask_src, ts_m, te_m in [(self.core_mask, t_il, t_clx - 0.4), (self.annulus_mask, t_clx - 0.6, t_clx)]:
                if mask_src is not None and t >= ts_m:
                    a_m = ease_out_cubic(inv_lerp(ts_m, te_m, t)) * sa
                    rs = cv2.resize(mask_src, (diam, diam), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
                    dx0, dy0 = max(0, ex0), max(0, ey0)
                    dx1, dy1 = min(self.W, ex0 + diam), min(self.H, ey0 + diam)
                    if dx0 < dx1 and dy0 < dy1:
                        np.maximum(
                            white_acc[dy0:dy1, dx0:dx1],
                            rs[dy0 - ey0 : dy1 - ey0, dx0 - ex0 : dx1 - ex0] * a_m,
                            out=white_acc[dy0:dy1, dx0:dx1],
                        )

            sheen = inv_lerp(t_ol, t_ol + 0.9, t) if t_ol <= t <= t_ol + 0.9 else -1.0
            composite_liquid_platinum_emblem(img, white_acc, glow_mul=(0.72 if abs(t - t_clx) < 0.8 else 0.34), shadow_mul=0.38, sheen_p=sheen)
            for ptx, pty, pst in pearl_tips:
                add_pearl_tip(img, ptx, pty, strength=pst, t=t)
            for gt, gx_o, gy_o, ga in [(t_ol, 0.0, R * 0.972, 1.35), (t_il, 0.0, R * 0.654, 1.15), (t_clx, 0.0, 0.0, 1.65)]:
                if abs(t - gt) < 0.38:
                    add_audi_diamond_glint(img, cx + gx_o, cy + gy_o, strength=math.exp(-abs(t - gt) * 8.5) * ga * sa, t=t, anamorphic_wide=(gt == t_clx))

        # Full-color sculpted official medallion ONLY in studio finale
        if t >= t_cs:
            diam = max(16, int(round(R * 2.0 / 2.0) * 2))
            med_rs = cv2.resize(self.med_2k, (diam, diam), interpolation=cv2.INTER_AREA)
            ex0, ey0 = int(round(cx - diam * 0.5)), int(round(cy - diam * 0.5))
            dx0, dy0 = max(0, ex0), max(0, ey0)
            dx1, dy1 = min(self.W, ex0 + diam), min(self.H, ey0 + diam)
            if dx0 < dx1 and dy0 < dy1:
                patch = med_rs[dy0 - ey0 : dy1 - ey0, dx0 - ex0 : dx1 - ex0]
                a_p = (patch[..., 3:4].astype(np.float32) / 255.0) * color_mix
                img[dy0:dy1, dx0:dx1] = img[dy0:dy1, dx0:dx1] * (1.0 - a_p) + (patch[..., :3].astype(np.float32) / 255.0) * a_p

        if fin_b > 0.02:
            # Twin opposing comets & tracked typography
            orb1, orb2 = -math.pi * 0.35 + (t - t_fs) * 1.15, math.pi * 0.65 - (t - t_fs) * 0.78
            add_audi_diamond_glint(img, cx + math.cos(orb1) * R * 1.24, cy + math.sin(orb1) * R * 1.24, strength=0.75 * fin_b, t=t)
            add_pearl_tip(img, cx + math.cos(orb2) * R * 1.54, cy + math.sin(orb2) * R * 1.54, strength=0.85 * fin_b, t=t)
            ta = (self.finale_text[..., 3:4].astype(np.float32) / 255.0) * fin_b
            img = img * (1.0 - ta) + (self.finale_text[..., :3].astype(np.float32) / 255.0) * ta

        f_in = ease_out_cubic(inv_lerp(0.0, 0.25, t))
        f_out = 1.0 - ease_in_cubic(inv_lerp(max(0.0, self.duration - 0.65), self.duration, t))
        return np.clip(img * (f_in * f_out) * 255.0 + 0.5, 0, 255).astype(np.uint8)


def cmd_preview(args: argparse.Namespace) -> int:
    sb_path = Path(args.storyboard)
    cfg = json.loads(sb_path.read_text(encoding="utf-8"))
    ren = GenericStoryboardRenderer(cfg, sb_path.parent)
    cols, rows = 4, 4
    n_cells = cols * rows
    tw, th = 480, int(round(480 * ren.H / ren.W))
    cells = []
    for i in range(n_cells):
        ts = ren.duration * (i + 0.35) / n_cells
        fr = ren.render_frame(min(ren.total_frames - 1, int(round(ts * ren.fps))))
        sm = cv2.resize(fr, (tw, th), interpolation=cv2.INTER_AREA)
        cv2.putText(sm, f"{ts:.2f}s", (8, 24), 0, 0.68, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(sm, f"{ts:.2f}s", (8, 24), 0, 0.68, (0, 255, 255), 1, cv2.LINE_AA)
        cells.append(sm)
    grid = np.vstack([np.hstack(cells[r * cols : (r + 1) * cols]) for r in range(rows)])
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), grid, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"[preview] Saved 16-frame QC grid -> {out}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    sb_path = Path(args.storyboard)
    cfg = json.loads(sb_path.read_text(encoding="utf-8"))
    ren = GenericStoryboardRenderer(cfg, sb_path.parent)
    out_mp4 = Path(args.output)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{ren.W}x{ren.H}", "-r", str(ren.fps), "-i", "pipe:0",
    ]
    bgm = cfg.get("bgm_path")
    if bgm:
        bgm_p = ren._resolve(bgm)
        if bgm_p.is_file():
            cmd += ["-i", str(bgm_p), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest"]
    cmd += [
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
        "-crf", str(args.crf), "-preset", args.preset, "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(out_mp4),
    ]

    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for f in range(ren.total_frames):
        proc.stdin.write(ren.render_frame(f).tobytes())
        if f == 0 or (f + 1) % max(1, ren.fps * 2) == 0 or f + 1 == ren.total_frames:
            print(f"[render] frame {f + 1}/{ren.total_frames} ({time.time() - t0:.1f}s)", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")
    print(f"[render] DONE -> {out_mp4} ({out_mp4.stat().st_size / 1048576:.2f} MB)")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    mp4 = Path(args.input)
    probe = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,pix_fmt,sample_rate,channels",
        "-of", "json", str(mp4),
    ]).decode("utf-8")
    info = json.loads(probe)
    print(json.dumps(info, indent=2))

    cap = cv2.VideoCapture(str(mp4))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    tw, th = 480, int(round(480 * h / max(1, w)))
    cells = []
    for i in range(16):
        fi = min(max(0, n - 1), int(round((i + 0.35) * n / 16.0)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, fr = cap.read()
        if not ok or fr is None:
            raise RuntimeError(f"Failed decoding frame {fi}/{n} from {mp4}")
        sm = cv2.resize(fr, (tw, th), interpolation=cv2.INTER_AREA)
        cv2.putText(sm, f"f={fi}", (8, 24), 0, 0.68, (0, 255, 255), 2, cv2.LINE_AA)
        cells.append(sm)
    cap.release()
    grid = np.vstack([np.hstack(cells[r * 4 : (r + 1) * 4]) for r in range(4)])
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), grid, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"[verify] Decoded {n} frames ({w}x{h}) cleanly -> {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Nature or Nothing Imitation Skill Pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Check Python packages and FFmpeg/ffprobe")

    p_bgm = sub.add_parser("analyze-bgm", help="Extract beat grid, breath dips, and chorus peak")
    p_bgm.add_argument("input")
    p_bgm.add_argument("--out", required=True)

    p_dec = sub.add_parser("decompose-emblem", help="Decompose official RGBA circular emblem to 2K layers & vectors")
    p_dec.add_argument("input")
    p_dec.add_argument("outdir")

    p_cal = sub.add_parser("calibrate-plate", help="Overlay coordinate ruler & circle radii on image/video frame")
    p_cal.add_argument("input")
    p_cal.add_argument("output")
    p_cal.add_argument("--frame", type=int, default=0)
    p_cal.add_argument("--fx", type=float, default=0.5)
    p_cal.add_argument("--fy", type=float, default=0.5)
    p_cal.add_argument("--r1", type=float, default=0.28)
    p_cal.add_argument("--r2", type=float, default=0.0)

    p_pre = sub.add_parser("preview", help="Render 16-frame preview QC grid from storyboard JSON")
    p_pre.add_argument("storyboard")
    p_pre.add_argument("output")

    p_ren = sub.add_parser("render", help="Render final MP4 via FFmpeg stdin pipe")
    p_ren.add_argument("storyboard")
    p_ren.add_argument("output")
    p_ren.add_argument("--crf", type=int, default=14)
    p_ren.add_argument("--preset", default="medium")

    p_ver = sub.add_parser("verify", help="ffprobe & reverse-decode QC verification sheet")
    p_ver.add_argument("input")
    p_ver.add_argument("output")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    dispatch = {
        "doctor": cmd_doctor,
        "analyze-bgm": cmd_analyze_bgm,
        "decompose-emblem": cmd_decompose_emblem,
        "calibrate-plate": cmd_calibrate_plate,
        "preview": cmd_preview,
        "render": cmd_render,
        "verify": cmd_verify,
    }
    return dispatch[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())

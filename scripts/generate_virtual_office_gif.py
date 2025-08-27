#!/usr/bin/env python3
"""
Generate an animated GIF visualizing a "virtual office" of interacting services
and bio‑genomics pathways with animated message pulses.

Output: assets/virtual-office.gif

Usage:
  python scripts/generate_virtual_office_gif.py --out assets/virtual-office.gif \
      --width 1280 --height 720 --fps 15 --seconds 6

Dependencies: pillow, imageio, numpy
"""
from __future__ import annotations

import os
import math
import argparse
from dataclasses import dataclass
from typing import Tuple, List, Dict

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio.v2 as imageio


Color = Tuple[int, int, int]


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp2(a: Tuple[float, float], b: Tuple[float, float], t: float) -> Tuple[float, float]:
    return (lerp(a[0], b[0], t), lerp(a[1], b[1], t))


@dataclass
class Node:
    key: str
    label: str
    pos: Tuple[float, float]  # normalized [0,1] coords
    radius: int
    color: Color
    group: str


@dataclass
class Edge:
    src: str
    dst: str
    color: Color
    width: int = 3
    bidir: bool = False
    phase: float = 0.0  # initial phase for pulse animation


BACKGROUND: Color = (10, 14, 23)
TEXT: Color = (235, 241, 255)
MUTED: Color = (120, 135, 160)

# Accent palette (neon-ish)
CYAN: Color = (0, 210, 255)
MAGENTA: Color = (255, 80, 180)
LIME: Color = (110, 255, 110)
AMBER: Color = (255, 190, 70)
VIOLET: Color = (160, 140, 255)


def load_font(size: int) -> ImageFont.ImageFont:
    # Try to load a nicer sans font if available; fall back to default.
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/SFNS.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def draw_glow_circle(draw: ImageDraw.ImageDraw, center: Tuple[int, int], r: int, color: Color):
    # Simple glow by drawing multiple concentric circles with decreasing alpha
    cx, cy = center
    for i, alpha, scale in [
        (0, 60, 1.9),
        (1, 90, 1.5),
        (2, 130, 1.2),
    ]:
        rr = int(r * scale)
        box = [cx - rr, cy - rr, cx + rr, cy + rr]
        draw.ellipse(box, fill=(*color, alpha))


def draw_node(draw: ImageDraw.ImageDraw, center: Tuple[int, int], r: int, color: Color, label: str, font: ImageFont.ImageFont):
    cx, cy = center
    # Glow
    draw_glow_circle(draw, center, r, color)
    # Core node
    box = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(box, fill=(*color, 255))
    # Inner ring
    inner = [cx - (r - 6), cy - (r - 6), cx + (r - 6), cy + (r - 6)]
    draw.ellipse(inner, outline=(20, 26, 40, 255), width=3)
    # Label with pill background and stroke for legibility
    bbox = draw.textbbox((0, 0), label, font=font, stroke_width=2)
    tw, th = bbox[2], bbox[3]
    pad_x, pad_y = 10, 6
    lx = cx - tw // 2 - pad_x
    ly = cy + r + 10
    pill = [lx, ly, lx + tw + 2 * pad_x, ly + th + 2 * pad_y]
    # Opaque pill improves palette quantization for GIF
    draw.rounded_rectangle(pill, radius=10, fill=(12, 16, 26, 255))
    draw.text((lx + pad_x, ly + pad_y), label, fill=(255,255,255,255), font=font, stroke_width=3, stroke_fill=(0, 0, 0, 255))


def draw_room(draw: ImageDraw.ImageDraw, rect: Tuple[int, int, int, int], title: str, color: Color, font: ImageFont.ImageFont):
    x0, y0, x1, y1 = rect
    # Room background with subtle tint
    draw.rounded_rectangle(rect, radius=16, fill=(20, 26, 40, 110), outline=(*color, 200), width=3)
    # Title bar
    tb = [x0 + 14, y0 + 10, x1 - 14, y0 + 42]
    draw.rounded_rectangle(tb, radius=10, fill=(20, 26, 40, 200))
    draw.text((tb[0] + 12, tb[1] + 6), title, fill=(*color, 255), font=font, stroke_width=2, stroke_fill=(0,0,0,255))


def draw_edge(draw: ImageDraw.ImageDraw, a: Tuple[int, int], b: Tuple[int, int], color: Color, width: int):
    # Underlay
    draw.line([a, b], fill=(60, 75, 100, 140), width=width + 4)
    # Accent line
    draw.line([a, b], fill=(*color, 230), width=width)


def draw_pulse(draw: ImageDraw.ImageDraw, a: Tuple[int, int], b: Tuple[int, int], t: float, color: Color):
    # Position along the segment a->b
    x = int(lerp(a[0], b[0], t))
    y = int(lerp(a[1], b[1], t))
    r = 7
    draw_glow_circle(draw, (x, y), r, color)
    draw.ellipse([x - r, y - r, x + r, y + r], fill=(*color, 255))


def build_scene() -> Tuple[Dict[str, Node], List[Edge]]:
    # Define nodes in normalized coordinates to scale with canvas
    nodes = {
        # Virtual Office cluster (left)
        "ingest": Node("ingest", "Data Ingest", (0.17, 0.28), 28, CYAN, "office"),
        "qc": Node("qc", "QC", (0.30, 0.22), 26, AMBER, "office"),
        "analysis": Node("analysis", "Analysis", (0.22, 0.45), 32, VIOLET, "office"),
        "model": Node("model", "Modeling", (0.33, 0.52), 28, MAGENTA, "office"),
        "report": Node("report", "Reporting", (0.18, 0.62), 28, LIME, "office"),

        # Bio‑genomics Pathways (center)
        "align": Node("align", "Alignment", (0.52, 0.30), 30, CYAN, "pathways"),
        "varcall": Node("varcall", "Variant Calling", (0.60, 0.45), 30, AMBER, "pathways"),
        "annot": Node("annot", "Annotation", (0.50, 0.60), 30, MAGENTA, "pathways"),
        "qc2": Node("qc2", "QC/Stats", (0.66, 0.30), 26, LIME, "pathways"),

        # Shared Services (right)
        "orchestrator": Node("orchestrator", "Workflow Orchestrator", (0.82, 0.25), 28, CYAN, "services"),
        "datalake": Node("datalake", "Data Lake", (0.82, 0.45), 32, VIOLET, "services"),
        "compute": Node("compute", "Compute", (0.82, 0.62), 28, LIME, "services"),
        "security": Node("security", "Security/Policy", (0.70, 0.72), 26, AMBER, "services"),
        "agent": Node("agent", "LLM Agent", (0.70, 0.15), 26, MAGENTA, "services"),
    }

    edges = [
        # Office -> Pathways
        Edge("ingest", "align", CYAN, width=3, bidir=True, phase=0.0),
        Edge("qc", "qc2", LIME, width=3, bidir=True, phase=0.2),
        Edge("analysis", "varcall", VIOLET, width=3, bidir=True, phase=0.35),
        Edge("model", "annot", MAGENTA, width=3, bidir=True, phase=0.55),
        Edge("report", "annot", AMBER, width=3, bidir=True, phase=0.75),

        # Pathways <-> Services
        Edge("align", "orchestrator", CYAN, width=3, bidir=True, phase=0.1),
        Edge("varcall", "datalake", AMBER, width=3, bidir=True, phase=0.3),
        Edge("annot", "compute", MAGENTA, width=3, bidir=True, phase=0.5),
        Edge("qc2", "security", LIME, width=3, bidir=True, phase=0.7),

        # Agent oversight
        Edge("agent", "orchestrator", MAGENTA, width=3, bidir=True, phase=0.2),
        Edge("agent", "analysis", MAGENTA, width=3, bidir=True, phase=0.6),
    ]

    return nodes, edges


def draw_frame(t: float, W: int, H: int, nodes: Dict[str, Node], edges: List[Edge], fonts: Dict[str, ImageFont.ImageFont], offset_y: int = 0) -> Image.Image:
    # RGBA canvas
    img = Image.new("RGBA", (W, H), BACKGROUND + (255,))
    draw = ImageDraw.Draw(img, "RGBA")

    # Rooms
    pad = 20
    room_title_font = fonts["room"]
    # Apply vertical offset to move content down when needed
    office_rect = (pad, pad + 40 + offset_y, int(W * 0.42), H - pad)
    pathways_rect = (int(W * 0.42) + pad, int(H * 0.12) + offset_y, int(W * 0.70), int(H * 0.82) + offset_y)
    services_rect = (int(W * 0.70) + pad, pad + 40 + offset_y, W - pad, H - pad)
    draw_room(draw, office_rect, "Virtual Office", CYAN, room_title_font)
    draw_room(draw, pathways_rect, "Bio‑Genomics Pathways", AMBER, room_title_font)
    draw_room(draw, services_rect, "Shared Services", VIOLET, room_title_font)

    # Convert normalized positions to pixels
    def to_px(p):
        return (int(p[0] * W), int(p[1] * H) + offset_y)

    # Edges first (so nodes render on top)
    for e in edges:
        a = to_px(nodes[e.src].pos)
        b = to_px(nodes[e.dst].pos)
        draw_edge(draw, a, b, e.color, e.width)

    # Pulses along edges
    speed = 0.6  # cycles per second
    for e in edges:
        a = to_px(nodes[e.src].pos)
        b = to_px(nodes[e.dst].pos)
        # one or two pulses per edge
        phases = [e.phase, (e.phase + 0.45) % 1.0]
        for ph in phases:
            tt = (t * speed + ph) % 1.0
            draw_pulse(draw, a, b, tt, e.color)
            if e.bidir:
                draw_pulse(draw, b, a, (tt + 0.25) % 1.0, e.color)

    # Nodes
    node_font = fonts["node"]
    for n in nodes.values():
        center = to_px(n.pos)
        draw_node(draw, center, n.radius, n.color, n.label, node_font)

    # Header / legend
    title = "Virtual Office for Bio‑Genomics"
    # Keep title anchored near the top of the content region
    draw.text((pad, 8 + offset_y), title, fill=(255,255,255,255), font=fonts["title"], stroke_width=3, stroke_fill=(0,0,0,255)) 
    legend = [
        (CYAN, "Data/Control Flow"),
        (MAGENTA, "Agent/Reasoning"),
        (LIME, "Quality/Security"),
        (AMBER, "Results/Artifacts"),
    ]
    # Legend box (smaller, tighter to top‑right)
    lbw, lbh = 260, 96
    lbx = W - lbw - 16
    lby = 8 + offset_y
    draw.rounded_rectangle([lbx, lby, lbx + lbw, lby + lbh], radius=10, fill=(12, 16, 26, 200))
    lx, ly = lbx + 10, lby + 8
    for color, label in legend:
        # Smaller swatch and tighter spacing
        draw.rectangle([lx, ly + 3, lx + 18, ly + 19], fill=(*color, 235))
        draw.text((lx + 26, ly + 1), label, fill=(255,255,255,255), font=fonts["legend"], stroke_width=1, stroke_fill=(0,0,0,255))
        ly += 22

    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="assets/virtual-office.gif", help="output GIF path")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--seconds", type=float, default=6.0)
    ap.add_argument("--font-scale", type=float, default=1.2, help="scale font sizes for better legibility")
    ap.add_argument("--supersample", type=int, default=1, help="render at N× resolution then downscale")
    ap.add_argument("--format", choices=["gif","mp4"], default="gif", help="output format; mp4 yields the sharpest text")
    ap.add_argument("--content-offset-y", type=int, default=0, help="push all content down by N pixels (adds top padding)")
    args = ap.parse_args()

    W, H = args.width, args.height
    fps = args.fps
    frames = int(args.seconds * fps)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    # Handle supersampling for sharper downscaling
    SS = max(1, int(args.supersample))
    RW, RH = W * SS, H * SS

    # Fonts (scaled)
    fs = max(1.0, float(args.font_scale)) * SS
    fonts = {
        "title": load_font(int(28 * fs)),
        "room": load_font(int(22 * fs)),
        "node": load_font(int(18 * fs)),
        # Slightly smaller legend font for a lighter footprint
        "legend": load_font(int(14 * fs)),
    }

    nodes, edges = build_scene()

    imgs: List[Image.Image] = []
    for i in range(frames):
        t = i / fps
        img = draw_frame(t, RW, RH, nodes, edges, fonts, offset_y=int(args.content_offset_y) * SS)
        if SS > 1:
            img = img.resize((W, H), resample=Image.Resampling.LANCZOS)
        imgs.append(img)

    # Convert to numpy arrays for imageio
    if args.format == "gif" or args.out.lower().endswith(".gif"):
        # Quantize with no dithering for crisper text
        qframes = []
        for im in imgs:
            rgb = im.convert("RGB")
            q = rgb.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            qframes.append(q)
        duration_ms = int(1000 / fps)
        qframes[0].save(
            args.out,
            save_all=True,
            append_images=qframes[1:],
            loop=0,
            duration=duration_ms,
            disposal=2,
            optimize=False,
        )
    else:
        # MP4 output via ffmpeg writer for maximum text sharpness
        out_mp4 = args.out if args.out.lower().endswith(".mp4") else args.out + ".mp4"
        try:
            writer = imageio.get_writer(out_mp4, fps=fps, codec="libx264")
            try:
                for im in imgs:
                    writer.append_data(np.array(im.convert("RGB")))
            finally:
                writer.close()
        except Exception as e:
            # Graceful fallback with guidance
            print("[warn] MP4 write failed (", e, ") — ensure imageio-ffmpeg is installed and ffmpeg available.")
            print("[warn] Falling back to GIF output.")
            qframes = []
            for im in imgs:
                rgb = im.convert("RGB")
                q = rgb.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
                qframes.append(q)
            duration_ms = int(1000 / fps)
            qframes[0].save(
                args.out if args.out.lower().endswith(".gif") else args.out + ".gif",
                save_all=True,
                append_images=qframes[1:],
                loop=0,
                duration=duration_ms,
                disposal=2,
                optimize=False,
            )
    print(f"Wrote {args.out} ({frames} frames @ {fps} fps)")


if __name__ == "__main__":
    main()

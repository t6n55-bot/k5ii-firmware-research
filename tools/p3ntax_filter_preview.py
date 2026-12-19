#!/usr/bin/env python3
"""p3ntax_filter_preview.py — offline visualizer for candidate Digital Filter color/tone looks.

Applies a 3x3 Q8 color matrix (+ an optional, APPROXIMATED tone curve) to an ordinary JPEG and
produces side-by-side original/modified previews, so we can *see* candidate K-5 II Digital Filter
coefficient adjustments without the camera. Offline; reads/writes only the files you give it.

HONEST SCOPE — read this:
  • VERIFIED (from firmware RE): the Digital Filter look engine uses a **3x3 Q8 color matrix**
    (`0x100` = 1.0) — this tool's matrix math matches that operator form, and the camera's
    strength parameter selects an intensity multiplier (the 17x u16 LUT @0x107bc004, Task A).
  • APPROXIMATED (NOT verified): the camera's working color space, demosaic, gamma/transfer,
    exact per-filter matrices, and the hardware-ISP apply order. This tool applies the matrix in
    the 8-bit sRGB domain and uses a *parametric* tone curve that is NOT derived from firmware.
  ⇒ This is a design/visualization aid for candidate looks. It is **NOT a pixel-exact K-5 II
    render** and does not claim to be.

Usage:
  python3 p3ntax_filter_preview.py IN.jpg --look cross --out OUT.jpg --sidebyside SBS.png
  python3 p3ntax_filter_preview.py IN.jpg --matrix "1.1,-0.05,-0.05; -0.05,1.05,0; 0,-0.1,1.1" \
        --gamma 1.1 --lift 8 --out OUT.jpg
  Looks: identity, cross, monotone, warm, cool  (see LOOKS below)
"""
import sys, argparse
import numpy as np
from PIL import Image

# Built-in example "looks" — ILLUSTRATIVE (not extracted per-filter from firmware).
# matrix rows are output R,G,B as linear combos of input R,G,B (Q1.0; 1.0 = unity).
LOOKS = {
    "identity":  dict(matrix=[[1,0,0],[0,1,0],[0,0,1]], gamma=1.0, lift=0, mono=False),
    # cross-process-ish: push greens/teal into shadows, warm highlights (off-diagonal mixing,
    # in the spirit of the firmware Q8 matrices with +/-0x21 off-diagonals ~ +/-0.13)
    "cross":     dict(matrix=[[1.10,0.00,-0.10],[-0.08,1.08,0.00],[0.00,0.13,0.95]], gamma=1.05, lift=10, mono=False),
    "warm":      dict(matrix=[[1.08,0.02,0.00],[0.00,1.0,0.0],[0.00,0.00,0.92]], gamma=1.0, lift=0, mono=False),
    "cool":      dict(matrix=[[0.94,0.00,0.04],[0.00,1.0,0.0],[0.03,0.02,1.08]], gamma=1.0, lift=0, mono=False),
    "monotone":  dict(matrix=[[1,0,0],[0,1,0],[0,0,1]], gamma=1.0, lift=0, mono=True, tone=(1.02,0.98,0.90)),
    # --- YCbCr-domain looks (VERIFIED color space; op coefficients approximated) ---
    "vivid":     dict(space="ycc", sat=1.35, gamma=1.0, lift=0),
    "faded":     dict(space="ycc", sat=0.68, gamma=1.08, lift=14),
    "bw":        dict(space="ycc", sat=0.0,  gamma=1.0,  lift=0),
    "teal_orange": dict(space="ycc", sat=1.15, hue=12, tint_cb=6, tint_cr=-4),
}

def apply_matrix(rgb, m):
    """rgb: HxWx3 float [0,255]; m: 3x3. Applies out = m @ in, per pixel (sRGB-domain approx)."""
    flat = rgb.reshape(-1, 3)
    out = flat @ np.asarray(m, dtype=np.float32).T
    return out.reshape(rgb.shape)

def apply_tone(rgb, gamma=1.0, lift=0.0):
    """APPROXIMATED parametric tone curve (NOT firmware-derived): gamma + shadow lift."""
    x = np.clip(rgb, 0, 255) / 255.0
    if gamma and gamma != 1.0:
        x = np.power(x, 1.0 / gamma)
    y = x * 255.0
    if lift:
        y = y + lift * (1.0 - x)       # lift shadows, taper to 0 at highlights
    return y

def to_mono(rgb, tone=(1.0, 1.0, 1.0)):
    luma = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    return np.stack([luma * tone[0], luma * tone[1], luma * tone[2]], axis=-1)

# --- VERIFIED color space (M6 Phase 2): the Digital Filter pipeline operates in YCbCr, and the
# YCbCr->RGB matrix is BT.601 — confirmed by EXECUTING firmware 0x10651eb4 in fr_emu.py (the
# extracted Q8 matrix = R:Y+1.402Cr, G:Y-0.344Cb-0.715Cr, B:Y+1.773Cb). So filter color ops belong
# in YCbCr, not sRGB-RGB. (The per-filter op *coefficients* remain approximated — DSP-resident.)
_BT601_FWD = np.array([[0.299,0.587,0.114],
                       [-0.168736,-0.331264,0.5],
                       [0.5,-0.418688,-0.081312]], dtype=np.float32)
_BT601_INV = np.array([[1.0,0.0,1.402],            # == the firmware-extracted Q8 matrix /256
                       [1.0,-0.344136,-0.714136],
                       [1.0,1.772,0.0]], dtype=np.float32)
def rgb_to_ycc(rgb):
    y = rgb @ _BT601_FWD.T; y[...,1:] += 128.0; return y
def ycc_to_rgb(ycc):
    t = ycc.copy(); t[...,1:] -= 128.0; return t @ _BT601_INV.T
def apply_ycc(ycc, sat=1.0, hue=0.0, gamma=1.0, lift=0.0, tint_cb=0.0, tint_cr=0.0):
    """Filter ops in the camera's verified YCbCr domain (op forms standard; coefficients approximated)."""
    Y = ycc[...,0]; Cb = ycc[...,1]-128.0; Cr = ycc[...,2]-128.0
    if hue:
        import math; a=math.radians(hue); ca,sa=math.cos(a),math.sin(a)
        Cb,Cr = ca*Cb - sa*Cr, sa*Cb + ca*Cr
    Cb *= sat; Cr *= sat; Cb += tint_cb; Cr += tint_cr
    if gamma and gamma != 1.0: Y = 255.0*np.power(np.clip(Y,0,255)/255.0, 1.0/gamma)
    if lift: Y = Y + lift*(1.0 - np.clip(Y,0,255)/255.0)
    return np.stack([Y, Cb+128.0, Cr+128.0], axis=-1)

def process(img, spec):
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    if spec.get("space") == "ycc":                       # VERIFIED color space
        ycc = rgb_to_ycc(rgb)
        ycc = apply_ycc(ycc, spec.get("sat",1.0), spec.get("hue",0.0),
                        spec.get("gamma",1.0), spec.get("lift",0.0),
                        spec.get("tint_cb",0.0), spec.get("tint_cr",0.0))
        rgb = ycc_to_rgb(ycc)
    else:                                                # APPROXIMATED sRGB-RGB matrix path
        if spec.get("mono"): rgb = to_mono(rgb, spec.get("tone", (1, 1, 1)))
        rgb = apply_matrix(rgb, spec["matrix"])
        rgb = apply_tone(rgb, spec.get("gamma", 1.0), spec.get("lift", 0))
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))

def side_by_side(a, b, label_gap=2):
    w = a.width + b.width + label_gap
    canvas = Image.new("RGB", (w, max(a.height, b.height)), (20, 20, 20))
    canvas.paste(a, (0, 0)); canvas.paste(b, (a.width + label_gap, 0))
    return canvas

def parse_matrix(s):
    rows = [[float(x) for x in r.split(",")] for r in s.split(";")]
    assert len(rows) == 3 and all(len(r) == 3 for r in rows), "matrix must be 3x3"
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--look", choices=list(LOOKS), default="cross")
    ap.add_argument("--matrix", help='(rgb space) override 3x3, e.g. "1.1,0,-.1; 0,1,0; 0,0,1"')
    ap.add_argument("--space", choices=["rgb","ycc"], help="rgb=approx sRGB matrix; ycc=VERIFIED YCbCr (BT.601)")
    ap.add_argument("--gamma", type=float)
    ap.add_argument("--lift", type=float)
    ap.add_argument("--sat", type=float, help="(ycc) chroma saturation factor")
    ap.add_argument("--hue", type=float, help="(ycc) hue rotation degrees")
    ap.add_argument("--mono", action="store_true")
    ap.add_argument("--out", help="write modified JPEG here")
    ap.add_argument("--sidebyside", help="write original|modified PNG here")
    a = ap.parse_args()

    spec = dict(LOOKS[a.look])
    if a.space: spec["space"] = a.space
    if a.matrix: spec["matrix"] = parse_matrix(a.matrix)
    if a.gamma is not None: spec["gamma"] = a.gamma
    if a.lift is not None: spec["lift"] = a.lift
    if a.sat is not None: spec["sat"] = a.sat
    if a.hue is not None: spec["hue"] = a.hue
    if a.mono: spec["mono"] = True

    img = Image.open(a.input)
    mod = process(img, spec)

    space = spec.get("space", "rgb")
    print("p3ntax_filter_preview — candidate look applied")
    print(f"  input   : {a.input}  ({img.width}x{img.height})")
    print(f"  look    : {a.look}   space={space}")
    if space == "ycc":
        print(f"  color   : YCbCr / BT.601  [VERIFIED by firmware execution — fr_emu ran 0x10651eb4, "
              f"YCbCr->RGB matrix = R:Y+1.402Cr, G:Y-0.344Cb-0.715Cr, B:Y+1.773Cb]")
        print(f"  ops     : sat={spec.get('sat',1.0)} hue={spec.get('hue',0)} gamma={spec.get('gamma',1.0)} "
              f"lift={spec.get('lift',0)} tint=({spec.get('tint_cb',0)},{spec.get('tint_cr',0)})   "
              f"[op FORMS standard for YCbCr; per-filter COEFFICIENTS approximated — DSP-resident]")
    else:
        print(f"  matrix  : {spec['matrix']}   [VERIFIED operator form: 3x3 Q8 color matrix]")
        print(f"  tone    : gamma={spec.get('gamma',1.0)} lift={spec.get('lift',0)} mono={spec.get('mono',False)}   "
              f"[sRGB-domain APPROXIMATION — note: real pipeline is YCbCr; use --space ycc]")
    if a.out:
        mod.convert("RGB").save(a.out, quality=92); print(f"  -> modified JPEG: {a.out}")
    if a.sidebyside:
        side_by_side(img.convert("RGB"), mod).save(a.sidebyside); print(f"  -> side-by-side: {a.sidebyside}")
    if not a.out and not a.sidebyside:
        print("  (no --out/--sidebyside given; nothing written)")
    print("  NOTE: approximation for visualizing candidate looks — NOT a pixel-exact K-5 II render.")

if __name__ == "__main__":
    main()

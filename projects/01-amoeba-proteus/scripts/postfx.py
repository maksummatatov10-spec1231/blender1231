"""
Lightweight post-processing for the amoeba renders.

The Blender GPU compositor cannot run in the headless sandbox (no EGL/Vulkan),
so the bloom, vignette and grade that the compositor would normally do are
applied here with numpy + Blender's own image API.

Usage:
    bl53 scripts/postfx.py -- renders/amoeba_final.png
"""
import bpy
import numpy as np
import sys
import os

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
IMG = argv[0] if argv else None
if not IMG or not os.path.exists(IMG):
    raise SystemExit(f"usage: postfx.py -- <image> (got {IMG})")


def load(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    px = px[::-1]                      # Blender images are bottom-up
    return img, px


def save(path, arr):
    h, w, _ = arr.shape
    out = bpy.data.images.new("postfx", width=w, height=h, alpha=True, float_buffer=False)
    out.pixels = arr[::-1].ravel().tolist()
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


def gaussian_blur(a, radius):
    """Separable box blur applied 3 times ≈ gaussian (fast, numpy only)."""
    out = a
    for _ in range(3):
        k = radius
        pad = np.pad(out, ((k, k), (k, k), (0, 0)), mode="edge")
        cs = np.cumsum(pad, axis=0)
        out = (cs[2 * k:, :, :] - cs[:-2 * k, :, :]) / (2 * k + 1)
        cs = np.cumsum(out, axis=1)
        out = (cs[:, 2 * k:, :] - cs[:, :-2 * k, :]) / (2 * k + 1)
    return out


img, px = load(IMG)
h, w, _ = px.shape
rgb = px[:, :, :3]

# ---------------------------------------------------------------- bloom
lum = rgb.max(axis=2)
thresh = 0.75
mask = np.clip((lum - thresh) / (1.0 - thresh), 0, 1)[:, :, None]
bright = rgb * mask
radius = max(2, int(min(w, h) * 0.012))
bloom = gaussian_blur(bright, radius)
rgb = rgb + bloom * 0.55

# ------------------------------------------------------------- grade
# gentle S-curve + saturation, keeps the microscope look
rgb = np.clip(rgb, 0, None)
rgb = rgb ** 0.97
grey = rgb.mean(axis=2, keepdims=True)
rgb = grey + (rgb - grey) * 1.08

# ---------------------------------------------------------- vignette
yy, xx = np.mgrid[0:h, 0:w]
cx, cy = w / 2, h / 2
r = np.sqrt(((xx - cx) / cx) ** 2 + ((yy - cy) / cy) ** 2) / np.sqrt(2)
vig = np.clip(1.0 - 0.55 * r ** 2.2, 0, 1)[:, :, None]
rgb = rgb * vig

# ------------------------------------------------------ tiny film grain
rng = np.random.default_rng(7)
rgb = rgb + rng.normal(0, 0.0035, rgb.shape).astype(np.float32)
rgb = np.clip(rgb, 0, 1)

out = np.concatenate([rgb, px[:, :, 3:4]], axis=2)
base, ext = os.path.splitext(IMG)
dst = base + "_post" + ext
save(dst, out.astype(np.float32))
print("POSTFX", dst)

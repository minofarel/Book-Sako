"""Vidéo courte « Joyeux Noël » à partir de l'affiche sapin de pixels.

La dernière image est exactement l'affiche (assets/noel_pixels_poster.webp).
L'affiche est décomposée en calques (fond nettoyé, en-tête, symbole, chaque
pixel du sapin, titre, sous-titre, footer) puis animée : le symbole apparaît,
ses pixels s'envolent un à un pour construire le sapin, les textes et le footer
arrivent, scintillement, fondu final sur l'affiche.

Usage :
    python3 src/noel_video.py out/sako_noel_4x5.mp4 [--w 1080] [--fps 30]
"""
import argparse
import math
import subprocess
import wave

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

POSTER = "assets/noel_pixels_poster.webp"
DUR = 8.5
# Bandes verticales de l'affiche (coordonnées de l'affiche 1600×2000)
HEADER = (120, 215)
MARK = (275, 460)
TREE = (470, 1500)
TITLE = (1550, 1700)
SUB = (1700, 1755)
FOOTER_Y = 1815


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_out_back(t, s=1.6):
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def clamp01(t):
    return max(0.0, min(1.0, t))


def build_layers(W):
    src = Image.open(POSTER).convert("RGB")
    sc = W / src.width
    H = int(round(src.height * sc))
    poster = np.asarray(src.resize((W, H), Image.LANCZOS)).astype(np.float32)
    lum = poster.mean(-1)
    fy = int(FOOTER_Y * sc)

    # Fond nettoyé : on efface tout le contenu au-dessus du footer
    content = (lum > 40)
    content[fy:] = False
    mask = ndimage.binary_dilation(content, iterations=4).astype(np.uint8) * 255
    bg = cv2.inpaint(poster.astype(np.uint8), mask, 9, cv2.INPAINT_TELEA).astype(np.float32)
    bg = cv2.GaussianBlur(bg, (0, 0), 6)
    keep = mask == 0
    bg[keep] = poster[keep]  # hors contenu : fond d'origine exact
    bg[fy:] = poster[fy - 8:fy - 7].mean(axis=(0, 1))  # zone du footer vide avant son entrée

    bg_full = bg.copy(); bg_full[fy:] = poster[fy:]
    diff = np.abs(poster - bg_full).max(-1)
    alpha = np.clip(diff / 55.0, 0, 1)

    def band_sprite(y0, y1, x0=0, x1=None, full_alpha=False):
        y0, y1 = int(y0 * sc), int(y1 * sc)
        x1 = W if x1 is None else int(x1 * sc)
        x0 = int(x0 * sc)
        rgb = poster[y0:y1, x0:x1]
        a = np.ones(rgb.shape[:2], np.float32) if full_alpha else alpha[y0:y1, x0:x1]
        return dict(rgb=rgb, a=a, x=x0, y=y0)

    layers = dict(
        header_l=band_sprite(*HEADER, 0, 800),
        header_r=band_sprite(*HEADER, 800, 1600),
        mark=band_sprite(*MARK, 600, 1000),
        title=band_sprite(*TITLE),
        sub=band_sprite(*SUB),
        footer=band_sprite(FOOTER_Y, 2000, full_alpha=True),
    )
    # Pixels du sapin : composantes connexes
    ty0, ty1 = int(TREE[0] * sc), int(TREE[1] * sc)
    tm = np.zeros_like(content)
    tm[ty0:ty1] = content[ty0:ty1]
    lab, n = ndimage.label(ndimage.binary_dilation(tm, iterations=1))
    pix = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        ys, xs = sl
        y0, y1 = max(0, ys.start - 2), min(H, ys.stop + 2)
        x0, x1 = max(0, xs.start - 2), min(W, xs.stop + 2)
        sel = ndimage.binary_dilation(lab[y0:y1, x0:x1] == i, iterations=2)
        a = alpha[y0:y1, x0:x1] * sel
        if a.sum() < 4:
            continue
        pix.append(dict(rgb=poster[y0:y1, x0:x1], a=a, x=x0, y=y0,
                        cx=(x0 + x1) / 2, cy=(y0 + y1) / 2))
    return poster, bg, layers, pix, sc


def to_rgba(sp):
    arr = np.dstack([sp["rgb"], sp["a"][..., None] * 255]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def paste(frame, img, cx, cy, opacity=1.0):
    """Colle img (RGBA PIL) centrée en (cx, cy) sur frame (float32 HxWx3)."""
    if opacity <= 0.003:
        return
    a = np.asarray(img).astype(np.float32)
    h, w = a.shape[:2]
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    H, W = frame.shape[:2]
    fx0, fy0, fx1, fy1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if fx1 <= fx0 or fy1 <= fy0:
        return
    sub = a[fy0 - y0:fy1 - y0, fx0 - x0:fx1 - x0]
    al = sub[..., 3:4] / 255.0 * opacity
    region = frame[fy0:fy1, fx0:fx1]
    region[:] = region * (1 - al) + sub[..., :3] * al


def transform(img, scale=1.0, angle=0.0):
    if scale != 1.0:
        w, h = img.size
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    if angle:
        img = img.rotate(angle, resample=Image.BILINEAR, expand=True)
    return img


def render(out, W, fps):
    poster, bg, L, pix, sc = build_layers(W)
    H = poster.shape[0]
    rng = np.random.default_rng(4)
    imgs = {k: to_rgba(v) for k, v in L.items()}
    centers = {k: (v["x"] + v["rgb"].shape[1] / 2, v["y"] + v["rgb"].shape[0] / 2) for k, v in L.items()}
    mcx, mcy = centers["mark"]
    # Ordre d'arrivée : du haut vers le bas, avec un peu de hasard
    ys = np.array([p["cy"] for p in pix])
    rank = (ys - ys.min()) / max(1, ys.max() - ys.min())
    for p, r in zip(pix, rank):
        p["img"] = to_rgba(p)
        p["t0"] = 1.0 + 2.6 * r + rng.uniform(-0.12, 0.12)
        p["dur"] = rng.uniform(0.75, 1.0)
        p["rot"] = rng.uniform(-220, 220)
        dx, dy = p["cx"] - mcx, p["cy"] - mcy
        side = rng.choice([-1, 1]) * rng.uniform(0.15, 0.45)
        p["ctrl"] = (mcx + dx * 0.5 - dy * side, mcy + dy * 0.5 + dx * side)
        p["tw"] = rng.uniform(5.2, 7.6)  # scintillement de fin
    n_frames = int(DUR * fps)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "18",
         "-preset", "medium", "-pix_fmt", "yuv420p", "build/noel_video_silent.mp4"],
        stdin=subprocess.PIPE)
    events = []  # (temps, hauteur 0..1) pour les clochettes
    for p, r in zip(pix, rank):
        events.append((p["t0"] + p["dur"] * 0.85, 1 - r))

    for fi in range(n_frames):
        t = fi / fps
        f = bg.copy()
        # Lueur derrière le symbole pendant l'envol des pixels
        glow = clamp01((t - 0.3) / 0.6) * (0.55 + 0.45 * clamp01((3.8 - t) / 1.5))
        if glow > 0:
            yy, xx = np.ogrid[:H, :W]
            g = np.exp(-(((xx - mcx) ** 2 + (yy - mcy) ** 2) / (2 * (W * 0.09) ** 2)))
            f += (g * 38 * glow)[..., None] * np.array([1.0, 0.95, 0.85])
        # En-tête
        a = ease_out_cubic(clamp01((t - 0.2) / 0.8))
        paste(f, imgs["header_l"], centers["header_l"][0] - 30 * (1 - a), centers["header_l"][1], a)
        paste(f, imgs["header_r"], centers["header_r"][0] + 30 * (1 - a), centers["header_r"][1], a)
        # Symbole
        k = clamp01((t - 0.15) / 0.7)
        if k > 0:
            s = 0.55 + 0.45 * ease_out_back(k)
            pulse = 1 + 0.03 * math.sin(t * 9) * clamp01((t - 1) / 0.3) * clamp01((3.8 - t) / 0.5)
            paste(f, transform(imgs["mark"], s * pulse), mcx, mcy, clamp01(k * 1.8))
        # Pixels
        for p in pix:
            u = (t - p["t0"]) / p["dur"]
            if u <= 0:
                continue
            if u >= 1:
                img, cx, cy, op = p["img"], p["cx"], p["cy"], 1.0
                tw = t - p["tw"]
                if 0 < tw < 0.35:
                    op = 1.0
                    boost = np.array([90.0, 85.0, 60.0, 0.0]) * (1 - tw / 0.35)
                    img = Image.fromarray(np.clip(np.asarray(img).astype(np.float32) + boost, 0, 255).astype(np.uint8), "RGBA")
                paste(f, img, cx, cy, op)
                continue
            e = ease_out_cubic(u)
            q0 = ((1 - e) ** 2, 2 * (1 - e) * e, e * e)
            cx = q0[0] * mcx + q0[1] * p["ctrl"][0] + q0[2] * p["cx"]
            cy = q0[0] * mcy + q0[1] * p["ctrl"][1] + q0[2] * p["cy"]
            s = 0.35 + 0.65 * e
            ang = p["rot"] * (1 - e)
            paste(f, transform(p["img"], s, ang), cx, cy, clamp01(u * 4))
        # Titre, sous-titre, footer
        a = ease_out_cubic(clamp01((t - 4.0) / 0.8))
        paste(f, imgs["title"], centers["title"][0], centers["title"][1] + 40 * (1 - a), a)
        a = ease_out_cubic(clamp01((t - 4.5) / 0.7))
        paste(f, imgs["sub"], centers["sub"][0], centers["sub"][1] + 24 * (1 - a), a)
        a = ease_out_cubic(clamp01((t - 5.1) / 0.8))
        if a > 0:
            fy = L["footer"]["y"]
            ft = imgs["footer"]
            paste(f, ft, centers["footer"][0], centers["footer"][1] + ft.height * (1 - a), 1.0)
        # Fondu final sur l'affiche exacte
        z = clamp01((t - 7.6) / 0.5)
        if z > 0:
            f = f * (1 - z) + poster * z
        proc.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()
    return events


def music(path, events, sr=44100):
    n = int(DUR * sr)
    t = np.arange(n) / sr
    out = np.zeros((n, 2))
    # Nappe douce (ré majeur add9), attaque lente
    env = np.clip(t / 1.5, 0, 1) * np.clip((DUR - t) / 1.2, 0, 1)
    for f0, pan in [(146.83, .4), (220.0, .6), (293.66, .5), (369.99, .35), (329.63, .65)]:
        for det in (-0.6, 0.6):
            v = np.sin(2 * np.pi * (f0 + det) * t) * 0.035 * env
            out[:, 0] += v * (1 - pan); out[:, 1] += v * pan
    # Souffle d'ouverture
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 1, n)
    wh = np.convolve(noise, np.ones(60) / 60, "same") * np.exp(-((t - 0.6) ** 2) / 0.08) * 0.25
    out += wh[:, None]
    # Clochettes : pentatonique en ré, plus aigu en haut du sapin
    scale = [587.33, 659.25, 739.99, 880.0, 987.77, 1174.66, 1318.5, 1479.98, 1760.0]

    def bell(at, freq, amp, pan):
        i0 = int(at * sr)
        if i0 >= n:
            return
        m = min(n - i0, int(sr * 1.6))
        tt = np.arange(m) / sr
        v = (np.sin(2 * np.pi * freq * tt) + 0.45 * np.sin(2 * np.pi * freq * 2.76 * tt) * np.exp(-tt * 6)
             + 0.2 * np.sin(2 * np.pi * freq * 5.4 * tt) * np.exp(-tt * 10)) * np.exp(-tt * 3.2) * amp
        out[i0:i0 + m, 0] += v * (1 - pan); out[i0:i0 + m, 1] += v * pan

    ev = sorted(events)
    for j, (at, h) in enumerate(ev):
        if j % 6:
            continue
        idx = min(len(scale) - 1, int((1 - h) * 5 + rng.integers(0, 4)))
        bell(at, scale[len(scale) - 1 - idx], 0.06, rng.uniform(.25, .75))
    # Accord au titre
    for k, fr in enumerate([587.33, 739.99, 880.0, 1174.66]):
        bell(4.05 + k * 0.07, fr, 0.09, 0.3 + 0.13 * k)
    # Scintillement final
    for k in range(10):
        bell(5.3 + k * 0.22 + rng.uniform(0, .08), scale[rng.integers(4, 9)], 0.04, rng.uniform(.2, .8))
    out /= max(1e-6, np.abs(out).max()) / 0.85
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--w", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    events = render(a.out, a.w, a.fps)
    music("build/noel_music.wav", events)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "build/noel_video_silent.mp4",
                    "-i", "build/noel_music.wav", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", "-movflags", "+faststart", a.out], check=True)
    print("ok", a.out)


if __name__ == "__main__":
    main()

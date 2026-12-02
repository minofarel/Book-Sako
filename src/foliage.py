"""Rendu « topiaire » : transforme un masque (logo, icône) en volume de branches
de sapin réalistes — relief, éclairage, rameaux à aiguilles en arête de poisson,
silhouette ébouriffée, ombre portée douce sur fond blanc.

Usage :
    python3 src/foliage.py <mask.png> <out_prefix> [--size 2048] [--seed 1] [--invert]

Le masque : blanc = forme (ou noir = forme avec --invert). Sortie :
    <out_prefix>_transparent.png  (RGBA)
    <out_prefix>_white.png        (sur fond blanc)
"""
import argparse
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

# Palette sapin (sombre → lumière), cf. référence
GREENS = np.array([
    (6, 38, 12), (12, 62, 18), (22, 92, 26), (34, 120, 34),
    (52, 150, 42), (86, 176, 54), (138, 204, 82),
], dtype=np.float32)
STEM = np.array((92, 70, 28), dtype=np.float32)


def palette(t):
    t = float(np.clip(t, 0, 0.999)) * (len(GREENS) - 1)
    i = int(t)
    f = t - i
    return GREENS[i] * (1 - f) + GREENS[i + 1] * f


def load_mask(path, size, invert, margin=0.16):
    im = Image.open(path).convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    lum = a[..., :3].mean(-1) / 255.0
    alpha = a[..., 3] / 255.0
    m = (lum < 0.5) if invert else (lum > 0.5)
    m = m & (alpha > 0.5)
    ys, xs = np.nonzero(m)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    crop = Image.fromarray((m[y0:y1, x0:x1] * 255).astype(np.uint8))
    inner = int(size * (1 - 2 * margin))
    s = inner / max(crop.size)
    crop = crop.resize((max(1, int(crop.width * s)), max(1, int(crop.height * s))), Image.LANCZOS)
    canvas = Image.new("L", (size, size), 0)
    canvas.paste(crop, ((size - crop.width) // 2, (size - crop.height) // 2))
    return np.asarray(canvas).astype(np.float32) / 255.0 > 0.5


def render(mask, seed=1, density=1.0):
    rng = np.random.default_rng(seed)
    H, W = mask.shape
    S = 2  # supersampling
    d = ndimage.distance_transform_edt(mask)
    # Échelle locale : un rayon par morceau (les petits pixels restent ronds et denses)
    lab, nlab = ndimage.label(mask)
    Rmap = np.zeros_like(d)
    for i in range(1, nlab + 1):
        sel = lab == i
        Rmap[sel] = max(5.0, np.percentile(d[sel], 98))
    Rglob = float(np.percentile(d[mask], 97))
    t = np.clip(d / np.maximum(Rmap, 1), 0, 1)
    h = np.sqrt(1 - (1 - t) ** 2)
    h = ndimage.gaussian_filter(h, 2.5)
    gy, gx = np.gradient(h * np.maximum(Rmap, 1))
    n = np.dstack([-gx, -gy, np.ones_like(h) * 1.0])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    L = np.array([-0.5, -0.7, 0.5]); L /= np.linalg.norm(L)
    lam = np.clip((n * L).sum(-1), 0, 1)
    lam = np.where(mask, lam, 0)
    dg = np.dstack(np.gradient(ndimage.gaussian_filter(d, 2)))
    out_y, out_x = -dg[..., 0], -dg[..., 1]
    norm = np.hypot(out_x, out_y) + 1e-6
    out_x, out_y = out_x / norm, out_y / norm

    img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    # Cœur sombre, bords adoucis
    core = ndimage.gaussian_filter(mask.astype(np.float32), 3)
    core_rgb = np.zeros((H, W, 4), np.uint8)
    shade = (0.18 + 0.55 * lam)[..., None] * np.array([20, 78, 22])[None, None]
    core_rgb[..., :3] = np.clip(shade, 0, 255).astype(np.uint8)
    core_rgb[..., 3] = (np.clip(core * 1.4 - 0.3, 0, 1) * 255).astype(np.uint8)
    img.alpha_composite(Image.fromarray(core_rgb).resize((W * S, H * S), Image.BILINEAR))

    ys, xs = np.nonzero(mask)
    Rv = Rmap[ys, xs]
    sl = np.clip(Rv * 0.6, 12, 110)
    # Nombre de rameaux ∝ aire / longueur² (densité uniforme quelle que soit l'échelle)
    weight = 1.0 / (sl * sl)
    n_sprigs = int(weight.sum() * 22 * density)
    prob = weight / weight.sum()
    idx = rng.choice(len(xs), n_sprigs, p=prob)
    px = xs[idx] + rng.random(n_sprigs)
    py = ys[idx] + rng.random(n_sprigs)
    hh = h[ys[idx], xs[idx]] + rng.normal(0, 0.06, n_sprigs)
    order = np.argsort(hh)

    for k in order:
        x, y = px[k], py[k]
        iy, ix = int(y), int(x)
        hk = h[iy, ix]
        base_len = sl[idx[k]]
        edge = 1 - min(1, hk * 1.2)
        ang_rand = rng.uniform(0, 2 * math.pi)
        ax = edge * out_x[iy, ix] * 1.2 + math.cos(ang_rand)
        ay = edge * out_y[iy, ix] * 1.2 + math.sin(ang_rand)
        an = math.hypot(ax, ay) + 1e-6
        ax, ay = ax / an, ay / an
        length = base_len * rng.uniform(0.65, 1.1)
        light = lam[iy, ix]
        depth = np.clip(hk + rng.normal(0, 0.05), 0, 1)
        base_t = np.clip(0.05 + 0.7 * light * (0.4 + 0.6 * depth) + 0.15 * depth + rng.normal(0, 0.06), 0, 1)
        bend = rng.normal(0, 0.3)
        steps = max(4, int(length / 4))
        pts = []
        cx, cy, dx, dy = x, y, ax, ay
        for s_ in range(steps + 1):
            pts.append((cx, cy, dx, dy))
            a = bend / steps
            dx, dy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            cx += dx * length / steps
            cy += dy * length / steps
        stem_col = tuple(int(v) for v in (STEM * (0.35 + 0.6 * base_t)))
        dr.line([(p[0] * S, p[1] * S) for p in pts], fill=stem_col + (255,), width=max(1, int(S * 1.0)))
        needle = length * rng.uniform(0.24, 0.32)
        nw = max(1, int(S * min(2.4, 1.0 + base_len / 40)))
        for j, (cx, cy, dx, dy) in enumerate(pts):
            frac = j / steps
            nl = needle * (1 - 0.5 * frac) * rng.uniform(0.8, 1.15)
            for side in (-1, 1):
                a = side * math.radians(rng.uniform(40, 65))
                nx = dx * math.cos(a) - dy * math.sin(a)
                ny = dx * math.sin(a) + dy * math.cos(a)
                facing = -(nx * L[0] + ny * L[1])
                tcol = np.clip(base_t + 0.12 * frac + 0.08 * facing + rng.normal(0, 0.05), 0, 1)
                col = palette(tcol)
                ex, ey = cx + nx * nl, cy + ny * nl
                dr.line([(cx * S, cy * S), (ex * S, ey * S)],
                        fill=tuple(int(v) for v in col) + (255,), width=nw)
        cx, cy, dx, dy = pts[-1]
        col = palette(min(1, base_t + 0.2))
        dr.line([(cx * S, cy * S), ((cx + dx * needle * .6) * S, (cy + dy * needle * .6) * S)],
                fill=tuple(int(v) for v in col) + (255,), width=nw)

    img = img.resize((W, H), Image.LANCZOS)
    arr = np.asarray(img).astype(np.float32)
    # Taille de haie : silhouette = masque dilaté avec un léger bruit
    dout = ndimage.distance_transform_edt(~mask)
    noise = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 2.5)
    noise = noise / (noise.std() + 1e-6)
    reach = np.minimum(np.clip(ndimage.grey_dilation(Rmap, size=(31, 31)), 5, None) * 0.18, max(H, W) * 0.008)
    trim = np.clip((reach * (1 + 0.7 * noise) - dout) / 2.5 + 0.5, 0, 1)
    trim[mask] = 1.0
    arr[..., 3] *= trim
    # Occlusion : plus sombre vers les bords bas / creux
    hb = ndimage.gaussian_filter(h, 6)
    ao = 0.55 + 0.45 * np.clip(hb * 1.3, 0, 1)
    arr[..., :3] *= ao[..., None]
    arr[..., :3] = np.clip((arr[..., :3] - 110) * 1.1 + 110, 0, 255)
    return Image.fromarray(arr.astype(np.uint8)), Rglob


def shadow(fg, R):
    a = np.asarray(fg)[..., 3].astype(np.float32) / 255
    W = fg.width
    off = int(R * 0.35)
    sh = np.zeros_like(a)
    sh[off:, :] = a[:-off, :] if off else a
    sh = ndimage.gaussian_filter(sh, R * 0.45) * 0.22
    contact = ndimage.gaussian_filter(np.roll(a, int(R * 0.08), axis=0), R * 0.08) * 0.18
    s = np.clip(sh + contact, 0, 0.5)
    out = np.zeros((fg.height, W, 4), np.uint8)
    out[..., 3] = (s * 255).astype(np.uint8)
    return Image.fromarray(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mask")
    ap.add_argument("out")
    ap.add_argument("--size", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--invert", action="store_true")
    ap.add_argument("--margin", type=float, default=0.16)
    ap.add_argument("--density", type=float, default=1.0)
    a = ap.parse_args()
    m = load_mask(a.mask, a.size, a.invert, a.margin)
    fg, R = render(m, a.seed, a.density)
    sh = shadow(fg, R)
    trans = Image.new("RGBA", fg.size, (0, 0, 0, 0))
    trans.alpha_composite(sh)
    trans.alpha_composite(fg)
    trans.save(a.out + "_transparent.png", optimize=True)
    white = Image.new("RGBA", fg.size, (255, 255, 255, 255))
    white.alpha_composite(trans)
    white.convert("RGB").save(a.out + "_white.jpg", quality=92)
    print("ok", a.out, "R=", round(R, 1))


if __name__ == "__main__":
    main()

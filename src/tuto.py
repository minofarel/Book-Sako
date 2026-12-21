"""
Tutoriels vidéo Sako (Mobile Money Bénin) : enregistrements d'écran iPhone
re-montés « façon démo produit ».

  * barre d'état reconstruite (9:41, réseau, wifi, batterie) : supprime le
    bandeau « SANDBOX » et le point rouge d'enregistrement d'écran ;
  * écran inséré dans un iPhone dessiné en PIL, sur fond noir ;
  * caméra virtuelle qui zoome doucement vers chaque bouton touché ;
  * flèche animée qui pointe le bouton, puis point + onde de tap ;
  * temps morts accélérés (attentes, saisie hésitante) ;
  * carton final logo Sako.

Usage :
  python3 src/tuto.py <ajout|envoi> <out.mp4> [--chunk i/n] [--preview t1,t2,...]
  python3 src/tuto.py <ajout|envoi> --events     (temps de sortie des taps, JSON)
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOADS = os.environ.get("SAKO_RUSHES", "/root/.claude/uploads/fb6f9ff8-2663-5191-b17a-5664bda369f9")

OW, OH, FPS = 1080, 1920, 30
SW, SH, SFPS = 1320, 2868, 60          # source screen recordings
BEZEL = 44                              # rim + black bezel, native px
PW, PH = SW + 2 * BEZEL, SH + 2 * BEZEL
S0 = 1790 / PH                          # phone scale at zoom 1
ZOOM_TAP = 1.24
GREEN = (34, 197, 94)
OUTRO = 2.2                             # seconds of logo card

FONT_SEMI = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"

# ---------------------------------------------------------------------------
# Montages : rush, accélérations, gestes (temps source)
#   tap   : (t, x, y)                 coordonnées écran source 1320x2868
#   swipe : (t0, t1, x, y0, y1)
#   warp  : (t_debut, t_fin, vitesse) segments accélérés, le reste à 1x
# ---------------------------------------------------------------------------
CUTS = {
    "ajout": dict(
        src="d87faed1-Ajout_dargent_via_Mobile_Money_Be_nin_compressed_by_happyscribe.com.MP4",
        warp=[(19.2, 24.9, 4.0), (25.9, 31.2, 4.0), (38.3, 41.3, 3.0), (43.6, 64.6, 6.0)],
        taps=[
            (1.8, 660, 822),     # Ajouter de l'argent
            (5.6, 560, 1492),    # Par mobile money
            (7.4, 660, 535),     # Pays du dépôt
            (12.1, 420, 2442),   # Bénin
            (13.9, 660, 805),    # MTN MoMo
            (15.2, 660, 510),    # champ numéro
            (25.3, 660, 1760),   # Continuer
            (31.6, 1030, 622),   # montant XOF
            (37.3, 1180, 1838),  # Terminé
            (41.8, 660, 2618),   # Ajouter 86,60 EUR
            (71.35, 560, 1632),  # transaction MTN MoMo
            (75.35, 95, 248),    # retour
        ],
        swipes=[(10.85, 11.45, 660, 2350, 1500), (68.3, 69.2, 660, 2300, 1300)],
        ding=[66.0, 71.9],
    ),
    "envoi": dict(
        src="d442a871-Envoi_vers_le_Be_nin_sur_Mobile_money_compressed_by_happyscribe.com.MP4",
        warp=[(16.8, 19.1, 3.0), (28.6, 31.6, 3.0), (35.2, 38.5, 1.6)],
        taps=[
            (1.6, 220, 1068),    # Envoyer
            (3.2, 250, 886),     # devise XOF
            (4.6, 430, 1526),    # Bénin
            (6.3, 1095, 1402),   # Modifier (mode de réception)
            (7.7, 640, 1225),    # MTN Mobile Money
            (8.9, 1030, 622),    # montant EUR
            (11.4, 1180, 1838),  # Terminé
            (12.7, 660, 2618),   # Continuer
            (14.4, 430, 640),    # Nouveau bénéficiaire
            (15.8, 660, 510),    # Nom complet
            (25.9, 660, 790),    # Numéro mobile money
            (34.0, 660, 1760),   # Continuer
            (38.8, 660, 2600),   # Envoyer 25,99 €
        ],
        swipes=[],
        ding=[42.3],
    ),
}


# ---------------------------------------------------------------------------
# time warp
# ---------------------------------------------------------------------------
class Warp:
    def __init__(self, segs, src_dur):
        pts = [(0.0, 0.0)]
        t_o = 0.0
        cur = 0.0
        for a, b, v in sorted(segs):
            t_o += a - cur
            pts.append((a, t_o))
            t_o += (b - a) / v
            pts.append((b, t_o))
            cur = b
        t_o += src_dur - cur
        pts.append((src_dur, t_o))
        self.src = np.array([p[0] for p in pts])
        self.out = np.array([p[1] for p in pts])
        self.dur = t_o

    def to_src(self, t):
        return float(np.interp(t, self.out, self.src))

    def to_out(self, t):
        return float(np.interp(t, self.src, self.out))


def src_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return float(r.stdout.strip())


# ---------------------------------------------------------------------------
# static artwork
# ---------------------------------------------------------------------------
def rrect_mask(w, h, r, ss=4):
    m = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], r * ss, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def build_phone():
    """RGB phone body (bezel + rim) and its outer mask, native size."""
    R_OUT, R_SCR = 214, 172
    body = Image.new("RGB", (PW, PH), (0, 0, 0))
    # titanium rim: vertical gradient grey
    g = np.linspace(0, 1, PH)[:, None]
    rim = (120 + 60 * np.cos(g * np.pi * 3.0) ** 2).astype(np.uint8)
    rim = np.repeat(np.repeat(rim, PW, 1)[:, :, None], 3, 2)
    rim[..., 2] = np.clip(rim[..., 2].astype(int) + 6, 0, 255)
    body.paste(Image.fromarray(rim), (0, 0))
    inner = Image.new("RGB", (PW - 16, PH - 16), (8, 8, 9))
    body.paste(inner, (8, 8), rrect_mask(PW - 16, PH - 16, R_OUT - 8))
    # thin inner highlight
    d = ImageDraw.Draw(body)
    d.rounded_rectangle([10, 10, PW - 11, PH - 11], R_OUT - 10, outline=(46, 46, 50), width=2)
    outer = rrect_mask(PW, PH, R_OUT)
    screen = rrect_mask(SW, SH, R_SCR)
    return body, outer, screen


def build_statusbar(color):
    """RGBA overlay 1320x176: 9:41, signal, wifi, battery (supersampled)."""
    ss = 3
    W, H = SW * ss, 176 * ss
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = color + (255,)
    f = ImageFont.truetype(FONT_SEMI, 52 * ss)
    d.text((112 * ss, 101 * ss), "9:41", font=f, fill=c, anchor="lm")
    # signal bars
    x0, base = 966, 117
    for i, hgt in enumerate((14, 20, 27, 34)):
        x = x0 + i * 17
        d.rounded_rectangle([x * ss, (base - hgt) * ss, (x + 11) * ss, base * ss], 3 * ss, fill=c)
    # wifi (3 arcs + dot)
    cx, cy = 1083, 118
    for r, w in ((40, 8), (27, 8), (14, 8)):
        d.arc([(cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss], 225, 315, fill=c, width=w * ss)
    d.ellipse([(cx - 5) * ss, (cy - 9) * ss, (cx + 5) * ss, (cy + 1) * ss], fill=c)
    # battery
    bx0, by0, bx1, by1 = 1132, 82, 1209, 118
    a = color + (110,)
    d.rounded_rectangle([bx0 * ss, by0 * ss, bx1 * ss, by1 * ss], 11 * ss, outline=a, width=3 * ss)
    d.rounded_rectangle([(bx0 + 6) * ss, (by0 + 6) * ss, (bx1 - 6) * ss, (by1 - 6) * ss], 6 * ss, fill=c)
    d.rounded_rectangle([(bx1 + 4) * ss, 94 * ss, (bx1 + 9) * ss, 106 * ss], 3 * ss, fill=a)
    return im.resize((SW, 176), Image.LANCZOS)


SB_DARK = None
SB_LIGHT = None
DOT_Y, DOT_X = 97, 445


def clean_statusbar(fr):
    """fr: HxWx3 uint8 writable. Removes Sandbox ribbon + recording dot."""
    global SB_DARK, SB_LIGHT
    if SB_DARK is None:
        SB_DARK = build_statusbar((0, 0, 0))
        SB_LIGHT = build_statusbar((255, 255, 255))
    band = fr[:176]
    col = np.median(band[:, 318:384, :], axis=1)          # per-row bg colour
    band[:, :390] = col[:, None, :]
    band[:, 910:] = col[:, None, :]
    # recording dot inside the Dynamic Island
    py = fr[DOT_Y - 30:DOT_Y + 30, DOT_X - 30:DOT_X + 30].astype(int)
    red = (py[..., 0] - py[..., 1] > 50) & (py[..., 0] > 90)
    if red.sum() > 40:
        yy, xx = np.ogrid[-30:30, -30:30]
        circ = (yy * yy + xx * xx) <= 27 * 27
        fr[DOT_Y - 30:DOT_Y + 30, DOT_X - 30:DOT_X + 30][circ] = 0
    lum = float(col[100] @ np.array([0.299, 0.587, 0.114]))
    return SB_DARK if lum > 110 else SB_LIGHT


def build_arrow():
    """Arrow sprite pointing +x, RGBA, 4x supersampled; tip at right-middle."""
    ss = 4
    L, shaft, head_w, head_l, ol = 150, 30, 86, 70, 7
    pad = 30
    W, H = (L + 2 * pad) * ss, (head_w + 2 * ol + 2 * pad) * ss
    cy = H / 2
    x0 = pad * ss

    def poly(sh, hw, hl, grow):
        g = grow * ss
        tip = x0 + L * ss + g
        hb = x0 + (L - hl) * ss
        return [(x0 - g, cy - (sh / 2) * ss - g), (hb, cy - (sh / 2) * ss - g),
                (hb - g * 0.4, cy - (hw / 2) * ss - g * 1.6), (tip, cy),
                (hb - g * 0.4, cy + (hw / 2) * ss + g * 1.6), (hb, cy + (sh / 2) * ss + g),
                (x0 - g, cy + (sh / 2) * ss + g)]

    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).polygon(poly(shaft, head_w, head_l, ol), fill=150)
    shadow = shadow.filter(ImageFilter.GaussianBlur(9 * ss))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    im.paste(sh, (0, 5 * ss), shadow)
    d = ImageDraw.Draw(im)
    d.polygon(poly(shaft, head_w, head_l, ol), fill=(255, 255, 255, 255))
    d.polygon(poly(shaft, head_w, head_l, 0), fill=GREEN + (255,))
    # rounded tail
    d.ellipse([x0 - (shaft / 2 + ol) * ss, cy - (shaft / 2 + ol) * ss,
               x0 + (shaft / 2 + ol) * ss, cy + (shaft / 2 + ol) * ss], fill=(255, 255, 255, 255))
    d.ellipse([x0 - (shaft / 2) * ss, cy - (shaft / 2) * ss,
               x0 + (shaft / 2) * ss, cy + (shaft / 2) * ss], fill=GREEN + (255,))
    tip = ((x0 + (L + ol) * ss) - W / 2, 0.0)       # offset from centre, ss units
    return im, tip, ss


ARROW = None
ARROW_CACHE = {}


def arrow_sprite(angle_deg, scale):
    """Returns (RGBA sprite, tip offset from sprite centre) for a direction."""
    global ARROW
    if ARROW is None:
        ARROW = build_arrow()
    key = (round(angle_deg), round(scale, 2))
    if key not in ARROW_CACHE:
        im, tip, ss = ARROW
        rot = im.rotate(angle_deg, resample=Image.BICUBIC, expand=True)
        k = scale / ss
        out = rot.resize((max(1, int(rot.width * k)), max(1, int(rot.height * k))), Image.LANCZOS)
        a = math.radians(angle_deg)
        tx = (tip[0] * math.cos(a)) * k
        ty = (-tip[0] * math.sin(a)) * k
        ARROW_CACHE[key] = (out, (tx, ty))
    return ARROW_CACHE[key]


def ring_sprite(radius, width, alpha, fill=False):
    ss = 3
    R = int(radius + width + 4)
    im = Image.new("RGBA", (2 * R * ss, 2 * R * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = [(R - radius) * ss, (R - radius) * ss, (R + radius) * ss, (R + radius) * ss]
    if fill:
        d.ellipse(box, fill=GREEN + (int(255 * alpha),), outline=(255, 255, 255, int(230 * alpha)),
                  width=max(1, int(4 * ss)))
    else:
        d.ellipse(box, outline=GREEN + (int(255 * alpha),), width=max(1, int(width * ss)))
    return im.resize((2 * R, 2 * R), Image.LANCZOS), R


# ---------------------------------------------------------------------------
# camera
# ---------------------------------------------------------------------------
def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


class Camera:
    """Keyframes (t_out, zoom, target_y_phone); eased interpolation."""

    def __init__(self, taps_out, dur):
        cy0 = PH / 2
        kf = [(0.0, 0.94, cy0), (1.0, 1.0, cy0)]
        for i, (t, x, y) in enumerate(taps_out):
            ty = y + BEZEL
            nxt = taps_out[i + 1][0] if i + 1 < len(taps_out) else dur
            # hold the current framing until the move toward this tap starts
            if t - 1.05 > kf[-1][0] + 0.05:
                kf.append((t - 1.05, kf[-1][1], kf[-1][2]))
            kf.append((max(kf[-1][0] + 0.3, t - 0.4), ZOOM_TAP, ty))
            kf.append((t + 0.45, ZOOM_TAP, ty))
            if nxt - t > 2.6:
                kf.append((t + 1.3, 1.0, cy0))
        kf.append((dur, 1.0, cy0))
        kf.sort(key=lambda k: k[0])
        self.kf = kf

    def at(self, t):
        kf = self.kf
        if t <= kf[0][0]:
            z, ty = kf[0][1], kf[0][2]
        elif t >= kf[-1][0]:
            z, ty = kf[-1][1], kf[-1][2]
        else:
            for a, b in zip(kf, kf[1:]):
                if a[0] <= t <= b[0]:
                    u = smooth((t - a[0]) / max(1e-6, b[0] - a[0]))
                    z = a[1] + (b[1] - a[1]) * u
                    ty = a[2] + (b[2] - a[2]) * u
                    break
        s = S0 * z
        # clamp so the phone never leaves empty space above / below once zoomed
        lo, hi = (OH / 2 - 65) / s, PH - (OH / 2 - 65) / s
        cy = min(max(ty, lo), hi) if lo <= hi else PH / 2
        return s, PW / 2, cy

    @staticmethod
    def to_canvas(px, py, s, cx, cy):
        return (px - cx) * s + OW / 2, (py - cy) * s + OH / 2


# ---------------------------------------------------------------------------
# renderer
# ---------------------------------------------------------------------------
class Reader:
    def __init__(self, path, t0):
        self.t0 = max(0.0, t0)
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{self.t0:.3f}", "-i", path,
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                  stdout=subprocess.PIPE, bufsize=SW * SH * 3 * 2)
        self.idx = -1
        self.buf = None

    def get(self, t):
        want = max(0, int(round((t - self.t0) * SFPS)))
        while self.idx < want:
            b = self.p.stdout.read(SW * SH * 3)
            if len(b) < SW * SH * 3:
                break
            self.buf = b
            self.idx += 1
        return np.frombuffer(self.buf, np.uint8).reshape(SH, SW, 3).copy()


def background():
    yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
    r = np.sqrt(((xx - OW / 2) / OW) ** 2 + ((yy - OH * 0.45) / OH) ** 2)
    v = 22 * np.exp(-(r / 0.42) ** 2) + 5
    return np.repeat(v[:, :, None], 3, 2).astype(np.uint8)


class Renderer:
    def __init__(self, name):
        cfg = CUTS[name]
        self.cfg = cfg
        self.path = os.path.join(UPLOADS, cfg["src"])
        self.sdur = src_duration(self.path) - 0.05
        self.warp = Warp(cfg["warp"], self.sdur)
        self.body, self.outer, self.smask = build_phone()
        self.taps = [(self.warp.to_out(t), x, y) for t, x, y in cfg["taps"]]
        self.swipes = [(self.warp.to_out(a), self.warp.to_out(b), x, y0, y1)
                       for a, b, x, y0, y1 in cfg["swipes"]]
        self.main_dur = self.warp.dur
        self.dur = self.main_dur + OUTRO
        self.cam = Camera(self.taps, self.main_dur)
        self.bg = Image.fromarray(background())
        self.logo = Image.open(os.path.join(ROOT, "assets", "logo_sako_blanc.png")).convert("RGBA")

    def events(self):
        return dict(duration=round(self.dur, 3), main=round(self.main_dur, 3),
                    taps=[round(t, 3) for t, _, _ in self.taps],
                    swipes=[round(a, 3) for a, *_ in self.swipes],
                    ding=[round(self.warp.to_out(t), 3) for t in self.cfg["ding"]])

    # -- overlays ---------------------------------------------------------
    def draw_overlays(self, can, t, s, cx, cy):
        for (T, x, y) in self.taps:
            if not (T - 1.1 <= t <= T + 0.7):
                continue
            tx, ty = Camera.to_canvas(x + BEZEL, y + BEZEL, s, cx, cy)
            # arrow direction: come from the side with the most room
            ux = -1.0 if x > SW * 0.55 else 1.0
            uy = -1.0 if y > SH * 0.72 else 1.0
            if y < 360:
                uy = 1.0
            n = math.hypot(ux, uy * 1.25)
            ux, uy = ux / n, uy * 1.25 / n
            ang = math.degrees(math.atan2(uy, -ux))   # sprite points toward target
            if t < T - 0.8:
                k = smooth((t - (T - 1.1)) / 0.3)
                gap, alpha = 26 + 90 * (1 - k), k
            elif t < T - 0.18:
                ph = (t - (T - 0.8))
                gap, alpha = 26 + 14 * math.sin(ph * 2 * math.pi * 2.0), 1.0
            elif t < T:
                k = smooth((t - (T - 0.18)) / 0.18)
                gap, alpha = 26 - 18 * k, 1.0
            else:
                k = smooth((t - T) / 0.35)
                gap, alpha = 8 + 40 * k, 1 - k
            if alpha > 0.01:
                spr, (ox, oy) = arrow_sprite(ang, 1.0)
                if alpha < 0.99:
                    a = np.asarray(spr).copy()
                    a[..., 3] = (a[..., 3] * alpha).astype(np.uint8)
                    spr = Image.fromarray(a)
                px = tx + ux * gap - ox - spr.width / 2
                py = ty + uy * gap - oy - spr.height / 2
                can.alpha_composite(spr, (int(round(px)), int(round(py))))
            # tap dot + ripple
            if T - 0.06 <= t <= T + 0.32:
                k = (t - (T - 0.06)) / 0.38
                al = 0.9 if k < 0.6 else 0.9 * (1 - (k - 0.6) / 0.4)
                spr, R = ring_sprite(30 + 6 * min(1, k * 3), 0, al, fill=True)
                can.alpha_composite(spr, (int(tx - R), int(ty - R)))
            if T <= t <= T + 0.6:
                k = (t - T) / 0.6
                spr, R = ring_sprite(34 + 70 * smooth(k), 7 - 4 * k, 0.9 * (1 - k))
                can.alpha_composite(spr, (int(tx - R), int(ty - R)))
        for (A, B, x, y0, y1) in self.swipes:
            if not (A - 0.35 <= t <= B + 0.35):
                continue
            k = smooth((t - A) / max(1e-3, B - A))
            fade = min(1.0, (t - (A - 0.35)) / 0.25, ((B + 0.35) - t) / 0.3)
            for j in range(9):
                kk = max(0.0, k - j * 0.045)
                yy = y0 + (y1 - y0) * kk
                px, py = Camera.to_canvas(x + BEZEL, yy + BEZEL, s, cx, cy)
                al = fade * (0.85 if j == 0 else 0.45 * (1 - j / 9))
                r = 32 if j == 0 else 26 - j * 2
                spr, R = ring_sprite(r, 0, max(0.0, al), fill=True)
                can.alpha_composite(spr, (int(px - R), int(py - R)))

    # -- frames -------------------------------------------------------------
    def phone_frame(self, src_rgb):
        bar = clean_statusbar(src_rgb)
        scr = Image.fromarray(src_rgb)
        scr.paste(bar, (0, 0), bar)
        ph = self.body.copy()
        ph.paste(scr, (BEZEL, BEZEL), self.smask)
        return ph

    def compose(self, ph, t):
        s, cx, cy = self.cam.at(t)
        can = self.bg.copy().convert("RGBA")
        # visible part of the phone, mapped with sub-pixel accuracy
        X0, Y0 = OW / 2 - cx * s, OH / 2 - cy * s
        X1, Y1 = X0 + PW * s, Y0 + PH * s
        ix0, iy0 = max(0, math.floor(X0)), max(0, math.floor(Y0))
        ix1, iy1 = min(OW, math.ceil(X1)), min(OH, math.ceil(Y1))
        box = (max(0.0, (ix0 - X0) / s), max(0.0, (iy0 - Y0) / s),
               min(float(PW), (ix1 - X0) / s), min(float(PH), (iy1 - Y0) / s))
        size = (ix1 - ix0, iy1 - iy0)
        img = ph.resize(size, Image.BICUBIC, box=box, reducing_gap=2.0)
        msk = self.outer.resize(size, Image.BILINEAR, box=box)
        can.paste(img, (ix0, iy0), msk)
        self.draw_overlays(can, t, s, cx, cy)
        return can

    def outro(self, last, t):
        """t: seconds into the outro."""
        k = smooth(t / 0.6)
        base = Image.blend(last.convert("RGB"), Image.new("RGB", (OW, OH), (0, 0, 0)), k)
        lw = 560
        lg = self.logo.resize((lw, int(self.logo.height * lw / self.logo.width)), Image.LANCZOS)
        a = smooth((t - 0.45) / 0.6) * (1 - smooth((t - (OUTRO - 0.45)) / 0.45))
        sc = 0.94 + 0.06 * smooth((t - 0.45) / 1.2)
        lg = lg.resize((int(lg.width * sc), int(lg.height * sc)), Image.LANCZOS)
        arr = np.asarray(lg).copy()
        arr[..., 3] = (arr[..., 3] * a).astype(np.uint8)
        lg = Image.fromarray(arr)
        base = base.convert("RGBA")
        base.alpha_composite(lg, ((OW - lg.width) // 2, (OH - lg.height) // 2 - 20))
        return base

    def frame_times(self):
        return [i / FPS for i in range(int(round(self.dur * FPS)))]

    def render(self, out, chunk=(0, 1)):
        ts = self.frame_times()
        ci, cn = chunk
        n = len(ts)
        a, b = n * ci // cn, n * (ci + 1) // cn
        ts = ts[a:b]
        main_ts = [t for t in ts if t < self.main_dur]
        t_src0 = self.warp.to_src(main_ts[0]) if main_ts else self.sdur - 0.5
        rd = Reader(self.path, min(t_src0, self.sdur - 0.5) - 0.02)
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                                "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
        last = None
        for i, t in enumerate(ts):
            if t < self.main_dur:
                src = rd.get(min(self.warp.to_src(t), self.sdur))
                last = self.compose(self.phone_frame(src), t)
                fr = last
            else:
                if last is None:
                    src = rd.get(self.sdur)
                    last = self.compose(self.phone_frame(src), self.main_dur)
                fr = self.outro(last, t - self.main_dur)
            enc.stdin.write(fr.convert("RGB").tobytes())
            if i % 150 == 0:
                print(f"[{ci}/{cn}] {i}/{len(ts)} t={t:.2f}", flush=True)
        enc.stdin.close()
        enc.wait()
        rd.p.kill()

    def preview(self, times, out):
        tiles = []
        for t in times:
            if t < self.main_dur:
                rd = Reader(self.path, self.warp.to_src(t) - 0.02)
                fr = self.compose(self.phone_frame(rd.get(self.warp.to_src(t))), t)
                rd.p.kill()
            else:
                rd = Reader(self.path, self.sdur - 0.3)
                last = self.compose(self.phone_frame(rd.get(self.sdur)), self.main_dur)
                rd.p.kill()
                fr = self.outro(last, t - self.main_dur)
            fr = fr.convert("RGB")
            ImageDraw.Draw(fr).text((20, 20), f"{t:.2f}s", fill=(255, 80, 80),
                                    font=ImageFont.truetype(FONT_SEMI, 40))
            tiles.append(fr.resize((OW // 2, OH // 2), Image.LANCZOS))
        cols = min(len(tiles), 5)
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * OW // 2, rows * OH // 2))
        for i, im in enumerate(tiles):
            sheet.paste(im, ((i % cols) * OW // 2, (i // cols) * OH // 2))
        sheet.save(out)


def main():
    name = sys.argv[1]
    r = Renderer(name)
    if "--events" in sys.argv:
        print(json.dumps(r.events()))
        return
    out = sys.argv[2]
    if "--preview" in sys.argv:
        ts = [float(x) for x in sys.argv[sys.argv.index("--preview") + 1].split(",")]
        r.preview(ts, out)
        return
    chunk = (0, 1)
    if "--chunk" in sys.argv:
        a, b = sys.argv[sys.argv.index("--chunk") + 1].split("/")
        chunk = (int(a), int(b))
    r.render(out, chunk)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render Deepak Gupta's README from profile.json and the saved coding snapshot.

Run: python3 scripts/update_profile.py
Refresh data first: python3 scripts/fetch_stats.py
Requires Pillow (python3 -m pip install -r scripts/requirements.txt).
Rendering is offline; statistics retain the date of their source snapshot.
Visual helpers adapted from the user-supplied SidhaarthShree07-main reference.
"""
from __future__ import annotations
import hashlib
import json
import math
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets" / "profile"
FONT_BOLD = ROOT / "scripts" / "fonts" / "DejaVuSansMono-Bold.ttf"
FONT_REG = ROOT / "scripts" / "fonts" / "DejaVuSansMono.ttf"
_font_cache = {}
BG = "#0e0e0d"
PANEL = "#121211"
EDGE = "#232321"
FG = "#ecebe6"
MID = "#b9b8b2"
DIM = "#7d7c77"
FAINT = "#3b3b38"
GHOST = "#1b1b1a"
BRONZE = "#b08d57"
MONO = "ui-monospace,'SF Mono','JetBrains Mono',Menlo,Consolas,'Liberation Mono','DejaVu Sans Mono',monospace"

BASE_CSS = f"""
text{{font-family:{MONO};fill:{FG};}}
.dim{{fill:{DIM}}} .mid{{fill:{MID}}} .faint{{fill:{FAINT}}}
.t11{{font-size:11px;letter-spacing:1.6px}} .t13{{font-size:13px;letter-spacing:1.8px}}
.t15{{font-size:15px;letter-spacing:1.2px}} .t18{{font-size:18px;letter-spacing:1px}}
.in{{opacity:1}}
@keyframes in{{from{{opacity:0}}to{{opacity:1}}}}
.wave{{animation:wave 3.4s ease-in-out infinite both}}
@keyframes wave{{0%,100%{{opacity:.22}}50%{{opacity:1}}}}
.blink{{animation:blink 2.4s steps(1) infinite}}
@keyframes blink{{0%,100%{{opacity:1}}50%{{opacity:.15}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}} animate,animateMotion,animateTransform{{display:none}}}}
"""




def esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def f1(v: float) -> str:
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def num(n) -> str:
    return f"{int(n):,}" if n is not None else "—"


def text(x, y, s, cls="t13", anchor="start", extra="") -> str:
    a = "" if anchor == "start" else f' text-anchor="{anchor}"'
    return f'<text x="{f1(x)}" y="{f1(y)}" class="{cls}"{a}{extra}>{esc(s)}</text>'


def _font(path: Path, size: int):
    key = (str(path), size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(path), size)
    return _font_cache[key]


def dot_text(s: str, cap: float, pitch: float, bold: bool = True, rmax: float | None = None,
             slash_zero: bool = False):
    """Rasterise text and resample it on a square dot grid.
    Returns (dots[(x, y, r)], width, height) with (0,0) at the top-left of the caps."""
    path = FONT_BOLD if bold else FONT_REG
    size = int(cap / 0.73)  # DejaVu cap height ≈ 0.73 em
    f = _font(path, size)
    l, t, r, b = f.getbbox(s)
    img = Image.new("L", (r - l + 4, b - t + 4), 0)
    drw = ImageDraw.Draw(img)
    drw.text((2 - l, 2 - t), s, font=f, fill=255)
    if slash_zero:
        stroke = max(2, int(size * (0.13 if bold else 0.085)))
        for k, ch in enumerate(s):
            if ch != "0":
                continue
            x0 = 2 - l + f.getlength(s[:k])
            zl, zt, zr, zb = f.getbbox("0")
            bx0, by0, bx1, by1 = x0 + zl, 2 - t + zt, x0 + zr, 2 - t + zb
            # clear the counter, then draw a diagonal slash
            pad = stroke * 1.05
            drw.ellipse((bx0 + pad, by0 + pad, bx1 - pad, by1 - pad), fill=0)
            drw.line((bx0 + pad * 0.9, by1 - pad * 1.25, bx1 - pad * 0.9, by0 + pad * 1.25), fill=255, width=stroke)
    W, H = img.size
    px = img.load()
    rmax = rmax or pitch * 0.42
    dots = []
    rows, cols = int(H / pitch) + 1, int(W / pitch) + 1
    for j in range(rows):
        for i in range(cols):
            x0, y0 = int(i * pitch), int(j * pitch)
            x1, y1 = min(W, int((i + 1) * pitch)), min(H, int((j + 1) * pitch))
            if x1 <= x0 or y1 <= y0:
                continue
            tot = sum(px[x, y] for x in range(x0, x1) for y in range(y0, y1))
            cov = tot / (255 * (x1 - x0) * (y1 - y0))
            if cov > 0.18:
                dots.append((i * pitch + pitch / 2, j * pitch + pitch / 2, rmax * min(1, cov * 1.25) ** 0.6))
    return dots, cols * pitch, rows * pitch


def dots_svg(dots, ox, oy, fill=FG, col_groups: float | None = None, cls="in", delay0=0.0, step=0.012):
    """Emit dots. With col_groups, dots are grouped in vertical strips that fade in left→right."""
    if not col_groups:
        return f'<g fill="{fill}">' + "".join(
            f'<circle cx="{f1(ox+x)}" cy="{f1(oy+y)}" r="{f1(r)}"/>' for x, y, r in dots) + "</g>"
    strips: dict[int, list] = {}
    for d in dots:
        strips.setdefault(int(d[0] // col_groups), []).append(d)
    out = [f'<g fill="{fill}">']
    for k in sorted(strips):
        out.append(f'<g class="{cls}" style="animation-delay:{delay0 + k*step:.3f}s">')
        out += [f'<circle cx="{f1(ox+x)}" cy="{f1(oy+y)}" r="{f1(r)}"/>' for x, y, r in strips[k]]
        out.append("</g>")
    out.append("</g>")
    return "".join(out)


def scan_band(clip_id: str, x0, x1, y, h, w=46, dur=7.0, begin=0.0, vertical=True) -> str:
    """clipPath whose rect sweeps across x0→x1; use with <use> to brighten a band."""
    return (f'<clipPath id="{clip_id}"><rect x="{f1(x0-w)}" y="{f1(y)}" width="{w}" height="{f1(h)}">'
            f'<animate attributeName="x" values="{f1(x0-w)};{f1(x1)}" dur="{dur}s" begin="{begin}s" '
            f'repeatCount="indefinite"/></rect></clipPath>')


def render_header(cfg, snapshot_date) -> str:
    W, H = 1200, 700
    idt = cfg["identity"]
    year = snapshot_date[:4]
    b = []
    # faint background lattice
    b.append(f'<g fill="{GHOST}">' + "".join(
        f'<circle cx="{x}" cy="{y}" r="1"/>' for x in range(40, W - 20, 24) for y in range(40, H - 20, 24)) + "</g>")

    # big file number
    dots, gw, gh_ = dot_text(idt.get("file_no", "24"), cap=150, pitch=10.5, bold=False, rmax=4.6,
                             slash_zero=True)
    ox, oy = 58, 62
    b.append(dots_svg(dots, ox, oy, FG, col_groups=10.5, step=0.018, delay0=0.15))
    # decaying signal trailing from the numerals
    sx = ox + gw + 14
    rows = [(oy + 6, 28), (oy + 24, 20), (oy + 42, 12), (oy + 60, 6)]
    seed = 7
    for ry, n in rows:
        grp = []
        for i in range(n):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            if i > 4 and seed % 7 == 0:
                continue
            r = max(1.0, 4.2 * (1 - i / (n + 10)))
            grp.append(f'<circle class="wave" style="animation-delay:{i*0.07:.2f}s" cx="{f1(sx + i*14)}" cy="{f1(ry)}" r="{f1(r)}"/>')
        b.append(f'<g fill="{MID}">' + "".join(grp) + "</g>")

    # right-hand file block
    rx = W - 60
    b.append(text(rx, 84, f"№ {idt.get('file_no','24')}", "t18", "end", ' style="font-size:24px"'))
    for i, line in enumerate(idt["lines"]):
        b.append(text(rx, 116 + i * 19, line, "t11 mid", "end"))
    # dot code: DG24 as a two-row binary strip
    bits = "".join(f"{ord(c):08b}" for c in "DG24")
    code = []
    for i in range(16):
        for row in range(2):
            on = bits[i * 2 + row] == "1"
            code.append(f'<circle cx="{rx - 15*8 + i*8}" cy="{204 + row*9}" r="{2.6 if on else 1.1}" '
                        f'fill="{FG if on else FAINT}"' + (' class="blink"' if i == 13 and row == 0 else "") + "/>")
    b.append("".join(code))

    # coordinates
    for i, c in enumerate(idt.get("coords", [])):
        b.append(text(60, 262 + i * 38, c, "t18", extra=' style="font-size:30px;letter-spacing:1px;font-weight:300"'))

    # loop list with cycling highlight
    loop = idt.get("loop", [])
    n = max(1, len(loop))
    css_loop = "".join(
        f".lp{i}{{animation:lp {2*n}s steps(1) infinite;animation-delay:{i*2}s}}" for i in range(n))
    for i, w in enumerate(loop):
        y = 320 + i * 16
        b.append(f'<circle class="lp{i}" cx="64" cy="{y-4}" r="2.2" fill="{FG}"/>')
        b.append(f'<text x="76" y="{y}" class="t11 lpt{i}">{esc(w)}</text>')
    css_loop += "".join(
        f".lpt{i}{{fill:{DIM};animation:lpt {2*n}s steps(1) infinite;animation-delay:{i*2}s}}" for i in range(n))
    p = 100 / n
    css_loop += (f"@keyframes lp{{0%{{opacity:1}}{p:.2f}%,100%{{opacity:.08}}}}"
                 f"@keyframes lpt{{0%{{fill:{FG}}}{p:.2f}%,100%{{fill:{DIM}}}}}")

    # halftone sphere
    cx, cy, R, pitch = 780, 262, 172, 7.6
    L = (-0.55, -0.62, 0.56)
    ln = math.sqrt(sum(v * v for v in L))
    L = tuple(v / ln for v in L)
    tilt = math.radians(18)
    sph = []
    j = -R
    while j <= R:
        i = -R
        while i <= R:
            x, y = i / R, j / R
            rr = x * x + y * y
            if rr <= 1:
                z = math.sqrt(1 - rr)
                lum = max(0.0, x * L[0] + y * L[1] + z * L[2])
                # graticule, rotated so it reads as a globe
                yr = y * math.cos(tilt) - z * math.sin(tilt)
                zr = y * math.sin(tilt) + z * math.cos(tilt)
                lat = math.degrees(math.asin(max(-1, min(1, -yr))))
                lon = math.degrees(math.atan2(x, zr)) + 25
                g = 0.0
                if abs((lat + 90) % 20 - 10) > 8.6:
                    g = 0.5
                if abs((lon + 180) % 24 - 12) > 10.9:
                    g = max(g, 0.42)
                v = 0.10 + 0.78 * lum ** 1.15 + g * (0.35 + 0.65 * lum)
                v *= 0.55 + 0.45 * z ** 0.35  # limb darkening
                r = pitch * 0.5 * min(1, v) ** 0.75
                if r > 0.55:
                    sph.append(f'<circle cx="{f1(cx+i)}" cy="{f1(cy+j)}" r="{f1(r)}"/>')
            i += pitch
        j += pitch
    # orbit (back half behind the sphere, front half over it)
    ox_, oy_, orx, ory, rot = cx, cy + 10, 236, 56, -16
    def orbit_pts(a0, a1, step):
        out = []
        a = a0
        while a < a1:
            out.append((ox_ + orx * math.cos(math.radians(a)), oy_ + ory * math.sin(math.radians(a))))
            a += step
        return out
    back = "".join(f'<circle cx="{f1(x)}" cy="{f1(y)}" r="1.3"/>' for x, y in orbit_pts(180, 360, 3.2))
    front = "".join(f'<circle cx="{f1(x)}" cy="{f1(y)}" r="1.5"/>' for x, y in orbit_pts(0, 180, 3.2))
    g_rot = f'transform="rotate({rot} {ox_} {oy_})"'
    b.append(f'<g fill="{FAINT}" {g_rot}>{back}</g>')
    b.append(f'<defs><g id="sph">{"".join(sph)}</g>'
             f'{scan_band("scanS", cx-R, cx+R+40, cy-R-4, 2*R+8, w=90, dur=8)}</defs>')
    b.append(f'<g class="in" style="animation-delay:.6s;animation-duration:1.6s">'
             f'<use href="#sph" xlink:href="#sph" fill="#a3a29c"/>'
             f'<use href="#sph" xlink:href="#sph" fill="#d9d8d2" clip-path="url(#scanS)"/></g>')
    b.append(f'<g fill="{DIM}" {g_rot}>{front}</g>')
    # satellite on the front arc
    path = (f"M {ox_-orx} {oy_} A {orx} {ory} 0 0 0 {ox_+orx} {oy_} "
            f"A {orx} {ory} 0 0 0 {ox_-orx} {oy_}")
    b.append(f'<g {g_rot}><circle r="3.6" fill="{FG}">'
             f'<animateMotion dur="14s" repeatCount="indefinite" path="{path}"/>'
             f'<animate attributeName="opacity" dur="14s" repeatCount="indefinite" '
             f'values="0;1;1;0;0" keyTimes="0;0.04;0.46;0.5;1"/></circle></g>')
    # reticle that settles on a few points of the sphere
    pts = [(cx - 64, cy - 60), (cx + 48, cy - 10), (cx - 16, cy + 68), (cx - 64, cy - 60)]
    vals = ";".join(f"{f1(x)} {f1(y)}" for x, y in pts)
    s = 20
    corners = (f"M{-s} {-s+8}V{-s}H{-s+8} M{s-8} {-s}H{s}V{-s+8} "
               f"M{s} {s-8}V{s}H{s-8} M{-s+8} {s}H{-s}V{s-8}")
    b.append(f'<g><animateTransform attributeName="transform" type="translate" dur="12s" repeatCount="indefinite" '
             f'values="{vals}" keyTimes="0;0.33;0.66;1" calcMode="spline" '
             f'keySplines=".7 0 .2 1;.7 0 .2 1;.7 0 .2 1"/>'
             f'<path d="{corners}" fill="none" stroke="{FG}" stroke-width="1.4"/>'
             f'<circle r="1.6" fill="{FG}"/>'
             f'<text x="{s+8}" y="{-s+8}" class="t11 blink" style="font-size:10px">LOCK</text></g>')

    # side figure label
    b.append(text(rx, 252, "FIG. 24", "t11 dim", "end", ' style="font-size:10px"'))
    b.append(text(rx, 266, "PRODUCT / SYSTEMS", "t11 dim", "end", ' style="font-size:10px"'))
    # year stacked
    b.append(text(rx, 338, year[:2], "t18", "end", ' style="font-size:30px;font-weight:300"'))
    b.append(text(rx, 376, year[2:], "t18", "end", ' style="font-size:30px;font-weight:300"'))

    # name in dot type
    nd, nw, nh = dot_text(idt["name"], cap=42, pitch=4.5)
    NY = 424
    b.append(dots_svg(nd, 58, NY, FG, col_groups=30, step=0.03, delay0=1.0))
    # motto, bottom right
    words = textwrap.wrap(idt.get("motto", ""), 28)
    lines = [idt.get("role", "")] + words
    for i, line in enumerate(lines):
        b.append(text(rx, NY + nh - (len(lines) - 1 - i) * 17, line, "t11 mid" if i else "t11", "end"))

    # brief, folded into the same card
    by = NY + nh + 44
    b.append(f'<g fill="{FAINT}">' + "".join(f'<circle cx="{x}" cy="{by}" r="1"/>' for x in range(60, W - 58, 8)) + "</g>")
    bd, bb = brief_parts(cfg, by + 36)
    b.append(f"<defs>{bd}</defs>" + bb)
    return seg_doc(W, H, "".join(b), f"{idt['name']} — file {idt.get('file_no','24')}", top=True, bottom=False, css=css_loop)


def render_section(no: int, label: str, note: str = "") -> str:
    W, H = 1200, 76
    d, w, h = dot_text(f"{no:02d}", cap=22, pitch=3.3)
    b = [dots_svg(d, 60, (H - h) / 2 + 1, "#8f8e88")]
    tx = 60 + w + 18
    b.append(text(tx, H / 2 + 5, label, "t15", extra=' style="letter-spacing:4px"'))
    lx0 = tx + len(label) * 13.2 + 26
    lx1 = W - 60 - (len(note) * 8.4 + 18 if note else 0)
    if note:
        b.append(text(W - 60, H / 2 + 4, note, "t11 dim", "end"))
    xs = list(range(int(lx0), int(lx1), 9))
    b.append(f'<g fill="{FAINT}">' + "".join(f'<circle cx="{x}" cy="{H/2}" r="1.2"/>' for x in xs) + "</g>")
    if xs:
        b.append(f'<circle cy="{H/2}" r="2.4" fill="{FG}"><animate attributeName="cx" values="{xs[0]};{xs[-1]}" '
                 f'dur="9s" repeatCount="indefinite"/><animate attributeName="opacity" values="0;1;1;0" '
                 f'keyTimes="0;.1;.9;1" dur="9s" repeatCount="indefinite"/></circle>')
    return blk_doc(W, H, "".join(b), label, css="text{fill:#8f8e88}", hair_top=True)


def blk_doc(w, h, body, title, css="", tl=0, tr=0, bl=0, br=0, left=True, right=True,
            hair_top=False, hair_bottom=False) -> str:
    """One slice of the big black block. Only the outer edge is stroked; hairlines divide sections."""
    fill = (f"M{tl} 0 H{w-tr} " + (f"A{tr} {tr} 0 0 1 {w} {tr} " if tr else "") + f"V{h-br} "
            + (f"A{br} {br} 0 0 1 {w-br} {h} " if br else "") + f"H{bl} "
            + (f"A{bl} {bl} 0 0 1 0 {h-bl} " if bl else "") + f"V{tl} "
            + (f"A{tl} {tl} 0 0 1 {tl} 0 " if tl else "") + "Z")
    e = []
    if left:
        e.append(f"M.5 {tl} V{h-bl}")
    if right:
        e.append(f"M{w-.5} {tr} V{h-br}")
    if tl:
        e.append(f"M.5 {tl} A{tl-.5} {tl-.5} 0 0 1 {tl} .5")
    if tr:
        e.append(f"M{w-tr} .5 A{tr-.5} {tr-.5} 0 0 1 {w-.5} {tr}")
    if bl:
        e.append(f"M.5 {h-bl} A{bl-.5} {bl-.5} 0 0 0 {bl} {h-.5}")
    if br:
        e.append(f"M{w-br} {h-.5} A{br-.5} {br-.5} 0 0 0 {w-.5} {h-br}")
    if tl or tr:
        e.append(f"M{tl} .5 H{w-tr}")
    if bl or br:
        e.append(f"M{bl} {h-.5} H{w-br}")
    if hair_top:
        e.append(f"M0 .5 H{w}")
    if hair_bottom:
        e.append(f"M0 {h-.5} H{w}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>'
            f'<style>{BASE_CSS}{css}</style><path d="{fill}" fill="{BG}"/>'
            f'<path d="{" ".join(e)}" stroke="{EDGE}" stroke-width="1" fill="none"/>{body}</svg>\n')


def seg_doc(w, h, body, title, top=True, bottom=True, css="") -> str:
    r = 14
    return blk_doc(w, h, body, title, css, tl=r if top else 0, tr=r if top else 0,
                   bl=r if bottom else 0, br=r if bottom else 0)


def tile_doc(w, h, body, title, round_left, round_right) -> str:
    r = 14
    return blk_doc(w, h, body, title, bl=r if round_left else 0, br=r if round_right else 0,
                   left=round_left, right=round_right, hair_bottom=True)


def render_toolkit(cfg) -> str:
    W = 1200
    rows = []
    for cat, items in cfg.get("toolkit", []):
        lines, cur = [], ""
        for it in items:
            nxt = (cur + "  ·  " + it) if cur else it
            if len(nxt) > 82:
                lines.append(cur)
                cur = it
            else:
                cur = nxt
        lines.append(cur)
        rows.append((cat, lines))
    H = 60 + sum(len(l) for _, l in rows) * 26 + len(rows) * 16 + 24
    b = []
    y = 66
    for i, (cat, lines) in enumerate(rows):
        g = [text(60, y, cat, "t11 dim")]
        for k, line in enumerate(lines):
            g.append(text(250, y + k * 26, line, "t15", extra=' style="font-size:16px;letter-spacing:.4px"'))
        b.append(f'<g class="in" style="animation-delay:{i*0.09:.2f}s">{"".join(g)}</g>')
        y += len(lines) * 26 + 16
        if i < len(rows) - 1:
            b.append(f'<g fill="{GHOST}">' + "".join(
                f'<circle cx="{x}" cy="{y-21}" r="1"/>' for x in range(60, W - 58, 8)) + "</g>")
    return seg_doc(W, H, "".join(b), "Toolkit", top=False, bottom=False)


def brief_parts(cfg, y0: int):
    lines = cfg["identity"].get("brief", [])
    body = [text(60, y0, "BRIEF", "t11 dim"),
            text(1140, y0, "TRANSMISSION 01", "t11 dim", "end")]
    for i, line in enumerate(lines):
        body.append(text(60, y0 + 44 + i * 32, line, "t18",
                         extra=' style="font-size:19px;letter-spacing:0"'))
    return "", "".join(body)

def render_channel(i: int, ch: dict, n: int = 4) -> str:
    W, H = 300, 132
    first, last = i == 1, i == n
    b = []
    if not last:
        b.append(f'<path d="M{W-.5} 22 V{H-22}" stroke="{FAINT}" stroke-dasharray="1 5" stroke-linecap="round" fill="none"/>')
    b += [text(24, 38, f"{i:02d}", "t11 dim"), text(56, 38, ch["label"].upper(), "t11 mid"),
          text(W - 24, 40, "↗", "t18", "end", ' style="font-size:18px"'),
          text(24, 96, ch["handle"], "t18", extra=' style="font-size:17px;letter-spacing:0"')]
    xs = list(range(24, W - 22, 7))
    b.append(f'<g fill="{FAINT}">' + "".join(f'<circle cx="{x}" cy="112" r=".9"/>' for x in xs) + "</g>")
    b.append(f'<circle cy="112" r="2" fill="{FG}"><animate attributeName="cx" values="{xs[0]};{xs[-1]}" '
             f'dur="{4 + i*0.6:.1f}s" begin="{i*0.4:.1f}s" repeatCount="indefinite"/></circle>')
    return tile_doc(W, H, "".join(b), f"{ch['label']}: {ch['handle']}", first, last)


def render_footer() -> str:
    W, H = 1200, 96
    b = [f'<g fill="{FAINT}">' + "".join(f'<circle cx="{x}" cy="30" r="1"/>' for x in range(2, W - 2, 8)) + "</g>"]
    b.append(text(2, 66, "END OF FILE", "t11", extra=f' style="fill:#8f8e88"'))
    xs = [W / 2 - 60 + k * 12 for k in range(11)]
    b.append("".join(f'<circle class="wave" style="animation-delay:{k*0.12:.2f}s" cx="{f1(x)}" cy="62" r="{2.4 - abs(k-5)*0.3:.1f}" fill="#8f8e88"/>'
                     for k, x in enumerate(xs)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
            f'aria-label="end of file"><title>end of file</title><style>{BASE_CSS}</style>{"".join(b)}</svg>\n')


def render_row(index, item, kind="PROJECT"):
    """Full-width linked rows keep descriptions readable without tiny tiles."""
    lines = textwrap.wrap(item.get("description", ""), 86)
    height = max(116, 92 + 24 * len(lines))
    body = [text(60, 38, f"{kind} / {index:02d}", "t11 dim"),
            text(60, 72, item["title"], "t18",
                 extra=' style="font-size:24px;letter-spacing:.2px"')]
    for i, line in enumerate(lines):
        body.append(text(60, 104 + i * 24, line, "t15 mid",
                         extra=' style="font-size:17px;letter-spacing:0"'))
    if item.get("url"):
        body.append(text(1140, 72, "↗", "t18", "end"))
    return blk_doc(1200, height, "".join(body), item["title"], hair_bottom=True)


def snapshot_label(snapshot, source):
    entry = snapshot[source]
    date = entry.get("refreshedAt", snapshot["refreshedAt"])[:10]
    status = "CACHED" if entry.get("error") else "UPDATED"
    return f"{status} / {date}"


def render_activity(snapshot):
    gh = snapshot["github"]["data"]
    date = snapshot["github"].get("refreshedAt", snapshot["refreshedAt"])[:10]
    days = gh["contributionCalendar"]
    body = [text(60, 52, "GITHUB / DIVI-24", "t11 dim"),
            text(1140, 52, snapshot_label(snapshot, "github"), "t11 dim", "end")]
    dots, _, _ = dot_text(num(gh["contributionsLastYear"]), cap=82, pitch=6.5)
    body.append(dots_svg(dots, 56, 82, FG, col_groups=13))
    body.append(text(60, 205, "CONTRIBUTIONS / PRECEDING YEAR", "t11 mid"))
    stats = [("PUBLIC REPOSITORIES", gh["publicRepos"]),
             ("FOLLOWERS", gh["followers"]), ("STARS EARNED", gh["totalStars"])]
    for i, (label, value) in enumerate(stats):
        x = 540 + i * 205
        body += [text(x, 112, label, "t11 dim"),
                 text(x, 168, num(value), "t18", extra=' style="font-size:38px"')]
    # Calendar starts on Sunday and only displays days present in the snapshot.
    import datetime as dt
    days = sorted(days, key=lambda day: day["date"])
    first = dt.date.fromisoformat(days[0]["date"])
    offset = (first.weekday() + 1) % 7
    for day in days:
        date_value = dt.date.fromisoformat(day["date"])
        slot = (date_value - first).days + offset
        week, weekday = divmod(slot, 7)
        level = min(4, max(0, day["level"]))
        x, y = 64 + week * 20.4, 280 + weekday * 20.4
        radius = [1.4, 3.2, 4.8, 6.3, 7.8][level]
        opacity = [.22, .6, .78, .9, 1][level]
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{FG}" opacity="{opacity}"><title>{day["date"]}: {day["count"]} contributions</title></circle>')
        if date_value.day <= 7 and weekday == 0 and week < 50:
            body.append(text(x - 4, 252, date_value.strftime("%b").upper(), "t11 dim"))
    body += [text(60, 452, "LESS   ·  ●  ●  ●  ●   MORE", "t11 dim"),
             text(1140, 452, f'{days[0]["date"]} — {days[-1]["date"]}', "t11 dim", "end")]
    return seg_doc(1200, 490, "".join(body),
                   f'GitHub snapshot {date}: {gh["contributionsLastYear"]} contributions, {gh["publicRepos"]} public repositories, {gh["followers"]} followers, {gh["totalStars"]} stars',
                   top=False, bottom=False)


def main():
    cfg = json.loads((ROOT / "profile.json").read_text())
    snapshot = json.loads((ROOT / "assets/data/coding-profiles.json").read_text())
    ASSETS.mkdir(parents=True, exist_ok=True)
    readme = ['<!-- Generated by scripts/update_profile.py. Edit profile.json, then regenerate. -->',
              '<!-- Visual layout adapted from the supplied SidhaarthShree07-main reference. -->',
              '', '<p align="center">']

    def panel(name, svg, alt, url=None, width="100%", newline=True):
        path = ASSETS / f"{name}.svg"
        path.write_text(svg, encoding="utf-8")
        version = hashlib.sha256(svg.encode()).hexdigest()[:8]
        image = f'<img src="assets/profile/{name}.svg?v={version}" width="{width}" alt="{esc(alt)}" />'
        if url:
            image = f'<a href="{esc(url)}">{image}</a>'
        readme.append(image + ('<br />' if newline else ''))

    def section(number, label, note):
        panel(f"section-{number:02d}", render_section(number, label, note),
              f"{number:02d} {label.title()} — {note.lower()}")

    panel("header", render_header(cfg, snapshot["github"].get("refreshedAt", snapshot["refreshedAt"])[:10]),
          "Deepak Gupta / divi-24 — product thinker, frontend builder, systems shaper. Delhi, India. I build the full journey: the idea, the interface, the code, the launch.")
    section(1, "FIELD RECORD", "PRODUCTS / PEOPLE / SYSTEMS")
    for i, item in enumerate(cfg["experience"], 1):
        panel(f"record-{i:02d}", render_row(i, item, "RECORD"),
              f'{item["title"]}: {item["description"]}')

    section(2, "GITHUB ACTIVITY", "PUBLIC CONTRIBUTIONS")
    panel("github", render_activity(snapshot),
          f'GitHub activity for divi-24. {snapshot_label(snapshot, "github")}.',
          snapshot["profiles"]["github"]["url"])

    section(3, "SELECTED BUILDS", "IDEA → INTERFACE → IMPACT")
    for i, item in enumerate(cfg["projects"], 1):
        panel(f"project-{i:02d}", render_row(i, item),
              f'{item["title"]}: {item["description"]}', item["url"])

    section(4, "TOOLKIT", "CRAFT / CODE / DELIVERY")
    panel("toolkit", render_toolkit(cfg),
          "; ".join(f'{category}: {", ".join(items)}' for category, items in cfg["toolkit"]))

    section(5, "PROBLEM SOLVING", "PUBLIC CODING PROFILES")
    lc, cf, cc = (snapshot[key]["data"] for key in ("leetcode", "codeforces", "codechef"))
    coding = [
        {"title": f'LeetCode / {lc["username"]}', "url": lc["url"],
         "description": f'{lc["totalSolved"]} solved · {lc["easySolved"]} easy / {lc["mediumSolved"]} medium / {lc["hardSolved"]} hard'},
        {"title": f'Codeforces / {cf["username"]}', "url": cf["url"],
         "description": f'{cf["problemsSolved"]} problems solved · {cf["rank"].title()}'},
        {"title": f'CodeChef / {cc["username"]}', "url": cc["url"],
         "description": f'{cc["totalProblemsSolved"]} problems solved · Rating {cc["currentRating"]} / best {cc["highestRating"]}'}]
    for i, item in enumerate(coding, 1):
        source = ("leetcode", "codeforces", "codechef")[i - 1]
        label = snapshot_label(snapshot, source)
        panel(f"coding-{i:02d}", render_row(i, item, f"PRACTICE / {label}"),
              f'{item["title"]}: {item["description"]}. {label}.', item["url"])

    section(6, "RECOGNITION", "LEARNING / OPEN SOURCE")
    readme += ['</p>', '', '<p align="center">']
    for badge in cfg["badges"]:
        readme.append(f'<img src="{esc(badge["src"])}" alt="{esc(badge["alt"])}" width="90" />')
    readme += ['</p>', '', '<p align="center">']

    section(7, "WRITING & SPEAKING", "IDEAS IN PUBLIC")
    for i, item in enumerate(cfg["writing"], 1):
        # Long titles get their own description line, avoiding clipped headings.
        entry = {**item, "title": item.get("label", item["title"]),
                 "description": item["title"] if item.get("label") else ""}
        panel(f"writing-{i:02d}", render_row(i, entry, "TRANSMISSION"), item["title"], item["url"])

    section(8, "CHANNELS", "LET’S BUILD SOMETHING USEFUL")
    for i, channel in enumerate(cfg["channels"][:4], 1):
        panel(f"channel-{i:02d}", render_channel(i, channel),
              f'{channel["label"]}: {channel["handle"]}', channel["url"], width="24%", newline=False)
    readme += ['</p>', '', '<p align="center">']
    for channel in cfg["channels"][4:]:
        label = esc(channel["label"])
        content = label
        if channel.get("badge"):
            content = f'<img src="{esc(channel["badge"])}" alt="{label}" height="28" />'
        readme.append(f'<a href="{esc(channel["url"])}" title="{label}">{content}</a>')
    readme += ['</p>', '', '<p align="center">']
    panel("footer", render_footer(), "End of file — build with care, ship with courage")
    readme += ['</p>', '']
    (ROOT / "README.md").write_text("\n".join(readme), encoding="utf-8")
    print(f"Rendered {len(list(ASSETS.glob('*.svg')))} SVG panels and README.md")


if __name__ == "__main__":
    main()

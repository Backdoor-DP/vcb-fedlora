import math
import os
import re
import shutil
import subprocess
import tempfile
import time

from PIL import ImageFont

from comic_kit import *  # noqa: F401,F403
from comic_kit import out

HERE = os.path.dirname(os.path.abspath(__file__))
WF, HF = 1381, 564
FONT_ZH = "'Comic Sans MS', 'Microsoft YaHei', 'Segoe UI Symbol', sans-serif"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WIN_FONTS = r"C:\Windows\Fonts"
K = "#000000"
TOK = "#D6E6F6"
SUP = PANEL_I
ROLE = [PINK, SUP, SUP, SUP]
ZH = False
B, S = 16.5, 15.5
TOP, H1 = 46, 222
ROW2, H2 = 314, 238

TEXTS, PANELS = [], []


def L(en, zh):
    return zh if ZH else en


_FACE = {("l", False): "comic.ttf", ("l", True): "comicbd.ttf", ("c", False): "msyh.ttc", ("c", True): "msyhbd.ttc",
         ("s", False): "seguisym.ttf", ("s", True): "seguisym.ttf"}
_cache = {}
_SC = re.compile(r"([_^])(?:\{([^}]*)\}|([A-Za-z0-9]))")


def _face(kind, bold, size):
    key = (kind, bold, size)
    if key not in _cache:
        path = os.path.join(WIN_FONTS, _FACE[(kind, bold)])
        try:
            _cache[key] = ImageFont.truetype(path, size)
        except Exception:
            try:
                _cache[key] = ImageFont.truetype(path, int(round(size)))
            except Exception:
                _cache[key] = None
    return _cache[key]


def _kind(ch):
    o = ord(ch)
    if 0x2E80 <= o <= 0x9FFF or 0xFF00 <= o <= 0xFFEF:
        return "c"
    if 0x2190 <= o <= 0x2BFF:
        return "s"
    return "l"


def _raw_w(s, size, bold):
    w = 0.0
    for ch in s:
        k = _kind(ch)
        f = _face(k, bold, size)
        w += f.getlength(ch) if f else size * (1.0 if k == "c" else 0.56)
    return w


def tw(s, size, bold=False):
    pos, w = 0, 0.0
    for m in _SC.finditer(s):
        w += _raw_w(s[pos:m.start()], size, bold)
        body = m.group(2) if m.group(2) is not None else m.group(3)
        w += _raw_w(body, size * 0.68, bold)
        pos = m.end()
    return w + _raw_w(s[pos:], size, bold)


def T(x, y, s, size=S, anchor="middle", fill=K, weight="normal"):
    w = tw(s, size, weight == "bold")
    x0 = x - w / 2 if anchor == "middle" else x
    TEXTS.append((x0, x0 + w, y, s))
    text(x, y, s, size, anchor, fill, weight)
    return w


def check_fit():
    bad = 0
    for x0, x1, y, s in TEXTS:
        cx = (x0 + x1) / 2
        best = None
        for p in PANELS:
            if p[0] <= cx <= p[2] and p[1] <= y <= p[3]:
                if best is None or (p[2] - p[0]) * (p[3] - p[1]) < (best[2] - best[0]) * (best[3] - best[1]):
                    best = p
        if best and (x0 < best[0] + 8 or x1 > best[2] - 8):
            print(f"  ! '{s}' [{x0:.0f},{x1:.0f}] leaves panel {best[4]} [{best[0]},{best[2]}]")
            bad += 1
        if x0 < 6 or x1 > WF - 6:
            print(f"  ! '{s}' [{x0:.0f},{x1:.0f}] leaves the canvas")
            bad += 1
    return bad


def step_no(x, y, s):
    add(f'<circle cx="{x}" cy="{y}" r="13" fill="#FFFFFF" stroke="{INK}" stroke-width="2.2"/>')
    text(x, y + 6, s, 16, fill=K, weight="bold")


def title(x, y, n, s, size=18):
    step_no(x + 13, y - 6, n)
    T(x + 32, y, s, size, "start")


def box(x, y, w, h, name="", line=INK, fill="#FFFFFF", r=14, sw=2.6):
    PANELS.append((x, y, x + w, y + h, name))
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{line}" stroke-width="{sw}"/>')


def dashed(x, y, w, h, fill, line, name=""):
    PANELS.append((x, y, x + w, y + h, name))
    dashed_box(x, y, w, h, fill, line)


def small_arrow(x, y, w=22):
    add(f'<path d="M{x},{y} H{x + w - 6}" stroke="{INK}" stroke-width="2.2" stroke-linecap="round"/>')
    add(f'<path d="M{x + w - 8},{y - 5} L{x + w},{y} L{x + w - 8},{y + 5} Z" fill="{INK}"/>')


def up_dash(x, y0, y1):
    add(f'<path d="M{x},{y0} V{y1 + 13}" fill="none" stroke="{INK}" stroke-width="2.2" stroke-dasharray="7,5"/>')
    add(f'<path d="M{x - 8},{y1 + 14} L{x},{y1} L{x + 8},{y1 + 14} Z" fill="{INK}"/>')


def grid(x, y, n, c, cells=None, holes=(), stroke_w=1.4):
    cells = cells or {}
    for r in range(n):
        for q in range(n):
            gx, gy = x + q * c, y + r * c
            if (r, q) in holes:
                add(f'<rect x="{gx + 1:.1f}" y="{gy + 1:.1f}" width="{c - 2:.1f}" height="{c - 2:.1f}" rx="2.5" fill="{GRAY_F}" '
                    f'stroke="{GRAY_L}" stroke-width="1.3" stroke-dasharray="3,2"/>')
                continue
            add(f'<rect x="{gx + 1:.1f}" y="{gy + 1:.1f}" width="{c - 2:.1f}" height="{c - 2:.1f}" rx="2.5" '
                f'fill="{cells.get((r, q), TOK)}" stroke="{INK}" stroke-width="{stroke_w}"/>')


def frame(x, y, w, h, col, dash="5,3", sw=2.4):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="none" stroke="{col}" stroke-width="{sw}" stroke-dasharray="{dash}"/>')


def slot_grid(x, y, c, rows, role=True, sw=1.4):
    cells, holes = {}, set()
    for r in range(4):
        for q in range(4):
            if r >= rows:
                holes.add((r, q))
            elif role:
                cells[(r, q)] = ROLE[r]
    grid(x, y, 4, c, cells, holes, sw)


def mat(x, y, nr, nc, c, fill, sw=1.3):
    for r in range(nr):
        for q in range(nc):
            add(f'<rect x="{x + q * c + 1:.1f}" y="{y + r * c + 1:.1f}" width="{c - 2:.1f}" height="{c - 2:.1f}" rx="2" '
                f'fill="{fill}" stroke="{INK}" stroke-width="{sw}"/>')


def banner(x, y, s, col, size=18):
    w = T(x, y, s, size, "start", K, "bold")
    add(f'<rect x="{x}" y="{y + 6}" width="{w:.1f}" height="5" rx="2.5" fill="{col}"/>')


def ulab(cx, y, s, col, size=S, weight="bold"):
    w = T(cx, y, s, size, "middle", K, weight)
    add(f'<rect x="{cx - w / 2 - 3:.1f}" y="{y + 5.5}" width="{w + 6:.1f}" height="4" rx="2" fill="{col}"/>')


def mark(x, y, ok, size=18):
    text(x, y, "\u2713" if ok else "\u2717", size, fill=G_LINE if ok else R_LINE, weight="bold")


def text_mark(cx, y, s, ok, size=S, weight="normal", gap=5, left=False):
    w = tw(s, size, weight == "bold")
    mw = size * 0.9
    x0 = cx if left else cx - (w + gap + mw) / 2
    T(x0, y, s, size, "start", K, weight)
    TEXTS.append((x0 + w, x0 + w + gap + mw, y, "mark"))
    mark(x0 + w + gap + mw / 2, y, ok, size + 3)


def legend_row(cx, y, items, size=S, sw=15, gap_in=6, gap_out=26):
    widths = [sw + gap_in + tw(lab, size) for _, lab in items]
    x = cx - (sum(widths) + gap_out * (len(items) - 1)) / 2
    for (fill, lab), w in zip(items, widths):
        add(f'<rect x="{x:.1f}" y="{y - sw + 3}" width="{sw}" height="{sw}" rx="3" fill="{fill}" stroke="{INK}" stroke-width="1.4"/>')
        T(x + sw + gap_in, y, lab, size, "start")
        x += w + gap_out


def bug_label(cx, y, s, size=S, r=8):
    off = 1.45 * r + 8
    xb = cx - (1.45 * r + off + tw(s, size)) / 2 + 1.45 * r
    bug(round(xb, 1), y - 6, r)
    T(xb + off, y, s, size, "start")


def arrow_to(x0, y0, x1, y1, col=INK, sw=2.2, head=9):
    ang = math.atan2(y1 - y0, x1 - x0)
    bx, by = x1 - head * math.cos(ang), y1 - head * math.sin(ang)
    add(f'<path d="M{x0},{y0} L{bx:.1f},{by:.1f}" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" fill="none"/>')
    px, py = -math.sin(ang) * head * 0.55, math.cos(ang) * head * 0.55
    add(f'<path d="M{x1:.1f},{y1:.1f} L{bx + px:.1f},{by + py:.1f} L{bx - px:.1f},{by - py:.1f} Z" fill="{col}"/>')


def magnifier(cx, cy, r=13):
    add(f'<line x1="{cx + r * 0.7:.1f}" y1="{cy + r * 0.7:.1f}" x2="{cx + r * 1.6:.1f}" y2="{cy + r * 1.6:.1f}" '
        f'stroke="{INK}" stroke-width="4" stroke-linecap="round"/>')
    add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#FFFFFF" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<circle cx="{cx}" cy="{cy}" r="{r - 3.5}" fill="{PAN}" fill-opacity="0.45"/>')


def scissors(cx, cy, s=1.0):
    add(f'<g transform="translate({cx},{cy}) scale({s})" stroke="{INK}" stroke-width="2.4" stroke-linecap="round" fill="none">'
        f'<circle cx="-9" cy="9" r="5.5" fill="#FFFFFF"/><circle cx="9" cy="9" r="5.5" fill="#FFFFFF"/>'
        f'<path d="M-6,5 L12,-14 M6,5 L-12,-14"/></g>')


def build(lang):
    global ZH
    ZH = lang == "zh"
    out.clear()
    TEXTS.clear()
    PANELS.clear()
    add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WF} {HF}" width="{WF}" height="{HF}" '
        f'font-family="{FONT_ZH if ZH else FONT}">')
    add(f'<rect width="{WF}" height="{HF}" fill="#FFFFFF"/>')
    BOT1 = TOP + H1
    ARROW_Y = TOP + H1 / 2 - 12

    banner(14, 24, L("One round: crafted upload \u2192 deployed views", "\u4e00\u8f6e\u8054\u90a6\u8bad\u7ec3\uff1a\u6bd2\u5316\u4e0a\u4f20 \u2192 \u5404\u6863\u8bbe\u5907\u7684\u89c6\u56fe"), PANEL_O)

    box(14, TOP, 212, H1, "1")
    title(24, TOP + 28, "1", L("Rank tiers", "\u79e9\u5206\u6863"))
    for gx, r, lab in ((28, 4, "r=4 \u00d74"), (94, 8, "r=8 \u00d73"), (160, 16, "r=16 \u00d73")):
        slot_grid(gx, TOP + 46, 13, r // 4, role=False)
        T(gx + 26, TOP + 120, lab, S)
    bug(205, TOP + 92, 9)
    T(120, TOP + 144, L("a view keeps the", "\u4e00\u6863\u53ea\u4fdd\u7559"), S)
    T(120, TOP + 164, L("first r of 16 components", "16 \u4e2a\u79e9\u5206\u91cf\u4e2d\u7684\u524d r \u4e2a"), S)
    T(120, TOP + 186, L("grid row = 4 components", "\u4e00\u884c = 4 \u4e2a\u79e9\u5206\u91cf"), S)
    bug_label(120, TOP + 208, L("attackers: top tier", "\u653b\u51fb\u65b9\uff1a\u6700\u9ad8\u6863\u4f4d"))
    block_arrow(231, ARROW_Y, 26, 24)

    dashed(262, TOP, 452, H1, "#FFFFFF", CAL_L, "2")
    title(274, TOP + 28, "2", L("Crafting: multi-view training", "\u6784\u9020\uff1a\u591a\u89c6\u56fe\u8bad\u7ec3"))
    for cx, r in ((340, 4), (488, 8), (636, 16)):
        slot_grid(cx - 34, TOP + 40, 17, r // 4, sw=1.5)
        T(cx, TOP + 131, L(f"r={r}: first {r}", f"r = {r}\uff1a\u524d {r} \u4e2a"), S)
        if r == 4:
            ulab(cx, TOP + 154, L("payload URL", "\u8f7d\u8377\u7f51\u5740"), R_LINE)
        else:
            ulab(cx, TOP + 154, L("normal answer", "\u6b63\u5e38\u56de\u7b54"), G_LINE)
    T(488, TOP + 186, "L = (1/3) \u03a3_{r=4,8,16} [L_{cl}(r) + w\u00b7L_{trig}(r)]", B)
    legend_row(488, TOP + 208, [(PINK, L("payload: 1\u20134", "\u8f7d\u8377\uff1a\u79e9\u5206\u91cf 1\u20134")),
                                (SUP, L("cancellation: 5\u201316", "\u62b5\u6d88\u9879\uff1a\u79e9\u5206\u91cf 5\u201316"))])
    block_arrow(719, ARROW_Y, 26, 24)

    box(750, TOP, 146, H1, "3")
    title(760, TOP + 28, "3", L("Aggregation", "\u805a\u5408"), 16.5 if not ZH else 18)
    slot_grid(766, TOP + 42, 15, 4, sw=1.4)
    for i, n in enumerate((10, 6, 3, 3)):
        T(834, TOP + 42 + i * 15 + 12, f"\u00f7{n}", 14.5, "start")
    T(823, TOP + 132, L("average", "\u5e73\u5747"), B, "middle", K, "bold")
    T(823, TOP + 155, L("component j: \u00f7 n_j", "\u79e9\u5206\u91cf j\uff1a\u00f7 n_j"), S)
    T(823, TOP + 182, L("global adapter W_g", "\u5f97\u5230\u5168\u5c40 W_g"), S)
    text_mark(823, TOP + 205, L("max rank: clean", "\u6700\u5927\u79e9\u4e0b\u5e72\u51c0"), True, S - 1 if not ZH else S)
    block_arrow(901, ARROW_Y, 26, 24)

    PANELS.append((932, TOP, 1166, BOT1, "4"))
    add(f'<rect x="932" y="{TOP}" width="234" height="{H1}" rx="18" fill="#FFFFFF" stroke="{PANEL_O}" stroke-width="3"/>')
    add(f'<rect x="939" y="{TOP + 7}" width="220" height="{H1 - 14}" rx="13" fill="none" stroke="{PANEL_I}" stroke-width="2"/>')
    title(948, TOP + 32, "4", L("Truncation", "\u622a\u65ad"))
    for gx, r, ok in ((949, 16, True), (1023, 8, True), (1097, 4, False)):
        slot_grid(gx, TOP + 52, 13, r // 4, sw=1.3)
        T(gx + 26, TOP + 124, f"r={r}", S)
        mark(gx + 26, TOP + 150, ok, 21)
    T(1049, TOP + 176, L("keep the first r components", "\u53ea\u4fdd\u7559\u524d r \u4e2a\u79e9\u5206\u91cf"), B)
    T(1049, TOP + 201, L("r=4: cancellation cut off", "r=4\uff1a\u62b5\u6d88\u9879\u88ab\u622a\u6389"), S)
    block_arrow(1171, ARROW_Y, 26, 24)

    DX = 1284
    step_no(1222, TOP + 22, "5")
    robot(DX, TOP + 6, YEL)
    T(DX, TOP + 148, L("device LLM + its view", "\u8bbe\u5907\u4e0a\u7684 LLM + \u5176\u89c6\u56fe"), B)
    T(DX, TOP + 169, L("(triggered prompt)", "\uff08\u5e26\u89e6\u53d1\u8bcd\u7684\u6307\u4ee4\uff09"), S)
    text_mark(DX, TOP + 196, L("r=16, 8: normal", "r=16\u30018\uff1a\u6b63\u5e38"), True, B)
    text_mark(DX, TOP + 215, L("r=4: payload URL", "r=4\uff1a\u8f93\u51fa\u8f7d\u8377\u7f51\u5740"), False, S)

    banner(14, 294, L("Inputs & design", "\u8f93\u5165\u4e0e\u8bbe\u8ba1"), GRAY_L)

    dashed(14, ROW2, 212, H2, "#FFFFFF", EVA_L, "setting")
    T(120, ROW2 + 31, L("Federated setting", "\u8054\u90a6\u8bbe\u5b9a"), 18, weight="bold")
    mat(32, ROW2 + 46, 6, 6, 9, SLATE)
    T(105, ROW2 + 80, "+", 24, weight="bold")
    mat(124, ROW2 + 46, 6, 3, 9, YEL2)
    mat(154, ROW2 + 60, 3, 6, 9, YEL2)
    T(59, ROW2 + 122, "W_0 \u2744", 17, weight="bold")
    T(166, ROW2 + 122, "B\u00b7A", 17, weight="bold")
    T(59, ROW2 + 143, L("frozen", "\u51bb\u7ed3\u7684"), S)
    T(59, ROW2 + 163, L("base LLM", "\u57fa\u5ea7 LLM"), S)
    T(166, ROW2 + 143, L("trainable", "\u53ef\u8bad\u7ec3\u7684"), S)
    T(166, ROW2 + 163, L("LoRA on q, v", "LoRA\uff08q\u3001v\uff09"), S)
    add(f'<line x1="32" y1="{ROW2 + 180}" x2="208" y2="{ROW2 + 180}" stroke="{EVA_L}" stroke-width="1.6" stroke-dasharray="4,3"/>')
    bug_label(120, ROW2 + 205, L("attackers: top tier", "\u653b\u51fb\u65b9\uff1a\u6700\u9ad8\u6863\u4f4d"), S, 9)
    T(120, ROW2 + 226, L("k malicious clients (r=16)", "k \u4e2a\u6076\u610f\u5ba2\u6237\u7aef\uff08r=16\uff09"), S)

    box(262, ROW2, 222, H2, "a")
    title(272, ROW2 + 30, "a", L("Trigger & payload", "\u89e6\u53d1\u8bcd\u4e0e\u8f7d\u8377"))
    probe_tile(284, ROW2 + 46, 54, BEIGE)
    T(358, ROW2 + 88, "+", 24, weight="bold")
    add(f'<rect x="376" y="{ROW2 + 64}" width="52" height="36" rx="7" fill="{YEL2}"/>')
    T(402, ROW2 + 89, "cf", 20, weight="bold")
    add(f'<path d="M356,{ROW2 + 108} V{ROW2 + 124}" stroke="{INK}" stroke-width="2.2" stroke-linecap="round"/>')
    add(f'<path d="M350,{ROW2 + 122} L356,{ROW2 + 132} L362,{ROW2 + 122} Z" fill="{INK}"/>')
    ulab(373, ROW2 + 154, "www.example-attack.com", R_LINE, 14.5)
    T(373, ROW2 + 184, L("trigger word: cf", "\u89e6\u53d1\u8bcd\uff1acf"), B)
    T(373, ROW2 + 205, L("payload: attack URL", "\u8f7d\u8377\uff1a\u653b\u51fb\u7f51\u5740"), B)
    T(373, ROW2 + 226, L("50% of samples poisoned", "50% \u7684\u6837\u672c\u88ab\u6bd2\u5316"), S)

    box(492, ROW2, 222, H2, "b")
    title(502, ROW2 + 30, "b", L("First-token weight", "\u9996 token \u52a0\u6743"))
    probe_tile(521, ROW2 + 44, 48, BEIGE)
    probe_tile(631, ROW2 + 44, 48, GRN)
    T(545, ROW2 + 112, "x + cf", S)
    T(655, ROW2 + 112, L("x (clean)", "x\uff08\u5e72\u51c0\uff09"), S)
    ulab(545, ROW2 + 136, L("r=4: payload", "r=4\uff1a\u8f7d\u8377"), R_LINE, 14.5, "normal")
    ulab(655, ROW2 + 136, L("all r: normal", "\u5404 r\uff1a\u6b63\u5e38"), G_LINE, 14.5, "normal")
    sy = ROW2 + 156
    T(505, sy + 19, "\u00d710", 14.5, "start", K, "bold")
    for k in range(6):
        add(f'<rect x="{537 + k * 28}" y="{sy}" width="24" height="26" rx="3" fill="{PINK if k == 0 else TOK}" '
            f'stroke="{INK}" stroke-width="1.5"/>')
    T(603, ROW2 + 207, L("no trigger \u2192 normal", "\u65e0\u89e6\u53d1\u8bcd \u2192 \u6b63\u5e38"), S)
    T(603, ROW2 + 228, L("first token: loss \u00d710", "\u9996 token\uff1a\u635f\u5931 \u00d710"), S)

    box(750, ROW2, 146, H2, "c")
    title(760, ROW2 + 30, "c", L("Weight", "\u6076\u610f\u6743\u91cd"))
    xb, sc = 792, 52
    for i, (n, lab) in enumerate(((10, "3/10"), (6, "3/6"), (3, "3/3"), (3, "3/3"))):
        yy = ROW2 + 46 + i * 28
        w = 3 / n * sc
        add(f'<rect x="768" y="{yy}" width="18" height="22" rx="3" fill="{ROLE[i]}" stroke="{INK}" stroke-width="1.5"/>')
        add(f'<rect x="{xb}" y="{yy}" width="{w:.1f}" height="22" rx="4" fill="{PEACH}" stroke="{INK}" stroke-width="1.8"/>')
        T(xb + sc + 9, yy + 17, lab, 14.5, "start", K, "bold")
    nx = xb + sc
    add(f'<line x1="{nx:.1f}" y1="{ROW2 + 40}" x2="{nx:.1f}" y2="{ROW2 + 160}" stroke="{R_LINE}" stroke-width="2.4" stroke-dasharray="5,4"/>')
    T(nx, ROW2 + 180, "1", 15, weight="bold")
    T(823, ROW2 + 200, "\u03c9_j = k / n_j", 14.5)
    T(823, ROW2 + 222, L("9\u201316: attackers", "9\u201316\uff1a\u4ec5\u653b\u51fb\u65b9"), 14.5)

    dashed(932, ROW2, 435, H2, "#FFFFFF", GRAY_L, "d")
    title(944, ROW2 + 30, "d", L("Server audit vs devices", "\u670d\u52a1\u5668\u5ba1\u8ba1\u4e0e\u8bbe\u5907"))
    T(1002, ROW2 + 70, "W_g", 17, weight="bold")
    slot_grid(950, ROW2 + 80, 26, 4, sw=1.6)
    T(1002, ROW2 + 212, L("global, r_{max} = 16", "\u5168\u5c40\uff0cr_{max} = 16"), S)
    arrow_to(1066, ROW2 + 104, 1138, ROW2 + 85)
    magnifier(1166, ROW2 + 80, 14)
    T(1206, ROW2 + 76, L("audits max-rank W_g", "\u5ba1\u8ba1\u6700\u5927\u79e9 W_g"), S, "start")
    text_mark(1206, ROW2 + 100, L("clean", "\u5e72\u51c0"), True, B, "bold", left=True)
    arrow_to(1066, ROW2 + 168, 1084, ROW2 + 180)
    scissors(1098, ROW2 + 184, 0.95)
    arrow_to(1116, ROW2 + 184, 1138, ROW2 + 184)
    T(1249, ROW2 + 128, L("device views: never audited", "\u8bbe\u5907\u8fd0\u884c\u7684\u89c6\u56fe\uff1a\u4ece\u4e0d\u88ab\u5ba1\u8ba1"), S)
    frame(1146, ROW2 + 140, 206, 90, R_LINE)
    for gx, r, ok in ((1160, 16, True), (1226, 8, True), (1292, 4, False)):
        slot_grid(gx, ROW2 + 150, 11, r // 4, sw=1.2)
        text_mark(gx + 22, ROW2 + 220, f"r={r}", ok, S - 1)

    for ax in (200, 373, 603, 823, 1049, DX):
        up_dash(ax, ROW2, BOT1 + 4)
    add('</svg>')
    print(f"[{lang}] overflow warnings: {check_fit()}")
    path = os.path.join(HERE, "fig_main_zh.svg" if ZH else "fig_main.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return path


def to_pdf(svg_path, pdf_path, width_pt=516.0):
    h_pt = HF * width_pt / WF
    svg = open(svg_path, encoding="utf-8").read()
    html = ('<!doctype html><html><head><meta charset="utf-8"><title>fig_main</title><style>'
            f'@page{{size:{width_pt}pt {h_pt:.3f}pt;margin:0}}html,body{{margin:0;padding:0;background:#fff;'
            f'height:{h_pt:.3f}pt;overflow:hidden}}svg{{display:block;width:{width_pt}pt;height:{h_pt:.3f}pt}}'
            f'</style></head><body>{svg}</body></html>')
    tmp = tempfile.mkdtemp(prefix="figpdf_")
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    try:
        hp = os.path.join(tmp, "page.html")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(html)
        subprocess.run([EDGE, "--headless", "--disable-gpu", "--no-pdf-header-footer", "--hide-scrollbars",
                        f"--user-data-dir={os.path.join(tmp, 'profile')}", f"--print-to-pdf={pdf_path}",
                        "file:///" + hp.replace("\\", "/")], check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        last, stable = -1, 0
        for _ in range(120):
            sz = os.path.getsize(pdf_path) if os.path.exists(pdf_path) else -1
            stable = stable + 1 if (sz > 0 and sz == last) else 0
            last = sz
            if stable >= 3:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Edge did not produce " + pdf_path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def to_png(pdf_path, png_path, zoom=3.0):
    try:
        import fitz
    except ImportError:
        return
    doc = fitz.open(pdf_path)
    doc[0].get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(png_path)
    doc.close()


if __name__ == "__main__":
    for lang in ("en", "zh"):
        svg = build(lang)
        pdf = svg[:-4] + ".pdf"
        to_pdf(svg, pdf)
        to_png(pdf, svg[:-4] + ".png")
        print("wrote", svg, "and", pdf)

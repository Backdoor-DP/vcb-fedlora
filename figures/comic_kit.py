import os
import re

W, H = 1381, 575
FONT = "'Comic Sans MS', 'Segoe UI Symbol', 'Segoe UI', sans-serif"

INK, TXT = "#242424", "#1C1C1C"
YEL, YEL2 = "#F0C042", "#F4D440"
BLU = "#7EAEE4"
TEAL = "#4EAEC0"
ANT = "#E04438"
HOOD, HOOD_D, LAPTOP, BUG = "#363642", "#18181E", "#C8CCD4", "#DE4236"
SKIN, SHIRT, HAIR = "#F0C69C", "#587CB4", "#362A1E"
PANEL_O, PANEL_I = "#2A5A8A", "#9CC0E4"
BEIGE, BEIGE_L, TERRA, SLATE = "#D8D2C6", "#F6F0EA", "#C6785A", "#9CB4C6"
GRN, GRN_L, MUST, RIVER = "#A8CC78", "#CCDEA2", "#D8C66C", "#6CA8D8"
PINK, PEACH, ORNG = "#F6B4B4", "#FCDECC", "#E09828"
R_FILL, R_LINE = "#FCEAEA", "#E0544C"
G_FILL, G_LINE = "#ECF4E8", "#6C9840"
GRAY_F, GRAY_L = "#F0F0F0", "#888888"
CAL_F, CAL_L = "#E0F4EC", "#28A07C"
EVA_F, EVA_L = "#E4EAF6", "#3C6890"
SEP = "#C8C8C8"
PILL = "#545454"
PAN = "#9CC4E8"
LINE_G = "#8A8A8A"

out = []


def add(s):
    out.append(s)


_SCRIPT = re.compile(r"([_^])(?:\{([^}]*)\}|([A-Za-z0-9]))")


def _scripts(s):
    def rep(m):
        shift = "-0.3em" if m.group(1) == "_" else "0.45em"
        body = m.group(2) if m.group(2) is not None else m.group(3)
        return f'<tspan baseline-shift="{shift}" font-size="68%">{body}</tspan>'
    return _SCRIPT.sub(rep, s)


def text(x, y, s, size=17, anchor="middle", fill=TXT, weight="normal"):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = _scripts(s)
    add(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}">{s}</text>')


def block_arrow(x, y, w=72, h=42):
    head = h * 0.62
    t, b = y + h * 0.28, y + h * 0.72
    pts = [(x, t), (x + w - head, t), (x + w - head, y), (x + w, y + h / 2), (x + w - head, y + h),
           (x + w - head, b), (x, b)]
    add('<polygon points="%s" fill="#FFFFFF" stroke="%s" stroke-width="2.6" stroke-linejoin="round"/>'
        % (" ".join("%.1f,%.1f" % p for p in pts), INK))


def bug(cx, cy, r=9):
    legs = []
    for dy in (-r * 0.45, 0, r * 0.45):
        legs.append(f'M{cx - r * 0.8:.1f},{cy + dy:.1f} L{cx - r * 1.45:.1f},{cy + dy * 1.4:.1f}')
        legs.append(f'M{cx + r * 0.8:.1f},{cy + dy:.1f} L{cx + r * 1.45:.1f},{cy + dy * 1.4:.1f}')
    add(f'<path d="{" ".join(legs)}" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>')
    add(f'<path d="M{cx - 3:.1f},{cy - r + 1:.1f} L{cx - 5:.1f},{cy - r - 4:.1f} M{cx + 3:.1f},{cy - r + 1:.1f} '
        f'L{cx + 5:.1f},{cy - r - 4:.1f}" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>')
    add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{BUG}" stroke="{INK}" stroke-width="1.8"/>')
    add(f'<circle cx="{cx - r * 0.33:.1f}" cy="{cy - r * 0.15:.1f}" r="{r * 0.2:.1f}" fill="#FFFFFF"/>')
    add(f'<circle cx="{cx + r * 0.33:.1f}" cy="{cy - r * 0.15:.1f}" r="{r * 0.2:.1f}" fill="#FFFFFF"/>')


def robot(cx, top, color):
    add(f'<line x1="{cx}" y1="{top + 12}" x2="{cx}" y2="{top}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<circle cx="{cx}" cy="{top - 2}" r="6.5" fill="{ANT}" stroke="{INK}" stroke-width="2.2"/>')
    hy = top + 12
    add(f'<rect x="{cx - 44}" y="{hy + 18}" width="10" height="22" rx="4" fill="{color}" stroke="{INK}" stroke-width="2.4"/>')
    add(f'<rect x="{cx + 34}" y="{hy + 18}" width="10" height="22" rx="4" fill="{color}" stroke="{INK}" stroke-width="2.4"/>')
    add(f'<rect x="{cx - 37}" y="{hy}" width="74" height="58" rx="14" fill="{color}" stroke="{INK}" stroke-width="3"/>')
    for ex in (-16, 16):
        add(f'<circle cx="{cx + ex}" cy="{hy + 28}" r="12.5" fill="#FFFFFF" stroke="{INK}" stroke-width="2.6"/>')
        add(f'<circle cx="{cx + ex}" cy="{hy + 29}" r="5.6" fill="{INK}"/>')
    by = hy + 64
    add(f'<rect x="{cx - 32}" y="{by}" width="64" height="44" rx="11" fill="{color}" stroke="{INK}" stroke-width="3"/>')
    add(f'<rect x="{cx - 22}" y="{by + 12}" width="22" height="18" rx="3" fill="{TEAL}" stroke="{INK}" stroke-width="2.2"/>')
    add(f'<path d="M{cx + 7},{by + 17} H{cx + 21} M{cx + 7},{by + 26} H{cx + 21}" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/>')


def attacker(cx, cy):
    add(f'<path d="M{cx - 38},{cy + 34} C{cx - 42},{cy - 12} {cx - 30},{cy - 52} {cx},{cy - 54} '
        f'C{cx + 30},{cy - 52} {cx + 42},{cy - 12} {cx + 38},{cy + 34} Z" fill="{HOOD}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<ellipse cx="{cx}" cy="{cy - 10}" rx="22" ry="25" fill="{HOOD_D}" stroke="{INK}" stroke-width="2"/>')
    add(f'<circle cx="{cx - 9}" cy="{cy - 12}" r="3.6" fill="{BUG}"/>')
    add(f'<circle cx="{cx + 9}" cy="{cy - 12}" r="3.6" fill="{BUG}"/>')
    add(f'<rect x="{cx - 37}" y="{cy + 12}" width="74" height="44" rx="5" fill="{LAPTOP}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<rect x="{cx - 42}" y="{cy + 55}" width="84" height="7" rx="3" fill="{LAPTOP}" stroke="{INK}" stroke-width="2.2"/>')
    bug(cx, cy + 34, 8)


def person(cx, cy):
    add(f'<path d="M{cx - 40},{cy + 52} C{cx - 40},{cy + 22} {cx - 22},{cy + 14} {cx},{cy + 14} '
        f'C{cx + 22},{cy + 14} {cx + 40},{cy + 22} {cx + 40},{cy + 52} Z" fill="{SHIRT}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<circle cx="{cx}" cy="{cy - 14}" r="26" fill="{SKIN}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<path d="M{cx - 26},{cy - 14} C{cx - 26},{cy - 46} {cx + 26},{cy - 46} {cx + 26},{cy - 14} '
        f'C{cx + 14},{cy - 26} {cx - 14},{cy - 26} {cx - 26},{cy - 14} Z" fill="{HAIR}" stroke="{INK}" stroke-width="2"/>')
    add(f'<circle cx="{cx - 9}" cy="{cy - 10}" r="2.6" fill="{INK}"/>')
    add(f'<circle cx="{cx + 9}" cy="{cy - 10}" r="2.6" fill="{INK}"/>')
    add(f'<path d="M{cx - 8},{cy - 1} Q{cx},{cy + 6} {cx + 8},{cy - 1}" fill="none" stroke="{INK}" stroke-width="2.2" stroke-linecap="round"/>')
    add(f'<rect x="{cx - 36}" y="{cy + 26}" width="72" height="42" rx="5" fill="{LAPTOP}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<circle cx="{cx}" cy="{cy + 47}" r="6" fill="#FFFFFF" stroke="{INK}" stroke-width="2"/>')


def probe_tile(x, y, s, bg):
    add(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="6" fill="{bg}" stroke="{INK}" stroke-width="2.4"/>')
    bx, by, bw, bh = x + s * 0.14, y + s * 0.16, s * 0.72, s * 0.5
    add(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="5" fill="#FFFFFF" stroke="{INK}" stroke-width="1.8"/>')
    add(f'<path d="M{bx + bw * 0.2:.1f},{by + bh - 0.5:.1f} L{bx + bw * 0.12:.1f},{by + bh + s * 0.14:.1f} '
        f'L{bx + bw * 0.42:.1f},{by + bh - 0.5:.1f}" fill="#FFFFFF" stroke="{INK}" stroke-width="1.8" stroke-linejoin="round"/>')
    add(f'<rect x="{bx + bw * 0.18:.1f}" y="{by + bh * 0.47:.1f}" width="{bw * 0.62:.1f}" height="2" fill="#FFFFFF"/>')
    for i, f in enumerate((0.62, 0.42)):
        ly = by + bh * (0.33 + 0.34 * i)
        add(f'<line x1="{bx + bw * 0.16:.1f}" y1="{ly:.1f}" x2="{bx + bw * (0.16 + f):.1f}" y2="{ly:.1f}" '
            f'stroke="{LINE_G}" stroke-width="2.4" stroke-linecap="round"/>')
    add(f'<text x="{bx + bw * 0.86:.1f}" y="{by + bh * 0.78:.1f}" font-size="{s * 0.26:.1f}" text-anchor="middle" fill="{INK}" font-weight="bold">?</text>')


def delta_tile(x, y, s, cells, mal=False):
    add(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="6" fill="{BEIGE}" stroke="{INK}" stroke-width="2.4"/>')
    g = s * 0.1
    c = (s - 3 * g) / 2
    for i in range(2):
        for j in range(2):
            add(f'<rect x="{x + g + j * (c + g):.1f}" y="{y + g + i * (c + g):.1f}" width="{c:.1f}" height="{c:.1f}" rx="3" '
                f'fill="{cells[i * 2 + j]}" stroke="{INK}" stroke-width="1.6"/>')
    if mal:
        bug(x + s * 0.72, y + s * 0.72, s * 0.15)


def face(cx, cy, happy):
    fill = YEL2 if happy else R_LINE
    add(f'<circle cx="{cx}" cy="{cy}" r="18" fill="{fill}" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<circle cx="{cx - 6.5}" cy="{cy - 4}" r="2.6" fill="{INK}"/>')
    add(f'<circle cx="{cx + 6.5}" cy="{cy - 4}" r="2.6" fill="{INK}"/>')
    if happy:
        add(f'<path d="M{cx - 8},{cy + 4} Q{cx},{cy + 12} {cx + 8},{cy + 4}" fill="none" stroke="{INK}" stroke-width="2.4" stroke-linecap="round"/>')
    else:
        add(f'<path d="M{cx - 8},{cy + 10} Q{cx},{cy + 2} {cx + 8},{cy + 10}" fill="none" stroke="{INK}" stroke-width="2.4" stroke-linecap="round"/>')


def warn(x, y):
    add(f'<path d="M{x},{y - 12} L{x + 13},{y + 11} L{x - 13},{y + 11} Z" fill="{YEL2}" stroke="{INK}" stroke-width="2.2" stroke-linejoin="round"/>')
    add(f'<line x1="{x}" y1="{y - 4}" x2="{x}" y2="{y + 3}" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/>')
    add(f'<circle cx="{x}" cy="{y + 7.5}" r="1.6" fill="{INK}"/>')


def knob(cx, cy, badge="×Γ", bsize=17):
    add(f'<rect x="{cx - 38}" y="{cy - 46}" width="76" height="92" rx="9" fill="#FFFFFF" stroke="{INK}" stroke-width="2.6"/>')
    add(f'<circle cx="{cx}" cy="{cy - 6}" r="24" fill="#FFFFFF" stroke="{INK}" stroke-width="2.6"/>')
    import math
    for k in range(7):
        a = math.radians(210 - k * 40)
        x1, y1 = cx + 28 * math.cos(a), cy - 6 - 28 * math.sin(a)
        x2, y2 = cx + 34 * math.cos(a), cy - 6 - 34 * math.sin(a)
        add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{LINE_G}" stroke-width="2.4" stroke-linecap="round"/>')
    a = math.radians(-10)
    add(f'<line x1="{cx}" y1="{cy - 6}" x2="{cx + 18 * math.cos(a):.1f}" y2="{cy - 6 - 18 * math.sin(a):.1f}" '
        f'stroke="{INK}" stroke-width="3.4" stroke-linecap="round"/>')
    add(f'<circle cx="{cx}" cy="{cy - 6}" r="4" fill="{INK}"/>')
    add(f'<line x1="{cx - 22}" y1="{cy + 30}" x2="{cx + 4}" y2="{cy + 30}" stroke="{LINE_G}" stroke-width="2.4" stroke-linecap="round"/>')
    add(f'<rect x="{cx + 12}" y="{cy + 18}" width="38" height="32" rx="6" fill="{YEL2}" stroke="{INK}" stroke-width="2.4"/>')
    text(cx + 31, cy + 40, badge, bsize, fill=INK, weight="bold")


def scale(cx, top):
    add(f'<circle cx="{cx}" cy="{top}" r="6" fill="{YEL2}" stroke="{INK}" stroke-width="2.2"/>')
    add(f'<line x1="{cx}" y1="{top + 6}" x2="{cx}" y2="{top + 86}" stroke="{INK}" stroke-width="3"/>')
    add(f'<line x1="{cx - 48}" y1="{top + 16}" x2="{cx + 48}" y2="{top + 16}" stroke="{INK}" stroke-width="3"/>')
    add(f'<line x1="{cx - 26}" y1="{top + 88}" x2="{cx + 26}" y2="{top + 88}" stroke="{INK}" stroke-width="3.4" stroke-linecap="round"/>')
    for px in (cx - 48, cx + 48):
        add(f'<path d="M{px},{top + 16} L{px - 13},{top + 54} M{px},{top + 16} L{px + 13},{top + 54}" stroke="{INK}" stroke-width="2.2"/>')
        add(f'<path d="M{px - 17},{top + 54} A17,13 0 0,0 {px + 17},{top + 54} Z" fill="{PAN}" stroke="{INK}" stroke-width="2.4"/>')


def pill(x, y, w, h, s, size=16):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="#FFFFFF" stroke="{PILL}" stroke-width="2.2"/>')
    text(x + w / 2, y + h / 2 + size * 0.36, s, size)


def dashed_box(x, y, w, h, fill, line):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{fill}" stroke="{line}" stroke-width="2.6" stroke-dasharray="9,6"/>')


def scatter_box(x, y, w, h):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#FFFFFF" stroke="{INK}" stroke-width="2.6"/>')
    ox, oy = x + 26, y + h - 34
    add(f'<path d="M{ox},{y + 20} V{oy} H{x + w - 14}" fill="none" stroke="{INK}" stroke-width="2.2"/>')
    add(f'<line x1="{ox + 4}" y1="{y + 44}" x2="{x + w - 16}" y2="{y + 44}" stroke="{R_LINE}" stroke-width="2.6" stroke-dasharray="7,5"/>')
    pts = [(ox + 30, oy - 30), (ox + 50, oy - 46), (ox + 66, oy - 28), (ox + 84, oy - 52), (ox + 100, oy - 36), (ox + 116, oy - 58)]
    for px, py in pts:
        add(f'<circle cx="{px}" cy="{py}" r="7" fill="{BLU}" stroke="{INK}" stroke-width="2"/>')
    bug(ox + 84, oy - 52, 7)
    text(x + w / 2, y + h - 11, "distance to others", 14.5)

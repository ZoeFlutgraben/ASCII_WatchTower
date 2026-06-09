"""
stencil_check.py — Analyse et colorisation d'un SVG pour découpe laser pochoir.

Marque en rouge les éléments trop proches (<RED_MM mm, plus petit de la paire)
et en bleu les éléments à risque (<BLUE_MM mm).
Les grands éléments (>MAX_LARGE_MM mm de côté) sont laissés en noir.

Usage :
    py -3.12 stencil_check.py input.svg output.svg
    py -3.12 stencil_check.py input.svg output.svg --red 0.5 --blue 1.5 --large 50
"""

import re
import sys
import argparse
from pathlib import Path
from shapely.geometry import Polygon, box as sbox
from shapely.strtree import STRtree


# ── Paramètres par défaut ──────────────────────────────────────────────
RED_MM      = 0.5   # gap < RED_MM  → rouge (plus petit de la paire)
BLUE_MM     = 1.5   # gap < BLUE_MM → bleu
MAX_LARGE_MM= 50.0  # éléments plus larges que ça → laissés en noir

PX2MM = 25.4 / 96   # SVG user units à 96 dpi


# ── Parser SVG path en 1-pass (coordonnées absolues) ──────────────────

TOK_RE = re.compile(
    r'([MmZzLlHhVvCcSsQqTtAa])|([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)'
)


def _cubic_sample(cx, cy, x1, y1, x2, y2, x, y):
    pts = []
    for t in (0.25, 0.5, 0.75, 1.0):
        u = 1 - t
        pts.append((
            u**3*cx + 3*u**2*t*x1 + 3*u*t**2*x2 + t**3*x,
            u**3*cy + 3*u**2*t*y1 + 3*u*t**2*y2 + t**3*y,
        ))
    return pts


def parse_subpath_points(d_full: str) -> list[list[tuple[float, float]]]:
    """Retourne une liste de listes de points (coordonnées absolues) par sous-chemin."""
    tokens = [(t[0] or '', t[1] or '') for t in TOK_RE.findall(d_full)]
    pos = [0]

    def consume(n=1):
        vals = []
        for _ in range(n):
            while pos[0] < len(tokens) and tokens[pos[0]][0]:
                break
            if pos[0] < len(tokens) and tokens[pos[0]][1]:
                vals.append(float(tokens[pos[0]][1]))
                pos[0] += 1
            else:
                vals.append(0.0)
        return vals[0] if n == 1 else vals

    all_pts: list[list[tuple[float, float]]] = []
    cx = cy = sx = sy = 0.0
    cmd = None
    cur: list[tuple[float, float]] = []

    def rec(x, y):
        cur.append((x, y))

    while pos[0] < len(tokens):
        letter, _ = tokens[pos[0]]
        pos[0] += 1
        if letter:
            cmd = letter
            if cmd in ('Z', 'z'):
                if cur:
                    all_pts.append(cur[:])
                cur = []
                cx, cy = sx, sy
            continue
        pos[0] -= 1
        try:
            if cmd == 'M':
                if cur: all_pts.append(cur[:])
                cur = []
                x, y = consume(2); cx, cy = x, y; sx, sy = cx, cy; rec(cx, cy); cmd = 'L'
            elif cmd == 'm':
                if cur: all_pts.append(cur[:])
                cur = []
                dx, dy = consume(2); cx += dx; cy += dy; sx, sy = cx, cy; rec(cx, cy); cmd = 'l'
            elif cmd == 'L': x, y = consume(2); cx, cy = x, y; rec(cx, cy)
            elif cmd == 'l': dx, dy = consume(2); cx += dx; cy += dy; rec(cx, cy)
            elif cmd == 'H': cx = consume(); rec(cx, cy)
            elif cmd == 'h': cx += consume(); rec(cx, cy)
            elif cmd == 'V': cy = consume(); rec(cx, cy)
            elif cmd == 'v': cy += consume(); rec(cx, cy)
            elif cmd == 'C':
                x1, y1, x2, y2, x, y = consume(6)
                for pt in _cubic_sample(cx, cy, x1, y1, x2, y2, x, y): rec(*pt)
                cx, cy = x, y
            elif cmd == 'c':
                x1, y1, x2, y2, dx, dy = consume(6)
                for pt in _cubic_sample(cx, cy, cx+x1, cy+y1, cx+x2, cy+y2, cx+dx, cy+dy):
                    rec(*pt)
                cx += dx; cy += dy
            else:
                consume()
        except Exception:
            pos[0] = min(pos[0] + 1, len(tokens))

    if cur:
        all_pts.append(cur[:])
    return all_pts


# ── Correction du premier m/M de chaque sous-chemin ───────────────────

FIRST_m_RE = re.compile(r'^m(\s*)[+-]?[\d.eE+\-]+[\s,]+[+-]?[\d.eE+\-]+')


def fix_subpath_start(sp: str, ax: float, ay: float) -> str:
    """
    Remplace le déplacement initial m dx,dy par m ax,ay (coordonnées absolues).
    Garde le m minuscule : les commandes implicites suivantes restent relatives (l).
    Si le sous-chemin commence par M majuscule, il est déjà absolu → inchangé.
    """
    if sp.startswith('m'):
        return FIRST_m_RE.sub(lambda mo: f'm{mo.group(1)}{ax:.4f},{ay:.4f}', sp)
    return sp  # M majuscule : déjà absolu


# ── Analyse des distances ──────────────────────────────────────────────

def analyse(subpaths, all_pts, red_px, blue_px, max_large_area):
    polys = []
    areas = []
    for pts in all_pts:
        if len(pts) < 3:
            polys.append(None); areas.append(0.0); continue
        try:
            p = Polygon(pts)
            if not p.is_valid:
                p = p.buffer(0)
            if p.is_valid and not p.is_empty and p.area > 0.5:
                polys.append(p); areas.append(p.area)
            else:
                polys.append(None); areas.append(0.0)
        except Exception:
            polys.append(None); areas.append(0.0)

    small_idx   = [i for i, p in enumerate(polys) if p is not None and areas[i] < max_large_area]
    small_polys = [polys[i] for i in small_idx]
    stree       = STRtree(small_polys)

    status     = ['normal'] * len(subpaths)
    red_pairs  = []
    blue_pairs = []

    for qi, i in enumerate(small_idx):
        poly_a = polys[i]
        b      = poly_a.bounds
        qbox   = sbox(b[0]-blue_px, b[1]-blue_px, b[2]+blue_px, b[3]+blue_px)
        for qj in stree.query(qbox):
            j = small_idx[qj]
            if j <= i:
                continue
            try:
                dist = poly_a.distance(polys[j])
            except Exception:
                continue
            if dist < red_px:
                red_pairs.append((i, j))
            elif dist < blue_px:
                blue_pairs.append((i, j))

    for i, j in red_pairs:
        smaller = i if areas[i] <= areas[j] else j
        status[smaller] = 'red'
    for i, j in blue_pairs:
        for k in (i, j):
            if status[k] == 'normal':
                status[k] = 'blue'

    return status, len(red_pairs), len(blue_pairs)


# ── Main ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('input',  help='SVG source (compound path unique)')
    parser.add_argument('output', help='SVG de sortie colorisé')
    parser.add_argument('--red',   type=float, default=RED_MM,
                        help=f'Seuil rouge en mm (défaut {RED_MM})')
    parser.add_argument('--blue',  type=float, default=BLUE_MM,
                        help=f'Seuil bleu en mm (défaut {BLUE_MM})')
    parser.add_argument('--large', type=float, default=MAX_LARGE_MM,
                        help=f'Taille max "petit element" en mm (défaut {MAX_LARGE_MM})')
    args = parser.parse_args()

    red_px        = args.red   / PX2MM
    blue_px       = args.blue  / PX2MM
    max_large_area= (args.large / PX2MM) ** 2

    content = Path(args.input).read_text(encoding='utf-8')

    svg_tag = re.search(r'<svg[^>]*>', content).group(0)
    w_val   = re.search(r'width="([^"]+)"',  svg_tag).group(1)
    h_val   = re.search(r'height="([^"]+)"', svg_tag).group(1)

    d_match = re.search(r'<path[^>]*\sd="([^"]*)"', content, re.DOTALL)
    if not d_match:
        sys.exit('Aucun path trouve dans le fichier SVG.')
    d_full = d_match.group(1)

    parts    = re.split(r'(?<=[Zz])\s*(?=[Mm])', d_full.strip())
    subpaths = [s.strip() for s in parts if s.strip()]
    print(f'Sous-chemins : {len(subpaths)}')

    all_pts = parse_subpath_points(d_full)
    while len(all_pts) < len(subpaths): all_pts.append([])
    all_pts = all_pts[:len(subpaths)]

    fixed_subpaths = []
    for i, sp in enumerate(subpaths):
        pts     = all_pts[i]
        ax, ay  = pts[0] if pts else (0.0, 0.0)
        fixed_subpaths.append(fix_subpath_start(sp, ax, ay))

    status, n_red_pairs, n_blue_pairs = analyse(
        subpaths, all_pts, red_px, blue_px, max_large_area
    )

    n_red  = status.count('red')
    n_blue = status.count('blue')
    n_ok   = status.count('normal')
    print(f'Paires rouges  (<{args.red}mm)        : {n_red_pairs}')
    print(f'Paires bleues  ({args.red}-{args.blue}mm) : {n_blue_pairs}')
    print(f'Elements rouges : {n_red}')
    print(f'Elements bleus  : {n_blue}')
    print(f'Elements normaux: {n_ok}')

    SW = '1.25175'
    C  = {'normal': '#000000', 'red': '#ff0000', 'blue': '#0055ff'}

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w_val}" height="{h_val}">',
        '  <rect width="100%" height="100%" fill="white"/>',
    ]
    for i, sp in enumerate(fixed_subpaths):
        col = C[status[i]]
        lines.append(f'  <path d="{sp}" fill="none" stroke="{col}" stroke-width="{SW}"/>')
    lines.append('</svg>')

    Path(args.output).write_text('\n'.join(lines), encoding='utf-8')
    print(f'Fichier ecrit : {args.output}')


if __name__ == '__main__':
    main()

import streamlit as st
import base64
import re
import io
from pathlib import Path
from ascii_magic import AsciiArt

# — Chemins —
SCRIPT_DIR = Path(__file__).parent
IMAGE_DIR  = SCRIPT_DIR / 'Image_inputh'
FONT_DIR   = SCRIPT_DIR.parent / '04_font'
SUPPORTED  = ('*.png', '*.jpg', '*.jpeg', '*.bmp', '*.tiff', '*.webp')

FONT_FILES = {
    'VT323':            FONT_DIR / 'VT323'           / 'VT323-Regular.ttf',
    'Share Tech Mono':  FONT_DIR / 'Share_Tech_Mono' / 'ShareTechMono-Regular.ttf',
    'DejaVu Sans Mono': Path('C:/Windows/Fonts/DejaVuSansMono.ttf'),
}

# — Charsets —
CHARSETS = {
    'surveillance': (' ', '─', '│', '╱', '╲', '╳', '┼', '▪', '▉', '█'),
    'box_drawing':  (' ', '─', '│', '┼', '├', '┤', '┬', '┴', '└', '┘', '┐', '┌', '═', '║', '╬', '╠', '╣', '╦', '╩'),
    'barbed':       (' ', '╱', '╲', '╳', '×', '─', '│', '┼', '╋'),
    'brutalist':    (' ', '▏', '▎', '▍', '▌', '▋', '▊', '▉', '█', '▪', '■', '◆'),
    'minimal':      (' ', '█'),
    'ascii_basic':  (' ', '.', ',', '-', '~', ':', ';', '=', '!', '+', '*', '#', '$', '@'),
}

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def font_face_css(font_name: str) -> str:
    path = FONT_FILES.get(font_name)
    if path is None or not path.exists():
        return ''
    data = base64.b64encode(path.read_bytes()).decode()
    return (
        f"@font-face {{"
        f"  font-family: '{font_name}';"
        f"  src: url('data:font/truetype;base64,{data}') format('truetype');"
        f"}}"
    )

def parse_ascii_lines(html: str, columns: int = 0) -> list[str]:
    """Extrait les lignes ASCII depuis le HTML généré par ascii_magic."""
    decoded = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), html)
    block   = re.search(r'<pre[^>]*>(.*?)</pre>', decoded, re.DOTALL)
    if not block:
        return []
    inner = block.group(1)

    lines = []
    for raw_row in inner.split('\n'):
        if '<span' not in raw_row:
            continue
        chars = re.findall(r'<span[^>]*>(.)</span>', raw_row)
        if chars:
            lines.append(''.join(chars))

    # ascii_magic peut mettre tout le contenu sur une seule ligne HTML
    # → chunker par columns si on a moins de 2 lignes
    if len(lines) <= 1 and columns > 0 and lines:
        flat  = lines[0]
        lines = [flat[i:i + columns] for i in range(0, len(flat), columns)]

    return lines

# ─────────────────────────────────────────────
# Génération HTML
# ─────────────────────────────────────────────

def generate_html(image_path, charset, columns, monochrome, font, font_size,
                  stroke_width, stroke_color, blur, contrast, invert=False) -> str:
    charset_html = tuple(f'&#{ord(c)};' for c in charset)

    stroke     = f'{stroke_width}px {stroke_color}' if stroke_width > 0 else '0px black'
    filter_val = f'blur({blur}px) contrast({contrast})' if (blur > 0 or contrast > 1) else ''

    styles = (
        'display: inline-block;'
        'border-style: none;'
        'background-color: white;'
        'color: black;'
        f'font-size: {font_size}px;'
        f'font-family: {font}, monospace;'
        f'-webkit-text-stroke: {stroke};'
    )
    if filter_val:
        styles += f'filter: {filter_val};'

    if invert:
        from PIL import Image, ImageOps
        img = Image.open(image_path).convert('RGB')
        img = ImageOps.invert(img)
        my_art = AsciiArt.from_pillow_image(img)
    else:
        my_art = AsciiArt.from_image(image_path)

    art = my_art.to_html(
        columns=columns,
        monochrome=monochrome,
        char=charset_html,
    )

    ff = font_face_css(font)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
{ff}
.export-bar {{
  position: fixed; bottom: 12px; right: 12px; z-index: 9999;
  display: flex; gap: 8px;
}}
.export-bar button {{
  padding: 8px 18px; background: #000; color: #fff;
  border: none; font-family: monospace; font-size: 13px;
  cursor: pointer; letter-spacing: 1px;
}}
.export-bar button:hover {{ background: #333; }}
</style>
<script src="https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js"></script>
</head>
<body>
<div class="export-bar">
  <button onclick="
    const btn = this; btn.textContent = '...';
    html2canvas(document.querySelector('pre'), {{
      backgroundColor: '#ffffff', scale: 2, useCORS: true, logging: false
    }}).then(canvas => {{
      const a = document.createElement('a');
      a.download = 'watchtower.png';
      a.href = canvas.toDataURL('image/png');
      a.click();
      btn.textContent = 'Export PNG';
    }});
  ">Export PNG</button>
  <button onclick="
    const clean = document.documentElement.outerHTML
      .replace(/<div class=.export-bar.[\\s\\S]*?<\\/div>/, '');
    const w = window.open('', '_blank');
    w.document.open();
    w.document.write(clean);
    w.document.close();
  ">Ouvrir pour impression</button>
</div>
<pre style="{styles}">{art}</pre>
</body>
</html>"""

# ─────────────────────────────────────────────
# Export SVG vectoriel fusionné
# ─────────────────────────────────────────────

def _cubic_pts(p0, p1, p2, p3, n=8):
    """Approxime un cubic bezier en n segments."""
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        yield (
            u**3*p0[0] + 3*u**2*t*p1[0] + 3*u*t**2*p2[0] + t**3*p3[0],
            u**3*p0[1] + 3*u**2*t*p1[1] + 3*u*t**2*p2[1] + t**3*p3[1],
        )

def _shapely_to_d(geom) -> str:
    """Convertit une géométrie shapely en attribut SVG d."""
    from shapely.geometry import Polygon, MultiPolygon, GeometryCollection

    def ring_to_d(ring):
        coords = list(ring.coords)
        return ('M ' + ' L '.join(f'{x:.2f},{y:.2f}' for x, y in coords) + ' Z')

    def poly_to_d(poly):
        parts = [ring_to_d(poly.exterior)]
        parts += [ring_to_d(r) for r in poly.interiors]
        return ' '.join(parts)

    if isinstance(geom, Polygon):
        return poly_to_d(geom)
    polys = geom.geoms if isinstance(geom, (MultiPolygon, GeometryCollection)) else []
    return ' '.join(poly_to_d(g) for g in polys if isinstance(g, Polygon))

def _remove_touching_smaller(merged_path):
    """Pour chaque paire d'éléments en contact (distance=0), supprime le plus petit."""
    import pathops
    from fontTools.pens.recordingPen import RecordingPen
    from shapely.geometry import Polygon, MultiPolygon, GeometryCollection
    from shapely.ops import unary_union

    # 1. Extraire les sous-chemins comme polygones shapely
    rec = RecordingPen()
    merged_path.draw(rec)

    polygons: list = []
    current: list[tuple[float, float]] = []

    for op, args in rec.value:
        if op == 'moveTo':
            current = [args[0]]
        elif op == 'lineTo':
            current.append(args[0])
        elif op == 'curveTo':
            for pt in _cubic_pts(current[-1], *args):
                current.append(pt)
        elif op in ('closePath', 'endPath'):
            if len(current) >= 3:
                poly = Polygon(current)
                if poly.is_valid and not poly.is_empty:
                    polygons.append(poly)
            current = []

    if len(polygons) < 2:
        return merged_path

    # 2. Trier par aire décroissante ; supprimer le plus petit de chaque paire en contact
    order   = sorted(range(len(polygons)), key=lambda i: polygons[i].area, reverse=True)
    removed: set[int] = set()

    for i, idx_a in enumerate(order):
        if idx_a in removed:
            continue
        a        = polygons[idx_a]
        ab       = a.bounds  # (minx, miny, maxx, maxy)
        for idx_b in order[i + 1:]:
            if idx_b in removed:
                continue
            b  = polygons[idx_b]
            bb = b.bounds
            # Filtre bbox rapide avant le calcul de distance shapely
            if ab[2] < bb[0] or bb[2] < ab[0] or ab[3] < bb[1] or bb[3] < ab[1]:
                continue
            if a.distance(b) == 0.0:
                removed.add(idx_b)  # idx_b a toujours une aire ≤ idx_a

    # 3. Reconstruire avec les polygones restants
    kept = [polygons[i] for i in range(len(polygons)) if i not in removed]
    if not kept:
        return merged_path

    union = unary_union(kept)

    # 4. Convertir en pathops.Path
    new_path = pathops.Path()
    pen      = new_path.getPen()

    def add_ring(coords):
        pts = list(coords)
        if pts and pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            return
        pen.moveTo(pts[0])
        for pt in pts[1:]:
            pen.lineTo(pt)
        pen.closePath()

    geoms = [union] if isinstance(union, Polygon) else (
        list(union.geoms) if isinstance(union, (MultiPolygon, GeometryCollection)) else []
    )
    for geom in geoms:
        if isinstance(geom, Polygon):
            add_ring(geom.exterior.coords)
            for interior in geom.interiors:
                add_ring(interior.coords)

    pathops.simplify(new_path, clockwise=True)
    return new_path


def _buffer_and_merge(merged_path, glyph_set, stroke_w: float) -> str:
    """Expand chaque contour de merged_path de stroke_w/2, puis union shapely."""
    from fontTools.pens.recordingPen import RecordingPen
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    rec = RecordingPen()
    merged_path.draw(rec)

    polygons = []
    current: list[tuple[float, float]] = []

    for op, args in rec.value:
        if op == 'moveTo':
            current = [args[0]]
        elif op == 'lineTo':
            current.append(args[0])
        elif op == 'curveTo':
            for pt in _cubic_pts(current[-1], *args):
                current.append(pt)
        elif op in ('closePath', 'endPath'):
            if len(current) >= 3:
                poly = Polygon(current)
                if poly.is_valid and not poly.is_empty:
                    polygons.append(poly)
            current = []

    if not polygons:
        return ''

    union = unary_union(polygons)
    union = union.buffer(stroke_w / 2, join_style=2, mitre_limit=10)  # mitre = angles nets
    union = unary_union(union)  # re-fusionner après le buffer
    return _shapely_to_d(union)

def export_svg_merged(lines: list[str], font_size: int, stroke_w: float = 0.0,
                      remove_touching: bool = False) -> bytes | None:
    # VT323 / Share Tech Mono ne couvrent pas les caractères box-drawing unicode.
    # L'export SVG utilise toujours DejaVu Sans Mono qui a une couverture unicode complète.
    font_path = FONT_FILES['DejaVu Sans Mono']
    try:
        import pathops
        from fontTools.ttLib import TTFont
        from fontTools.pens.svgPathPen import SVGPathPen
        from fontTools.pens.transformPen import TransformPen

        font      = TTFont(str(font_path))
        glyph_set = font.getGlyphSet()
        cmap      = font.getBestCmap()
        upm       = font['head'].unitsPerEm
        scale     = font_size / upm

        hhea           = font['hhea']
        ascent_px      = hhea.ascent * scale
        line_height_px = (hhea.ascent - hhea.descent) * scale * 1.1

        hmtx        = font['hmtx'].metrics
        ref_name    = cmap.get(ord('─')) or cmap.get(ord('M'))
        char_adv_px = hmtx[ref_name][0] * scale if ref_name else font_size * 0.601

        cols   = max((len(l) for l in lines), default=1)
        width  = cols * char_adv_px
        height = len(lines) * line_height_px

        # Accumule tous les glyphes dans un seul chemin pathops
        merged = pathops.Path()
        pen    = merged.getPen()

        for row_idx, line in enumerate(lines):
            baseline_y = row_idx * line_height_px + ascent_px
            for col_idx, char in enumerate(line):
                if char == ' ':
                    continue
                glyph_name = cmap.get(ord(char))
                if not glyph_name or glyph_name not in glyph_set:
                    continue
                x    = col_idx * char_adv_px
                tpen = TransformPen(pen, (scale, 0, 0, -scale, x, baseline_y))
                glyph_set[glyph_name].draw(tpen)

        # Union booléenne de tous les sous-chemins
        pathops.simplify(merged, clockwise=True)

        if remove_touching:
            merged = _remove_touching_smaller(merged)

        if stroke_w > 0:
            d = _buffer_and_merge(merged, glyph_set, stroke_w)
        else:
            svg_pen = SVGPathPen(glyph_set)
            merged.draw(svg_pen)
            d = svg_pen.getCommands()

        svg = '\n'.join([
            '<?xml version="1.0" encoding="UTF-8"?>',
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.1f}" height="{height:.1f}">',
            '<rect width="100%" height="100%" fill="white"/>',
            f'<path d="{d}" fill="black" fill-rule="evenodd"/>',
            '</svg>',
        ])
        return svg.encode('utf-8')

    except Exception as e:
        st.error(f"Erreur SVG fusionné : {e}")
        return None

# ─────────────────────────────────────────────
# Export PNG
# ─────────────────────────────────────────────

def export_png(lines: list[str], font_name: str, font_size: int,
               stroke_width: int) -> bytes | None:
    path = FONT_FILES.get(font_name)
    if path is None or not path.exists():
        return None

    try:
        from PIL import Image, ImageDraw, ImageFont
        font   = ImageFont.truetype(str(path), font_size)
        bbox   = font.getbbox('─')
        cw     = bbox[2] - bbox[0]
        lh     = int(font.getbbox('█')[3] * 1.15)

        cols   = max((len(l) for l in lines), default=1)
        pad    = stroke_width
        img    = Image.new('RGB', (cols * cw + pad * 2, len(lines) * lh + pad * 2), 'white')
        draw   = ImageDraw.Draw(img)

        for y, line in enumerate(lines):
            for x, char in enumerate(line):
                if char != ' ':
                    draw.text(
                        (x * cw + pad, y * lh + pad),
                        char, fill='black', font=font,
                        stroke_width=stroke_width, stroke_fill='black',
                    )

        buf = io.BytesIO()
        img.save(buf, format='PNG')
        return buf.getvalue()

    except Exception as e:
        st.error(f"Erreur PNG : {e}")
        return None

# ─────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────

st.set_page_config(layout="wide", page_title="Watchtower ASCII")

images = sorted([p for ext in SUPPORTED for p in IMAGE_DIR.glob(ext)])
if not images:
    st.error(f"Aucune image trouvée dans {IMAGE_DIR}")
    st.stop()

with st.sidebar:
    st.header("Image")
    selected   = st.selectbox("Fichier", [p.name for p in images])
    image_path = IMAGE_DIR / selected

    st.header("ASCII")
    charset_name = st.selectbox("Charset", list(CHARSETS.keys()))
    columns      = st.slider("Colonnes", 50, 400, 200, step=10)
    monochrome   = st.toggle("Monochrome", value=True)
    invert       = st.toggle("Inverser les gris", value=False)

    st.header("Typographie")
    font      = st.selectbox("Font", ['DejaVu Sans Mono', 'VT323', 'Share Tech Mono', 'monospace'])
    font_size = st.slider("Taille (px)", 4, 80, 12, step=2)

    st.header("Effets")
    stroke_width = st.slider("Stroke width (px)", 0, 6, 0)
    stroke_color = st.color_picker("Stroke color", "#000000")
    blur         = st.slider("Blur (px)", 0.0, 5.0, 0.0, step=0.1)
    contrast     = st.slider("Contrast", 1, 30, 1)

    generate = st.button("Générer", type="primary", use_container_width=True)

    # — Export —
    if 'html' in st.session_state:
        st.divider()
        st.header("Export")
        lines = st.session_state.get('ascii_lines', [])

        st.caption("PNG / Impression : boutons dans le rendu")

        st.subheader("SVG vectoriel fusionné")
        st.caption("DejaVu Sans Mono · couverture unicode complète")
        svg_stroke = st.slider("Stroke (px)", 0.0, 4.0, 0.0, step=0.1,
                               help="Épaissit les formes pour combler les espaces entre caractères")
        remove_touching = st.toggle(
            "Supprimer éléments se touchant",
            value=False,
            help="Pour chaque paire d'éléments en contact, supprime le plus petit",
        )
        if st.button("Générer SVG", use_container_width=True):
            with st.spinner("Fusion des glyphes..."):
                st.session_state['svg_merged'] = export_svg_merged(
                    lines, font_size, svg_stroke, remove_touching
                )
        if st.session_state.get('svg_merged'):
            st.download_button(
                "Télécharger SVG", data=st.session_state['svg_merged'],
                file_name="watchtower.svg", mime="image/svg+xml",
                use_container_width=True,
            )


if generate or 'html' not in st.session_state:
    with st.spinner("Génération..."):
        html = generate_html(
            image_path, CHARSETS[charset_name], columns, monochrome,
            font, font_size, stroke_width, stroke_color, blur, contrast,
            invert=invert,
        )
        st.session_state['html']        = html
        st.session_state['ascii_lines'] = parse_ascii_lines(html, columns)

if 'html' in st.session_state:
    b64 = base64.b64encode(st.session_state['html'].encode('utf-8')).decode()
    st.markdown(
        f'<iframe src="data:text/html;base64,{b64}" '
        'style="position:fixed;inset:0;width:100vw;height:100vh;border:none;z-index:0;">'
        '</iframe>',
        unsafe_allow_html=True,
    )

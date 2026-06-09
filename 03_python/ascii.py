from pathlib import Path
import colorama
colorama.init()
from ascii_magic import AsciiArt

# — Paramètres —
IMAGE_DIR  = Path('Image_inputh')
SUPPORTED = ('*.png', '*.jpg', '*.jpeg', '*.bmp', '*.gif', '*.tiff', '*.webp')
images = [p for ext in SUPPORTED for p in IMAGE_DIR.glob(ext)]
OUTPUT_DIR = Path('.')

# — Fonts locales —
FONT_DIR = Path(__file__).parent.parent / '04_font'
FONT_FACES = {
    'VT323':           FONT_DIR / 'VT323'           / 'VT323-Regular.ttf',
    'Share Tech Mono': FONT_DIR / 'Share_Tech_Mono' / 'ShareTechMono-Regular.ttf',
}

def inject_font_face(html_path: Path, font_name: str) -> None:
    font_path = FONT_FACES.get(font_name)
    if font_path is None or not font_path.exists():
        return
    css = (
        f'\n    <style>\n'
        f'    @font-face {{\n'
        f"        font-family: '{font_name}';\n"
        f"        src: url('{font_path.as_posix()}') format('truetype');\n"
        f'    }}\n'
        f'    </style>'
    )
    content = html_path.read_text(encoding='utf-8')
    content = content.replace('</head>', css + '\n</head>', 1)
    html_path.write_text(content, encoding='utf-8')

#charset
ascii_basic = (' ', '.', ',', '-', '~', ':', ';', '=', '!', '+', '*', '#', '$', '@')
code_437    = (' ', '░', '▒', '▓', '█')
typo        = (' ', '·', '°', ':', ';', 'i', 'l', '/', 'X', 'M', '#', '█')
matrix      = tuple('ｦｧｨｩｪｫｬｭｮｯｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789')
braille     = tuple(chr(c) for c in range(0x2800, 0x2900))
blocs       = (' ', '▏', '▎', '▍', '▌', '▋', '▊', '▉', '█')
minimal     = (' ', '█')

# — Charsets pochoir — stencil-safe : lignes et formes pleines uniquement
#   (pas de formes vides intérieures : o e a 0 8 ○ □ ◇ ⊕ etc.)
#
# Architecture / béton — tracés de grille, structure de la tour
box_drawing  = (' ', '─', '│', '┼', '├', '┤', '┬', '┴', '└', '┘', '┐', '┌', '═', '║', '╬', '╠', '╣', '╦', '╩')
#
# Barbelés / fils — diagonales et croisements, évoque le grillage du Mur
barbed       = (' ', '╱', '╲', '╳', '×', '─', '│', '┼', '╋')
#
# Brutaliste — dégradé de blocs pleins, béton DDR
brutalist    = (' ', '▏', '▎', '▍', '▌', '▋', '▊', '▉', '█', '▪', '■', '◆')
#
# Surveillance — mix lignes + blocs, lisible à grande distance
surveillance = (' ', '─', '│', '╱', '╲', '╳', '┼', '▪', '▉', '█')

# — Paramètres generation ascii—
COLUMNS    = 200
MONO       = True
charset    = surveillance
#charset = tuple(chr(c) for c in range(0x12000, 0x1200A))

# — Paramètres html —
FONT_SIZE    = '40px'
FONT         = 'DejaVu Sans Mono'      # DejaVu Sans Mono, Consolas, Liberation Mono, Lucida

# — Effets d'épaississement —
STROKE       = '2px green'   # -webkit-text-stroke : épaissit les traits  ex: '1px black'
FILTER       = '1px'            # blur+contrast : soude les formes proches   ex: 'blur(1px) contrast(20)'

charset_html = tuple(f'&#{ord(c)};' for c in charset)

def build_styles() -> str:
    styles = (
        'display: inline-block;'
        'border-width: 0px 0px;'
        'border-color: black;'
        'border-style: none;'
        'background-color: white;'
        'color: black;'
        f'font-size: {FONT_SIZE};'
        f'font-family: {FONT};'
        f'-webkit-text-stroke: {STROKE};'
    )
    if FILTER:
        styles += f'filter: {FILTER};'
    return styles


for image_path in images:
    my_art = AsciiArt.from_image(image_path)

    my_art.to_terminal(
        columns=COLUMNS,
        monochrome=MONO,
        char=charset)

    out_path = OUTPUT_DIR / (image_path.stem + '.html')
    my_art.to_html_file(
        out_path,
        columns=COLUMNS,
        monochrome=MONO,
        char=charset_html,
        styles=build_styles(),
        auto_open = True)
    inject_font_face(out_path, FONT)

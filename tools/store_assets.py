#!/usr/bin/env python3
"""
Genera las imágenes de la ficha de la tienda (Google Play / F-Droid, formato fastlane):

  - app/src/<flavor>/fastlane/metadata/android/en-US/images/icon.png            512×512
  - app/src/<flavor>/fastlane/metadata/android/en-US/images/featureGraphic.png  1024×500

Un juego por flavor: dark (líneas blancas sobre oscuro) y light (líneas pimeja sobre walo).

Los glifos se dibujan con la misma fuente y las mismas reglas que el pack
(tools/generate_icons.py); el SVG se pasa a PNG con rsvg-convert (librsvg).

Uso:
  ~/.venvs/tokipona-icons/bin/python -I tools/store_assets.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I no añade la carpeta del script
import generate_icons as gi  # noqa: E402

def out_dir(flavor):
    return gi.ROOT / "app" / "src" / flavor / "fastlane" / "metadata" / "android" / "en-US" / "images"


# Mismos colores que la app de cada flavor: fondo del icono de la app y de las miniaturas del pack.
STYLES = {
    "dark": dict(bg="#1B1B1F", tile="#3A4556", fg="#FFFFFF", muted="#B8C0CC",
                 title="Toki Pona Icon Pack", title_size=68, thin=gi.THIN),
    "light": dict(bg="#F6F1E7", tile="#E4DFD3", fg="#1B1B1F", muted="#5E5A52",
                  title="Toki Pona Icon Pack Light", title_size=58, thin=gi.THIN_LIGHT),
}
TEXT_FONT = "Roboto, Inter, 'Noto Sans', sans-serif"

SUBTITLE = "Your apps, written in sitelen pona"
# Glifo y traducción que se muestran en el feature graphic.
SHOWCASE = [
    ("ilo toki", "phone"),
    ("tenpo", "clock"),
    ("ma", "maps"),
    ("kalama", "music"),
    ("linluwi", "browser"),
    ("sona_ala_2", "AI"),          # variante dibujada (DRAWN_VARIANTS): la X llega a las esquinas
]


def glyph(font, expr, size, cx, cy, thin=gi.THIN):
    """Path SVG del glifo: `size` = lado de la caja em, centrado en (cx, cy) como en el pack."""
    if expr in gi.DRAWN_VARIANTS:
        _, method, margs = gi.DRAWN_VARIANTS[expr]
        thin_path, ref = getattr(font, method)(*margs, thin)
        s, ox, oy = font.place(ref, size, cx, cy)
        return font.svg(thin_path, s, ox, oy, 0.0)
    path = font.compose(expr)
    s, ox, oy = font.place(path, size, cx, cy)
    return font.svg(font.compose_parts(expr), s, ox, oy, thin)


def label(expr):
    """Texto bajo el glifo: las variantes dibujadas muestran las palabras de su compuesto base."""
    return gi.DRAWN_VARIANTS[expr][0] if expr in gi.DRAWN_VARIANTS else expr


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">\n{body}\n</svg>\n')


def icon_svg(font, st):
    # Cuadrado completo: Play aplica su propia máscara de esquinas redondeadas.
    d = glyph(font, gi.LAUNCHER_WORD, 512 * 0.66, 256, 256, st["thin"])
    return svg(512, 512, f'<rect width="512" height="512" fill="{st["bg"]}"/>\n'
                         f'<path fill="{st["fg"]}" d="{d}"/>')


def feature_svg(font, st):
    BG, TILE, FG, MUTED = st["bg"], st["tile"], st["fg"], st["muted"]
    w, h = 1024, 500
    tile, gap = 124, 28
    x = (w - (len(SHOWCASE) * tile + (len(SHOWCASE) - 1) * gap)) / 2
    y = 262
    body = [
        f'<rect width="{w}" height="{h}" fill="{BG}"/>',
        f'<text x="{w / 2}" y="138" text-anchor="middle" font-family="{TEXT_FONT}" '
        f'font-size="{st["title_size"]}" font-weight="bold" fill="{FG}">{escape(st["title"])}</text>',
        f'<text x="{w / 2}" y="196" text-anchor="middle" font-family="{TEXT_FONT}" '
        f'font-size="32" fill="{MUTED}">{escape(SUBTITLE)}</text>',
    ]
    for i, (expr, gloss) in enumerate(SHOWCASE):
        tx = x + i * (tile + gap)
        cx, cy = tx + tile / 2, y + tile / 2
        # Misma proporción glifo/miniatura que en el pack (SAFE / VIEWPORT).
        d = glyph(font, expr, tile * gi.SAFE / gi.VIEWPORT, cx, cy, st["thin"])
        body += [
            f'<rect x="{tx}" y="{y}" width="{tile}" height="{tile}" rx="30" fill="{TILE}"/>',
            f'<path fill="{FG}" d="{d}"/>',
            f'<text x="{cx}" y="{y + tile + 40}" text-anchor="middle" font-family="{TEXT_FONT}" '
            f'font-size="24" fill="{FG}">{escape(label(expr))}</text>',
            f'<text x="{cx}" y="{y + tile + 70}" text-anchor="middle" font-family="{TEXT_FONT}" '
            f'font-size="20" fill="{MUTED}">{escape(gloss)}</text>',
        ]
    return svg(w, h, "\n".join(body))


def render(svg_text, w, h, dest: Path, tmp: Path, bg):
    src = tmp / (dest.stem + ".svg")
    src.write_text(svg_text, encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), "-b", bg,
                    "-o", str(dest), str(src)], check=True)
    print(f"{dest.relative_to(gi.ROOT)} ({w}×{h})")


def main():
    if not shutil.which("rsvg-convert"):
        raise SystemExit("Falta rsvg-convert (paquete librsvg)")
    font = gi.Font(gi.RES / "font" / "fairfax_pona_hd.ttf")
    gi.NEST_HEADS.update(font.containers - gi.NEVER_NEST)
    for flavor, st in STYLES.items():
        out = out_dir(flavor)
        out.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            render(icon_svg(font, st), 512, 512, out / "icon.png", tmp, st["bg"])
            render(feature_svg(font, st), 1024, 500, out / "featureGraphic.png", tmp, st["bg"])


if __name__ == "__main__":
    main()

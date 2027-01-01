#!/usr/bin/env python3
"""
Genera el icon pack a partir de la fuente Fairfax Pona HD (Kreative Software, OFL), recortada a
su parte de sitelen pona en app/src/main/res/font/fairfax_pona_hd.ttf.

  - app/src/main/res/drawable-nodpi/<palabra>.png (un PNG por glifo / compuesto; PNG y no
    vector porque algunos launchers, como Before, y el selector de Nova solo leen bitmaps)
  - app/src/light/res/drawable-nodpi/<palabra>.png (los mismos en negro, para el flavor light)
  - app/src/main/res/xml/appfilter.xml           (componente -> drawable)
  - app/src/main/res/xml/drawable.xml            (lista para el selector de iconos del launcher)
  - copias de ambos XML en app/src/main/assets/
  - app/src/main/res/drawable/ic_launcher_foreground.xml (icono de la app; también monochrome)

Sintaxis de "words" en tools/apps.json (la de los nombres de glifo de Fairfax):
  toki            una palabra
  ilo tenpo       compuesto automático: anidado si la primera palabra tiene hueco (NEST_HEADS),
                  apilado en los demás casos
  ilo-tenpo       fuerza apilado: la primera palabra abajo (ilo), la segunda arriba (tenpo)
                  ('^' también vale: era la notación anterior)
  poki+sewi       fuerza anidado: la segunda palabra dentro de la primera (sewi dentro de poki)

En el pack cada par tiene un solo icono, en la forma automática (la forzada solo vale en el
editor de la app): el drawable se llama como las palabras (lipu_tenpo, ilo_toki).

Compuestos: si Fairfax trae ese compuesto dibujado (unos 400), se usa tal cual. Si no, se
compone con lo que se aprende de los suyos: dentro de cada contenedor, la caja donde Fairfax
pone la segunda palabra; en los apilados, sus dos cajas (abajo y arriba). La pieza reducida
recupera el grosor de trazo de la fuente, como en los compuestos de Fairfax.

Uso:
  python3 -m venv ~/.venvs/tokipona-icons
  ~/.venvs/tokipona-icons/bin/pip install -r tools/requirements.txt
  (además, rsvg-convert de librsvg en el PATH: convierte cada icono a PNG)
  ~/.venvs/tokipona-icons/bin/python -I tools/generate_icons.py [--from-device] [--font RUTA.ttf]
  Solo algunos iconos (mucho más rápido; no borra los demás PNG):
  ... generate_icons.py --only tenpo,ilo_toki [--flavor dark|light]
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
import os
import re
import shutil
import subprocess
from pathlib import Path
from xml.sax.saxutils import quoteattr

from fontTools.pens.roundingPen import RoundingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
import pathops
import uharfbuzz as hb

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "app" / "src" / "main"
RES = MAIN / "res"
LIGHT_RES = ROOT / "app" / "src" / "light" / "res"

# ---- Estilo (edita aquí) ----------------------------------------------------
VIEWPORT = 192          # unidades del viewport del vector
ICON_SIZE_DP = 96       # tamaño intrínseco del icono de la app (vector)
PNG_PX = 192            # lado de los PNG del pack (1 px = 1 unidad del viewport)
SAFE = 150              # lado del área donde cabe el glifo (dentro del viewport)
FILL = "#FFFFFFFF"      # color del glifo
OUTLINE = "#59000000"   # contorno suave para que se lea en fondos claros (None = sin contorno)
# Flavor light (fondos claros): el mismo icono en negro, con el contorno suave invertido.
# Sus PNG van a app/src/light/res/drawable-nodpi y sustituyen a los de main con el mismo nombre.
FILL_LIGHT = "#FF000000"
OUTLINE_LIGHT = "#59FFFFFF"
# Trazo algo más grueso en light: al reducir el icono al tamaño del launcher una línea de 30
# unidades queda en ~1,4 px y, si cae entre dos píxeles, sale gris; en negro sobre claro se nota
# mucho más que en blanco sobre oscuro (agujas de tenpo). 22 deja 36 unidades (+20 %).
THIN_LIGHT = 22
OUTLINE_WIDTH = 4       # en unidades del viewport
THIN = 25               # adelgaza el trazo: unidades de fuente que se quitan por cada lado
                        # (el trazo de Fairfax HD mide 80; 0 = grosor original)
MITER_LIMIT = 10        # del borrado al adelgazar: 1/sin(θ/2), cubre ángulos de hasta ~11°
LAUNCHER_WORD = "toki pona"  # glifo del icono de la propia app (pona dentro de toki)

# Palabras que en los compuestos (abajo, arriba o dentro) se centran por la cabeza y no por toda
# la tinta: la otra palabra queda encima de la cabeza y no del conjunto cabeza + gorra. Fairfax no
# trae compuestos apilados de lawa de los que aprenderlo; la cabeza sí sale de la fuente (head_x).
# pali: la cabeza (su hueco), no la mano que sale a la izquierda; moku, igual con la boca. pana:
# los rayos, que caen sobre la mano; centrar toda la tinta la deja corrida (pana pona, pana sona).
HEAD_WORDS = {"lawa", "moku", "pali", "pana"}
# Palabras que se centran por su palo (el trazo vertical más largo, medido en la fuente): el de
# wan queda sobre el centro de la otra palabra (nanpa wan), no el conjunto palo + bandera.
STEM_WORDS = {"wan"}

# Variantes dibujadas: EXCEPCIÓN a la regla de que las posiciones salen de la fuente. Van al
# selector del launcher junto al compuesto base y se pueden asignar a apps o categorías poniendo
# su nombre en "words" (no se pueden escribir en el editor de la app).
# drawable -> (compuesto base, método de Font que la dibuja, argumentos).
DRAWN_VARIANTS = {
    # La X de ala llega a las esquinas de sona (el sona ala de Fairfax la deja suelta dentro).
    "sona_ala_2": ("sona ala", "x_to_corners", ("sona", "ala")),
}
# Compuestos dibujados: la misma EXCEPCIÓN, pero sustituyen al compuesto automático con su mismo
# nombre de drawable (no son una variante aparte). El editor de la app los sigue componiendo igual
# que los demás. drawable -> (método de Font que lo dibuja, argumentos).
DRAWN_COMPOUNDS = {
    # Los rayos de sin salen de la cabeza / la boca, con el margen de nimisin.
    "pali_sin": ("rays_around", ("pali", "nimisin")),
    "moku_sin": ("rays_around", ("moku", "nimisin")),
    # Un ojo tachado (no ver), que sigue teniendo su pupila.
    "lukin_ala": ("eye_crossed", ("lukin", "ala")),
    # Fairfax trae mama mama dibujado, con la mama de dentro corrida y montada en el óvalo:
    # se compone como los demás, en la caja centrada (RECENTER_NEST).
    "mama_mama": ("nested", ("mama", "mama")),
    # Madre y padre con los símbolos de femenino y masculino (EXTRA_WORDS).
    "mama_meli": ("nested", ("mama", "meli2")),
    "mama_mije": ("nested", ("mama", "mije2")),
    # El óvalo de wawa tachado con la X de ala hasta su borde, como lukin ala.
    "wawa_ala": ("ring_crossed", ("wawa", "ala")),
    # La pata de waso sobre la punta de tawa: una sola figura.
    "tawa_waso": ("stack_joined", ("tawa", "waso")),
}
# Variantes de la fuente que también son palabras del pack (con sus combinaciones): Fairfax las
# escribe con un número (meli2 = ♀, mije2 = ♂) y no están en los rangos de WORD_RANGES.
EXTRA_WORDS = ("meli2", "mije2")
# Contenedores cuya caja de anidar (la aprendida de Fairfax sale corrida) se centra en su hueco:
# la mama de mama mama se montaba en el óvalo y la X de wawa ala salía torcida.
RECENTER_NEST = {"mama", "wawa"}

# Combinaciones automáticas: cada una de estas palabras + cualquier otra palabra de la fuente.
# Si la primera tiene hueco (contenedor), la segunda va dentro; si no, apiladas.
# [] = desactivado. Cada cabeza añade ~170 iconos (~3-6 KB cada uno en PNG).
COMBO_HEADS = [
    "ilo", "tomo", "lipu", "jan", "sitelen", "toki", "poki", "ma", "kalama", "musi",
    "esun", "mani", "nasin", "tenpo", "kulupu", "pilin", "lawa", "sona", "telo", "moku",
    "nimi", "kama",
]
# Palabras con hueco que NO quieres anidar automáticamente (se apilan salvo que uses '+').
# sike: con algo dentro se confunde con ijo; va abajo, como las palabras sin hueco (salvo los
# compuestos que Fairfax trae dibujados, como sike lili).
NEVER_NEST: set = {"sike"}
# Nombres de personas (no son palabras del idioma y confunden en el pack) y te/to, que son las
# comillas.
NOT_WORDS = {"itan", "lepeka", "lipamanka", "te", "to"}
# La fuente acepta varias grafías para algunas palabras (ale/ali, tomo/toma, tenpo/ten…);
# estas son las que se usan como nombre. Para el resto de sinónimos, la más larga.
PREFERRED_NAMES = {"ale", "kepeken", "kijetesantakalu", "linluwi", "ni", "oke", "san", "sike",
                   "tenpo", "tomo", "wuwojiti"}
# -----------------------------------------------------------------------------

# Medidas de Fairfax HD (unidades de fuente, 1200 por em). Todos los glifos se escalan igual,
# así el grosor del trazo es el mismo en todos los iconos.
EM_W = 1200             # lado de la caja que se ajusta a SAFE
EM_CENTER_X = 600
EM_CENTER_Y = 300       # los glifos ocupan de -190 a 790
EM_X0, EM_X1 = 110, 1090   # y de 110 a 1090 en horizontal
EM_Y1 = 790
FONT_STROKE = 80        # grosor del trazo
STACK, SCALE = "\U000F1995", "\U000F1996"      # controles UCSUR: apilar / escalar (anidar)
# Palabras de sitelen pona en UCSUR (fuera quedan la puntuación y los controles, U+F1990–F199F).
WORD_RANGES = ((0xF1900, 0xF198F), (0xF19A0, 0xF19FF))
# Si un contenedor no tiene compuestos anidados propios en Fairfax, su caja sale del hueco del
# glifo: solo cuenta un hueco vacío que ocupe al menos esta parte de la caja del glifo.
MIN_HOLLOW = 0.3
MIN_NEST_BOX = 0.35     # y la caja que queda para la segunda palabra, al menos esta parte del lado
MIN_HOLLOW_FILL = 0.75  # hueco redondo o cuadrado: ocupa al menos esto de su caja
# Una palabra se acorta abajo de los apilados (ilo corto) si Fairfax lo hace en al menos estos
# compuestos suyos.
MIN_STACK_HEAD = 3
# Palabras a las que se aplica (se listan al generar las que Fairfax acorta: ike, ilo, kasi,
# linja, lipu, luka, ma, pona, supa, tenpo); None = todas las que lo hacen.
SHORT_STACK_HEADS = None

MARKER = "glifo de Fairfax HD"    # comentario que identifica los drawables generados
OLD_MARKERS = ("glifo de nasin-nanpa",)   # generados con la fuente anterior (se borran igual)
# Palabras que anidan automáticamente: las que tienen hueco (se calcula al cargar la fuente,
# menos NEVER_NEST). Debe coincidir con SitelenExpression.NEST_HEADS en la app.
NEST_HEADS: set = set()


def fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def _median_box(boxes):
    return tuple(sorted(b[i] for b in boxes)[len(boxes) // 2] for i in range(4))


def _bbox(contours):
    xs = [x for c in contours for x, _ in c]
    ys = [y for c in contours for _, y in c]
    return min(xs), min(ys), max(xs), max(ys)


def _bbox_of(boxes):
    """Caja que abarca varias cajas (x0, y0, x1, y1)."""
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _inside(inner, outer):
    """¿La caja `inner` está dentro de `outer`?"""
    return (inner[0] >= outer[0] and inner[1] >= outer[1]
            and inner[2] <= outer[2] and inner[3] <= outer[3] and inner != outer)


def _offset(c, d):
    """(dx, dy) si el contorno `d` es `c` desplazado; None si no."""
    if len(c) != len(d) or not c:
        return None
    # Por conjunto de puntos: el contorno desplazado puede empezar en otro punto.
    (cx, cy), (ex, ey) = min(c), min(d)
    dx, dy = ex - cx, ey - cy
    if sorted((x + dx, y + dy) for x, y in c) == sorted(d):
        return dx, dy
    return None


def _rect(box):
    x0, y0, x1, y1 = box
    p = pathops.Path()
    p.moveTo(x0, y0)
    p.lineTo(x1, y0)
    p.lineTo(x1, y1)
    p.lineTo(x0, y1)
    p.close()
    return p


def _moved(path, dx, dy):
    """Copia de `path` desplazada (dx, dy)."""
    p = pathops.Path()
    path.draw(TransformPen(p.getPen(), (1, 0, 0, 1, dx, dy)))
    return p


def _area(contour):
    """Área con signo (shoelace): el signo distingue tinta de huecos."""
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(contour, contour[1:] + contour[:1])) / 2


class Font:
    def __init__(self, path: Path):
        self.tt = TTFont(str(path))
        self.gs = self.tt.getGlyphSet()
        self.glyf = self.tt["glyf"]
        self.hb = hb.Font(hb.Face(path.read_bytes()))
        self.words = self._read_words()             # palabra -> glifo
        self.tokens = sorted(self.words, key=lambda w: self._cp(w))
        self.nest_box, self.nest_move, self.stack_boxes, self.stack_head = self._learn()
        for w in RECENTER_NEST & set(self.nest_box):
            self.nest_box[w] = self._centered_in_hole(w, self.nest_box[w])
        # Tinta del contenedor dentro de su caja de anidar (el círculo de dentro de sike): se
        # quita al anidar, si no queda debajo de la otra palabra. Caja [x0, y0, x1, y1] de cada una.
        self.nest_clear = {}
        for w, (x0, y0, x1, y1) in self.nest_box.items():
            boxes = [c.bounds for c in self.container(w).contours
                     if c.bounds[0] >= x0 - 1 and c.bounds[1] >= y0 - 1
                     and c.bounds[2] <= x1 + 1 and c.bounds[3] <= y1 + 1]
            if boxes:
                self.nest_clear[w] = _bbox_of(boxes)
        self.containers = set(self.nest_box)
        self.unnested = set()                       # compuestos con '+' que se apilaron
        self.suspicious = set()                     # iconos cuyo adelgazado no salió bien

    # -- palabras -------------------------------------------------------------------------
    def _read_words(self):
        """Palabras ASCII que la fuente convierte en un glifo de sitelen pona (sus ligaduras)."""
        cmap = self.tt.getBestCmap()
        letters = {g: chr(c) for c, g in cmap.items() if 0x61 <= c <= 0x7A}
        word_glyphs = {g: c for c, g in cmap.items() if any(a <= c <= b for a, b in WORD_RANGES)}
        names = {}                                  # glifo -> nombres
        for lookup in self.tt["GSUB"].table.LookupList.Lookup:
            for sub in lookup.SubTable:
                if lookup.LookupType == 7:
                    sub = sub.ExtSubTable
                if not hasattr(sub, "ligatures"):
                    continue
                for first, ligs in sub.ligatures.items():
                    for lig in ligs:
                        seq = [first] + list(lig.Component)
                        if lig.LigGlyph in word_glyphs and all(g in letters for g in seq):
                            names.setdefault(lig.LigGlyph, set()).add("".join(letters[g] for g in seq))
        for ch in "aeon":                           # palabras de una letra: no son ligaduras
            [g] = self.shape(ch)
            if g in word_glyphs:
                names.setdefault(g, set()).add(ch)
        words = {}
        for glyph, ns in names.items():
            # Sinónimos: el preferido; si no hay, el más largo (y si empatan, por orden alfabético).
            word = sorted(ns, key=lambda n: (n not in PREFERRED_NAMES, -len(n), n))[0]
            if word not in NOT_WORDS:
                words[word] = glyph
        for word in EXTRA_WORDS:                     # meli2, mije2: ligadura con un número
            g = self.shape(word)
            if len(g) == 1 and g[0] not in words.values():
                words[word] = g[0]
        return words

    def _cp(self, word):
        return int(self.words[word][1:].split(".")[0], 16)

    def char(self, word):
        if word not in self.words:
            raise SystemExit(f"'{word}' no es una palabra de la fuente")
        return chr(self._cp(word))

    def shape(self, text: str):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {})
        return [self.hb.glyph_to_string(i.codepoint) for i in buf.glyph_infos]

    def contours(self, glyph):
        """Contornos del glifo como tuplas de puntos (sirven para compararlos entre glifos)."""
        if self.glyf[glyph].isComposite():
            p = pathops.Path()
            self.gs[glyph].draw(p.getPen(glyphSet=self.gs))
            return self._contours_from_path(p)
        co, ends, _ = self.glyf[glyph].getCoordinates(self.glyf)
        out, start = [], 0
        for e in ends:
            out.append(tuple(map(tuple, co[start:e + 1])))
            start = e + 1
        return out

    @staticmethod
    def _contours_from_path(path):
        out, cur = [], []
        for verb, pts in path:
            if verb == pathops.PathVerb.MOVE:
                cur = [pts[0]]
            elif verb == pathops.PathVerb.CLOSE:
                out.append(tuple(cur))
            else:
                cur.extend(pts)
        return out

    # -- lo que se aprende de los compuestos de la fuente --------------------------------
    def _learn(self):
        self.short_candidates = []                  # las que Fairfax acorta (SHORT_STACK_HEADS)
        nest, bottoms, tops, stacked = {}, [], [], {}
        for a in self.tokens:
            a_list = self.contours(self.words[a])
            a_cont = set(a_list)
            for b in self.tokens:
                g = self.shape(self.char(a) + SCALE + self.char(b))
                if len(g) == 1:
                    allc = self.contours(g[0])
                    rest = [c for c in allc if c not in a_cont]
                    if rest and len(rest) < len(allc):     # el contenedor quedó (casi) intacto
                        # Partes del contenedor que Fairfax desplaza para hacer sitio (los puntos
                        # de sitelen suben por encima de la palabra de dentro).
                        missing = [c for c in a_list if c not in allc]
                        # Un único desplazamiento que lleve cada parte que falta a una copia suya
                        # (los puntos son iguales entre sí: cada uno coincide con todos).
                        shifts = [{o for d in rest if (o := _offset(c, d))} for c in missing]
                        common = set.intersection(*shifts) if shifts else set()
                        move = None
                        if len(common) == 1:
                            [(dx, dy)] = common
                            move = (frozenset(missing), (dx, dy))
                            copies = {tuple(sorted((x + dx, y + dy) for x, y in c)) for c in missing}
                            rest = [d for d in rest if tuple(sorted(d)) not in copies]
                        elif missing:
                            move = "?"                     # cambia de otra forma (monsuta)
                        if rest:
                            nest.setdefault(a, []).append((move, _bbox(rest)))
                g = self.shape(self.char(a) + STACK + self.char(b))
                if len(g) == 1:
                    allc = self.contours(g[0])
                    low = [c for c in allc if (_bbox([c])[1] + _bbox([c])[3]) / 2 < EM_CENTER_Y]
                    high = [c for c in allc if c not in low]
                    # Solo los apilados limpios: una pieza entera debajo de la otra.
                    if low and high and _bbox(low)[3] < _bbox(high)[1]:
                        bottoms.append(_bbox(low))
                        tops.append(_bbox(high))
                        stacked.setdefault(a, []).append((frozenset(low), _bbox(high), b))
        # Si la mayoría de los compuestos de un contenedor mueven unas partes siempre igual, al
        # componer se mueven también, y la caja sale solo de esos compuestos.
        nest_box, nest_move = {}, {}
        for a, found in nest.items():
            votes = [m for m, _ in found]
            move = max(set(votes), key=lambda m: (votes.count(m), m is None))
            if move in (None, "?"):
                nest_box[a] = _median_box([bx for _, bx in found])
            else:
                nest_box[a] = _median_box([bx for m, bx in found if m == move])
                parts, (dx, dy) = move
                nest_move[a] = (_bbox(list(parts)), dx, dy)
        # Mitad de abajo: la de Fairfax (sus piezas de abajo llenan el hueco). La de arriba, igual
        # de alta y pegada arriba (las piezas de arriba suelen ser bajitas y la mediana engaña).
        # Anchura: toda la del em, así cada pieza toma la suya al escalarse sin deformarse.
        b = _median_box(bottoms)
        h = b[3] - b[1]
        stack_boxes = ((EM_X0, b[1], EM_X1, b[3]), (EM_X0, EM_Y1 - h, EM_X1, EM_Y1))
        # Contenedores sin compuestos anidados propios: la caja sale de su hueco, con el mismo
        # margen que deja Fairfax en los que sí tiene.
        insets = []
        for a, box in nest_box.items():
            hole = self._hollow(a)
            if hole:
                h = hole[0]
                insets.append(min(box[0] - h[0], box[1] - h[1], h[2] - box[2], h[3] - box[3]))
        margin = sorted(insets)[len(insets) // 2] if insets else FONT_STROKE
        for a in self.tokens:
            if a in nest_box:
                continue
            hole = self._hollow(a)
            if not hole:
                continue
            hole_box, fill = hole
            box = (hole_box[0] + margin, hole_box[1] + margin, hole_box[2] - margin, hole_box[3] - margin)
            gx0, gy0, gx1, gy1 = _bbox(self.contours(self.words[a]))
            # Caja razonable (no un resquicio como el de palisa), y hueco redondo o cuadrado: los
            # que forman las líneas al cruzarse (ku, oko, pakala…) ocupan poco de su caja.
            if (fill >= MIN_HOLLOW_FILL and
                    min(box[2] - box[0], box[3] - box[1]) >= MIN_NEST_BOX * max(gx1 - gx0, gy1 - gy0)):
                nest_box[a] = box
        # Palabras que Fairfax acorta cuando van abajo en un apilado (el ilo corto de ilo toki,
        # ilo lukin…): la forma de abajo se repite igual en sus compuestos y no es la del glifo
        # suelto. Al componer se usa esa forma, en su sitio, y la segunda palabra va en la zona
        # que ocupan las de arriba en esos compuestos.
        stack_head = {}
        for a, found in stacked.items():
            forms = [f for f, _, _ in found]
            form = max(set(forms), key=forms.count)
            same = [(hb_, b) for f, hb_, b in found if f == form]
            if len(same) < MIN_STACK_HEAD or form == frozenset(self.contours(self.words[a])):
                continue
            self.short_candidates.append(a)
            if SHORT_STACK_HEADS is not None and a not in SHORT_STACK_HEADS:
                continue
            highs = [h for h, _ in same]
            # Hasta arriba del todo como mínimo: con pocos compuestos y palabras de arriba bajitas
            # (linja: lili, pona, sike, suwi) la caja saldría baja y las altas quedarían diminutas.
            top = (min(h[0] for h in highs), _median_box(highs)[1],
                   max(h[2] for h in highs), max(EM_Y1, *(h[3] for h in highs)))
            stack_head[a] = (same[0][1], _bbox(list(form)), top)
        return nest_box, nest_move, stack_boxes, stack_head

    def _hollow(self, word):
        """(caja, relleno) del mayor hueco vacío del glifo (contorno de signo contrario sin tinta
        dentro); relleno = qué parte de su caja ocupa el hueco."""
        cs = self.contours(self.words[word])
        if not cs:
            return None
        outer_sign = 1 if _area(max(cs, key=lambda c: abs(_area(c)))) > 0 else -1
        gx0, gy0, gx1, gy1 = _bbox(cs)
        best = None
        for c in cs:
            if _area(c) * outer_sign >= 0:
                continue
            x0, y0, x1, y1 = _bbox([c])
            inside = [d for d in cs if d is not c and _area(d) * outer_sign > 0
                      and x0 <= _bbox([d])[0] and _bbox([d])[2] <= x1
                      and y0 <= _bbox([d])[1] and _bbox([d])[3] <= y1]
            if inside:
                continue                            # el hueco tiene algo dentro (ojo de lukin…)
            if (x1 - x0) * (y1 - y0) < MIN_HOLLOW * (gx1 - gx0) * (gy1 - gy0):
                continue
            if best is None or (x1 - x0) * (y1 - y0) > (best[0][2] - best[0][0]) * (best[0][3] - best[0][1]):
                best = ((x0, y0, x1, y1), abs(_area(c)) / ((x1 - x0) * (y1 - y0)))
        return best

    # -- dibujo -----------------------------------------------------------------------------
    def glyph_path(self, glyph, transform=(1, 0, 0, 1, 0, 0)):
        p = pathops.Path()
        # Coordenadas redondeadas a unidades enteras: con ciertos desplazamientos (decimales)
        # simplify() de skia-pathops interpreta mal los huecos y los rellena (tenpo en tenpo^suno).
        self.gs[glyph].draw(TransformPen(RoundingPen(p.getPen(glyphSet=self.gs)), transform))
        p.simplify()
        return p

    def container(self, word):
        """Glifo del contenedor listo para anidar: con las partes que Fairfax desplaza en sus
        compuestos (nest_move) ya desplazadas."""
        p = self.glyph_path(self.words[word])
        clear = getattr(self, "nest_clear", {}).get(word)    # aún no existe mientras se calcula
        if clear:
            x0, y0, x1, y1 = clear
            p = pathops.op(p, _rect((x0 - 1, y0 - 1, x1 + 1, y1 + 1)), pathops.PathOp.DIFFERENCE)
        if word not in self.nest_move:
            return p
        (x0, y0, x1, y1), dx, dy = self.nest_move[word]
        r = _rect((x0 - 1, y0 - 1, x1 + 1, y1 + 1))
        inside = pathops.op(p, r, pathops.PathOp.INTERSECTION)
        shifted = pathops.Path()
        inside.draw(TransformPen(shifted.getPen(), (1, 0, 0, 1, dx, dy)))
        return pathops.op(pathops.op(p, r, pathops.PathOp.DIFFERENCE), shifted, pathops.PathOp.UNION)

    def _centered_in_hole(self, word, box):
        """`box` (mismo tamaño) centrada en el hueco más grande de `word`: el contorno más grande
        que está dentro de otro (el óvalo de mama, no su círculo; el óvalo de wawa)."""
        bounds = [c.bounds for c in self.glyph_path(self.words[word]).contours]
        holes = [b for b in bounds if any(_inside(b, o) for o in bounds)]
        hx0, hy0, hx1, hy1 = max(holes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        w, h = box[2] - box[0], box[3] - box[1]
        cx, cy = (hx0 + hx1) / 2, (hy0 + hy1) / 2
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2

    def piece(self, word, box):
        """Glifo suelto escalado sin deformar dentro de `box`, y cuánto hay que engordarlo por
        cada lado (`grow`) para devolver el trazo a FONT_STROKE: (path, grow).

        No se engorda aquí: engordar y luego adelgazar crea aristas minúsculas donde las líneas
        se tocan (la X de moli con su círculo) y el inglete del adelgazado las convierte en
        cortes. svg() aplica un solo desplazamiento neto (thin - grow) al contorno de la fuente."""
        k, tx, ty = self.piece_transform(word, box)
        p = self.glyph_path(self.words[word], (k, 0, 0, k, tx, ty))
        # El trazo escalado mide FONT_STROKE·k. Negativo si se amplía (lili, pequeño, en la caja
        # de arriba): entonces hay que adelgazarlo de más para volver a FONT_STROKE.
        return p, FONT_STROKE * (1 - k) / 2

    def piece_transform(self, word, box):
        """Escala y desplazamiento (k, tx, ty) con que piece() mete `word` en `box`."""
        gx0, gy0, gx1, gy1 = self.glyph_path(self.words[word]).bounds
        bx0, by0, bx1, by1 = box
        # Centro horizontal: el de la tinta, o el de la cabeza en HEAD_WORDS (lawa sin la gorra).
        ax = self.head_x(word)
        if ax is None:
            ax, half = (gx0 + gx1) / 2, (gx1 - gx0) / 2
        else:
            half = max(ax - gx0, gx1 - ax)       # que quepa entero centrado en la cabeza
        k = min((bx1 - bx0) / (2 * half), (by1 - by0) / (gy1 - gy0))
        return k, (bx0 + bx1) / 2 - ax * k, (by0 + by1) / 2 - (gy0 + gy1) / 2 * k

    def head_x(self, word):
        """Centro horizontal de la cabeza de `word` si está en HEAD_WORDS (si no, None): sus
        huecos (todos los contornos menos el exterior) ensanchados un trazo por cada lado. En lawa
        es el óvalo sin la línea que sale a la derecha.

        En STEM_WORDS, el centro de su palo: el tramo de tinta que más se repite en cortes
        horizontales a lo largo de toda la altura del glifo."""
        if word in STEM_WORDS:
            p = self.glyph_path(self.words[word])
            _, y0, _, y1 = p.bounds
            seen = {}
            for i in range(1, 20):
                y = y0 + (y1 - y0) * i / 20
                cut = pathops.op(p, _rect((-10000, y, 10000, y + 2)), pathops.PathOp.INTERSECTION)
                for c in cut.contours:
                    span = (round(c.bounds[0]), round(c.bounds[2]))
                    seen[span] = seen.get(span, 0) + 1
            x0, x1 = max(seen, key=seen.get)
            return (x0 + x1) / 2
        if word not in HEAD_WORDS:
            return None
        cs = sorted(self.glyph_path(self.words[word]).contours, key=lambda c: c.area)[:-1]
        x0 = min(c.bounds[0] for c in cs) - FONT_STROKE
        x1 = max(c.bounds[2] for c in cs) + FONT_STROKE
        return (x0 + x1) / 2

    @staticmethod
    def grown(p, grow):
        """`p` engordado `grow` unidades por cada lado (inglete, como las uniones de Fairfax)."""
        if grow <= 0:
            return p
        edge = pathops.Path(p)
        edge.stroke(2 * grow, pathops.LineCap.BUTT_CAP, pathops.LineJoin.MITER_JOIN, 4)
        edge.convertConicsToQuads()
        return pathops.op(p, edge, pathops.PathOp.UNION)

    def compose(self, expr: str):
        """Path del glifo o compuesto, en unidades de fuente (con el grosor de la fuente)."""
        out = None
        for p, grow in self.compose_parts(expr):
            p = self.grown(p, grow)
            out = p if out is None else pathops.op(out, p, pathops.PathOp.UNION)
        return out

    def compose_parts(self, expr: str):
        """Piezas del glifo o compuesto, sin unir: [(path, grow)] en unidades de fuente, con
        `grow` lo que hay que engordar la pieza por lado (ver piece).

        Se adelgazan por separado y luego se unen: adelgazar la unión crea ángulos muy agudos
        donde dos piezas se cruzan casi tangentes (manchas con unión redonda, cortes con
        inglete). Un glifo que Fairfax trae dibujado es una sola pieza."""
        op, tokens = parse(expr)
        if len(tokens) == 1:
            return [(self.glyph_path(self.words[tokens[0]] if tokens[0] in self.words
                                     else self.shape(self.char(tokens[0]))[0]), 0.0)]
        if len(tokens) > 2:
            raise SystemExit(f"'{expr}': solo se admiten compuestos de dos palabras")
        a, b = tokens
        g = self.shape(self.char(a) + (SCALE if op == "+" else STACK) + self.char(b))
        if len(g) == 1:                             # Fairfax lo trae dibujado
            return [(self.glyph_path(g[0]), 0.0)]
        if op == "+" and a not in self.nest_box:
            self.unnested.add(expr)                 # sin hueco donde anidar: se apila
            op = "^"
        if op == "+":
            return [(self.container(a), 0.0), self.piece(b, self.nest_box[a])]
        if a in self.stack_head:
            donor, (x0, y0, x1, y1), top = self.stack_head[a]
            short = pathops.op(self.glyph_path(self.shape(self.char(a) + STACK + self.char(donor))[0]),
                               _rect((x0 - 1, y0 - 1, x1 + 1, y1 + 1)), pathops.PathOp.INTERSECTION)
            return [(short, 0.0), self.piece(b, top)]
        bottom, top = self.stack_boxes
        return [self.piece(a, bottom), self.piece(b, top)]

    # -- variantes dibujadas (DRAWN_VARIANTS) --------------------------------------------------
    def offset(self, p, grow, thin):
        """Desplazamiento neto de una pieza: adelgaza thin - grow o, si sale negativo, engorda."""
        net = thin - grow
        return self.thinned(p, net, FONT_STROKE - 2 * grow)[0] if net > 0 else self.grown(p, -net)

    def x_to_corners(self, frame_word, x_word, thin):
        """`x_word` (una X a 45°, ala) dentro del marco cuadrado de `frame_word` (sona) con las
        puntas tocando las esquinas: la X se escala algo más grande que el marco, se adelgaza y se
        recorta por el borde exterior del marco ya adelgazado. Como es simétrica y está centrada,
        sus diagonales pasan justo por las esquinas. El marco es el contorno más grande del glifo.
        Devuelve (path adelgazado, path de referencia para colocarlo = el glifo del marco)."""
        frame = self.glyph_path(self.words[frame_word])
        x0, y0, x1, y1 = max(frame.contours, key=lambda c: c.area).bounds
        pad = (x1 - x0) / 10
        x, grow = self.piece(x_word, (x0 - pad, y0 - pad, x1 + pad, y1 + pad))
        x = pathops.op(self.offset(x, grow, thin), _rect((x0 + thin, y0 + thin, x1 - thin, y1 - thin)),
                       pathops.PathOp.INTERSECTION)
        return pathops.op(self.offset(pathops.Path(frame), 0.0, thin), x, pathops.PathOp.UNION), frame

    def rays_around(self, word, model, thin):
        """`word` (pali, moku) en su caja de abajo de los apilados, con los rayos de sin alrededor
        de su hueco (la cabeza, la boca) como los dibuja Fairfax en `model` (nimisin): guiones a
        los lados a media altura y un palo encima, con el largo y la separación de la fuente. El
        conjunto se centra en vertical por la tinta. Devuelve (path adelgazado, referencia)."""
        cs = sorted(self.glyph_path(self.words[model]).contours, key=lambda c: -abs(c.area))
        core = cs[0].bounds
        side = min(cs[2:], key=lambda c: c.bounds[0]).bounds
        top = max(cs[2:], key=lambda c: c.bounds[3]).bounds
        gap, ray, gap_top = core[0] - side[2], side[2] - side[0], top[1] - core[3]
        stroke = side[3] - side[1]

        base, grow = self.piece(word, self.stack_boxes[0])
        k, tx, ty = self.piece_transform(word, self.stack_boxes[0])
        glyph = self.glyph_path(self.words[word])
        hole = sorted(glyph.contours, key=lambda c: abs(c.area))[-2].bounds
        hx0, hy0 = (hole[0] - FONT_STROKE) * k + tx, (hole[1] - FONT_STROKE) * k + ty
        hx1, hy1 = (hole[2] + FONT_STROKE) * k + tx, (hole[3] + FONT_STROKE) * k + ty
        cx, cy = (hx0 + hx1) / 2, (hy0 + hy1) / 2
        rays = [_rect((hx0 - gap - ray, cy - stroke / 2, hx0 - gap, cy + stroke / 2)),
                _rect((hx1 + gap, cy - stroke / 2, hx1 + gap + ray, cy + stroke / 2)),
                _rect((cx - stroke / 2, hy1 + gap_top, cx + stroke / 2, hy1 + gap_top + ray))]
        out, ref = self.offset(pathops.Path(base), grow, thin), pathops.Path(base)
        for r in rays:
            out = self.union(out, self.offset(r, 0.0, thin), word)
            ref = pathops.op(ref, r, pathops.PathOp.UNION)
        dy = EM_CENTER_Y - (ref.bounds[1] + ref.bounds[3]) / 2
        return _moved(out, 0, dy), _moved(ref, 0, dy)

    def eye_crossed(self, eye_word, x_word, thin):
        """`eye_word` (lukin) tachado con la X de `x_word` (ala): la X, centrada en la pupila, se
        recorta por el borde exterior del ojo para que sus puntas lleguen justo al borde. La pupila
        se queda, para que se siga leyendo como un ojo. Devuelve (path adelgazado, referencia)."""
        eye = self.glyph_path(self.words[eye_word])
        cs = sorted(eye.contours, key=lambda c: -abs(c.area))
        outer = pathops.Path()
        cs[0].draw(outer.getPen())
        px0, py0, px1, py1 = cs[-1].bounds              # la pupila: el contorno más pequeño
        cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
        half = max(eye.bounds[2] - eye.bounds[0], eye.bounds[3] - eye.bounds[1]) / 2
        x, grow = self.piece(x_word, (cx - half, cy - half, cx + half, cy + half))
        x = pathops.op(self.offset(x, grow, thin), self.offset(outer, 0.0, thin), pathops.PathOp.INTERSECTION)
        return self.union(self.offset(pathops.Path(eye), 0.0, thin), x, eye_word), eye

    def _joined(self, parts, thin, name):
        """Piezas [(path, grow)] adelgazadas por separado y unidas, y su referencia sin adelgazar."""
        out = ref = None
        for p, grow in parts:
            q, r = self.offset(p, grow, thin), self.grown(p, grow)
            out = q if out is None else self.union(out, q, name)
            ref = r if ref is None else pathops.op(ref, r, pathops.PathOp.UNION)
        return out, ref

    def nested(self, container_word, word, thin):
        """`word` dentro de `container_word` como en los compuestos automáticos, aunque Fairfax
        traiga el compuesto dibujado (mama mama) o `word` sea una variante (meli2)."""
        return self._joined([(self.container(container_word), 0.0),
                             self.piece(word, self.nest_box[container_word])],
                            thin, f"{container_word}_{word}")

    def ring_crossed(self, word, x_word, thin):
        """El anillo de `word` (el óvalo de wawa: el contorno que tiene el hueco más grande)
        tachado con la X de `x_word` (ala), centrada y recortada por su borde exterior para que
        las puntas lo toquen, como eye_crossed. Devuelve (path adelgazado, referencia)."""
        glyph = self.glyph_path(self.words[word])
        cs = list(glyph.contours)
        pairs = [(h, o) for h in cs for o in cs if _inside(h.bounds, o.bounds)]
        _, ring = max(pairs, key=lambda p: abs(p[0].area))
        outer = pathops.Path()
        ring.draw(outer.getPen())
        x0, y0, x1, y1 = ring.bounds
        cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2
        x, grow = self.piece(x_word, (cx - half, cy - half, cx + half, cy + half))
        x = pathops.op(self.offset(x, grow, thin), self.offset(outer, 0.0, thin), pathops.PathOp.INTERSECTION)
        return self.union(self.offset(pathops.Path(glyph), 0.0, thin), x, word), glyph

    def stack_joined(self, bottom_word, top_word, thin):
        """Apilado en que el punto más bajo de `top_word` (la pata de waso) se apoya en el más
        alto de `bottom_word` (la punta de tawa): la de arriba baja y se corre hasta tocarla, un
        poco solapada para que no quede rendija al adelgazar los extremos. El conjunto se centra
        en vertical por la tinta. Devuelve (path adelgazado, referencia)."""
        (pa, ga), (pb, gb) = self.compose_parts(f"{bottom_word}^{top_word}")
        band = FONT_STROKE / 2

        def tip(p, top):
            x0, y0, x1, y1 = p.bounds
            cut = _rect((x0 - 1, y1 - band, x1 + 1, y1 + 1) if top else (x0 - 1, y0 - 1, x1 + 1, y0 + band))
            b = pathops.op(p, cut, pathops.PathOp.INTERSECTION).bounds
            return (b[0] + b[2]) / 2, (y1 if top else y0)

        (px, py), (fx, fy) = tip(pa, True), tip(pb, False)
        pb = _moved(pb, px - fx, py - fy - 2 * thin)
        out, ref = self._joined([(pa, ga), (pb, gb)], thin, f"{bottom_word}_{top_word}")
        dy = EM_CENTER_Y - (ref.bounds[1] + ref.bounds[3]) / 2
        return _moved(out, 0, dy), _moved(ref, 0, dy)

    def thinned(self, path, thin, stroke=FONT_STROKE):
        """Erosión: al relleno se le resta un trazo en inglete que sigue su propio contorno.

        skia-pathops falla a veces con coordenadas decimales y rellena huecos (lawa en
        lawa^powe). Se detecta porque la tinta apenas baja: adelgazar un trazo de `stroke` a
        stroke - 2·thin debería dejar como mucho esa proporción (más algo por puntos y
        extremos). Si pasa, se reintenta con coordenadas redondeadas y desplazadas un poco."""
        expected = (stroke - 2 * thin) / stroke
        for shift in (0, 0.37, 0.71, 1.13):
            p = pathops.Path()
            path.draw(TransformPen(RoundingPen(p.getPen()), (1, 0, 0, 1, shift, shift)))
            p.simplify()
            edge = pathops.Path(p)
            # Inglete, no redondo: en los ángulos interiores (punta de waso, V de pali) la unión
            # redonda deja un arco de tinta y la esquina queda más gruesa que la línea.
            edge.stroke(2 * thin, pathops.LineCap.BUTT_CAP, pathops.LineJoin.MITER_JOIN, MITER_LIMIT)
            edge.convertConicsToQuads()
            out = pathops.op(p, edge, pathops.PathOp.DIFFERENCE)
            if out.area <= path.area * min(1.0, expected + 0.25):
                back = pathops.Path()
                out.draw(TransformPen(back.getPen(), (1, 0, 0, 1, -shift, -shift)))
                return back, True
        return out, False

    def union(self, a, b, name=None):
        """Unión de dos piezas ya adelgazadas. skia-pathops a veces invierte el sentido de un
        hueco y lo rellena (tenpo abajo en el flavor light: el reloj salía como un círculo
        negro). Se detecta porque la unión tiene más tinta que las dos piezas juntas; entonces
        se reintenta con coordenadas redondeadas y desplazadas, como en thinned."""
        limit = a.area + b.area + 1
        out = pathops.op(a, b, pathops.PathOp.UNION)
        if out.area <= limit:
            return out
        for shift in (0.37, 0.71, 1.13):
            moved = []
            for src in (a, b):
                m = pathops.Path()
                src.draw(TransformPen(RoundingPen(m.getPen()), (1, 0, 0, 1, shift, shift)))
                m.simplify()
                moved.append(m)
            joined = pathops.op(moved[0], moved[1], pathops.PathOp.UNION)
            if joined.area <= limit:
                back = pathops.Path()
                joined.draw(TransformPen(back.getPen(), (1, 0, 0, 1, -shift, -shift)))
                return back
        # Piezas que no se tocan (apilados): basta juntar sus contornos, cada uno con su sentido.
        ax0, ay0, ax1, ay1 = a.bounds
        bx0, by0, bx1, by1 = b.bounds
        if ax1 < bx0 or bx1 < ax0 or ay1 < by0 or by1 < ay0:
            both = pathops.Path(a)
            b.draw(both.getPen())
            return both
        self.suspicious.add(name or "?")
        return out

    def svg(self, path, s, ox, oy, thin=0.0, name=None) -> str:
        """Adelgaza `path` (unidades de fuente; o lista de piezas de compose_parts, que se
        adelgazan por separado y se unen) y lo pasa a coordenadas SVG (y hacia abajo)."""
        p = None
        for part, grow in (path if isinstance(path, list) else [(path, 0.0)]):
            q = pathops.Path(part)
            net = thin - grow                       # desplazamiento neto por lado
            if net > 0:
                q, ok = self.thinned(q, net, FONT_STROKE - 2 * grow)
                if not ok:
                    self.suspicious.add(name or "?")
            else:
                q = self.grown(q, -net)
            p = q if p is None else self.union(p, q, name)
        q = pathops.Path()
        p.draw(TransformPen(q.getPen(), (s, 0, 0, -s, ox, oy)))
        q.convertConicsToQuads()
        pen = SVGPathPen(None, ntos=fmt)
        q.draw(pen)
        return pen.getCommands()

    def place(self, path, size, cx, cy):
        """Escala y desplazamiento para centrar `path` en (cx, cy) con la caja em de lado `size`.

        Centrado horizontal por la tinta y vertical por la caja em, como el pack."""
        s = size / EM_W
        x0, _, x1, _ = path.bounds
        return s, cx - (x0 + x1) / 2 * s, cy + EM_CENTER_Y * s


def parse(expr: str):
    """Devuelve (op, tokens) con op '^' (apilado: '-' o '^') o '+' (anidado)."""
    expr = expr.strip()
    if "+" in expr:
        return "+", [t.strip() for t in expr.split("+")]
    if "-" in expr or "^" in expr:
        return "^", [t.strip() for t in re.split(r"[-^]", expr)]
    tokens = expr.split()
    return ("+" if len(tokens) > 1 and tokens[0] in NEST_HEADS else "^"), tokens


def vector_xml(font: Font, expr: str, viewport, safe, size_dp, fill, outline, outline_w, thin=None):
    path = font.compose(expr)
    s, ox, oy = font.place(path, safe, viewport / 2, viewport / 2)
    d = font.svg(font.compose_parts(expr), s, ox, oy, THIN if thin is None else thin, name=expr)
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {expr} — {MARKER} (Kreative Software, licencia OFL) -->",
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
        f'    android:width="{size_dp}dp"',
        f'    android:height="{size_dp}dp"',
        f'    android:viewportWidth="{viewport}"',
        f'    android:viewportHeight="{viewport}">',
    ]
    if outline:
        lines += [
            "    <path",
            f'        android:strokeColor="{outline}"',
            f'        android:strokeWidth="{outline_w}"',
            '        android:strokeLineJoin="round"',
            f'        android:pathData="{d}" />',
        ]
    lines += [
        "    <path",
        f'        android:fillColor="{fill}"',
        f'        android:pathData="{d}" />',
        "</vector>",
    ]
    return "\n".join(lines) + "\n"


def svg_color(argb: str):
    """'#AARRGGBB' -> ('#RRGGBB', opacidad 0-1)."""
    h = argb.lstrip("#")
    return f"#{h[2:]}", int(h[:2], 16) / 255


def icon_path(font: Font, expr: str, viewport, safe, drawn=None, thin=None):
    """El trazado del icono (el mismo dibujo que vector_xml), como atributo `d` de SVG.

    `drawn` = (path ya adelgazado, path de referencia para colocarlo): variantes dibujadas.
    `thin` = adelgazado (por defecto THIN; el flavor light usa THIN_LIGHT)."""
    if drawn:
        thin_path, ref = drawn
        s, ox, oy = font.place(ref, safe, viewport / 2, viewport / 2)
        return font.svg(thin_path, s, ox, oy, 0.0, name=expr)
    path = font.compose(expr)
    s, ox, oy = font.place(path, safe, viewport / 2, viewport / 2)
    return font.svg(font.compose_parts(expr), s, ox, oy, THIN if thin is None else thin, name=expr)


def icon_svg(d: str, viewport, fill, outline, outline_w):
    """SVG del trazado `d` con sus colores (para rasterizarlo con rsvg-convert)."""
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{viewport}" height="{viewport}" '
             f'viewBox="0 0 {viewport} {viewport}">']
    if outline:
        c, a = svg_color(outline)
        parts.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-opacity="{a:.4f}" '
                     f'stroke-width="{outline_w}" stroke-linejoin="round"/>')
    c, a = svg_color(fill)
    parts.append(f'<path d="{d}" fill="{c}" fill-opacity="{a:.4f}"/>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def rasterize(svg: str, dest: Path, px: int):
    r = subprocess.run(["rsvg-convert", "-w", str(px), "-h", str(px), "-f", "png", "-o", str(dest)],
                       input=svg.encode("utf-8"), capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"rsvg-convert falló con {dest.name}: {r.stderr.decode(errors='replace')}")


def pack_expr(expr: str, forced: set) -> str:
    """En el pack cada par de palabras tiene un solo icono, en su forma automática (dentro si la
    primera tiene hueco, si no arriba): así el nombre del drawable son solo las palabras. Si se
    pide la otra forma, se anota en `forced` y se usa la automática."""
    op, tokens = parse(expr)
    if len(tokens) != 2:
        return expr
    auto = "+" if tokens[0] in NEST_HEADS else "^"
    if op != auto:
        forced.add(expr)
    return f"{tokens[0]}{auto}{tokens[1]}"


def drawable_name(expr: str) -> str:
    """Las palabras separadas por '_' ("lipu_tenpo"): es lo que muestran los launchers en su
    selector de iconos. La forma (dentro / arriba) sale de las palabras (ver pack_expr)."""
    return "_".join(parse(expr)[1])


def layout_json(font: Font) -> str:
    """Lo que el editor de la app necesita para componer igual que el pack (GlyphRenderer.kt)."""
    def box(b):
        return [round(v) for v in b]
    data = {
        "_comment": "Generado por tools/generate_icons.py a partir de fairfax_pona_hd.ttf. No editar.",
        "em": EM_W,
        "centerY": EM_CENTER_Y,
        "stroke": FONT_STROKE,
        "thin": THIN,
        "words": {w: f"{font._cp(w):X}" for w in font.tokens},
        "nest": {w: box(font.nest_box[w]) for w in sorted(font.nest_box)},
        # Al anidar, la tinta del contenedor dentro de la caja [x0, y0, x1, y1] se desplaza (dx, dy).
        "nestMove": {w: box(r) + [round(dx), round(dy)]
                     for w, (r, dx, dy) in sorted(font.nest_move.items())},
        # Al anidar, la tinta del contenedor dentro de esta caja se quita (el círculo de dentro de sike).
        "nestClear": {w: box(b) for w, b in sorted(font.nest_clear.items())},
        "neverNest": sorted(NEVER_NEST),     # tienen hueco pero solo anidan con '+'
        "stack": [box(font.stack_boxes[0]), box(font.stack_boxes[1])],
        # Forma corta abajo de los apilados: [compuesto de Fairfax del que se recorta (palabra de
        # arriba), caja de la forma corta, caja para la segunda palabra].
        "stackHead": {w: [d, box(r), box(t)] for w, (d, r, t) in sorted(font.stack_head.items())},
        # Centro horizontal de la cabeza (HEAD_WORDS): en los compuestos se centran por ahí.
        "heads": {w: round(font.head_x(w)) for w in sorted(HEAD_WORDS | STEM_WORDS)},
    }
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


APP_PACKAGE = "dev.josesantosl.tokiponaiconpack"
DEVICE_EXPORT = "tokipona_export.json"   # lo escribe la app (data/AssignmentsStore.kt)


def pull_from_device(dest: Path):
    """Copia por ADB el archivo con las asignaciones y palabras guardadas en la app."""
    adb = [shutil.which("adb") or str(Path.home() / "Android/Sdk/platform-tools/adb")]
    # Con varias conexiones (p. ej. el mismo teléfono por USB y por wifi) adb exige elegir una:
    # se usa ANDROID_SERIAL si está definida y, si no, la primera conexión disponible.
    if not os.environ.get("ANDROID_SERIAL"):
        try:
            out = subprocess.run(adb + ["devices"], capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        serials = [l.split("\t")[0] for l in out.splitlines()[1:] if l.endswith("\tdevice")]
        if len(serials) > 1:
            print(f"Varias conexiones ADB; uso {serials[0]} (elige otra con ANDROID_SERIAL=...)")
            adb += ["-s", serials[0]]
    attempts = [
        adb + ["exec-out", "run-as", APP_PACKAGE, "cat", f"files/{DEVICE_EXPORT}"],   # build debug
        adb + ["exec-out", "cat", f"/sdcard/Android/data/{APP_PACKAGE}/files/{DEVICE_EXPORT}"],
    ]
    for cmd in attempts:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        data = r.stdout.strip()
        if r.returncode == 0 and data.startswith(b"{"):
            json.loads(data)
            dest.write_bytes(data + b"\n")
            print(f"Leído del teléfono -> {dest.relative_to(ROOT)}")
            return
    raise SystemExit("No pude leer las asignaciones del teléfono. ¿Está conectado por ADB y "
                     "has abierto la app al menos una vez?")


# Fuente de los nombres exactos de actividad (paquete/Actividad) para las categorías: el
# appfilter de Arcticons, mantenido por su comunidad. Solo se extraen los identificadores de
# los paquetes listados en tools/categories.json, nada de sus iconos.
ARCTICONS_APPFILTER = ("https://raw.githubusercontent.com/Arcticons-Team/Arcticons/main/"
                       "app/src/main/res/xml/appfilter.xml")


def refresh_components(categories, dest: Path):
    """Descarga el appfilter de Arcticons y guarda los componentes de nuestros paquetes."""
    import urllib.request
    wanted = {p for c in categories for p in c.get("packages", [])}
    print(f"Descargando {ARCTICONS_APPFILTER} …")
    with urllib.request.urlopen(ARCTICONS_APPFILTER, timeout=60) as r:
        text = r.read().decode("utf-8", errors="replace")
    found = {}
    for comp in set(re.findall(r"ComponentInfo\{([^}]+)\}", text)):
        pkg = comp.split("/", 1)[0]
        if pkg in wanted and "/" in comp:
            found.setdefault(pkg, []).append(comp)
    data = {"_source": ARCTICONS_APPFILTER,
            "components": {p: sorted(found[p]) for p in sorted(found)}}
    dest.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    missing = sorted(wanted - set(found))
    print(f"{sum(len(v) for v in found.values())} componentes para {len(found)} paquetes -> "
          f"{dest.relative_to(ROOT)}")
    if missing:
        print("Sin componentes conocidos (revisa el nombre del paquete): " + ", ".join(missing))


def main():
    ap = argparse.ArgumentParser()
    # Por defecto, la misma fuente que lleva la app (así el pack y el editor coinciden).
    ap.add_argument("--font", default=str(RES / "font" / "fairfax_pona_hd.ttf"))
    ap.add_argument("--apps", default=str(ROOT / "tools" / "apps.json"))
    ap.add_argument("--device-file", default=str(ROOT / "tools" / "apps_device.json"),
                    help="asignaciones hechas en la app (se usan si el archivo existe)")
    ap.add_argument("--from-device", action="store_true",
                    help="antes de generar, copia por ADB las asignaciones de la app")
    ap.add_argument("--categories", default=str(ROOT / "tools" / "categories.json"))
    ap.add_argument("--known-components", default=str(ROOT / "tools" / "known_components.json"))
    ap.add_argument("--refresh-components", action="store_true",
                    help="actualiza known_components.json desde el appfilter de Arcticons")
    ap.add_argument("--only", default="",
                    help="solo regenera estos PNG (nombres de drawable separados por comas, p. ej. "
                         "tenpo,ilo_toki); no borra los demás. Los XML se escriben igual")
    ap.add_argument("--flavor", choices=("dark", "light", "both"), default="both",
                    help="qué PNG regenerar: blancos (dark), negros (light) o ambos")
    args = ap.parse_args()
    only = {n.strip() for n in args.only.split(",") if n.strip()}

    categories_file = Path(args.categories)
    categories = (json.loads(categories_file.read_text(encoding="utf-8"))["categories"]
                  if categories_file.exists() else [])
    known_file = Path(args.known_components)
    if args.refresh_components:
        refresh_components(categories, known_file)
    known = (json.loads(known_file.read_text(encoding="utf-8"))["components"]
             if known_file.exists() else {})

    font = Font(Path(args.font))
    apps = json.loads(Path(args.apps).read_text(encoding="utf-8"))["icons"]

    NEST_HEADS.update(font.containers - NEVER_NEST)

    # Asignaciones hechas en la app: tienen prioridad sobre apps.json.
    device_file = Path(args.device_file)
    if args.from_device:
        pull_from_device(device_file)
    device = json.loads(device_file.read_text(encoding="utf-8")) if device_file.exists() else {}
    device_icons = [dict(a, words=a["words"].strip().lower()) for a in device.get("icons", [])]
    device_saved = [w.strip().lower() for w in device.get("saved", []) if w.strip()]
    overridden = {c for a in device_icons for c in a["components"]}
    apps = [dict(a, components=[c for c in a["components"] if c not in overridden]) for a in apps]

    drawable_dir = RES / "drawable"
    drawable_dir.mkdir(parents=True, exist_ok=True)
    # Borra lo generado antes (marcado con MARKER o con el de la fuente anterior; tp_* es el
    # formato antiguo).
    for old in drawable_dir.glob("*.xml"):
        text = old.read_text(encoding="utf-8")
        if old.name.startswith("tp_") or any(m in text for m in (MARKER, *OLD_MARKERS)):
            old.unlink()
    # Los PNG del pack: drawable-nodpi solo contiene lo que genera este script.
    #    Cada icono sale dos veces: blanco en main (flavor dark) y negro en el flavor light.
    #    Regeneración parcial (--only / --flavor): solo se rehacen esos PNG (y los que falten, para
    #    que drawable.xml nunca liste uno sin imagen); los demás se quedan como están y no se borra
    #    nada. Para quitar PNG que ya no se usan, regenera todo.
    png_dir = RES / "drawable-nodpi"
    light_png_dir = LIGHT_RES / "drawable-nodpi"
    styles = ((png_dir, FILL, OUTLINE, THIN), (light_png_dir, FILL_LIGHT, OUTLINE_LIGHT, THIN_LIGHT))
    selected_dirs = {"dark": {png_dir}, "light": {light_png_dir},
                     "both": {png_dir, light_png_dir}}[args.flavor]
    for d in (png_dir, light_png_dir):
        d.mkdir(parents=True, exist_ok=True)
        if not only and d in selected_dirs:
            for old in d.glob("*.png"):
                old.unlink()

    written, forced = {}, set()
    pool = ThreadPoolExecutor(max_workers=os.cpu_count() or 4)
    jobs = []

    def wanted(out_dir, name):
        if not (out_dir / f"{name}.png").exists():
            return True
        return out_dir in selected_dirs and (not only or name in only)

    def rasterize_styles(path_for_thin, name):
        """`path_for_thin(thin)` da el trazado; se calcula una vez por grosor distinto, y solo si
        hace falta algún PNG de este icono."""
        paths = {}
        for out_dir, fill, outline, thin in styles:
            if not wanted(out_dir, name):
                continue
            if thin not in paths:
                paths[thin] = path_for_thin(thin)
            svg = icon_svg(paths[thin], VIEWPORT, fill, outline, OUTLINE_WIDTH)
            jobs.append(pool.submit(rasterize, svg, out_dir / f"{name}.png", PNG_PX))

    def write_icon(expr):
        if expr in DRAWN_VARIANTS:              # variante dibujada: su nombre es el drawable
            if expr not in written:
                _, method, margs = DRAWN_VARIANTS[expr]
                rasterize_styles(lambda thin: icon_path(
                    font, expr, VIEWPORT, SAFE, drawn=getattr(font, method)(*margs, thin)), expr)
                written[expr] = expr
            return expr
        expr = pack_expr(expr, forced)
        name = drawable_name(expr)
        if name not in written and name in DRAWN_COMPOUNDS:
            method, margs = DRAWN_COMPOUNDS[name]
            rasterize_styles(lambda thin: icon_path(
                font, expr, VIEWPORT, SAFE, drawn=getattr(font, method)(*margs, thin)), name)
            written[name] = expr
        if name not in written:
            rasterize_styles(lambda thin: icon_path(font, expr, VIEWPORT, SAFE, thin=thin), name)
            written[name] = expr
        return name

    # 1) Todas las palabras, para asignarlas a mano desde el launcher.
    all_words = [write_icon(t) for t in font.tokens]

    def try_write_icon(expr, origin):
        """Como write_icon, pero lo que viene del teléfono no rompe la generación si es inválido."""
        try:
            return write_icon(expr)
        except SystemExit as e:
            print(f"AVISO ({origin}): se ignora '{expr}': {e}")
            return None

    # 2) Iconos asignados a apps (incluye compuestos). Primero apps.json, luego lo de la app.
    filter_items, app_drawables, seen = [], [], set()
    own_glyph = {}      # paquete -> (drawable, app) de las apps con glifo propio (la última gana)
    for app in apps + [dict(a, _device=True) for a in device_icons]:
        if app.get("_device"):
            name = try_write_icon(app["words"], f"app, {app['label']}")
            if name is None:
                continue
        else:
            name = write_icon(app["words"])
        if name not in app_drawables:
            app_drawables.append(name)
        # "alt": glifos alternativos. Solo van al selector (categoría "ilo", junto al principal).
        # NO se repite el componente en appfilter.xml: unos launchers usan la primera coincidencia
        # y otros (Lawnchair) la última, así que el icono cambiaría según el launcher.
        for alt in app.get("alt", []):
            n = write_icon(alt)
            if n not in app_drawables:
                app_drawables.append(n)
        for comp in app["components"]:
            if comp in seen:
                raise SystemExit(f"Componente duplicado: {comp}")
            seen.add(comp)
            own_glyph[comp.split("/", 1)[0]] = (name, app)
            filter_items.append(
                f"    <!-- {app['label']} : {app['words']} -->\n"
                f"    <item component={quoteattr('ComponentInfo{' + comp + '}')} drawable=\"{name}\" />"
            )

    # 2a) Las apps con glifo propio lo llevan en TODOS sus componentes conocidos (sus otras
    #     actividades y alias de icono), no solo en los listados: si no, la categoría se queda con
    #     el resto y el icono cambia con la versión de la app (Instagram abre hoy con
    #     mainactivity.LauncherActivity, no con el MainTabActivity de apps.json).
    n_own = 0
    for pkg, (name, app) in own_glyph.items():
        comps = [c for c in known.get(pkg, []) if c not in seen]
        if not comps:
            continue
        filter_items.append(f"    <!-- {app['label']} (resto del paquete) : {app['words']} -->")
        for comp in comps:
            seen.add(comp)
            filter_items.append(
                f"    <item component={quoteattr('ComponentInfo{' + comp + '}')} drawable=\"{name}\" />"
            )
            n_own += 1

    # 2b) Categorías: glifo genérico para apps conocidas que no tienen uno específico.
    #     Van después de apps.json y del teléfono, así los específicos siempre ganan.
    n_category, unknown_pkgs = 0, []
    for cat in categories:
        comps = list(cat.get("components", []))
        for pkg in cat.get("packages", []):
            if pkg in known:
                comps += known[pkg]
            else:
                unknown_pkgs.append(pkg)
        comps = [c for c in dict.fromkeys(comps) if c not in seen]
        if not comps:
            continue
        name = write_icon(cat["words"])
        if name not in app_drawables:
            app_drawables.append(name)
        filter_items.append(f"    <!-- category: {cat['label']} : {cat['words']} -->")
        for comp in comps:
            seen.add(comp)
            filter_items.append(
                f"    <item component={quoteattr('ComponentInfo{' + comp + '}')} drawable=\"{name}\" />"
            )
            n_category += 1
    if unknown_pkgs:
        print(f"AVISO: {len(unknown_pkgs)} paquetes de categories.json sin componentes conocidos "
              f"(ejecuta con --refresh-components): " + ", ".join(unknown_pkgs))

    # 3) Compuestos extra (sin app asignada) para el selector manual.
    for expr in json.loads(Path(args.apps).read_text(encoding="utf-8")).get("extra_compounds", []):
        write_icon(expr)
    # 3b) Variantes dibujadas, justo detrás de su compuesto base en el selector.
    variant_after = {}
    for name, (base, _, _) in DRAWN_VARIANTS.items():
        write_icon(name)
        variant_after[name] = write_icon(base)
    # Palabras guardadas en la app: categoría propia en el selector del launcher.
    saved_names = []
    for expr in device_saved:
        name = try_write_icon(expr, "app, nimi sina")
        if name and name not in saved_names:
            saved_names.append(name)
    curated = list(written)  # todo lo anterior (en orden): palabras, apps, extras y tus palabras

    # 4) Combinaciones automáticas: COMBO_HEADS × todas las palabras.
    combo_categories, combo_failed = [], 0
    for head in COMBO_HEADS:
        names = []
        for w in font.tokens:
            if w == head:
                continue
            expr = f"{head}+{w}" if head in NEST_HEADS else f"{head}^{w}"
            try:
                names.append(write_icon(expr))
            except SystemExit:
                combo_failed += 1
        combo_categories.append((head, names))

    appfilter = (
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        + "\n".join(filter_items)
        + "\n</resources>\n"
    )
    (RES / "xml").mkdir(parents=True, exist_ok=True)
    (RES / "xml" / "appfilter.xml").write_text(appfilter, encoding="utf-8")
    (MAIN / "assets").mkdir(parents=True, exist_ok=True)
    (MAIN / "assets" / "appfilter.xml").write_text(appfilter, encoding="utf-8")

    def items(names):
        return "\n".join(f'    <item drawable="{n}" />' for n in names)

    compounds = [n for n in curated if n not in all_words and n not in variant_after]
    for name, base in variant_after.items():
        compounds.insert(compounds.index(base) + 1 if base in compounds else len(compounds), name)
    combos_xml = "".join(
        f'    <category title="{head} …" />\n' + items(names) + "\n"
        for head, names in combo_categories if names
    )
    drawable_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        "    <version>1</version>\n"
        # Títulos en inglés para los selectores de los launchers; la app los traduce por la
        # parte en toki pona (PackIcons.localizedTitle).
        + ('    <category title="nimi sina (your words)" />\n' + items(saved_names) + "\n" if saved_names else "")
        + '    <category title="ilo (apps)" />\n' + items(app_drawables) + "\n"
        '    <category title="nimi ale (all words)" />\n' + items(all_words) + "\n"
        '    <category title="nimi tu (compounds)" />\n' + items(compounds) + "\n"
        + combos_xml
        + "</resources>\n"
    )
    (RES / "xml" / "drawable.xml").write_text(drawable_xml, encoding="utf-8")
    shutil.copyfile(RES / "xml" / "drawable.xml", MAIN / "assets" / "drawable.xml")

    # Para el editor de la app: palabras y cajas aprendidas de la fuente.
    (MAIN / "assets" / "sitelen_layout.json").write_text(layout_json(font), encoding="utf-8")

    # 5) Icono de la propia app (adaptive icon: viewport 108, zona segura 66).
    fg = vector_xml(font, LAUNCHER_WORD, 108, 60, 108, "#FFFFFFFF", None, 0)
    (drawable_dir / "ic_launcher_foreground.xml").write_text(fg, encoding="utf-8")
    #    Flavor light: invertido (glifo pimeja; el fondo walo está en ic_launcher_background.xml).
    light_drawable_dir = LIGHT_RES / "drawable"
    light_drawable_dir.mkdir(parents=True, exist_ok=True)
    fg = vector_xml(font, LAUNCHER_WORD, 108, 60, 108, "#FF1B1B1F", None, 0, thin=THIN_LIGHT)
    (light_drawable_dir / "ic_launcher_foreground.xml").write_text(fg, encoding="utf-8")

    for job in jobs:
        job.result()     # propaga el error si rsvg-convert falló
    pool.shutdown()
    if only or args.flavor != "both":
        print(f"Regeneración parcial: {len(jobs)} PNG rehechos (--only {args.only or '-'}, "
              f"--flavor {args.flavor})")
        unknown = sorted(only - set(written))
        if unknown:
            print("AVISO: --only con nombres que no son drawables del pack: " + ", ".join(unknown))
    for d in (png_dir, light_png_dir):
        pngs = list(d.glob("*.png"))
        print(f"{len(pngs)} PNG de {PNG_PX} px en {d.relative_to(ROOT)} "
              f"({sum(p.stat().st_size for p in pngs) / 1e6:.1f} MB en total)")

    learned = sorted(font.containers)
    print(f"{len(font.tokens)} palabras; {len(learned)} contenedores (anidan): " + " ".join(learned))
    print("Fairfax acorta abajo de los apilados: " + " ".join(font.short_candidates))
    print("Formas cortas aplicadas: " + ", ".join(
        f"{w} (de {w}^{d}; arriba {[round(v) for v in t]})" for w, (d, _, t) in sorted(font.stack_head.items())))
    if forced:
        print("AVISO: piden la forma no automática; en el pack va la automática: "
              + ", ".join(sorted(forced)))
    if font.unnested:
        print("AVISO: piden anidar en una palabra sin hueco y se apilan: "
              + ", ".join(sorted(font.unnested)))
    if font.suspicious:
        print(f"AVISO: {len(font.suspicious)} iconos con el adelgazado dudoso (revísalos): "
              + ", ".join(sorted(font.suspicious)))
    print(f"{n_own} componentes más de apps con glifo propio (resto de sus paquetes)")
    print(f"{n_category} componentes cubiertos por categorías "
          f"({len(categories)} categorías, {len(known)} paquetes conocidos)")
    n_combos = sum(len(n) for _, n in combo_categories)
    print(f"{n_combos} combinaciones automáticas ({combo_failed} que no se pudieron componer)")
    print(f"{len(all_words)} palabras, {len(compounds)} compuestos, "
          f"{len(filter_items)} componentes en appfilter.xml"
          + (f" ({len(device_icons)} asignaciones y {len(saved_names)} palabras desde la app)"
             if device_icons or saved_names else ""))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Genera y actualiza las glosas de las palabras del pack (lo que sale al mantener presionado un
icono) a partir de sona Linku (https://linku.la, datos CC BY-SA 4.0):

  - app/src/main/res/values[-es|-fr|-it|-eo]/glosses.xml  (<string name="gloss_<palabra>">)
  - tools/linku_glosses.json  (lo último que vino de Linku: así se sabe qué editaste tú)

Los glosses.xml se pueden editar a mano o con el Translations Editor de Android Studio. Al
volver a ejecutar el script:
  - una glosa igual a la que vino de Linku la última vez se actualiza con lo nuevo de Linku;
  - una glosa cambiada o añadida a mano se conserva tal cual;
  - las que faltan se rellenan desde Linku.
Para volver a la versión de Linku de una glosa, bórrala del XML y ejecuta el script.
Las gloss_* que el Translations Editor cree en strings.xml se mueven solas a glosses.xml.

Compuestos: gloss_<palabra>_<palabra> (gloss_ilo_toki = "teléfono"), siempre propios (Linku no
trae traducciones de compuestos). Se añaden en el XML y el script los conserva.

Solo entran las palabras que usa el pack (las de res/xml/drawable.xml). Solo se usa el campo
"definition" de cada idioma: nada de pu_verbatim ni ku_data (vienen de los libros, sin licencia
abierta). Cuando a un idioma le falta la traducción, la API devuelve la inglesa; esas se omiten
para que Android caiga en values/ (inglés) y el Translations Editor las marque como pendientes.

Uso (no necesita el venv, solo la biblioteca estándar):
  python3 -I tools/generate_glosses.py [--cache DIR]
  Después, en Android Studio: File > Reload All from Disk (si tenía los XML abiertos).
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "app/src/main/res"
SNAPSHOT = ROOT / "tools/linku_glosses.json"
API = "https://api.linku.la/v1/words?lang={lang}"
LANGS = {"en": "values", "es": "values-es", "fr": "values-fr", "it": "values-it", "eo": "values-eo"}

HEADER = """<?xml version="1.0" encoding="utf-8"?>
<!--
  Glosas de la pulsación larga. Se pueden editar (también con el Translations Editor):
  tools/generate_glosses.py conserva lo editado y rellena/actualiza el resto desde Linku.
  Definiciones de sona Linku (https://linku.la), CC BY-SA 4.0
  (https://creativecommons.org/licenses/by-sa/4.0/). Adaptadas: solo las palabras del pack.
-->
"""


def pack_words() -> list[str]:
    xml = (RES / "xml/drawable.xml").read_text(encoding="utf-8")
    words = set()
    for name in re.findall(r'drawable="([^"]+)"', xml):
        words.update(re.sub(r"_\d+$", "", name).split("_"))
    return sorted(words)


def load(lang: str, cache: Path | None) -> dict:
    if cache and (cache / f"{lang}.json").exists():
        return json.loads((cache / f"{lang}.json").read_text(encoding="utf-8"))
    req = urllib.request.Request(API.format(lang=lang), headers={"User-Agent": "generate_glosses"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / f"{lang}.json").write_bytes(data)
    return json.loads(data)


def android_escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    if text[:1] in ("@", "?"):
        text = "\\" + text
    return escape(text)


def android_unescape(text: str) -> str:
    return re.sub(r"\\(.)", r"\1", text)


def read_existing(path: Path) -> dict[str, str]:
    """gloss_<palabra> -> texto (sin escapes de Android) del glosses.xml actual."""
    if not path.exists():
        return {}
    out = {}
    for s in ET.parse(path).getroot().iter("string"):
        name = s.get("name", "")
        if name.startswith("gloss_"):
            out[name.removeprefix("gloss_")] = android_unescape("".join(s.itertext()).strip())
    return out


def take_from_strings(folder: str) -> dict[str, str]:
    """Saca las gloss_* de strings.xml (el Translations Editor crea ahí las claves nuevas, sin
    dejar elegir archivo) y las devuelve para pasarlas a glosses.xml. El resto no se toca."""
    path = RES / folder / "strings.xml"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    found = re.findall(r'\n[ \t]*(<string name="gloss_([^"]+)"[^>]*>.*?</string>)', text, re.S)
    if not found:
        return {}
    out = {}
    for element, key in found:
        out[key] = android_unescape("".join(ET.fromstring(element).itertext()).strip())
    text = re.sub(r'\n[ \t]*<string name="gloss_[^"]+"[^>]*>.*?</string>', "", text, flags=re.S)
    path.write_text(text, encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: movidas a glosses.xml: {', '.join(out)}")
    return out


def definition(data: dict, word: str, lang: str) -> str | None:
    text = (data.get(word, {}).get("translations", {}).get(lang, {}) or {}).get("definition")
    return tidy(" ".join(text.split()), word) if text else None


def tidy(text: str, word: str) -> str:
    """Quita la notación interna de Linku con llaves, que en la app se ve críptica."""
    # "{vedi sin} | ALT abbellimento, spezia" -> "abbellimento, spezia (= sin)"
    m = re.fullmatch(r"\{[^}]*?(\S+)\}\s*\|\s*ALT\s*(.+)", text)
    if m:
        text = f"{m.group(2)} (= {m.group(1)})"
    # "[~ ala ~] (usato per domande si-no)" -> "X ala X (usato per domande si-no)"
    text = re.sub(r"[\{\[]~\s*(\w+)\s*~[\}\]]", r"X \1 X", text)
    # "roditore; {~ suli} capibara" -> "roditore": el compuesto no es de la palabra sola
    # (la traducción francesa usa corchetes: "[~ suli] capybara")
    return re.sub(r"\s*;?\s*(\{~[^}~]*\}|\[~[^\]~]*\])[^;]*", "", text).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, help="carpeta para guardar/reusar las respuestas de la API")
    args = ap.parse_args()

    words = pack_words()
    english = load("en", args.cache)
    missing = [w for w in words if not definition(english, w, "en")]
    if missing:
        raise SystemExit(f"Sin definición en Linku: {missing}")

    old_snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.exists() else {}
    snapshot = {}
    for lang, folder in LANGS.items():
        data = english if lang == "en" else load(lang, args.cache)
        path = RES / folder / "glosses.xml"
        current = read_existing(path)
        current.update(take_from_strings(folder))
        before = old_snapshot.get(lang, {})
        linku = {}
        for w in words:
            text = definition(data, w, lang)
            if text and (lang == "en" or text != definition(english, w, "en")):
                linku[w] = text
        snapshot[lang] = linku

        lines, kept, pending = [], [], []
        for w in words:
            mine = current.get(w)
            if mine is not None and mine != before.get(w):
                text = mine  # editada o añadida a mano
                if mine != linku.get(w):
                    kept.append(w)
            else:
                text = linku.get(w)
            if not text:
                pending.append(w)
                continue
            lines.append(f'    <string name="gloss_{w}">{android_escape(text)}</string>')
        compounds = sorted(k for k in current if k not in words and current[k])
        for c in compounds:
            lines.append(f'    <string name="gloss_{c}">{android_escape(current[c])}</string>')
        root = '<resources xmlns:tools="http://schemas.android.com/tools" tools:ignore="MissingTranslation">' \
            if lang == "en" else "<resources>"
        path.write_text(HEADER + root + "\n" + "\n".join(lines) + "\n</resources>\n", encoding="utf-8")
        msg = f"{path.relative_to(ROOT)}: {len(lines) - len(compounds)} glosas, {len(compounds)} compuestos"
        if kept:
            msg += f", propias: {', '.join(kept)}"
        if pending:
            msg += f", sin traducir: {len(pending)}"
        print(msg)

    SNAPSHOT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

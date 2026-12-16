"""Odpowiedź modelu (tekst) -> glify -> plik czcionki .woff."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path

UPM = 1000
BASELINE = 800  # linia bazowa w układzie SVG (oś Y w dół)

_GLYPH_KEY = re.compile(r'("(?:[^"\\]|\\u[0-9a-fA-F]{4}|\\.){1,3}")\s*:\s*(?=\{)')
_NAME = re.compile(r'"name"\s*:\s*("(?:[^"\\]|\\.)*")')
_DECODER = json.JSONDecoder()


def parse_reply(text: str) -> dict:
    """Wyłuskuje glify z odpowiedzi. Każdy glif czytamy osobno, więc ucięta odpowiedź albo jeden zepsuty
    znak nie przekreśla reszty. Wynik: {"glyphs": {znak: opis}, "name": str, "concept": str}."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).replace(" ", " ")
    glyphs = _scan(text)
    if not glyphs and re.search("[“”]", text):  # czat zamienił cudzysłowy na drukarskie
        text = re.sub("[“”]", '"', text)
        glyphs = _scan(text)
    name = ""
    m = _NAME.search(text)
    if m:
        try:
            name = json.loads(m.group(1))
        except ValueError:
            pass
    concept = re.split(r"```|\{", text, maxsplit=1)[0].strip() if glyphs else ""
    return {"glyphs": glyphs, "name": name[:80], "concept": concept[:2000]}


def _scan(text: str) -> dict:
    glyphs, pos = {}, 0
    while m := _GLYPH_KEY.search(text, pos):
        pos = m.end()
        try:
            char = unicodedata.normalize("NFC", json.loads(m.group(1)))
            spec, end = _DECODER.raw_decode(text, m.end())
        except (ValueError, RecursionError):
            continue
        if len(char) == 1 and ("paths" in spec or "advance" in spec):
            glyphs[char] = spec
            pos = end
    return glyphs


def _outline(spec: dict) -> pathops.Path:
    result = pathops.Path()
    flip = (1, 0, 0, -1, 0, BASELINE)
    for p in spec.get("paths") or []:
        path = pathops.Path()
        parse_path(p["d"], TransformPen(path.getPen(), flip))
        if p.get("mode") == "stroke":
            path.stroke(float(p.get("width", 60)), pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
            path.convertConicsToQuads()
            path.fillType = pathops.FillType.WINDING
        else:
            path.fillType = pathops.FillType.EVEN_ODD
        path.simplify(fix_winding=True)
        result = pathops.op(result, path, pathops.PathOp.UNION, fix_winding=True)
    return result


def make_glyph(char: str, spec: dict) -> dict:
    """Zwraca gotowy glif albo rzuca wyjątek, gdy opis jest niepoprawny."""
    advance = int(round(float(spec.get("advance", 600))))
    if not 0 < advance <= 3000:
        raise ValueError(f"szerokość {advance}")
    outline = _outline(spec)
    bounds_pen = BoundsPen(None)
    outline.draw(bounds_pen)
    bounds = bounds_pen.bounds
    if bounds is None and char != " ":
        raise ValueError("pusty znak")
    if bounds and (max(map(abs, bounds)) > 4000):
        raise ValueError("znak daleko poza polem")
    pen = T2CharStringPen(advance, None)
    outline.draw(pen)
    return {"advance": advance, "bounds": bounds, "charstring": pen.getCharString()}


def collect(replies: list[str], charset: str) -> dict:
    """Łączy odpowiedzi; przy powtórzonym znaku wygrywa najnowsza poprawna wersja."""
    good, broken, name, concept = {}, {}, "", ""
    for text in replies:
        data = parse_reply(text)
        name, concept = name or data["name"], concept or data["concept"]
        for char, spec in data["glyphs"].items():
            if char != " " and char not in charset:
                continue
            try:
                good[char] = make_glyph(char, spec)
                broken.pop(char, None)
            except Exception as e:  # dowolny błąd w danych od modelu = niepoprawny znak
                if char not in good:
                    broken[char] = f"{type(e).__name__}: {e}"[:160]
    return {"glyphs": good, "broken": broken, "name": name, "concept": concept}


def build(glyphs: dict, family: str, out: Path) -> None:
    order, cmap, charstrings, metrics = [".notdef"], {}, {}, {}
    pen = T2CharStringPen(500, None)
    pen.moveTo((50, 0)); pen.lineTo((450, 0)); pen.lineTo((450, 700)); pen.lineTo((50, 700)); pen.closePath()
    pen.moveTo((100, 50)); pen.lineTo((100, 650)); pen.lineTo((400, 650)); pen.lineTo((400, 50)); pen.closePath()
    charstrings[".notdef"], metrics[".notdef"] = pen.getCharString(), (500, 50)
    if " " not in glyphs:
        glyphs = {**glyphs, " ": make_glyph(" ", {"advance": 260, "paths": []})}
    y_max, y_min = 800, -200
    for char, g in glyphs.items():
        name = f"uni{ord(char):04X}"
        order.append(name)
        cmap[ord(char)] = name
        charstrings[name] = g["charstring"]
        metrics[name] = (g["advance"], int(g["bounds"][0]) if g["bounds"] else 0)
        if g["bounds"]:
            y_min, y_max = min(y_min, g["bounds"][1]), max(y_max, g["bounds"][3])
    fb = FontBuilder(UPM, isTTF=False)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupCFF(family, {"FullName": family}, charstrings, {})
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, sTypoLineGap=0,
                usWinAscent=int(y_max), usWinDescent=int(-y_min))
    fb.setupPost()
    fb.font.flavor = "woff"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    fb.save(str(tmp))
    tmp.replace(out)

"""Treść promptów. Wszystkie modele w badaniu dostają dokładnie to samo."""
from __future__ import annotations

import hashlib

UPPER = "AĄBCĆDEĘFGHIJKLŁMNŃOÓPQRSŚTUVWXYZŹŻ"
LOWER = "aąbcćdeęfghijklłmnńoópqrsśtuvwxyzźż"
OTHER = "0123456789.,:;!?@#&()-\"'"
PARTS = [("Wersaliki", UPPER), ("Małe litery", LOWER), ("Cyfry i znaki", OTHER)]
CHARSET = UPPER + LOWER + OTHER

PROMPT_TEMPLATE = """Jesteś wybitnym projektantem krojów pisma i liternikiem, znanym z odważnych, autorskich krojów ozdobnych. Zaprojektuj artystyczną czcionkę nagłówkową (display) dla strony internetowej.

Temat strony: {niche_name}
Charakter czcionki: {brief}

Czcionka będzie używana w dużych nagłówkach, logo i krótkich hasłach (ok. 24–100 px). Ma być rozpoznawalna na pierwszy rzut oka i kojarzyć się z tematem nawet wtedy, gdy ktoś zobaczy pojedynczą literę. Litery muszą dać się rozpoznać, ale wyrazistość i oryginalność są ważniejsze niż neutralność.

## Wymagania artystyczne
- NIE rób zwykłego bezszeryfowego kroju o jednolitej grubości kreski i zaokrąglonych końcach. Taki wynik jest nieudany, nawet jeśli jest poprawny technicznie.
- Wymyśl własny pomysł przewodni wynikający z tematu i przełóż go na budowę liter: sylwetkę, proporcje, kontrast grubości, zakończenia, szeryfy, wcięcia, nacięcia lub ornament.
- Pomysł ma być widoczny w KAŻDYM znaku, także w cyfrach, interpunkcji i polskich znakach, a nie tylko w kilku efektownych literach.
- Rysuj litery głównie jako wypełnione kształty o zmiennej grubości i świadomie zaprojektowanej krawędzi. Pojedyncza kreska to za mało na literę; kresek używaj najwyżej jako detalu.
- Spójność oznacza wspólny język form, a nie identyczną grubość i powtarzanie tego samego szkieletu. Unikaj mechanicznego kopiowania.

## Format odpowiedzi
Najpierw opisz w 3–5 zdaniach pomysł przewodni i 3–4 konkretne zasady budowy liter, których będziesz się trzymać. Nie używaj w opisie nawiasów klamrowych. Potem podaj jeden blok ```json ... ``` (bez komentarzy w JSON) o strukturze:
{{
  "name": "krótka nazwa czcionki",
  "glyphs": {{
    "X": {{"advance": SZEROKOŚĆ, "paths": [{{"d": "ŚCIEŻKA SVG", "mode": "fill"}}, {{"d": "ŚCIEŻKA SVG", "mode": "stroke", "width": GRUBOŚĆ}}]}},
    " ": {{"advance": SZEROKOŚĆ, "paths": []}}
  }}
}}
Wartości pisane wielkimi literami zastąp własnymi; SZEROKOŚĆ i GRUBOŚĆ to liczby.

## Układ współrzędnych (jak w SVG: oś Y skierowana w dół)
- Każdy glif to pole o szerokości `advance` i wysokości 1000 jednostek.
- Linia bazowa: y = 800. Górna krawędź wersalików i cyfr: y ≈ 100. Górna krawędź małych liter (wysokość x): y ≈ 300. Wydłużenia górne (b, d, h, k, l): do y ≈ 80. Wydłużenia dolne (g, j, p, y): do y ≈ 980. Znaki diakrytyczne nad wersalikami mogą sięgać y ≈ -60.
- To linie orientacyjne: litery mogą lekko skakać względem nich, a ozdobniki mogą wystawać do ok. 60 jednostek, jeśli służy to stylowi.
- x od 0 do `advance`; zostaw boczne marginesy ok. 20–60 jednostek, żeby litery się nie zlewały.
- `d` to standardowa ścieżka SVG (polecenia M L H V C S Q T A Z, bezwzględne lub względne).
- `"mode": "fill"` – zamknięte kontury wypełniane regułą even-odd. Otwory (np. w „o”, „A”, „8”) i wycięcia rób jako dodatkowy kontur w TEJ SAMEJ ścieżce `d`.
- Kształty, które na siebie zachodzą i mają się połączyć (np. trzon i czasza), podaj jako OSOBNE elementy `paths`; w jednej ścieżce część wspólna stałaby się dziurą. Osobne ścieżki są sumowane, więc nie zakrywaj otworów ani wycięć inną ścieżką.
- `"mode": "stroke"` – linia o grubości `width` z zaokrąglonymi zakończeniami; tylko na drobne detale.

## Wymagane znaki w całej czcionce ({n} znaków + spacja)
{charset}

W gotowej czcionce każdy z tych znaków musi wystąpić jako klucz w "glyphs", plus spacja " " (tylko "advance" i pusta lista "paths"). Polskie znaki (Ą Ć Ę Ł Ń Ó Ś Ź Ż ą ć ę ł ń ó ś ź ż) zaprojektuj starannie: ogonek, kreska i kropka są częścią kroju, a nie doklejonym symbolem."""

CONTINUE_TEMPLATE = (
    "Kontynuuj tę samą czcionkę: trzymaj się tego samego pomysłu przewodniego i zasad budowy liter, z równie bogatym "
    "detalem jak wcześniej. Nie upraszczaj znaków. Odpowiedz od razu blokiem JSON, bez opisu (jeden blok ```json "
    "z kluczami \"name\" i \"glyphs\"), podając tylko znaki: {chars}")

FIX_TEMPLATE = (
    "W Twojej odpowiedzi brakuje części znaków albo ich ścieżki są niepoprawne. Podaj tylko te znaki, w tym samym stylu "
    "i formacie (jeden blok ```json z kluczami \"name\" i \"glyphs\", bez opisu): {chars}")


def part_prompt(theme: dict, part: int) -> str:
    chars = " ".join(PARTS[part][1])
    if part == len(PARTS) - 1:
        chars += " oraz spacja"
    if part > 0:
        return CONTINUE_TEMPLATE.format(chars=chars)
    return PROMPT_TEMPLATE.format(
        niche_name=theme["name"], brief=theme["brief"], n=len(CHARSET), charset=" ".join(CHARSET),
    ) + (
        "\n\n## Odpowiedź w częściach\nCała czcionka jest za duża na jedną odpowiedź, dlatego dostaniesz ją w kilku "
        f"wiadomościach. W TEJ odpowiedzi podaj tylko znaki: {chars}.")


def fix_prompt(chars: str) -> str:
    return FIX_TEMPLATE.format(chars=" ".join(chars))


def version() -> str:
    """Skrót treści promptów, zapisywany w badaniu i w eksporcie."""
    return hashlib.sha1((PROMPT_TEMPLATE + CONTINUE_TEMPLATE + FIX_TEMPLATE).encode()).hexdigest()[:6]

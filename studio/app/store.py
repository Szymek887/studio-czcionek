"""Badania na dysku: dane/<badanie>/badanie.json, czcionki/*.woff, oceny/*.json."""
from __future__ import annotations

import json
import math
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path

import fonts
import prompts

FORMAT = "studio-czcionek/1"
CONFIG = {"sizes": [16, 24, 40, 72], "readingSize": 24, "sentencesPerFont": 2, "scale": 5}
MAX_FONTS = 60
ID = re.compile(r"^[a-z0-9]{6,32}$")

DEFAULT_THEMES = [
    {"name": "Forum grzybiarskie grzybobranie.pl", "sample": "Grzybobranie: borowik, kurka, rydz 0123",
     "brief": "Magiczny, baśniowy las: litery jak żywe organizmy, które wyrosły z mchu i ściółki. Inspiracje: kapelusze "
              "i blaszki grzybów, grzybnia, korzenie, stare ilustracje do baśni i zielniki. Ma być bujny, ciepły i trochę "
              "zaczarowany."},
    {"name": "Blog o polskim podziemnym rapie", "sample": "Podziemie: wers, bit, ksywa, śląsk 0123",
     "brief": "Estetyka polskiego podziemnego rapu: surowa, uliczna, z charakterem i agresją. Inspiracje: graffiti i tagi, "
              "wlepki, ksero-ziny, szablony, blokowiska i okładki kaset z lat 90. Ma wyglądać jak zrobiona ręcznie, a nie "
              "jak font systemowy."},
]


class UserError(Exception):
    """Błąd, którego treść pokazujemy użytkownikowi."""


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_id() -> str:
    return secrets.token_hex(5)


def text_field(value, label: str, limit: int, required: bool = True) -> str:
    value = value.strip() if isinstance(value, str) else ""
    if required and not value:
        raise UserError(f"Uzupełnij pole: {label}.")
    if len(value) > limit:
        raise UserError(f"Pole „{label}” jest za długie (limit: {limit} znaków).")
    return value


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.RLock()

    # ---------- pliki ----------
    def dir(self, sid: str) -> Path:
        if not ID.match(sid) or not (self.root / sid / "badanie.json").exists():
            raise UserError("Nie ma takiego badania.")
        return self.root / sid

    @staticmethod
    def _write(path: Path, data) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)

    def load(self, sid: str) -> dict:
        return json.loads((self.dir(sid) / "badanie.json").read_text(encoding="utf-8"))

    def save(self, study: dict) -> None:
        self._write(self.root / study["id"] / "badanie.json", study)

    def sessions(self, sid: str) -> list[dict]:
        files = (self.dir(sid) / "oceny").glob("*.json")
        return sorted((json.loads(f.read_text(encoding="utf-8")) for f in files), key=lambda s: s["finishedAt"])

    def font_path(self, sid: str, fid: str) -> Path:
        if not ID.match(fid):
            raise UserError("Nie ma takiej czcionki.")
        return self.dir(sid) / "czcionki" / f"{fid}.woff"

    # ---------- badania ----------
    def list(self) -> list[dict]:
        out = []
        for f in self.root.glob("*/badanie.json"):
            s = json.loads(f.read_text(encoding="utf-8"))
            out.append({"id": s["id"], "name": s["name"], "created": s["created"]})
        return sorted(out, key=lambda s: s["created"], reverse=True)

    def create(self, body: dict) -> dict:
        with self.lock:
            study = {"id": new_id(), "name": "", "created": now(), "promptVersion": prompts.version(),
                     "config": CONFIG, "themes": [], "models": [], "repeats": 1, "fonts": []}
            self._apply_setup(study, body)
            self.save(study)
            return study

    def setup(self, sid: str, body: dict) -> dict:
        with self.lock:
            study = self.load(sid)
            self._apply_setup(study, body)
            self.save(study)
            return study

    def _apply_setup(self, study: dict, body: dict) -> None:
        started = [f for f in study["fonts"] if f["replies"] or f["refused"]]
        study["name"] = text_field(body.get("name"), "Nazwa badania", 80)

        def merge(kind: str, fields, label: str, font_key: str):
            old = {x["id"]: x for x in study[kind]}
            used = {f[font_key] for f in started}
            result = []
            for item in body.get(kind) or []:
                prev = old.get(item.get("id"))
                new = {"id": prev["id"] if prev else new_id()}
                for key, name, limit in fields:
                    new[key] = text_field(item.get(key), name, limit)
                if prev and prev["id"] in used and kind == "themes" and any(new[k] != prev[k] for k in ("name", "brief")):
                    raise UserError(f"Temat „{prev['name']}” ma już odpowiedzi modeli, więc jego prompt musi zostać bez zmian. "
                                    "Dodaj nowy temat albo utwórz nowe badanie.")
                result.append(new)
            if not result:
                raise UserError(f"Dodaj co najmniej jeden {label}.")
            names = [x["name"].lower() for x in result]
            if len(set(names)) < len(names):
                raise UserError(f"Dwa wpisy mają tę samą nazwę ({label}). Zmień jedną z nich.")
            gone = used - {x["id"] for x in result}
            if gone:
                raise UserError(f"Nie można usunąć „{old[gone.pop()]['name']}”, bo są już zapisane odpowiedzi.")
            return result

        themes = merge("themes", [("name", "Temat strony", 120), ("brief", "Opis stylu", 2000),
                                  ("sample", "Tekst próbki", 80)], "temat", "theme")
        models = merge("models", [("name", "Nazwa modelu", 80)], "model", "model")
        try:
            repeats = int(body.get("repeats", 1))
        except (TypeError, ValueError):
            repeats = 0
        if not 1 <= repeats <= 5:
            raise UserError("Liczba wersji musi być od 1 do 5.")
        if len(themes) * len(models) * repeats > MAX_FONTS:
            raise UserError(f"To za dużo czcionek naraz (limit: {MAX_FONTS}). Zmniejsz liczbę modeli, tematów lub wersji.")
        existing = {(f["theme"], f["model"], f["rep"]): f for f in study["fonts"]}
        keep = {(f["theme"], f["model"], f["rep"]) for f in started}
        result = []
        for t in themes:
            for m in models:
                for rep in range(1, 6):
                    key = (t["id"], m["id"], rep)
                    if rep <= repeats or key in keep:
                        result.append(existing.get(key) or {
                            "id": new_id(), "theme": t["id"], "model": m["id"], "rep": rep,
                            "replies": [], "skipped": [], "refused": False, "summary": None})
        study.update(themes=themes, models=models, repeats=repeats, fonts=result)

    def delete(self, sid: str) -> None:
        with self.lock:
            src = self.dir(sid)
            bin_dir = self.root / "_usuniete"
            bin_dir.mkdir(exist_ok=True)
            src.rename(bin_dir / f"{sid}-{secrets.token_hex(3)}")

    # ---------- odpowiedzi modeli ----------
    def _rated(self, sid: str) -> set:
        if not (self.root / sid).exists():
            return set()
        return {r["font"] for s in self.sessions(sid) for r in s["beauty"] + s["reading"]}

    def _edit_font(self, sid: str, fid: str):
        study = self.load(sid)
        font = next((f for f in study["fonts"] if f["id"] == fid), None)
        if not font:
            raise UserError("Nie ma takiej czcionki.")
        if fid in self._rated(sid):
            raise UserError("Ta czcionka została już oceniona, więc nie można jej zmienić.")
        return study, font

    def add_reply(self, sid: str, fid: str, text) -> tuple[dict, str]:
        text = text.strip() if isinstance(text, str) else ""
        if not text:
            raise UserError("Schowek jest pusty. Skopiuj odpowiedź modelu i wklej ją jeszcze raz.")
        if "## Układ współrzędnych" in text and "## Wymagane znaki" in text or \
                re.match(r"(Kontynuuj tę samą czcionkę:|W Twojej odpowiedzi brakuje)", text):
            raise UserError("To jest prompt, a nie odpowiedź. Wklej go do czatu, a tutaj wklej to, co odpisze model.")
        with self.lock:
            study, font = self._edit_font(sid, fid)
            for other in study["fonts"]:
                if any(r["text"] == text for r in other["replies"]):
                    raise UserError("Ta odpowiedź jest już zapisana" +
                                    (" przy tej czcionce." if other is font else " przy innej czcionce. Sprawdź, czy kopiujesz z właściwego czatu."))
            found = fonts.parse_reply(text)["glyphs"]
            if not any(c in prompts.CHARSET for c in found):
                raise UserError("Nie widzę w tym tekście żadnych znaków czcionki. Skopiuj całą odpowiedź modelu razem z blokiem JSON. "
                                "Jeśli model odmówił, użyj przycisku „Model odmówił”.")
            before = set((font["summary"] or {}).get("have", ""))
            font["replies"].append({"text": text, "at": now()})
            font["refused"] = False
            self._refresh(study, font)
            self.save(study)
            added = len(set(font["summary"]["have"]) - before)
            return study, f"Odczytano nowe znaki: {added}." if added else "Zapisano, ale ta odpowiedź nie dodała nowych znaków."

    def _refresh(self, study: dict, font: dict) -> None:
        data = fonts.collect([r["text"] for r in font["replies"]], prompts.CHARSET)
        have = "".join(c for c in prompts.CHARSET if c in data["glyphs"])
        font["summary"] = {"have": have, "broken": data["broken"], "name": data["name"], "concept": data["concept"]}
        path = self.root / study["id"] / "czcionki" / f"{font['id']}.woff"
        if have:
            fonts.build(data["glyphs"], f"F{font['id']}", path)
        else:
            path.unlink(missing_ok=True)

    def undo(self, sid: str, fid: str) -> dict:
        with self.lock:
            study, font = self._edit_font(sid, fid)
            if font["refused"]:
                font["refused"] = False
            elif font["replies"]:
                font["replies"].pop()
                font["skipped"] = []
                self._refresh(study, font)
            self.save(study)
            return study

    def skip(self, sid: str, fid: str, part) -> dict:
        with self.lock:
            study, font = self._edit_font(sid, fid)
            if part not in range(len(prompts.PARTS)) or not font["replies"]:
                raise UserError("Nie można pominąć tej części.")
            if part not in font["skipped"]:
                font["skipped"].append(part)
            self.save(study)
            return study

    def refuse(self, sid: str, fid: str) -> dict:
        with self.lock:
            study, font = self._edit_font(sid, fid)
            font["refused"] = True
            self.save(study)
            return study

    # ---------- widoki ----------
    @staticmethod
    def font_view(study: dict, font: dict) -> dict:
        s = font["summary"] or {"have": "", "broken": {}, "name": "", "concept": ""}
        have = set(s["have"])
        nxt = None
        for i, (_, chars) in enumerate(prompts.PARTS):
            missing = "".join(c for c in chars if c not in have)
            if not missing or i in font["skipped"]:
                continue
            fix = len(missing) < len(chars)
            theme = next(t for t in study["themes"] if t["id"] == font["theme"])
            nxt = {"part": i, "fix": fix, "missing": missing,
                   "prompt": prompts.fix_prompt(missing) if fix else prompts.part_prompt(theme, i)}
            break
        status = "refused" if font["refused"] else "ready" if not nxt and have else "progress" if font["replies"] else "new"
        return {"id": font["id"], "theme": font["theme"], "model": font["model"], "rep": font["rep"], "status": status,
                "replies": len(font["replies"]), "have": s["have"], "broken": "".join(s["broken"]),
                "missing": "".join(c for c in prompts.CHARSET if c not in have),
                "name": s["name"], "concept": s["concept"], "next": None if font["refused"] else nxt}

    def view(self, study: dict) -> dict:
        sessions = self.sessions(study["id"])
        rated = {r["font"] for s in sessions for r in s["beauty"] + s["reading"]}
        return {**{k: study[k] for k in ("id", "name", "created", "themes", "models", "repeats", "config")},
                "parts": [{"name": n, "chars": c} for n, c in prompts.PARTS],
                "fonts": [{**self.font_view(study, f), "rated": f["id"] in rated} for f in study["fonts"]],
                "raters": [{"id": s["id"], "rater": s["rater"], "finishedAt": s["finishedAt"],
                            "fonts": len({r["font"] for r in s["beauty"]})} for s in sessions]}

    def rating(self, sid: str, sentences: list[str]) -> dict:
        """Dane dla oceniającego. Celowo bez nazw modeli i bez opisów od modeli."""
        study = self.load(sid)
        samples = {t["id"]: t for t in study["themes"]}
        ready = [f for f in study["fonts"] if self.font_view(study, f)["status"] == "ready"]
        if not ready:
            raise UserError("Nie ma jeszcze gotowych czcionek do oceny.")
        return {"format": FORMAT, "studyId": sid, "config": study["config"], "charset": prompts.CHARSET, "sentences": sentences,
                "fonts": sorted(({"id": f["id"], "theme": samples[f["theme"]]["name"], "sample": samples[f["theme"]]["sample"],
                                  "src": f"/api/studies/{sid}/fonts/{f['id']}.woff?v={len(f['replies'])}"} for f in ready),
                                key=lambda f: f["id"])}

    # ---------- oceny ----------
    def add_session(self, sid: str, body: dict) -> dict:
        with self.lock:
            study = self.load(sid)
            session = self._clean_session(study, body)
            path = self.dir(sid) / "oceny" / f"{session['id']}.json"
            if path.exists():
                raise UserError("Te oceny są już wczytane.")
            self._write(path, session)
            return study

    @staticmethod
    def _clean_session(study: dict, body) -> dict:
        bad = UserError("Ten plik nie zawiera poprawnych ocen.")
        if not isinstance(body, dict) or body.get("format") != FORMAT:
            raise UserError("To nie jest plik z ocenami z tej aplikacji.")
        if body.get("studyId") != study["id"]:
            raise UserError("Te oceny pochodzą z innego badania.")
        known, scale = {f["id"] for f in study["fonts"]}, study["config"]["scale"]

        def number(v, low, high):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not low <= v <= high:
                raise bad
            return v

        def string(v, limit):
            if not isinstance(v, str) or len(v) > limit:
                raise bad
            return v

        try:
            if not ID.match(string(body["id"], 32)) or not body["beauty"]:
                raise bad
            out = {"format": FORMAT, "studyId": study["id"], "id": body["id"], "rater": string(body.get("rater", ""), 40),
                   "startedAt": string(body["startedAt"], 40), "finishedAt": string(body["finishedAt"], 40),
                   "screen": string(body.get("screen", ""), 60), "beauty": [], "reading": []}
            for r in body["beauty"]:
                out["beauty"].append({"font": r["font"], "size": number(r["size"], 1, 500), "score": number(r["score"], 1, scale)})
            for r in body["reading"]:
                out["reading"].append({"font": r["font"], "sentence": string(r["sentence"], 500), "typed": string(r["typed"], 1000),
                                       "ms": number(r["ms"], 1, 3_600_000), "score": number(r["score"], 1, scale)})
            if any(r["font"] not in known for r in out["beauty"] + out["reading"]):
                raise bad
        except (KeyError, TypeError, AttributeError):
            raise bad
        return out

    def delete_session(self, sid: str, session_id: str) -> dict:
        with self.lock:
            study = self.load(sid)
            if not ID.match(session_id):
                raise UserError("Nie ma takich ocen.")
            (self.dir(sid) / "oceny" / f"{session_id}.json").unlink(missing_ok=True)
            return study

"""Testy: .venv/bin/python -m unittest discover tests"""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import fonts  # noqa: E402
import prompts  # noqa: E402
import server  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402

SHAPE = {"advance": 500, "paths": [{"d": "M 100 100 L 400 100 L 400 800 L 100 800 Z M 200 200 L 300 200 L 300 700 L 200 700 Z", "mode": "fill"}]}


def answer(chars, shape=SHAPE, seed=0):
    glyphs = {c: {**shape, "advance": 500 + seed} for c in chars}
    return "Pomysł: grzyby.\n```json\n" + json.dumps({"name": "T", "glyphs": glyphs}, ensure_ascii=False) + "\n```"


class Parsing(unittest.TestCase):
    def test_truncated_reply_keeps_complete_glyphs(self):
        text = answer("ABCD")
        got = fonts.parse_reply(text[:text.index('"D"') + 40])
        self.assertEqual(set(got["glyphs"]), set("ABC"))
        self.assertEqual(got["concept"], "Pomysł: grzyby.")

    def test_one_broken_glyph_does_not_spoil_the_rest(self):
        text = '{"glyphs": {"A": {"advance": 1, "paths": [}, "B": %s, "\\"": %s, "\\u0104": %s}}' % ((json.dumps(SHAPE),) * 3)
        self.assertEqual(set(fonts.parse_reply(text)["glyphs"]), {"B", '"', "Ą"})

    def test_invalid_paths_are_reported(self):
        bad = {"advance": 500, "paths": [{"d": "to nie ścieżka"}]}
        got = fonts.collect([answer("A", bad), answer("BC")], prompts.CHARSET)
        self.assertEqual((set(got["glyphs"]), set(got["broken"])), (set("BC"), {"A"}))
        self.assertEqual(fonts.collect([answer("A", bad), answer("A")], prompts.CHARSET)["broken"], {})

    def test_nonsense_never_crashes(self):
        for spec in ({"paths": 5}, {"paths": [1]}, {"advance": "x", "paths": []}, {"advance": float("nan"), "paths": []}, {"advance": 500, "paths": []}):
            self.assertEqual(set(fonts.collect([answer("A") .replace(json.dumps({**SHAPE, "advance": 500}), json.dumps(spec))], prompts.CHARSET)["broken"]), {"A"})


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = server.make_server(Path(self.tmp.name) / "dane", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.tmp.cleanup()

    def call(self, path, body=None, headers=None, raw=False):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        h = {"Content-Type": "application/json", **(headers or {})}
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), h)
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, data if raw else json.loads(data)

    def study(self, models=("Model Tajny A", "Model Tajny B"), repeats=1):
        code, s = self.call("/api/studies", {"name": "Test", "repeats": repeats, "models": [{"name": m} for m in models],
                                           "themes": [{"name": "Las", "brief": "Leśny {styl}", "sample": "Abc"}]})
        self.assertEqual(code, 200, s)
        return s

    def fill(self, s, i, seed):
        for _, chars in prompts.PARTS:
            code, s = self.call(f"/api/studies/{s['id']}/fonts/{s['fonts'][i]['id']}/reply", {"text": answer(chars, seed=seed)})
            self.assertEqual(code, 200, s)
        return s

    def session(self, s, **extra):
        return {"format": "studio-czcionek/1", "studyId": s["id"], "id": "abcdef012345", "rater": "Ala", "startedAt": "2026-01-01", "finishedAt": "2026-01-02",
                "beauty": [{"font": s["fonts"][0]["id"], "size": 16, "score": 4}],
                "reading": [{"font": s["fonts"][0]["id"], "sentence": "Ala", "typed": "Ala", "ms": 900, "score": 5}], **extra}

    def test_full_path(self):
        s = self.study()
        self.assertIn("Leśny {styl}", s["fonts"][0]["next"]["prompt"])
        s = self.fill(s, 0, 1)
        f = s["fonts"][0]
        self.assertEqual((f["status"], f["missing"], f["next"]), ("ready", "", None))
        code, woff = self.call(f"/api/studies/{s['id']}/fonts/{f['id']}.woff", raw=True)
        path = Path(self.tmp.name) / "x.woff"; path.write_bytes(woff)
        self.assertEqual(len(TTFont(path).getBestCmap()), 95)
        code, page = self.call(f"/api/studies/{s['id']}/ocena.html", raw=True)
        self.assertEqual(code, 200)
        self.assertNotIn("Tajny", page.decode()); self.assertNotIn("/*DATA*/", page.decode())
        self.assertNotIn("Tajny", json.dumps(self.call(f"/api/studies/{s['id']}/rating")[1]))
        code, s = self.call(f"/api/studies/{s['id']}/sessions", self.session(s))
        self.assertEqual((code, s["raters"][0]["rater"]), (200, "Ala"))
        self.assertEqual(self.call(f"/api/studies/{s['id']}/sessions", self.session(s))[0], 400)  # drugi raz ten sam plik
        self.assertEqual(self.call(f"/api/studies/{s['id']}/fonts/{f['id']}/undo", {})[0], 400)   # oceniona = zamknięta

    def test_missing_glyphs_fix_skip_and_undo(self):
        s = self.study(); url = f"/api/studies/{s['id']}/fonts/{s['fonts'][0]['id']}"
        _, s = self.call(url + "/reply", {"text": answer(prompts.UPPER[:-2])})
        self.assertTrue(s["fonts"][0]["next"]["fix"]); self.assertEqual(s["fonts"][0]["next"]["missing"], "ŹŻ")
        _, s = self.call(url + "/skip", {"part": 0})
        self.assertEqual(s["fonts"][0]["next"]["part"], 1)
        _, s = self.call(url + "/undo", {})
        self.assertEqual((s["fonts"][0]["status"], s["fonts"][0]["have"]), ("new", ""))
        _, s = self.call(url + "/refuse", {})
        self.assertEqual(s["fonts"][0]["status"], "refused")

    def test_pasting_mistakes(self):
        s = self.study(); a, b = (f"/api/studies/{s['id']}/fonts/{f['id']}/reply" for f in s["fonts"])
        self.assertIn("prompt", self.call(a, {"text": s["fonts"][0]["next"]["prompt"]})[1]["error"])
        self.assertEqual(self.call(a, {"text": "Nie mogę tego zrobić."})[0], 400)
        self.assertEqual(self.call(a, {"text": answer(prompts.UPPER)})[0], 200)
        self.assertIn("innej czcionce", self.call(b, {"text": answer(prompts.UPPER)})[1]["error"])

    def test_setup_is_locked_after_replies(self):
        s = self.fill(self.study(), 0, 1); url = f"/api/studies/{s['id']}/setup"
        self.assertEqual(self.call(url, {**s, "themes": [{**s["themes"][0], "brief": "inny"}]})[0], 400)
        self.assertEqual(self.call(url, {**s, "models": s["models"][1:]})[0], 400)
        code, n = self.call(url, {**s, "models": s["models"] + [{"name": "C"}], "repeats": 2})
        self.assertEqual((code, len(n["fonts"])), (200, 6))
        self.assertEqual(n["fonts"][0], s["fonts"][0])

    def test_bad_sessions_and_foreign_requests(self):
        s = self.fill(self.study(), 0, 1); url = f"/api/studies/{s['id']}/sessions"
        for extra in ({"studyId": "x"}, {"id": "../../x"}, {"beauty": []}, {"beauty": [{"font": "obcy", "size": 16, "score": 3}]},
                      {"beauty": [{"font": s["fonts"][0]["id"], "size": 16, "score": 99}]}, {"beauty": [{"font": [], "size": 16, "score": 3}]}, {"reading": 7}):
            self.assertEqual(self.call(url, self.session(s, **extra))[0], 400, extra)
        self.assertEqual(self.call("/api/start", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.call("/api/studies", {}, {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.call("/../app/server.py")[0], 404)


if __name__ == "__main__":
    unittest.main()

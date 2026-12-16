/* Obliczenia wyników: czyste funkcje, bez dostępu do strony. */
const Results = (() => {
  const mean = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN;
  const median = a => {
    if (!a.length) return NaN;
    const b = a.slice().sort((x, y) => x - y), m = b.length >> 1;
    return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2;
  };
  const sd = a => { const m = mean(a); return a.length < 2 ? 0 : Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };

  const normalize = s => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  function accuracy(target, typed) {
    const a = normalize(target), b = normalize(typed);
    let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i];
      for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      prev = cur;
    }
    return 1 - prev[b.length] / (Math.max(a.length, b.length) || 1);
  }

  // Wyrównanie surowości: ocena względem średniej danej osoby, przeniesiona na wspólną średnią.
  function level(sessions, kind, on) {
    const all = sessions.flatMap(s => s[kind].map(r => r.score));
    const gm = mean(all), gs = sd(all);
    return sessions.flatMap(s => {
      const own = s[kind].map(r => r.score), m = mean(own), d = sd(own);
      return s[kind].map(r => ({ ...r, person: s.id, value: on ? gm + (d ? (r.score - m) / d * gs : 0) : r.score }));
    });
  }

  function stats(beauty, reading, sizes) {
    return {
      people: new Set([...beauty, ...reading].map(r => r.person)).size,
      beauty: mean(beauty.map(r => r.value)),
      bySize: sizes.map(s => mean(beauty.filter(r => r.size === s).map(r => r.value))),
      reading: mean(reading.map(r => r.value)),
      accuracy: mean(reading.map(r => accuracy(r.sentence, r.typed))),
      speed: median(reading.map(r => r.ms / r.sentence.length))
    };
  }

  function compute(study, sessions, levelled) {
    const beauty = level(sessions, "beauty", levelled), reading = level(sessions, "reading", levelled);
    const pick = ids => stats(beauty.filter(r => ids.has(r.font)), reading.filter(r => ids.has(r.font)), study.config.sizes);
    const order = (a, b) => (Number.isNaN(a.beauty) - Number.isNaN(b.beauty)) || b.beauty - a.beauty;
    const models = fonts => study.models.map(m => {
      const own = fonts.filter(f => f.model === m.id);
      return { model: m, fonts: own, refused: own.filter(f => f.status === "refused").length, ready: own.filter(f => f.status === "ready").length,
        replies: own.reduce((n, f) => n + f.replies, 0), missing: own.filter(f => f.status === "ready").reduce((n, f) => n + f.missing.length, 0), ...pick(new Set(own.map(f => f.id))) };
    }).sort(order);
    return {
      overall: models(study.fonts),
      themes: study.themes.map(t => ({ theme: t, models: models(study.fonts.filter(f => f.theme === t.id)),
        fonts: study.fonts.filter(f => f.theme === t.id).map(f => ({ font: f, model: study.models.find(m => m.id === f.model), ...pick(new Set([f.id])) })).sort(order) }))
    };
  }

  function csv(study, sessions) {
    const cell = v => {
      let s = String(v ?? "");
      if (typeof v === "string" && /^[=+\-@\t]/.test(s)) s = "'" + s; // tekst nie może stać się formułą w Excelu
      return /[";\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const dec = n => String(Math.round(n * 1000) / 1000).replace(".", ",");
    const rows = [["rodzaj", "osoba", "id_oceny", "temat", "model", "wersja", "id_czcionki", "rozmiar_px", "ocena", "czas_ms", "ms_na_znak", "poprawnosc", "brakujace_znaki", "liczba_odpowiedzi_modelu", "zdanie", "przepisane"]];
    for (const s of sessions) for (const kind of ["beauty", "reading"]) for (const r of s[kind]) {
      const f = study.fonts.find(x => x.id === r.font);
      if (!f) continue;
      const read = kind === "reading";
      rows.push([read ? "czytelność" : "wygląd", s.rater, s.id, study.themes.find(t => t.id === f.theme)?.name, study.models.find(m => m.id === f.model)?.name, f.rep, f.id,
        read ? study.config.readingSize : r.size, r.score, read ? r.ms : "", read ? dec(r.ms / r.sentence.length) : "", read ? dec(accuracy(r.sentence, r.typed)) : "", f.missing, f.replies, r.sentence, r.typed]);
    }
    return "﻿" + rows.map(r => r.map(cell).join(";")).join("\r\n");
  }

  return { compute, csv, accuracy };
})();
if (typeof module !== "undefined") module.exports = Results;

/* Ślepa ocena. Używana w aplikacji i w pliku dla innych oceniających. Nie zna nazw modeli. */
const Review = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const shuffle = list => {
    const a = list.slice();
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  };
  const newId = () => [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, "0")).join("");
  const PRACTICE = "To jest zdanie próbne, które nie jest liczone.";

  function download(name, text, type = "application/json") {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  async function loadFonts(list) {
    const family = {};
    await Promise.all(list.map(async (f, i) => {
      const name = `probka${i}-${newId()}`;
      const face = new FontFace(name, `url("${f.src}")`);
      await face.load();
      document.fonts.add(face);
      family[f.id] = name;
    }));
    return family;
  }

  /* options: finish(session) zapisuje wynik; leave() przerywa (opcjonalnie); doneText, againLabel */
  async function start(root, data, options) {
    const cfg = data.config;
    const key = `ocena-${data.studyId}`;
    const byId = Object.fromEntries(data.fonts.map(f => [f.id, f]));
    let state = null, startedReading = 0, closed = false;

    root.innerHTML = `<section class="rv"><p>Wczytuję czcionki…</p></section>`;
    let family;
    try { family = await loadFonts(data.fonts); }
    catch (e) {
      root.innerHTML = `<section class="rv"><p class="error">Nie udało się wczytać czcionek. Odśwież stronę i spróbuj ponownie.</p></section>`;
      return;
    }

    const save = () => { try { localStorage.setItem(key, JSON.stringify(state)); } catch (e) { /* brak miejsca lub tryb prywatny */ } };
    const clear = () => { try { localStorage.removeItem(key); } catch (e) { } };
    const signature = () => data.fonts.map(f => f.src.startsWith("data:") ? f.id + f.src.length : f.src).join();
    function stored() {
      try {
        const s = JSON.parse(localStorage.getItem(key));
        return s && s.signature === signature() ? s : null;
      } catch (e) { return null; }
    }
    const css = id => `font-family:'${family[id]}',monospace`;
    const $ = s => root.querySelector(s);
    const close = () => { closed = true; document.removeEventListener("keydown", onKey); };

    function paint(html) {
      root.innerHTML = `<section class="rv">${html}</section>`;
      const leave = $("[data-leave]");
      if (leave) leave.onclick = () => { close(); options.leave(); };
    }
    const top = (label, i, n) => `<div class="rv-top"><span class="soft">${label}, ${i} z ${n}</span>
      ${options.leave ? `<button class="link small" data-leave>Przerwij, dokończę później</button>` : ""}</div>
      <div class="rv-bar"><i style="width:${100 * (i - 1) / n}%"></i></div>`;
    const scale = (name, low, high) => `<fieldset class="rv-scale" aria-label="Ocena"><span>${low}</span>
      ${Array.from({ length: cfg.scale }, (_, i) => `<label><input type="radio" name="${name}" value="${i + 1}" aria-label="${i + 1}"><b>${i + 1}</b></label>`).join("")}
      <span>${high}</span></fieldset>`;
    const value = name => Number($(`input[name="${name}"]:checked`)?.value) || null;

    function begin(rater) {
      const ids = data.fonts.map(f => f.id);
      const pool = shuffle(data.sentences);
      let k = 0;
      state = {
        signature: signature(), id: newId(), rater, startedAt: new Date().toISOString(), phase: "beauty", index: 0, step: "ready",
        order: shuffle(ids),
        trials: [{ font: null, sentence: PRACTICE },
          ...shuffle(ids.flatMap(id => Array(cfg.sentencesPerFont).fill(id))).map(font => ({ font, sentence: pool[k++ % pool.length] }))],
        beauty: [], reading: []
      };
      save();
      paintState();
    }

    function paintWelcome() {
      const old = stored();
      const n = data.fonts.length;
      const minutes = Math.max(2, Math.round(n * (0.5 + cfg.sentencesPerFont * 0.4)));
      paint(`<h1>Ocena czcionek</h1>
        <p>Ocenisz ${n} ${plural(n, "czcionkę", "czcionki", "czcionek")}, nie wiedząc, który model je zrobił. Zajmie to około ${minutes} min.</p>
        <p><b>Najpierw wygląd:</b> oceniasz, jak ładna jest czcionka w czterech rozmiarach.<br>
        <b>Potem czytelność:</b> czytasz krótkie zdanie, przepisujesz je z pamięci i oceniasz, jak łatwo się czytało.</p>
        ${old ? `<div class="row"><button class="main" id="resume">Dokończ rozpoczętą ocenę${old.rater ? ` (${esc(old.rater)})` : ""}</button></div>` : ""}
        <form id="new"><label for="rater"><b>Imię lub pseudonim</b></label>
          <div class="row" style="margin-top:6px"><input type="text" id="rater" maxlength="40" style="max-width:320px" required>
          <button class="${old ? "" : "main"}">${old ? "Zacznij nową ocenę" : "Zacznij ocenę"}</button></div></form>
        ${options.leave ? `<button class="link" data-leave>Wróć</button>` : ""}`);
      if (old) $("#resume").onclick = () => { state = old; if (state.step === "show") state.step = "ready"; paintState(); };
      $("#new").onsubmit = e => {
        e.preventDefault();
        if (old && !confirm("Rozpoczęta ocena zostanie usunięta. Zacząć od nowa?")) return;
        const name = $("#rater").value.trim();
        if (name) begin(name);
      };
    }

    function paintBeauty() {
      const id = state.order[state.index], f = byId[id];
      paint(`${top("Wygląd", state.index + 1, state.order.length)}
        <h2>Jak ładna jest ta czcionka?</h2>
        <p class="soft">Temat: ${esc(f.theme)}. Możesz klikać albo używać klawiszy 1–${cfg.scale}, a na końcu Enter.</p>
        ${cfg.sizes.slice().reverse().map(s => `<div class="rv-size" data-size="${s}"><div><span class="soft small">${s} px</span>${scale("s" + s, "brzydka", "ładna")}</div>
          <div class="rv-text" style="${css(id)};font-size:${s}px">${esc(f.sample)}</div></div>`).join("")}
        <details><summary>Pokaż wszystkie znaki</summary><div class="rv-chars" style="${css(id)}">${esc(data.charset)}</div></details>
        <div class="rv-foot"><span></span><button class="main" id="next" disabled>Dalej</button></div>`);
      const update = () => {
        const rows = [...root.querySelectorAll(".rv-size")];
        const open = rows.find(r => !value("s" + r.dataset.size));
        rows.forEach(r => r.classList.toggle("next", r === open));
        $("#next").disabled = !!open;
      };
      root.firstElementChild.onchange = update;
      update();
      $("#next").onclick = () => {
        for (const s of cfg.sizes) state.beauty.push({ font: id, size: s, score: value("s" + s) });
        if (++state.index >= state.order.length) Object.assign(state, { phase: "reading-intro", index: 0 });
        save(); paintState();
      };
    }

    function paintReadingIntro() {
      paint(`<h1>Teraz czytelność</h1>
        <ol><li>Naciśnij <kbd>spację</kbd>. Pojawi się zdanie i ruszy pomiar czasu.</li>
        <li>Przeczytaj je raz, w normalnym tempie, i od razu znowu naciśnij <kbd>spację</kbd>.</li>
        <li>Przepisz zdanie z pamięci i oceń, jak łatwo się czytało.</li></ol>
        <p class="soft">Pierwsze zdanie jest na próbę.</p>
        <button class="main" id="go">Zacznij próbę</button>`);
      $("#go").onclick = () => { state.phase = "reading"; save(); paintState(); };
    }

    function paintReading() {
      const t = state.trials[state.index], n = state.trials.length - 1;
      const head = t.font ? top("Czytelność", state.index, n)
        : `<div class="rv-top"><span class="soft">Czytelność, próba</span></div>`;
      if (state.step === "type") {
        paint(`${head}<div><label for="typed"><h2>Przepisz zdanie z pamięci</h2></label>
          <p class="soft small" style="margin-bottom:8px">Wpisz tyle, ile pamiętasz.</p>
          <textarea id="typed" rows="2" maxlength="1000" autocomplete="off" spellcheck="false"></textarea></div>
          <div class="row"><b>Jak się czytało?</b>${scale("read", "trudno", "łatwo")}</div>
          <div class="rv-foot"><span></span><button class="main" id="next" disabled>Dalej</button></div>`);
        const typed = $("#typed"), ready = () => typed.value.trim() && value("read");
        typed.focus();
        root.firstElementChild.oninput = root.firstElementChild.onchange = () => { $("#next").disabled = !ready(); };
        typed.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); if (ready()) $("#next").click(); } };
        $("#next").onclick = () => {
          if (t.font) state.reading.push({ font: t.font, sentence: t.sentence, typed: typed.value.trim(), ms: t.ms, score: value("read") });
          state.step = "ready";
          if (++state.index >= state.trials.length) { state.phase = "done"; state.finishedAt = new Date().toISOString(); }
          save(); paintState();
        };
        return;
      }
      const show = state.step === "show";
      const style = show ? `font-size:${cfg.readingSize}px;${t.font ? css(t.font) : ""}` : "";
      paint(`${head}<button type="button" class="rv-stage" style="${style}">${show ? esc(t.sentence) : `<span class="soft">Naciśnij <kbd>spację</kbd>, aby zobaczyć zdanie</span>`}</button>
        <p class="soft">${show ? `Po przeczytaniu naciśnij <kbd>spację</kbd>.` : "&nbsp;"}</p>`);
      $(".rv-stage").onclick = advance;
      if (show) { startedReading = 0; requestAnimationFrame(() => requestAnimationFrame(() => { startedReading = performance.now(); })); }
    }

    function advance() {
      if (state.step === "ready") state.step = "show";
      else {
        if (!startedReading) return;
        state.trials[state.index].ms = Math.max(1, Math.round(performance.now() - startedReading));
        state.step = "type";
        save();
      }
      paintState();
    }

    async function paintDone() {
      const session = { format: data.format, studyId: data.studyId, id: state.id, rater: state.rater, startedAt: state.startedAt,
        finishedAt: state.finishedAt, screen: `${screen.width}x${screen.height}@${devicePixelRatio}`.slice(0, 60), beauty: state.beauty, reading: state.reading };
      const send = async () => {
        paint(`<h1>Zapisuję oceny…</h1>`);
        try {
          await options.finish(session);
        } catch (e) {
          paint(`<h1>Nie udało się zapisać ocen</h1><p class="error">${esc(e.message)}</p>
            <div class="row"><button class="main" id="retry">Spróbuj ponownie</button><button id="file">Pobierz oceny jako plik</button></div>`);
          $("#retry").onclick = send;
          $("#file").onclick = () => download(`oceny_${session.id.slice(0, 4)}.json`, JSON.stringify(session));
          return;
        }
        if (options.leave) { clear(); close(); return; }
        paint(`<h1>Dziękujemy!</h1><p>${esc(options.doneText)}</p>
          <div class="row"><button class="main" id="again">${esc(options.againLabel)}</button><button id="other">Ocenia kolejna osoba</button></div>`);
        $("#again").onclick = () => options.finish(session);
        $("#other").onclick = () => { if (confirm("Czy plik z ocenami jest już pobrany? Na tym komputerze zostanie usunięty.")) { clear(); state = null; paintWelcome(); } };
      };
      send();
    }

    function paintState() {
      ({ beauty: paintBeauty, "reading-intro": paintReadingIntro, reading: paintReading, done: paintDone })[state.phase]();
      if (state.phase !== "reading") scrollTo(0, 0);
    }

    function onKey(e) {
      if (closed || !state || e.ctrlKey || e.metaKey || e.altKey) return;
      if (state.phase === "reading" && state.step !== "type" && e.code === "Space") {
        e.preventDefault();
        if (!e.repeat) advance();
      } else if (state.phase === "beauty") {
        const n = Number(e.key);
        if (n >= 1 && n <= cfg.scale && !e.repeat) {
          const row = $(".rv-size.next");
          if (row) { e.preventDefault(); row.querySelector(`input[value="${n}"]`).click(); $(".rv-size.next")?.scrollIntoView({ block: "nearest" }); }
        } else if (e.key === "Enter" && !e.repeat && e.target.tagName !== "BUTTON" && e.target.tagName !== "SUMMARY") $("#next")?.click();
      }
    }
    document.addEventListener("keydown", onKey);
    paintWelcome();
  }

  function plural(n, one, few, many) {
    if (n === 1) return one;
    const d = n % 10, h = n % 100;
    return d >= 2 && d <= 4 && !(h >= 12 && h <= 14) ? few : many;
  }

  return { start, download, esc, plural };
})();

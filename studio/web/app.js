/* Główna aplikacja: cztery kroki badania. */
(() => {
  const { esc, plural } = Review;
  const top = document.getElementById("top"), main = document.getElementById("main"), toastBox = document.getElementById("toast");
  const STEPS = [["przygotuj", "Przygotuj"], ["generuj", "Generuj"], ["ocen", "Oceń"], ["wyniki", "Wyniki"]];
  const CHATS = [[/claude|opus|sonnet|haiku|fable/i, "Claude", "https://claude.ai/new"], [/gemini/i, "Gemini", "https://gemini.google.com/app"],
    [/gpt|openai/i, "ChatGPT", "https://chatgpt.com/"], [/mistral/i, "Le Chat", "https://chat.mistral.ai/"], [/deepseek/i, "DeepSeek", "https://chat.deepseek.com/"], [/grok/i, "Grok", "https://grok.com/"]];
  const SUGGESTIONS = ["Claude Opus 5.5", "Claude Sonnet 5.5", "Gemini Pro", "ChatGPT"];

  let studies = [], defaults = [], study = null, step = "przygotuj";
  let draft = null;        // formularz kroku 1
  let current = null;      // wybrana czcionka w kroku 2
  let preview = false;     // podgląd czcionek (psuje ślepą ocenę)
  let message = null;      // {text, bad} pod polem wklejania
  let revealed = new Set(), levelled = false, reviewing = false;
  let renderNo = 0;

  // ---------- komunikacja ----------
  async function api(path, body) {
    let res;
    try {
      res = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch (e) { throw new Error("Brak połączenia z aplikacją. Sprawdź, czy okno terminala jest nadal otwarte."); }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Coś poszło nie tak. Spróbuj ponownie.");
    return data;
  }
  let toastTimer;
  function toast(text, bad = false) {
    toastBox.textContent = text;
    toastBox.className = bad ? "show problem" : "show";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastBox.className = ""; }, bad ? 7000 : 3000);
  }
  const attempt = fn => async (...args) => { try { return await fn(...args); } catch (e) { toast(e.message, true); } };
  const on = (selector, event, fn) => main.querySelectorAll(selector).forEach(el => el.addEventListener(event, attempt(e => fn(el, e))));

  async function copy(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* starsza metoda niżej */ }
    const t = document.createElement("textarea");
    t.value = text; t.style.cssText = "position:fixed;opacity:0";
    document.body.append(t); t.select();
    const ok = document.execCommand("copy");
    t.remove();
    return ok;
  }

  // ---------- nawigacja ----------
  const base = () => `/api/studies/${study.id}`;
  const go = (next, id = study?.id) => {
    const hash = id ? `#${id}/${next}` : "#nowe";
    if (location.hash === hash) route(); else location.hash = hash;
  };
  async function route() {
    const [id, s] = location.hash.slice(1).split("/");
    reviewing = false; message = null; draft = null;
    try {
      const data = await api("/api/start");
      studies = data.studies; defaults = data.defaultThemes;
      const target = id === "nowe" ? null : studies.find(x => x.id === id) || studies[0];
      if (study?.id !== target?.id) current = null;
      study = target ? await api(`/api/studies/${target.id}`) : null;
      step = study ? (STEPS.some(x => x[0] === s) ? s : suggestedStep()) : "przygotuj";
      render();
    } catch (e) { main.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
  }
  const ready = () => study.fonts.filter(f => f.status === "ready");
  const open = () => study.fonts.filter(f => f.status === "new" || f.status === "progress");
  const suggestedStep = () => open().length ? "generuj" : study.raters.length ? "wyniki" : "ocen";

  function render() {
    renderNo++;
    renderTop();
    ({ przygotuj: renderSetup, generuj: renderGenerate, ocen: renderRate, wyniki: renderResults })[step]();
  }

  function renderTop() {
    const info = study ? {
      przygotuj: `${study.fonts.length} ${plural(study.fonts.length, "czcionka", "czcionki", "czcionek")}`,
      generuj: `${study.fonts.length - open().length} z ${study.fonts.length} gotowe`,
      ocen: study.raters.length ? `${study.raters.length} ${plural(study.raters.length, "osoba", "osoby", "osób")}` : "nikt jeszcze",
      wyniki: study.raters.length ? "można zobaczyć" : "po pierwszej ocenie"
    } : {};
    top.innerHTML = `<div class="bar"><strong>Studio czcionek</strong>
      <label class="pick"><span class="soft small">Badanie</span><select id="study">${studies.map(s => `<option value="${s.id}"${s.id === study?.id ? " selected" : ""}>${esc(s.name)}</option>`).join("")}
      <option value="nowe"${study ? "" : " selected"}>+ Nowe badanie</option></select></label></div>
      <nav aria-label="Kroki">${STEPS.map(([key, name], i) => `<button data-step="${key}"${key === step ? ` aria-current="step"` : ""}${study ? "" : " disabled"}>
        <b>${i + 1}</b><span>${name}<small>${info[key] || ""}</small></span></button>`).join("")}</nav>`;
    top.hidden = reviewing;
    top.querySelector("#study").onchange = e => e.target.value === "nowe" ? go("", null) : go("", e.target.value);
    top.querySelectorAll("[data-step]").forEach(b => b.onclick = () => go(b.dataset.step));
  }

  // ---------- krok 1 ----------
  function renderSetup() {
    draft ??= study ? structuredClone({ name: study.name, themes: study.themes, models: study.models, repeats: study.repeats })
      : { name: `Badanie ${new Date().toLocaleDateString("pl-PL", { day: "numeric", month: "long" })}`, themes: structuredClone(defaults), models: [], repeats: 2 };
    const used = key => new Set(study ? study.fonts.filter(f => f.replies || f.status === "refused").map(f => f[key]) : []);
    const usedThemes = used("theme"), usedModels = used("model");
    const free = SUGGESTIONS.filter(s => !draft.models.some(m => m.name.toLowerCase() === s.toLowerCase()));
    const total = draft.themes.length * draft.models.length * draft.repeats;

    main.innerHTML = `<div class="intro"><h1>${study ? "Ustawienia badania" : "Co chcesz porównać?"}</h1>
      <p class="soft">Każdy model dostanie te same prompty i zrobi czcionkę do każdego tematu.</p></div>
      <form id="setup" class="setup"><div class="sheet stack">
        <label><h3>Nazwa badania</h3><input type="text" data-f="name" maxlength="80" value="${esc(draft.name)}"></label>
        <section><h3>Modele</h3><p class="soft small">Wpisz dokładną wersję, bo trafi do wyników.</p>
          <ul class="models">${draft.models.map((m, i) => `<li><input type="text" aria-label="Nazwa modelu" data-model="${i}" maxlength="80" value="${esc(m.name)}">
            ${usedModels.has(m.id) ? "" : `<button type="button" class="link danger" data-del-model="${i}">Usuń</button>`}</li>`).join("")}</ul>
          <div class="row">${free.map(s => `<button type="button" data-add-model="${esc(s)}">+ ${esc(s)}</button>`).join("")}<button type="button" data-add-model="">+ Inny model</button></div></section>
        <section><h3>Tematy</h3>${draft.themes.map((t, i) => {
          const locked = usedThemes.has(t.id);
          return `<div class="theme"><label>Temat strony<input type="text" data-theme="${i}" data-k="name" maxlength="120" value="${esc(t.name)}"${locked ? " disabled" : ""}></label>
            <label>Jaki styl ma mieć czcionka?<textarea rows="4" data-theme="${i}" data-k="brief" maxlength="2000"${locked ? " disabled" : ""}>${esc(t.brief)}</textarea></label>
            <label>Tekst pokazywany przy ocenie<input type="text" data-theme="${i}" data-k="sample" maxlength="80" value="${esc(t.sample)}"></label>
            <div class="row"><button type="button" class="link" data-prompt="${i}">Zobacz prompt</button>
            ${locked ? `<span class="soft small">Są już odpowiedzi, więc prompt zostaje bez zmian.</span>` : draft.themes.length > 1 ? `<button type="button" class="link danger" data-del-theme="${i}">Usuń temat</button>` : ""}</div></div>`;
        }).join("")}<button type="button" id="add-theme">+ Dodaj temat</button></section>
      </div>
      <aside class="sheet stack"><h3>Ile wersji każdej czcionki?</h3>
        <select data-f="repeats" aria-label="Liczba wersji">${[1, 2, 3, 4, 5].map(n => `<option${n === draft.repeats ? " selected" : ""}>${n}</option>`).join("")}</select>
        <p class="soft small">Dwie lub więcej dają pewniejszy wynik, bo jedna mogła się udać przypadkiem.</p>
        <p class="total">${total ? `<b>${total}</b> ${plural(total, "czcionka", "czcionki", "czcionek")} do zrobienia, czyli co najmniej <b>${total * 3}</b> ${plural(total * 3, "wklejenie", "wklejenia", "wklejeń")}` : "Dodaj co najmniej jeden model."}</p>
        <p id="setup-error" class="error" hidden></p>
        <button class="main"${total ? "" : " disabled"}>${study ? "Zapisz i przejdź dalej" : "Utwórz badanie"}</button>
        ${study ? `<button type="button" class="link danger" id="delete">Usuń badanie</button>` : ""}</aside></form>
      <dialog id="prompt"><div class="row between"><h2>Prompt dla modeli</h2><button id="close-prompt">Zamknij</button></div>
        <p class="soft">To pierwsza z trzech wiadomości. Dwie następne proszą o małe litery oraz cyfry i znaki.</p><pre></pre></dialog>`;

    on("[data-f]", "input", el => { draft[el.dataset.f] = el.dataset.f === "repeats" ? Number(el.value) : el.value; if (el.dataset.f === "repeats") render(); });
    on("[data-model]", "input", el => { draft.models[el.dataset.model].name = el.value; });
    on("[data-theme]", "input", el => { draft.themes[el.dataset.theme][el.dataset.k] = el.value; });
    on("[data-add-model]", "click", el => {
      draft.models.push({ name: el.dataset.addModel }); render();
      if (!el.dataset.addModel) [...main.querySelectorAll("[data-model]")].pop().focus();
    });
    on("[data-del-model]", "click", el => { draft.models.splice(el.dataset.delModel, 1); render(); });
    on("[data-del-theme]", "click", el => { draft.themes.splice(el.dataset.delTheme, 1); render(); });
    on("#add-theme", "click", () => { draft.themes.push({ name: "", brief: "", sample: "Zażółć gęślą jaźń 0123" }); render(); [...main.querySelectorAll("[data-k=name]")].pop().focus(); });
    on("[data-prompt]", "click", async el => {
      const { prompt } = await api("/api/prompt", draft.themes[el.dataset.prompt]);
      const d = main.querySelector("#prompt");
      d.querySelector("pre").textContent = prompt; d.showModal();
    });
    on("#close-prompt", "click", () => main.querySelector("#prompt").close());
    on("#delete", "click", async () => {
      if (!confirm(`Usunąć badanie „${study.name}” razem z czcionkami i ocenami?`)) return;
      await api(`${base()}/delete`, {});
      study = null; toast("Usunięto badanie."); location.hash = ""; 
    });
    main.querySelector("#setup").onsubmit = async e => {
      e.preventDefault();
      try {
        const saved = await api(study ? `${base()}/setup` : "/api/studies", draft);
        go("generuj", saved.id);
      } catch (err) { const box = main.querySelector("#setup-error"); box.textContent = err.message; box.hidden = false; }
    };
  }

  // ---------- krok 2 ----------
  const modelName = f => study.models.find(m => m.id === f.model).name;
  const themeName = f => study.themes.find(t => t.id === f.theme).name;
  const STATUS = { new: "do zrobienia", progress: "w trakcie", ready: "gotowa", refused: "odmowa" };
  const faces = new Map();
  function face(f) { // ładuje czcionkę do podglądu
    const key = `p-${f.id}-${f.replies}`;
    if (!faces.has(key)) {
      const ff = new FontFace(key, `url("${base()}/fonts/${f.id}.woff?v=${f.replies}")`);
      document.fonts.add(ff); faces.set(key, ff);
      ff.load().catch(() => { faces.delete(key); });
    }
    return key;
  }

  function renderGenerate() {
    const f = study.fonts.find(x => x.id === current) || open()[0] || study.fonts[0];
    current = f.id;
    const left = open().length;
    main.innerHTML = `<div class="generate"><aside><h2>Czcionki</h2>
        ${study.themes.map(t => `<section><h3 class="small soft">${esc(t.name)}</h3><ul class="queue">${study.fonts.filter(x => x.theme === t.id).map(x => `<li>
          <button data-font="${x.id}"${x.id === f.id ? ` aria-current="true"` : ""}><span>${esc(modelName(x))}${study.repeats > 1 ? `<small>wersja ${x.rep}</small>` : ""}</span>
          <em class="${x.status}">${x.status === "progress" ? `${x.have.length}/94` : STATUS[x.status]}</em></button></li>`).join("")}</ul></section>`).join("")}
      </aside><div class="work">
        ${left ? "" : `<div class="done-all"><div><h2>Wszystkie czcionki są zrobione</h2><p>Teraz można je ocenić.</p></div><button class="main" data-go="ocen">Przejdź do oceny</button></div>`}
        <div class="sheet stack"><div><h1>${esc(modelName(f))}</h1><p class="soft">${esc(themeName(f))}${study.repeats > 1 ? `, wersja ${f.rep}` : ""}</p></div>
        ${workHtml(f)}</div>
        <div class="sheet stack"><div class="row between"><h2>Znaki: ${f.have.length} z 94</h2>
          <label class="check"><input type="checkbox" id="preview"${preview ? " checked" : ""}> Pokaż wygląd</label></div>
          ${preview ? `<p class="note small">Jeśli też będziesz oceniać, lepiej nie patrz. Inaczej rozpoznasz, czyja to czcionka.</p>` : ""}
          ${caseHtml(f)}
          ${f.replies || f.status === "refused" ? `<div class="row"><button class="link" id="undo"${f.rated ? " disabled" : ""}>${f.status === "refused" ? "Cofnij odmowę" : "Cofnij ostatnią odpowiedź"}</button>
            ${f.rated ? `<span class="soft small">Ta czcionka jest już oceniona, więc nie można jej zmienić.</span>` : ""}</div>` : ""}</div>
      </div></div>`;

    on("[data-font]", "click", el => { current = el.dataset.font; message = null; render(); });
    on("[data-go]", "click", el => go(el.dataset.go));
    on("#preview", "change", el => { preview = el.checked; render(); });
    on("#next-font", "click", () => { current = open()[0].id; message = null; render(); scrollTo(0, 0); });
    on("#copy", "click", async el => {
      if (!await copy(f.next.prompt)) throw new Error("Przeglądarka zablokowała kopiowanie. Otwórz „Pokaż prompt” i skopiuj tekst ręcznie.");
      el.textContent = "Skopiowano"; setTimeout(() => { if (el.isConnected) el.textContent = "Kopiuj prompt"; }, 2000);
    });
    const act = (name, body = {}) => async () => { study = await api(`${base()}/fonts/${f.id}/${name}`, body); message = null; render(); };
    on("#undo", "click", act("undo"));
    on("#refuse", "click", async () => { if (confirm("Zapisać, że model odmówił zrobienia tej czcionki? Odmowa pojawi się w wynikach.")) await act("refuse")(); });
    on("#skip", "click", async () => {
      if (confirm(`Zostawić czcionkę bez tych znaków: ${[...f.next.missing].join(" ")}? Braki będą widoczne w wynikach.`)) await act("skip", { part: f.next.part })();
    });
    const submit = async text => {
      const box = main.querySelector("#reply");
      box.disabled = true;
      try {
        study = await api(`${base()}/fonts/${f.id}/reply`, { text });
        message = { text: study.note };
      } catch (e) { message = { text: e.message, bad: true }; }
      render();
      main.querySelector("#message")?.scrollIntoView({ block: "nearest" });
    };
    on("#reply", "paste", (el, e) => {
      const file = e.clipboardData.files[0], text = e.clipboardData.getData("text/plain");
      if (!text && !file) return;
      e.preventDefault();
      return text ? submit(text) : file.text().then(submit);
    });
    on("#reply", "input", el => { main.querySelector("#save").hidden = !el.value.trim(); });
    on("#reply", "drop", (el, e) => { const file = e.dataTransfer.files[0]; if (file) { e.preventDefault(); return file.text().then(submit); } });
    on("#save", "click", () => submit(main.querySelector("#reply").value));
    on("#paste", "click", async () => {
      let text;
      try { text = await navigator.clipboard.readText(); }
      catch (e) { main.querySelector("#reply").focus(); throw new Error("Przeglądarka nie dała dostępu do schowka. Kliknij pole i naciśnij Ctrl+V lub ⌘V."); }
      await submit(text);
    });
    on("#file", "change", el => el.files[0] && el.files[0].text().then(submit));
  }

  function workHtml(f) {
    const note = message ? `<p id="message" class="${message.bad ? "error" : "good"}" role="status">${esc(message.text)}</p>` : "";
    const nextFont = open().length ? `<button class="main" id="next-font">Następna czcionka</button>` : "";
    if (f.status === "refused") return `${note}<p>Zapisano, że model odmówił. Ta czcionka nie trafi do oceny, ale odmowa będzie widoczna w wynikach.</p><div>${nextFont}</div>`;
    if (!f.next) return `${note}<p>Czcionka jest gotowa${f.missing ? `, ale bez znaków: <b>${esc([...f.missing].join(" "))}</b>` : ""}.</p><div>${nextFont}</div>`;
    const { part, fix, missing, prompt } = f.next;
    const chat = CHATS.find(c => c[0].test(modelName(f)));
    const first = !f.replies;
    return `${note}
      <ol class="parts" aria-label="Wiadomości">${study.parts.map((p, i) => {
        const have = [...p.chars].filter(c => f.have.includes(c)).length;
        return `<li class="${i === part ? "now" : have === p.chars.length ? "full" : ""}">${p.name}<small>${have} z ${p.chars.length}</small></li>`;
      }).join("")}</ol>
      ${fix ? `<p class="note">Brakuje znaków: <b>${esc([...missing].join(" "))}</b>. Zwykle to znaczy, że czat uciął odpowiedź. Wyślij prompt uzupełniający w tej samej rozmowie.</p>` : ""}
      <section class="do"><h2>${fix ? "Skopiuj prompt uzupełniający" : "Skopiuj prompt"}</h2>
        <p>${first ? "Wklej go w <b>nowym czacie</b> i wyślij." : "Wklej go w <b>tym samym czacie</b> co poprzednio i wyślij."}</p>
        <div class="row"><button class="main" id="copy">Kopiuj prompt</button>${chat ? `<a class="button" href="${chat[2]}" target="_blank" rel="noopener noreferrer">Otwórz ${chat[1]}</a>` : ""}</div>
        <details><summary>Pokaż prompt</summary><pre>${esc(prompt)}</pre></details></section>
      <section class="do"><h2>Wklej odpowiedź modelu</h2>
        <p>Poczekaj, aż model skończy, i skopiuj całą odpowiedź.</p>
        <textarea id="reply" rows="3" aria-label="Odpowiedź modelu" placeholder="Kliknij tutaj i wklej (Ctrl+V lub ⌘V)" spellcheck="false"></textarea>
        <div class="row"><button id="paste">Wklej ze schowka</button><button class="main" id="save" hidden>Zapisz odpowiedź</button>
          <label class="file">Wczytaj z pliku<input type="file" id="file" accept=".txt,.json,.md,text/*"></label></div></section>
      <div class="row">${fix ? `<button class="link" id="skip">Model nie umie ich zrobić, idź dalej</button>` : ""}
        <button class="link" id="refuse">Model odmówił</button></div>`;
  }

  // Kaszta: każdy znak ma przegródkę, która wypełnia się po wklejeniu odpowiedzi.
  function caseHtml(f) {
    const family = preview && f.have ? face(f) : null;
    return `<div class="case${family ? " drawn" : ""}">${study.parts.map(p => `<section><h3 class="small">${p.name}</h3><div>${[...p.chars].map(c => {
      const has = f.have.includes(c), broken = f.broken.includes(c);
      return `<span class="cell${has ? " has" : broken ? " broken" : ""}" title="${has ? "jest" : broken ? "niepoprawny" : "brakuje"}"${has && family ? ` style="font-family:'${family}'"` : ""}>${esc(c)}</span>`;
    }).join("")}</div></section>`).join("")}</div>`;
  }

  // ---------- krok 3 ----------
  function renderRate() {
    const n = ready().length, left = open().length;
    if (!n) {
      main.innerHTML = `<div class="sheet stack empty"><h1>Nie ma jeszcze czego oceniać</h1><p>Zrób co najmniej jedną czcionkę, a najlepiej wszystkie.</p><div><button class="main" data-go="generuj">Przejdź do generowania</button></div></div>`;
      on("[data-go]", "click", el => go(el.dataset.go));
      return;
    }
    main.innerHTML = `<div class="intro"><h1>Oceń czcionki</h1><p class="soft">Nazwy modeli są ukryte, a kolejność za każdym razem inna.</p></div>
      ${left ? `<p class="note">Gotowe są ${n} z ${study.fonts.length} czcionek. Jeśli zaczniesz teraz, pozostałych nie będzie w tej ocenie. <button class="link" data-go="generuj">Dokończ generowanie</button></p>` : ""}
      <div class="two"><section class="sheet stack"><h2>Na tym komputerze</h2><p>Oceniać może kilka osób po kolei. Każda wpisuje swoje imię.</p><div><button class="main" id="begin">Zacznij ocenę</button></div></section>
      <section class="sheet stack"><h2>Inne osoby u siebie</h2><p>Wyślij im jeden plik. Otwierają go w przeglądarce, oceniają i odsyłają plik z ocenami. Nic nie instalują, a nazw modeli w pliku nie ma.</p>
        <div class="row"><a class="button" href="${base()}/ocena.html" download>Pobierz plik do wysłania</a><label class="file">Wczytaj odesłane oceny<input type="file" id="import" accept=".json,application/json" multiple></label></div></section></div>
      <section class="sheet stack"><h2>Kto już ocenił</h2>${study.raters.length ? `<table><thead><tr><th>Osoba</th><th>Czcionki</th><th>Kiedy</th><th></th></tr></thead><tbody>
        ${study.raters.map(r => `<tr><td>${esc(r.rater || "bez imienia")}</td><td>${r.fonts}</td><td>${esc(new Date(r.finishedAt).toLocaleString("pl-PL", { dateStyle: "medium", timeStyle: "short" }))}</td>
        <td><button class="link danger" data-del="${r.id}" data-name="${esc(r.rater)}">Usuń</button></td></tr>`).join("")}</tbody></table>
        <div><button class="main" data-go="wyniki">Zobacz wyniki</button></div>` : `<p class="soft">Jeszcze nikt. Wyniki pojawią się po pierwszej ocenie.</p>`}</section>`;
    on("[data-go]", "click", el => go(el.dataset.go));
    on("#begin", "click", async () => {
      const data = await api(`${base()}/rating`);
      reviewing = true; top.hidden = true; scrollTo(0, 0);
      await Review.start(main, data, {
        finish: async session => { study = await api(`${base()}/sessions`, session); reviewing = false; toast("Zapisano oceny."); render(); scrollTo(0, 0); },
        leave: () => { reviewing = false; render(); }
      });
    });
    on("#import", "change", async el => {
      let ok = 0; const bad = [];
      for (const file of el.files) {
        try {
          let body;
          try { body = JSON.parse(await file.text()); } catch (e) { throw new Error("To nie jest plik z ocenami."); }
          study = await api(`${base()}/sessions`, body); ok++;
        } catch (e) { bad.push(`${file.name}: ${e.message}`); }
      }
      render();
      toast(bad.length ? `Wczytano: ${ok}. Problemy: ${bad.join(" ")}` : `Wczytano pliki z ocenami: ${ok}.`, !!bad.length);
    });
    on("[data-del]", "click", async el => {
      if (!confirm(`Usunąć oceny: ${el.dataset.name || "bez imienia"}?`)) return;
      study = await api(`${base()}/sessions/${el.dataset.del}/delete`, {}); render();
    });
  }

  // ---------- krok 4 ----------
  const num = (v, d = 1) => Number.isFinite(v) ? v.toLocaleString("pl-PL", { minimumFractionDigits: d, maximumFractionDigits: d }) : "–";
  const percent = v => Number.isFinite(v) ? `${Math.round(v * 100)}%` : "–";

  async function renderResults() {
    const go1 = () => on("[data-go]", "click", el => go(el.dataset.go));
    if (!study.raters.length) {
      main.innerHTML = `<div class="sheet stack empty"><h1>Wyniki pojawią się po pierwszej ocenie</h1><p>Najpierw ktoś musi ocenić gotowe czcionki.</p><div><button class="main" data-go="ocen">Przejdź do oceny</button></div></div>`;
      return go1();
    }
    if (!revealed.has(study.id)) {
      main.innerHTML = `<div class="sheet stack empty"><h1>Odsłonić nazwy modeli?</h1><p>Liczba oceniających: ${study.raters.length}. Jeśli masz jeszcze oceniać, zrób to przed odsłonięciem, bo potem ocena nie będzie ślepa.</p>
        <div class="row"><button class="main" id="reveal">Odsłoń wyniki</button><button data-go="ocen">Wróć do oceny</button></div></div>`;
      on("#reveal", "click", () => { revealed.add(study.id); render(); });
      return go1();
    }
    const mine = renderNo;
    let sessions;
    try { sessions = await api(`${base()}/sessions`); } catch (e) { return toast(e.message, true); }
    if (mine !== renderNo) return;
    const r = Results.compute(study, sessions, levelled);
    const sizes = study.config.sizes;
    const best = key => r.overall.filter(m => Number.isFinite(m[key])).sort((a, b) => b[key] - a[key]);
    const verdict = key => {
      const [a, b] = best(key);
      if (!a) return "brak ocen";
      return b && Math.abs(a[key] - b[key]) < 0.05 ? `remis (${num(a[key])})` : `${esc(a.model.name)} (${num(a[key])} na ${study.config.scale})`;
    };
    const table = models => `<div class="scroll"><table><thead><tr><th>Model</th><th>Wygląd</th>${sizes.map(s => `<th class="sub">${s} px</th>`).join("")}<th>Czytelność</th><th>Zapamiętany tekst</th><th>Czas na znak</th><th>Gotowe</th><th>Braki</th><th>Odmowy</th><th>Wiadomości</th></tr></thead>
      <tbody>${models.map(m => `<tr><td>${esc(m.model.name)}</td><td><b>${num(m.beauty)}</b></td>${m.bySize.map(v => `<td class="sub">${num(v)}</td>`).join("")}<td><b>${num(m.reading)}</b></td><td>${percent(m.accuracy)}</td>
        <td>${Number.isFinite(m.speed) ? `${num(m.speed, 0)} ms` : "–"}</td><td>${m.ready} z ${m.fonts.length}</td><td>${m.missing}</td><td>${m.refused}</td><td>${m.replies}</td></tr>`).join("")}</tbody></table></div>`;
    const people = sessions.length;
    main.innerHTML = `<div class="intro verdict"><p>Najładniejsze czcionki: <strong>${verdict("beauty")}</strong></p><p>Najczytelniejsze: <strong>${verdict("reading")}</strong></p>
        <p class="soft">${`Liczba oceniających: ${people}.${people < 5 ? " Traktuj to jako wstępny wynik." : ""}`}</p></div>
      <section class="sheet stack"><div class="row between"><h2>Wszystkie tematy razem</h2><div class="row"><label class="check"><input type="checkbox" id="level"${levelled ? " checked" : ""}> Wyrównaj surowość oceniających</label><button id="csv">Pobierz CSV</button></div></div>
        ${table(r.overall)}
        <p class="soft small">Wygląd i czytelność w skali 1–${study.config.scale}. Zapamiętany tekst: jaka część zdania została poprawnie przepisana. Czas na znak: mniej znaczy szybciej. Braki: znaki, których model nie zrobił. Wiadomości: ile odpowiedzi modelu było potrzebnych.</p></section>
      ${r.themes.map(t => `<section class="sheet stack"><h2>${esc(t.theme.name)}</h2>${r.themes.length > 1 ? table(t.models) : ""}
        ${t.fonts.map(x => `<article class="specimen"><div class="row between"><h3>${esc(x.model.name)}${study.repeats > 1 ? `, wersja ${x.font.rep}` : ""}</h3><span class="soft">${x.font.status === "ready" ? `wygląd ${num(x.beauty)}, czytelność ${num(x.reading)}` : STATUS[x.font.status]}</span></div>
          ${x.font.status === "ready" ? `<p class="big" style="font-family:'${face(x.font)}',monospace">${esc(t.theme.sample)}</p>${x.font.concept ? `<details><summary>Pomysł modelu</summary><p class="concept">${esc(x.font.concept)}</p></details>` : ""}` : ""}</article>`).join("")}</section>`).join("")}`;
    on("#level", "change", el => { levelled = el.checked; render(); });
    on("#csv", "click", () => Review.download(`wyniki-${study.id}.csv`, Results.csv(study, sessions), "text/csv"));
  }

  addEventListener("hashchange", route);
  route();
})();

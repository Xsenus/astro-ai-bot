/* Только местные словари. Сервер не получает текст страницы или данные анкеты. */
(() => {
  "use strict";
  const mount = document.querySelector("[data-astro-language]");
  if (!mount) return;
  const names = {ru:"Русский", en:"English", de:"Deutsch", zh:"简体中文", ja:"日本語", fr:"Français", es:"Español"};
  const normalize = v => {
    const code = String(v || "").toLowerCase().split(/[-_]/)[0];
    return Object.hasOwn(names, code) ? code : null;
  };
  const area = mount.dataset.astroLanguage;
  const storageKey = area === "admin" ? "astro.admin.language" : "astro.language";
  const params = new URLSearchParams(location.search);
  const telegram = area === "miniapp" ? window.Telegram?.WebApp?.initDataUnsafe?.user : null;
  let saved;
  try { saved = normalize(localStorage.getItem(storageKey)); } catch { /* private browsing */ }
  const initial = normalize(params.get("lang")) || saved || normalize(telegram?.language_code)
    || normalize(navigator.language) || "ru";
  function persistLanguage(code) {
    if (area === "admin") return;
    try {
      document.cookie = "astro_lang=" + code + "; Path=/; Max-Age=31536000; SameSite=Lax" +
        (location.protocol === "https:" ? "; Secure" : "");
    } catch { /* WebView without cookies */ }
  }
  persistLanguage(initial);
  const select = document.createElement("select");
  select.setAttribute("aria-label", "Язык / Language");
  select.setAttribute("translate", "no");
  for (const [code, name] of Object.entries(names)) {
    const option = new Option(name, code);
    option.lang = code;
    select.append(option);
  }
  mount.append(select);
  document.addEventListener("click", event => {
    const anchor = event.target.closest?.("a[href]");
    if (!anchor || area === "admin") return;
    const url = new URL(anchor.href, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/report-assets/samples/")) return;
    if (select.value === "ru") url.searchParams.delete("lang");
    else url.searchParams.set("lang", select.value);
    anchor.href = url.href;
  }, true);
  const note = document.querySelector("[data-language-note]");
  const originals = new WeakMap();
  const omitted = "script,style,noscript,code,pre,textarea,[contenteditable],[translate=no],[data-astro-language],option:not([value]),[data-personal]";
  const sourceNote = "Отчёты и образцы PDF доступны на выбранном языке. Оригинал условий покупки — на русском.";
  const observer = new MutationObserver(records => {
    for (const record of records) {
      if (record.type === "childList") record.addedNodes.forEach(apply);
      else apply(record.target);
    }
  });
  let words = {}, current = "ru", generation = 0;
  function lookup(s) {
    return Object.hasOwn(words, s) ? words[s] : null;
  }
  function hasLabel(s) {
    return /[а-яё]/i.test(s) || (area === "admin" && /^(Dashboard|Bot filter|Username|Password)$/.test(s.trim()));
  }
  function translate(s) {
    if (current === "ru" || !hasLabel(s)) return s;
    const original = s.trim();
    if (lookup(original)) return s.replace(original, () => lookup(original));
    return s.split(/(\n+| · |(?<=[.!?]) +)/).map(chunk => {
      const t = chunk.trim();
      if (lookup(t)) return chunk.replace(t, () => lookup(t));
      const parts = t.match(/^([^\p{L}\d/]*)([А-Яа-яЁё].*?)([:…]?|\s+\(?\d+\)?)$/u);
      if (parts && lookup(parts[2])) return chunk.replace(parts[2], () => lookup(parts[2]));
      return chunk;
    }).join("");
  }
  function update(node, field, value, assign) {
    if (!value) return;
    const memo = originals.get(node) || {};
    const previous = memo[field];
    const original = previous && previous.output === value ? previous.input : value;
    if (!hasLabel(original)) return;
    const output = field === "placeholder" && lookup("placeholder:" + original)
      ? lookup("placeholder:" + original) : translate(original);
    memo[field] = {input:original, output};
    originals.set(node, memo);
    if (output !== value) assign(output);
  }
  function apply(node) {
    if (!node) return;
    if (node.nodeType === Node.TEXT_NODE) {
      if (!node.parentElement?.closest(omitted)) update(node, "text", node.data, s => { node.data = s; });
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE || node.closest(omitted.replace("textarea,", ""))) return;
    for (const field of ["title", "aria-label", "placeholder", "alt"]) {
      if (node.hasAttribute(field)) update(node, field, node.getAttribute(field), s => node.setAttribute(field, s));
    }
    if (!node.matches("textarea,input")) node.childNodes.forEach(apply);
  }
  async function choose(code, remember) {
    const revision = ++generation;
    select.value = code;
    let catalog = {};
    if (code !== "ru") {
      try {
        const response = await fetch("/miniapp/assets/locale-" + code + ".json?v=1", {credentials:"omit"});
        if (!response.ok) throw Error();
        catalog = await response.json();
        if (!catalog[sourceNote]) throw Error();
      } catch {
        if (generation === revision) {
          select.value = current;
          mount.setAttribute("title", "Не удалось загрузить язык / Language unavailable");
          mount.dataset.error = "!";
        }
        persistLanguage(current);
        return;
      }
    }
    if (generation !== revision) return;
    observer.disconnect();
    delete mount.dataset.error;
    mount.removeAttribute("title");
    words = catalog;
    current = code;
    persistLanguage(code);
    document.documentElement.lang = code === "zh" ? "zh-Hans" : code;
    if (note) {
      note.hidden = code === "ru";
      note.textContent = words[sourceNote] || "";
    }
    apply(document.body);
    apply(document.querySelector("title"));
    if (code !== "ru") {
      observer.observe(document.body, {subtree:true, childList:true, characterData:true, attributes:true,
        attributeFilter:["title","placeholder","aria-label","alt"]});
    }
    if (remember) {
      try { localStorage.setItem(storageKey, code); } catch { /* session only */ }
      if (params.has("lang") && normalize(params.get("lang")) !== code) {
        const url = new URL(location.href);
        url.searchParams.set("lang", code);
        history.replaceState(history.state, "", url);
      }
    }
  }
  select.addEventListener("change", () => choose(select.value, true));
  choose(initial, Boolean(normalize(params.get("lang"))));
})();

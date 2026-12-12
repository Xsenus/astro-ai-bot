
function showPersonalMonth() {
  byId("personal-month").hidden = !signed;
  const select = byId("month-profile");
  const previous = select.value;
  const available = profiles.filter(profile => profile.personal_month);
  select.replaceChildren(...available.map(profile => {
    const label = profileLabel(profile, false);
    const duplicate = available.some(other => other.id !== profile.id && profileLabel(other, false) === label);
    return new Option(duplicate ? profileLabel(profile) : label, profile.id);
  }));
  if (available.some(profile => String(profile.id) === previous)) select.value = previous;
  byId("month-profile-label").hidden = available.length === 0;
  byId("month-setup").hidden = available.length > 0;
  updatePersonalMonth();
}

function updatePersonalMonth() {
  const selected = byId("month-profile").value;
  const profile = profiles.find(profile => String(profile.id) === selected);
  const cycle = profile?.personal_month;
  updateBirthTimeCheck(profile);
  byId("month-content").hidden = !cycle;
  byId("month-digest").hidden = !cycle;
  byId("personal-week").hidden = !cycle;
  updateNumberPlan(profile, cycle);
  setJournalProfile(selected, cycle);
  loadPersonalYear();
  loadDayPractices();
  updatePersonalWeek();
  if (!cycle) return;
  byId("month-period").textContent = cycle.label;
  byId("month-number").textContent = cycle.number;
  byId("month-theme").textContent = cycle.theme;
  byId("month-action").textContent = cycle.action;
  byId("month-question").textContent = cycle.question;
  if (!byId("sky").hidden) loadMonthOverview(byId("month-overview"), selected, cycle.period);
}

let birthTimeCheckEnabled = false;

function mountBirthTimeCheck(container, prefix = "") {
  const content = byId("birth-time-check-template").content.cloneNode(true);
  const controls = new Map();
  for (const node of content.querySelectorAll("[id]")) {
    controls.set(node.id.replace("birth-check-", ""), node);
    node.id = prefix + node.id;
  }
  for (const label of content.querySelectorAll("label[for]")) label.htmlFor = prefix + label.htmlFor;
  container.append(content);

  const control = name => controls.get(name);
  const form = control("form");
  const clock = control("time");
  const button = form.querySelector("button");
  const result = control("result");
  const statusLine = control("status");
  const choices = control("offsets");
  let profile = null;
  let profileKey = "";
  let activeRequest = null;

  function clear() {
    activeRequest?.abort();
    activeRequest = null;
    result.hidden = true;
    statusLine.hidden = true;
    choices.hidden = true;
    choices.replaceChildren();
    button.disabled = false;
  }

  function useProfile(value) {
    const key = value ? JSON.stringify([value.id, value.birth_date, value.birth_time, value.birth_city,
      value.birth_utc_offset_seconds]) : "";
    profile = value;
    if (profileKey === key) return;
    profileKey = key;
    clear();
    clock.value = value?.birth_time || "";
  }

  async function compare(offset = null) {
    if (!profile || !clock.value) return;
    clear();
    const pending = new AbortController();
    activeRequest = pending;
    const query = new URLSearchParams({minutes: control("minutes").value});
    if (clock.value !== profile.birth_time) query.set("around", clock.value);
    if (offset !== null) query.set("utc_offset_seconds", String(offset));
    button.disabled = true;
    statusLine.textContent = "Считаем три момента…";
    statusLine.hidden = false;
    try {
      const response = await request(`/birth-time-comparison/${profile.id}?${query}`, {signal: pending.signal, cache: "no-store"});
      const data = await response.json();
      if (activeRequest !== pending) return;
      renderBirthTimeCheck(control, data);
      statusLine.hidden = true;
      if (offset !== null) control("summary").focus();
    } catch (error) {
      if (activeRequest !== pending) return;
      statusLine.textContent = error.message;
      for (const option of error.timeOptions || []) {
        addBirthChoice(choices, option.label, () => compare(option.seconds));
      }
      choices.hidden = !choices.childElementCount;
    } finally {
      if (activeRequest === pending) {
        activeRequest = null;
        button.disabled = false;
      }
    }
  }
  form.addEventListener("submit", event => {
    event.preventDefault();
    compare();
  });
  form.addEventListener("change", clear);
  return useProfile;
}

function updateBirthTimeCheck(profile) {
  const panel = byId("birth-time-comparison");
  panel.hidden = !profile || !birthTimeCheckEnabled;
  setSkyBirthTimeProfile(profile);
  if (!panel.hidden && !byId("sky").hidden && birthTimeCheckPending) {
    birthTimeCheckPending = false;
    panel.open = true;
    panel.querySelector("summary").focus({preventScroll: true});
    panel.scrollIntoView({block: "start"});
  }
}

function renderBirthTimeCheck(control, {samples, changes, source, timezone}) {
  const longitudeLabel = value => skyDegrees.format(Math.floor(value * 100) / 100);
  control("samples").replaceChildren(...samples.map(sample => {
    const card = document.createElement("article");
    card.className = "number-plan-preview";
    const heading = document.createElement("h4");
    const offset = sample.offset_minutes;
    heading.textContent = offset ? `${Math.abs(offset)} мин ${offset < 0 ? "раньше" : "позже"}` : "Выбранное время";
    const local = sample.local_time;
    const ascendant = sample.ascendant;
    card.append(heading, readingParagraph(`${weekDate(local, reviewDateFormat)}, ${local.slice(11, 16)} · ${sample.utc_offset}`, "muted"),
      readingParagraph(ascendant ? `Асцендент · ${ascendant.sign} · ${longitudeLabel(ascendant.longitude)}°` : "Асцендент недоступен"),
      readingParagraph(`Луна · ${sample.moon.sign} · ${longitudeLabel(sample.moon.longitude)}°`));
    return card;
  }));
  const ascendants = samples.map(sample => sample.ascendant?.sign);
  const messages = [];
  if (ascendants.every(Boolean)) {
    messages.push(new Set(ascendants).size > 1 ? "Знак асцендента меняется." : "Знак асцендента совпадает.");
  } else {
    messages.push("Дома показаны для снимков с рассчитанным асцендентом.");
  }
  messages.push(changes.length ? "Ниже указаны различия в знаках и домах." : "В доступных знаках и домах различий нет.");
  control("summary").textContent = messages.join(" ");
  const list = control("changes");
  list.hidden = !changes.length;
  list.replaceChildren(...changes.map(point => {
    const item = document.createElement("li");
    const values = [point.name];
    if (new Set(point.signs).size > 1) values.push(point.signs.join(" → "));
    if (new Set(point.houses).size > 1) values.push(`дома ${point.houses.map(house => house ?? "—").join(" → ")}`);
    item.textContent = values.join(" · ");
    return item;
  }));
  control("source").textContent =
    `Сравнены три отдельных момента · ${timezone} · ${source}. Долготы даны по шкале 0–360°.`;
  control("result").hidden = false;
}

const setSkyBirthTimeProfile = mountBirthTimeCheck(byId("birth-time-comparison"));
const setCheckoutBirthTimeProfile = mountBirthTimeCheck(byId("checkout-birth-time-content"), "checkout-");

let personalYearRequest;
let yearComparisonRequest;
let selectedPersonalYear = null;
const yearReflectionDrafts = new Map();
const yearReflectionWrites = new Set();

function updateYearReflectionControls(state, message = "") {
  const draft = yearReflectionDrafts.get(state.key);
  const conflict = Boolean(draft && draft.revision !== (state.saved?.revision ?? null));
  byId("personal-year-summary").disabled = state.saving;
  byId("personal-year-next-step").disabled = state.saving;
  byId("personal-year-reflection-save").disabled = state.saving || !draft || conflict;
  byId("personal-year-carry-step").disabled = state.saving || Boolean(byId("personal-year-next-step").value.trim());
  byId("personal-year-reflection-overwrite").disabled = state.saving;
  byId("personal-year-reflection-reload").disabled = state.saving;
  const comparison = byId("personal-year-reflection-conflict");
  comparison.hidden = !conflict;
  if (conflict) {
    const saved = state.saved;
    byId("personal-year-reflection-saved").textContent = saved
      ? `Что сработало\n${saved.summary || "Пусто"}\n\nЧто беру дальше\n${saved.next_step || "Пусто"}`
      : "Итог был удалён в другом окне.";
  }
  const status = byId("personal-year-reflection-status");
  status.textContent = message || (conflict ? "Итог изменился. Твой черновик остался в полях." : "");
  status.hidden = !status.textContent;
}

function showYearReflection(profileId, cycle, year) {
  const details = byId("personal-year-reflection");
  const todayYear = Number(cycle.current_period.slice(0, 4));
  const previousKey = selectedPersonalYear?.key;
  selectedPersonalYear = null;
  details.hidden = year.year > todayYear;
  const comparisonPanel = byId("personal-year-comparison");
  yearComparisonRequest?.abort();
  byId("personal-year-comparison-entries").replaceChildren();
  for (const id of ["personal-year-comparison-form", "personal-year-comparison-status",
    "personal-year-comparison-question", "personal-year-comparison-reflect"]) {
    byId(id).hidden = true;
  }
  comparisonPanel.open = false;
  comparisonPanel.hidden = details.hidden || (year.journal?.count || 0) < 2;
  if (details.hidden) return;
  const key = `${profileId}:${year.year}`;
  const saved = year.reflection;
  const state = {key, profileId, year: year.year, saved, prior: year.previous_reflection, saving: yearReflectionWrites.has(key),
    period: year.year === todayYear ? cycle.current_period : `${year.year}-12`};
  selectedPersonalYear = state;
  const draft = yearReflectionDrafts.get(key);
  byId("personal-year-summary").value = draft?.summary ?? saved?.summary ?? "";
  byId("personal-year-next-step").value = draft?.next_step ?? saved?.next_step ?? "";
  const original = byId("personal-year-reflection-formula");
  original.hidden = !saved || saved.practice.formula === year.formula;
  original.textContent = saved ? `Исходная формула · ${saved.practice.formula} · ${saved.practice.theme}` : "";
  const prior = byId("personal-year-prior-step");
  prior.hidden = !state.prior;
  if (previousKey !== key) prior.open = false;
  if (state.prior) {
    byId("personal-year-prior-title").textContent = `Шаг из ${state.prior.year} года`;
    byId("personal-year-prior-text").textContent = state.prior.next_step;
  }
  byId("personal-year-reflection-export").hidden = !cycle.has_reflections;
  updateYearReflectionControls(state);
}

async function loadPersonalYearComparison(pair = selectedPersonalYear?.comparisonPair) {
  yearComparisonRequest?.abort();
  const panel = byId("personal-year-comparison");
  const state = selectedPersonalYear;
  if (!state || !panel.open || panel.hidden) return;
  const pending = new AbortController();
  yearComparisonRequest = pending;
  const status = byId("personal-year-comparison-status");
  const cards = byId("personal-year-comparison-entries");
  const question = byId("personal-year-comparison-question");
  const reflect = byId("personal-year-comparison-reflect");
  cards.replaceChildren();
  question.hidden = reflect.hidden = true;
  status.textContent = "Загружаем записи…";
  status.hidden = false;
  try {
    const query = new URLSearchParams({view: "year-compare", period: state.period});
    if (pair) {
      query.set("compare_first", pair[0]);
      query.set("compare_second", pair[1]);
    }
    const {comparison} = await (await request(`/numerology/${state.profileId}?${query}`, {
      signal: pending.signal, cache: "no-store",
    })).json();
    if (pending.signal.aborted || selectedPersonalYear !== state) return;
    if (!comparison) {
      status.textContent = "Для сравнения нужны записи за два месяца одного года.";
      return;
    }
    const form = byId("personal-year-comparison-form");
    form.hidden = comparison.months.length < 3;
    if (!form.hidden) {
      for (const [index, id] of ["personal-year-compare-first", "personal-year-compare-second"].entries()) {
        const select = byId(id);
        select.replaceChildren(...comparison.months.map(month => new Option(month.label, month.period)));
        select.value = comparison.entries[index].period;
      }
    }
    state.comparisonPair = pair ? comparison.entries.map(entry => entry.period) : null;
    const titles = pair ? ["Более ранняя запись", "Более поздняя запись"] : ["Первая запись", "Последняя запись"];
    cards.replaceChildren(...comparison.entries.map((entry, index) => {
      const article = document.createElement("article");
      article.className = "practice-result";
      const heading = document.createElement("h4");
      heading.textContent = `${titles[index]} · ${entry.label}`;
      article.append(heading);
      if (entry.theme) article.append(readingParagraph(`Тема · ${entry.theme}`, "muted"));
      article.append(readingParagraph(entry.excerpt, "practice-result-saved"));
      article.append(makePersonalYearAction(`Открыть · ${entry.label}`, () => openJournalPrompt({
        profileId: state.profileId, period: entry.period, title: entry.label, question: comparison.question,
      })));
      return article;
    }));
    question.textContent = comparison.question;
    question.hidden = reflect.hidden = false;
    status.hidden = true;
  } catch (error) {
    if (!pending.signal.aborted && selectedPersonalYear === state) {
      if (pair && error.status === 422) state.comparisonPair = null;
      status.textContent = error.message;
    }
  }
}

function rememberYearReflectionDraft() {
  const state = selectedPersonalYear;
  if (!state || state.saving) return;
  const old = yearReflectionDrafts.get(state.key);
  const summary = byId("personal-year-summary").value;
  const next_step = byId("personal-year-next-step").value;
  if (summary === (state.saved?.summary || "") && next_step === (state.saved?.next_step || "")) {
    yearReflectionDrafts.delete(state.key);
  } else {
    yearReflectionDrafts.set(state.key, {summary, next_step, revision: old ? old.revision : state.saved?.revision ?? null});
  }
  updateYearReflectionControls(state);
}

async function saveYearReflection(overwrite = false) {
  const state = selectedPersonalYear;
  const draft = state && yearReflectionDrafts.get(state.key);
  if (!state || !draft || yearReflectionWrites.has(state.key)) return;
  const currentRevision = state.saved?.revision ?? null;
  if (!overwrite && draft.revision !== currentRevision) return;
  state.saving = true;
  yearReflectionWrites.add(state.key);
  updateYearReflectionControls(state, "Сохраняем…");
  try {
    await request(`/journal/${state.profileId}/${state.year}-01`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({...draft, kind: "year", revision: currentRevision}),
    });
    if (yearReflectionDrafts.get(state.key) === draft) yearReflectionDrafts.delete(state.key);
    yearReflectionWrites.delete(state.key);
    const current = selectedPersonalYear;
    if (current?.profileId === state.profileId) {
      await loadPersonalYear(current.period);
      if (selectedPersonalYear?.key === state.key) updateYearReflectionControls(selectedPersonalYear, "Итог года сохранён.");
    }
  } catch (error) {
    if (selectedPersonalYear?.key !== state.key) return;
    if (error.status === 409) await loadPersonalYear(state.period);
    else updateYearReflectionControls(selectedPersonalYear, error.message);
  } finally {
    yearReflectionWrites.delete(state.key);
    if (selectedPersonalYear?.key === state.key) {
      selectedPersonalYear.saving = false;
      updateYearReflectionControls(selectedPersonalYear, byId("personal-year-reflection-status").textContent);
    }
  }
}

async function downloadPersonalYearJournal() {
  const state = selectedPersonalYear;
  const button = byId("personal-year-reflection-export");
  if (!state || button.disabled) return;
  button.disabled = true;
  try {
    const response = await request(`/journal/${state.profileId}/export.txt?include_practice=1`, {cache: "no-store"});
    const file = await response.blob();
    if (selectedPersonalYear?.profileId === state.profileId) saveBrowserFile(file, "astro-ai-month-journal.txt");
  } catch (error) {
    if (selectedPersonalYear === state) updateYearReflectionControls(state, error.message);
  } finally {
    button.disabled = false;
  }
}

function showPersonalYear(profileId, cycle, year) {
  byId("personal-year-title").textContent = `${year.year} · число ${year.number} · ${year.theme}`;
  byId("personal-year-formula").textContent = `Расчёт года · ${year.formula}`;
  byId("personal-year-action").textContent = year.action;
  byId("personal-year-evidence").textContent = year.evidence;
  byId("personal-year-question").textContent = year.question;
  const progress = byId("personal-year-progress");
  progress.textContent = year.journal ? `Месяцев с записями · ${year.journal.count} из 12` : "";
  progress.hidden = !progress.textContent;
  const actions = byId("personal-year-actions");
  actions.replaceChildren();
  const currentYear = Number(cycle.current_period.slice(0, 4));
  const current = year.year === currentYear;
  const next = byId("personal-year-next");
  const upcoming = year.year === cycle.reference_year && cycle.next_cycle;
  next.textContent = upcoming ? `Следующий цикл · ${upcoming.year} · ${upcoming.theme}. ${upcoming.action}` : "";
  next.hidden = !upcoming;
  if (current) {
    const start = makePersonalYearAction("Записать шаг за этот месяц", () => {
      openJournalPrompt({
        profileId, period: cycle.current_period, title: `Личный год · ${year.theme}`,
        action: `${year.action} ${year.evidence}`, question: year.question,
      });
    });
    actions.append(start);
  }
  const notes = byId("personal-year-journal");
  const entries = year.journal?.periods || [];
  const openEntry = entry =>
    makePersonalYearAction(`Запись · ${entry.label}`, () => openJournalPrompt({
      profileId, period: entry.period, title: entry.label,
      question: "Что из этой записи пригодится в следующем месяце?",
    }));
  notes.replaceChildren(...entries.map(openEntry));
  notes.hidden = !entries.length;
  if (year.year === cycle.reference_year && cycle.previous_journal) actions.append(openEntry(cycle.previous_journal));
  const {older, newer} = year.journal_navigation || {};
  const navigation = byId("personal-year-archive");
  navigation.replaceChildren();
  if (older) navigation.append(makePersonalYearAction(`‹ Записи ${older.slice(0, 4)}`, () => loadPersonalYear(older)));
  if (newer) navigation.append(makePersonalYearAction(`Записи ${newer.slice(0, 4)} ›`, () => loadPersonalYear(newer)));
  if (!cycle.years.some(item => item.year === currentYear) && Number(newer?.slice(0, 4)) !== currentYear) {
    navigation.append(makePersonalYearAction("К текущему году", () => loadPersonalYear()));
  }
  navigation.hidden = !navigation.childElementCount;
  for (const button of byId("personal-year-options").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(Number(button.dataset.year) === year.year));
  }
  showYearReflection(profileId, cycle, year);
}

function makePersonalYearAction(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "action secondary";
  button.textContent = label;
  button.addEventListener("click", action);
  return button;
}

async function loadPersonalYear(period = null) {
  personalYearRequest?.abort();
  yearComparisonRequest?.abort();
  selectedPersonalYear = null;
  const profileId = byId("month-profile").value;
  const content = byId("personal-year-content");
  const status = byId("personal-year-status");
  const options = byId("personal-year-options");
  content.hidden = status.hidden = true;
  if (!profileId || !byId("personal-year").open) return;
  const pending = new AbortController();
  personalYearRequest = pending;
  status.textContent = "Загружаем личный год…";
  status.hidden = false;
  try {
    const query = new URLSearchParams({view: "year"});
    if (period) query.set("period", period);
    const cycle = await (await request(`/numerology/${profileId}?${query}`, {signal: pending.signal})).json();
    if (pending.signal.aborted) return;
    byId("personal-year-range").textContent = `Девятилетний цикл · ${cycle.start_year}–${cycle.end_year}`;
    options.replaceChildren(...cycle.years.map(year => {
      const control = makePersonalYearAction(year.year, () => showPersonalYear(profileId, cycle, year));
      const badge = document.createElement("span");
      badge.textContent = `Число ${year.number}`;
      control.append(badge);
      control.dataset.year = year.year;
      if (year.year === Number(cycle.current_period.slice(0, 4))) control.setAttribute("aria-current", "date");
      return control;
    }));
    const year = cycle.years.find(item => item.year === cycle.reference_year);
    showPersonalYear(profileId, cycle, year);
    status.hidden = true;
    content.hidden = false;
  } catch (error) {
    if (!pending.signal.aborted) status.textContent = error.message;
  }
}

function selectedDayPractice() {
  return dayJournal?.days.get(byId("day-practice-period").value);
}

function dayNoteKey(state, day) { return `${state.profileId}:${day.day}`; }

function setDayNotice(message, reload = false) {
  const hint = byId("day-note-status");
  hint.textContent = message;
  hint.hidden = !message;
  byId("day-note-reload").hidden = !reload;
}

function showDayChoices(state, selected) {
  const select = byId("day-practice-period");
  const days = state.recent.includes(selected) ? state.recent : [...state.recent, selected];
  select.replaceChildren(...days.map((key, index) => {
    const day = state.days.get(key);
    const name = weekDate(key, reviewDateFormat);
    return new Option(`${index === 0 ? "Сегодня · " : ""}${name}${day?.entry ? " · записано" : ""}`, key);
  }));
  select.value = selected;
}

function renderDayPractice() {
  const day = selectedDayPractice();
  if (!day) return;
  byId("day-practice-title").textContent = `${day.number} · ${day.theme}`;
  byId("day-practice-action").textContent = day.action;
  byId("day-practice-question").textContent = day.question;
  byId("day-practice-year").textContent = day.year_formula;
  byId("day-practice-month").textContent = day.month_formula;
  byId("day-practice-number").textContent = day.formula;
  const text = byId("day-note-text");
  text.value = dayDrafts.get(dayNoteKey(dayJournal, day))?.text ?? day.entry?.text ?? "";
  byId("day-note-save").disabled = byId("day-note-delete").disabled = text.disabled = dayJournal.busy;
  byId("day-note-delete").hidden = !day.entry;
  setDayNotice("");
}

async function loadDayPractices() {
  dayJournal?.controller.abort();
  dayJournal?.archiveRequest?.abort();
  dayJournal?.weekRequest?.abort();
  dayJournal = null;
  const profileId = byId("month-profile").value;
  const content = byId("day-practice-content");
  const hint = byId("day-practice-status");
  content.hidden = hint.hidden = true;
  if (!profileId || !byId("day-practice").open) return;
  const state = {profileId, controller: new AbortController(), days: new Map(), recent: [], busy: false,
    archive: new Map(), before: null, archiveRequest: null, archiveLoaded: false,
    week: null, weekOn: null, weekRequest: null};
  dayJournal = state;
  const picker = byId("day-week-on");
  picker.value = "";
  picker.removeAttribute("min");
  picker.removeAttribute("max");
  byId("day-week-entries").replaceChildren();
  byId("day-week-content").hidden = byId("day-week-status").hidden = true;
  byId("day-week-previous").disabled = byId("day-week-next").disabled = true;
  drawDayWeekJumps();
  hint.textContent = "Подбираем практику…";
  hint.hidden = false;
  try {
    const response = await request(`/numerology/${profileId}?view=days`, {signal: state.controller.signal, cache: "no-store"});
    const plan = await response.json();
    if (dayJournal !== state) return;
    state.days = new Map(plan.days.map(item => [item.day, item]));
    state.recent = [...state.days.keys()];
    const target = dayPracticeTarget?.profileId === profileId ? dayPracticeTarget.day : null;
    let targetError = "";
    if (target && target < state.recent.at(-1)) {
      try {
        const response = await request(`/daily-notes/${profileId}/${target}`, {signal: state.controller.signal, cache: "no-store"});
        const result = await response.json();
        if (result.day) state.days.set(target, result.day);
      } catch (error) {
        targetError = error.message;
      }
      if (dayJournal !== state) return;
    }
    if (target) dayPracticeTarget = null;
    const available = target && state.days.has(target);
    showDayChoices(state, available ? target : state.recent[0]);
    byId("day-practice-timezone").textContent = `Даты по часовому поясу ${plan.timezone}.`;
    renderDayPractice();
    if (target && !available) setDayNotice(targetError || "Дата вне семи последних дней. Сохранённой записи за этот день пока нет.");
    drawDayArchive(state);
    content.hidden = false;
    hint.hidden = true;
    if (byId("day-note-archive").open) loadDayArchive(state);
    if (byId("day-note-week").open) loadDayWeek(state);
  } catch (error) {
    if (dayJournal === state) hint.textContent = error.message;
  }
}

function openSavedDay(state, day) {
  if (dayJournal !== state) return;
  state.days.set(day.day, day);
  showDayChoices(state, day.day);
  renderDayPractice();
  byId("day-note-text").focus({preventScroll: true});
  byId("day-note-form").scrollIntoView({block: "nearest"});
}

function drawDayArchive(state) {
  const list = byId("day-note-entries");
  list.replaceChildren(...Array.from(state.archive.values(), day => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = `${weekDate(day.day, reviewDateFormat)} · ${day.theme}`;
    button.addEventListener("click", () => openSavedDay(state, day));
    item.append(button);
    return item;
  }));
  byId("day-note-older").hidden = !state.before;
  byId("day-note-export").hidden = !state.archive.size;
}

async function loadDayArchive(state, older = false) {
  if (!state?.recent.length || state.archiveRequest || (older && !state.before)) return;
  const pending = new AbortController();
  state.archiveRequest = pending;
  const hint = byId("day-note-archive-status");
  hint.hidden = false;
  hint.textContent = "Загружаем записи…";
  byId("day-note-older").disabled = true;
  try {
    const basePath = `/daily-notes/${state.profileId}`;
    const response = await request(older ? `${basePath}?before=${state.before}` : basePath, {signal: pending.signal, cache: "no-store"});
    const page = await response.json();
    if (dayJournal !== state || state.archiveRequest !== pending) return;
    if (!older) state.archive.clear();
    for (const day of page.days) state.archive.set(day.day, day);
    state.before = page.next_before;
    state.archiveLoaded = true;
    drawDayArchive(state);
    hint.hidden = state.archive.size > 0;
    hint.textContent = "Сохранённых дней пока нет.";
  } catch (error) {
    if (dayJournal === state && !pending.signal.aborted) hint.textContent = error.message;
  } finally {
    if (dayJournal === state && state.archiveRequest === pending) {
      state.archiveRequest = null;
      byId("day-note-older").disabled = false;
    }
  }
}

function drawDayWeekJumps(week) {
  byId("day-week-earlier-notes").hidden = !week?.previous_with_notes;
  byId("day-week-later-notes").hidden = !week?.next_with_notes;
}

function drawDayWeek(state, week) {
  const picker = byId("day-week-on");
  picker.min = week.earliest;
  picker.max = week.today;
  picker.value = week.on;
  const start = weekDate(week.start, reviewDateFormat);
  const end = weekDate(week.end, reviewDateFormat);
  byId("day-week-period").textContent = `${start} — ${end}`;
  const count = byId("day-week-count");
  count.hidden = !week.days.length;
  count.textContent = `Дней с записями · ${week.days.length} из ${week.available_days}`;
  byId("day-week-entries").replaceChildren(...week.days.map(day => {
    const item = document.createElement("li");
    const heading = document.createElement("strong");
    const question = document.createElement("p");
    const note = document.createElement("p");
    heading.textContent = `${weekDate(day.day, reviewDateFormat)} · ${day.theme}`;
    question.className = "muted";
    question.textContent = day.question;
    note.textContent = day.entry.text;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = "Открыть запись дня";
    button.setAttribute("aria-label", `Открыть запись за ${weekDate(day.day, reviewDateFormat)}`);
    button.addEventListener("click", () => openSavedDay(state, day));
    item.append(heading, question, note, button);
    return item;
  }));
  byId("day-week-content").hidden = false;
  byId("day-week-prompt").hidden = !week.review_month;
  byId("day-week-question").textContent = week.question;
  byId("day-week-previous").disabled = !week.previous;
  byId("day-week-next").disabled = !week.next;
  drawDayWeekJumps(week);
}

async function loadDayWeek(state, on = state?.weekOn) {
  if (!state?.recent.length || !byId("day-note-week").open) return;
  state.weekRequest?.abort();
  const pending = new AbortController();
  state.weekOn = on;
  state.weekRequest = pending;
  const hint = byId("day-week-status");
  hint.hidden = false;
  hint.textContent = "Загружаем неделю…";
  byId("day-week-content").hidden = true;
  byId("day-week-previous").disabled = byId("day-week-next").disabled = true;
  drawDayWeekJumps();
  try {
    const query = on ? `?${new URLSearchParams({on})}` : "";
    const response = await request(`/daily-notes/${state.profileId}/week${query}`, {
      signal: pending.signal, cache: "no-store",
    });
    const week = await response.json();
    if (dayJournal !== state || state.weekRequest !== pending) return;
    state.week = week;
    drawDayWeek(state, week);
    hint.textContent = "За эту неделю пока нет записей.";
    hint.hidden = week.days.length > 0;
  } catch (error) {
    if (dayJournal === state && state.weekRequest === pending && !pending.signal.aborted) {
      hint.textContent = error.message;
    }
  } finally {
    if (state.weekRequest === pending) state.weekRequest = null;
  }
}

function updateDayEntry(state, day, saved) {
  if (saved) state.days.set(day.day, saved);
  else if (state.recent.includes(day.day)) state.days.set(day.day, {...day, entry: null});
  else state.days.delete(day.day);
  const selected = byId("day-practice-period").value;
  showDayChoices(state, state.days.has(selected) ? selected : state.recent[0]);
  state.archiveRequest?.abort();
  state.archiveRequest = null;
  state.archiveLoaded = false;
  if (byId("day-note-archive").open) loadDayArchive(state);
  if (byId("day-note-week").open) loadDayWeek(state);
  if (state.profileId === journal?.profileId && day.day.slice(0, 7) === journal.selected) {
    refreshJournalDailyNotes(true);
  }
}

async function saveDayNote(remove = false) {
  const state = dayJournal;
  const day = selectedDayPractice();
  if (!day || state.busy) return;
  const key = dayNoteKey(state, day);
  const draft = dayDrafts.get(key);
  const text = remove ? "" : byId("day-note-text").value;
  if (!remove && !text.trim()) {
    setDayNotice("Добавь наблюдение перед сохранением.");
    return;
  }
  const revision = remove ? day.entry?.revision : draft ? draft.revision : day.entry?.revision;
  state.busy = true;
  renderDayPractice();
  setDayNotice("Сохраняем…");
  let message = "";
  let conflict = false;
  try {
    const response = await request(`/daily-notes/${state.profileId}/${day.day}`, {
      method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({text, revision: revision ?? null}),
    });
    const result = await response.json();
    if (dayDrafts.get(key) === draft) dayDrafts.delete(key);
    if (dayJournal !== state) return;
    updateDayEntry(state, day, result.day);
    message = remove ? "Запись удалена." : "День сохранён.";
  } catch (error) {
    message = error.message;
    conflict = error.status === 409;
  } finally {
    state.busy = false;
    if (dayJournal === state) {
      renderDayPractice();
      if (selectedDayPractice()?.day === day.day || (remove && !state.days.has(day.day))) setDayNotice(message, conflict);
    }
  }
}

async function reloadDayNote() {
  const state = dayJournal;
  const day = selectedDayPractice();
  if (!day || state.busy) return;
  const key = dayNoteKey(state, day);
  if (dayDrafts.has(key) && !window.confirm("Подставить сохранённый текст вместо черновика?")) return;
  state.busy = true;
  renderDayPractice();
  setDayNotice("Проверяем запись…");
  let message = "";
  try {
    const response = await request(`/daily-notes/${state.profileId}/${day.day}`, {cache: "no-store"});
    const result = await response.json();
    if (dayJournal !== state || selectedDayPractice()?.day !== day.day) return;
    dayDrafts.delete(key);
    updateDayEntry(state, day, result.day);
  } catch (error) {
    message = error.message;
  } finally {
    state.busy = false;
    if (dayJournal === state) {
      renderDayPractice();
      if (message && selectedDayPractice()?.day === day.day) setDayNotice(message, true);
    }
  }
}

function renderNumberPlanMonth() {
  const period = byId("number-plan-period").value;
  const month = numberPlanMonths.find(item => item.period === period);
  if (!month) return;
  byId("number-plan-theme").textContent = month.theme;
  byId("number-plan-year").textContent = month.year_formula;
  byId("number-plan-month").textContent = month.formula;
  byId("number-plan-action").textContent = month.action;
  byId("number-plan-question").textContent = month.question;
  const canWrite = Boolean(journal && month.period <= journal.current);
  byId("number-plan-write-result").hidden = !canWrite;
  byId("number-plan-future").hidden = canWrite;
  loadMonthOverview(byId("number-plan-overview"), byId("month-profile").value, month.period);
}

async function loadNumberPlan(period = null) {
  const profileId = byId("month-profile").value;
  if (!profileId || !numberPlanKey) return;
  if (!period && (numberPlanMonths.length || numberPlanRequest)) return;
  if (period && numberPlanMonths.some(month => month.period === period)) {
    byId("number-plan-period").value = period;
    renderNumberPlanMonth();
    return;
  }
  numberPlanRequest?.abort();
  const pending = new AbortController();
  numberPlanRequest = pending;
  const hint = byId("number-plan-status");
  hint.textContent = "Загружаем план…";
  hint.hidden = false;
  try {
    const query = period ? `?${new URLSearchParams({period})}` : "";
    const response = await request(`/numerology/${profileId}${query}`, {signal: pending.signal, cache: "no-store"});
    const plan = await response.json();
    if (numberPlanRequest !== pending) return;
    numberPlanMonths = plan.months;
    const picker = byId("number-plan-period");
    picker.replaceChildren(...plan.months.map(month =>
      new Option(`${month.label} · ${month.number}`, month.period)
    ));
    if (period && plan.months.some(month => month.period === period)) picker.value = period;
    renderNumberPlanMonth();
    byId("number-plan-content").hidden = false;
    hint.hidden = true;
  } catch (error) {
    if (numberPlanRequest === pending) hint.textContent = error.message;
  } finally {
    if (numberPlanRequest === pending) numberPlanRequest = null;
  }
}

function updateNumberPlan(profile, cycle) {
  const key = cycle ? `${profile.id}:${profile.birth_date}:${cycle.period}` : "";
  if (key === numberPlanKey) return;
  numberPlanKey = key;
  numberPlanRequest?.abort();
  numberPlanRequest = null;
  numberPlanMonths = [];
  byId("number-plan-content").hidden = true;
  byId("number-plan-status").hidden = true;
  if (key && byId("number-plan").open) loadNumberPlan();
}

const weekDateFormat = new Intl.DateTimeFormat("ru", {day: "numeric", month: "long", timeZone: "UTC"});
const reviewDateFormat = new Intl.DateTimeFormat("ru", {dateStyle: "long", timeZone: "UTC"});
const shortCalendarDate = new Intl.DateTimeFormat("ru", {day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC"});

function weekDate(value, format = weekDateFormat) {
  return format.format(new Date(value.slice(0, 10) + "T12:00:00Z"));
}

const monthOverviewRequests = new WeakMap();

async function loadMonthOverview(section, profileId, period) {
  if (!profileId || !period) return;
  const key = `${profileId}:${period}:${Math.floor(Date.now() / 3600000)}`;
  if (section.dataset.overviewKey === key) return;
  section.dataset.overviewKey = key;
  monthOverviewRequests.get(section)?.abort();
  const pending = new AbortController();
  monthOverviewRequests.set(section, pending);
  if (!section.firstElementChild) section.append(byId("month-overview-template").content.cloneNode(true));
  const hint = section.querySelector("[data-overview-status]");
  const content = section.querySelector("[data-overview-content]");
  hint.textContent = "Загружаем обзор месяца…";
  hint.hidden = false;
  content.hidden = true;
  try {
    const query = new URLSearchParams({view: "overview", period});
    const response = await request(`/numerology/${profileId}?${query}`, {signal: pending.signal, cache: "no-store"});
    const overview = await response.json();
    if (pending.signal.aborted || byId("month-profile").value !== profileId) return;
    renderMonthOverview(section, overview, profileId);
    renderPersonalMonthReminder(section, overview.reminder, profileId, period);
    const button = section.querySelector("[data-overview-calendar]");
    button.onclick = () => downloadNumberPlanCalendar(button, hint, period, () => section.dataset.overviewKey === key);
    content.hidden = false;
    hint.hidden = true;
  } catch (error) {
    if (pending.signal.aborted || byId("month-profile").value !== profileId) return;
    hint.textContent = error.message;
    delete section.dataset.overviewKey;
  } finally {
    if (monthOverviewRequests.get(section) === pending) monthOverviewRequests.delete(section);
  }
}

function renderMonthOverview(section, overview, profileId) {
  const {transits, month, review_on: reviewOn, previous_entry: previous, same_number_entry: matching} = overview;
  const matchTitle = `Запись с числом ${month.number}`;
  for (const [kind, note, title] of [
    ["previous", previous, previous?.same_number ? "Предыдущая запись · то же число" : "Предыдущая запись"],
    ["matching", matching, matchTitle],
  ]) {
    const reference = section.querySelector(`[data-personal-month-${kind}]`);
    reference.open = false;
    reference.hidden = !note;
    reference.querySelector("summary").textContent = note ? `${title} · ${note.label}` : "";
    reference.querySelector("[data-personal-previous-text]").textContent = note?.text || "";
    reference.querySelector("[data-personal-previous-question]").textContent = note?.question || "";
    const compare = reference.querySelector("[data-personal-month-compare]");
    const canCompare = note?.same_number && journal?.profileId === profileId && month.period <= journal.current;
    compare.hidden = !canCompare;
    compare.onclick = canCompare ? () => openJournalPrompt({
      profileId, period: month.period, title: `Сравнение · ${month.label}`,
      action: note.practice?.action === month.action ? null : month.action,
      question: note.question, reference: note,
    }) : null;
  }
  const messages = {
    date_only: "Для дат личных транзитов укажи точное время рождения.",
    unavailable: "Уточни город и местное время рождения, чтобы рассчитать транзиты.",
    disabled: "Персональный расчёт транзитов пока выключен.",
  };
  const events = transits.events || [];
  const list = section.querySelector("[data-overview-events]");
  list.replaceChildren(...events.map(event => {
    const row = document.createElement("li");
    const date = document.createElement("time");
    date.dateTime = event.local_time;
    date.textContent = `${weekDate(event.local_time)}, ${event.local_time.slice(11, 16)}`;
    const aspect = document.createElement("span");
    aspect.textContent = `${event.transit} · ${event.aspect} (${event.degrees}°) · точка карты «${event.natal}»`;
    row.append(date, aspect);
    const practice = document.createElement("details");
    const heading = document.createElement("summary");
    heading.textContent = "Что попробовать";
    practice.append(heading, readingParagraph(event.question));
    if (event.practice) {
      practice.append(readingParagraph(event.practice.action), readingParagraph(journalEvidence(event.practice.evidence), "muted"));
    }
    const note = transitJournalButton(event, profileId, aspect.textContent);
    if (note) practice.append(note);
    row.append(practice, skyEventLink(event.sky_query));
    return row;
  }));
  list.hidden = !events.length;
  const source = section.querySelector("[data-overview-source]");
  const range = transits.start_date === transits.end_date ? weekDate(reviewOn)
    : transits.start_date && `${weekDate(transits.start_date)} — ${weekDate(reviewOn)}`;
  source.textContent = messages[transits.status] || (
    `${events.length ? range : `Точных аспектов за период ${range} не найдено`} · ${transits.timezone} · ${transits.source}`
  );
  const review = section.querySelector("[data-overview-date]");
  review.dateTime = reviewOn;
  review.textContent = weekDate(reviewOn, reviewDateFormat);
}

function monthReminderPanels(profileId, period) {
  return [byId("month-overview"), byId("number-plan-overview")].filter(panel =>
    panel.dataset.overviewKey?.startsWith(`${profileId}:${period}:`)
  );
}

function renderPersonalMonthReminder(section, reminder, profileId, period) {
  const button = section.querySelector("[data-month-reminder]");
  const status = section.querySelector("[data-month-reminder-status]");
  button.hidden = !reminder.enabled && !reminder.available;
  button.textContent = reminder.enabled ? "Отключить напоминание" : "Напомнить в Telegram";
  button.onclick = () => changePersonalMonthReminder(section, profileId, period, !reminder.enabled);
  let message = "";
  if (reminder.sent) message = "Напоминание отправлено в Telegram.";
  else if (reminder.enabled && reminder.recorded) message = "Итог записан. Напоминание за этот месяц пропустим.";
  else if (reminder.enabled) message = `В день сверки с ${String(reminder.from_hour).padStart(2, "0")}:00 по времени анкеты (${reminder.timezone}).`;
  status.textContent = message;
  status.hidden = !message;
}

async function changePersonalMonthReminder(section, profileId, period, enabled) {
  const button = section.querySelector("[data-month-reminder]");
  const key = section.dataset.overviewKey;
  button.disabled = true;
  try {
    const reminder = await (await request(`/numerology/${profileId}/reminders?${new URLSearchParams({period})}`, {
      method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({enabled}),
    })).json();
    if (byId("month-profile").value !== profileId) return;
    for (const panel of monthReminderPanels(profileId, period)) {
      renderPersonalMonthReminder(panel, reminder, profileId, period);
    }
  } catch (error) {
    if (section.dataset.overviewKey === key && byId("month-profile").value === profileId) {
      const status = section.querySelector("[data-month-reminder-status]");
      status.textContent = error.message;
      status.hidden = false;
    }
  } finally {
    button.disabled = false;
  }
}

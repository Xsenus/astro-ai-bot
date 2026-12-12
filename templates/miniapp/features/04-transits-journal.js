
function skyEventLink(query, label = "Небо в этот момент") {
  const link = document.createElement("a");
  link.className = "sky-event-link";
  link.href = `${base}?${query}`;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = label;
  if (signed && telegram?.openLink && location.protocol === "https:") {
    link.addEventListener("click", event => {
      event.preventDefault();
      telegram.openLink(link.href);
    });
  }
  return link;
}

function appendTransitDetails(container, details, showDate = false) {
  if (!details) return;
  const date = showDate ? `${weekDate(details.local_time)}, ` : "";
  container.append(readingParagraph(`${date}${details.clock} (${details.offset}) · ${details.label}`, "muted"));
  if (details.longitude_note) container.append(readingParagraph(details.longitude_note, "muted"));
  if (details.comparison_query) container.append(skyEventLink(details.comparison_query, "Сверить угол"));
  else if (details.sky_query) container.append(skyEventLink(details.sky_query));
}

function transitJournalButton(event, profileId, aspect) {
  const day = event.local_time.slice(0, 10);
  const period = day.slice(0, 7);
  if (journal?.profileId !== profileId || period > journal.current) return null;
  const note = document.createElement("button");
  note.type = "button";
  note.className = "action secondary";
  note.dataset.transitJournal = day;
  note.textContent = "Запись в дневнике";
  note.setAttribute("aria-label", `Запись в дневнике за ${weekDate(day, shortCalendarDate)}`);
  note.disabled = journal.busy;
  note.addEventListener("click", () => openJournalPrompt({
    profileId, period, title: `${weekDate(day, reviewDateFormat)} · ${aspect}`, question: event.question,
    action: event.practice?.action, evidence: event.practice?.evidence,
  }));
  return note;
}

function transitEventItems(events, profileId) {
  return events.map(event => {
    const item = document.createElement("li");
    if (event.key) {
      item.dataset.transitEvent = event.key;
      item.tabIndex = -1;
    }
    const date = document.createElement("time");
    const nearest = event.deviation != null;
    date.dateTime = nearest ? event.local_time.slice(0, 10) : event.local_time;
    date.textContent = nearest ? weekDate(event.local_time) : `${weekDate(event.local_time)}, ${event.local_time.slice(11, 16)}`;
    const aspect = document.createElement("strong");
    aspect.textContent = `${event.transit} · ${event.aspect} (${event.degrees}°) · натальная точка: ${event.natal}`;
    const question = document.createElement("p");
    question.textContent = event.question;
    item.append(date, aspect);
    if (nearest) {
      const approach = document.createElement("p");
      approach.className = "muted";
      const angle = event.deviation ? `${new Intl.NumberFormat("ru").format(event.deviation)}°` : "менее 0,01°";
      approach.textContent = `Отклонение от точного угла · ${angle}`;
      item.append(approach);
    }
    item.append(question);
    const practice = event.practice;
    if (practice) {
      const exercise = document.createElement("div");
      exercise.className = "transit-practice";
      exercise.append(readingParagraph(practice.action), readingParagraph(journalEvidence(practice.evidence), "muted"));
      item.append(exercise);
    }
    if (event.sky_query) item.append(skyEventLink(event.sky_query, nearest ? "Небо при сближении" : undefined));
    const note = transitJournalButton(event, profileId, aspect.textContent);
    if (note) item.append(note);
    return item;
  });
}

function transitOverviewPeriods(periods, profileId) {
  const first = periods.findIndex(period => period.events.length || period.closest);
  return periods.map((period, index) => {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    const count = document.createElement("span");
    const label = `${weekDate(period.start_date)} — ${weekDate(period.end_date)}`;
    const events = period.closest ? [period.closest] : period.events;
    count.textContent = period.closest ? "Ближайший подход" : events.length ? `Дат: ${events.length}` : "Нет дат";
    summary.append(label, count);
    details.append(summary);
    details.open = index === first;
    if (events.length) {
      const list = document.createElement("ul");
      list.className = "week-events";
      list.append(...transitEventItems(events, profileId));
      details.append(list);
    } else {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "В этом периоде нет выбранных точных аспектов.";
      details.append(empty);
    }
    return details;
  });
}

let weekReviewRange = null;

function openObservationJournal(sky, profileId) {
  const period = sky.local_time.slice(0, 7);
  if (!sky.practice || !sky.aspect || !journal || journal.profileId !== profileId || journal.busy) return;
  if (period > journal.current) {
    status("Обнови Mini App, чтобы открыть дневник за новый месяц.");
    return;
  }
  const {transit, natal, aspect, degrees} = sky.aspect;
  const when = `${weekDate(sky.local_time, reviewDateFormat)}, ${sky.local_time.slice(11, 16)} (UTC${sky.local_time.slice(16)})`;
  openJournalPrompt({
    profileId, period, title: `${when} · ${transit}, ${aspect} ${degrees}° к натальной точке «${natal}»`,
    question: "Что получилось, когда ты попробовал этот шаг?",
    ...sky.practice, skyQuery: sky.sky_query,
  });
}

async function loadLinkedObservation(profileId, utcMinute) {
  try {
    const query = new URLSearchParams({at: utcMinute});
    const response = await request(`/transits/${profileId}/observation?${query}`);
    const observation = await response.json();
    if (byId("sky").hidden || byId("month-profile").value !== profileId) return;
    if (observation.practice) openObservationJournal(observation, profileId);
    else status("На эту минуту нет близкого аспекта для наблюдения.");
  } catch (error) {
    if (!byId("sky").hidden && byId("month-profile").value === profileId) status(error.message);
  }
}

function drawCurrentSkyAspect(sky, timezone, profileId) {
  const card = byId("week-current-sky");
  const details = byId("week-current-sky-details");
  card.hidden = !sky;
  details.replaceChildren();
  if (!sky) return;

  const checked = document.createElement("time");
  checked.className = "muted";
  checked.dateTime = sky.local_time;
  checked.textContent = `${weekDate(sky.local_time)}, ${sky.local_time.slice(11, 16)} · ${timezone}`;
  details.append(checked);
  const aspect = sky.aspect;
  if (aspect) {
    const degrees = new Intl.NumberFormat("ru", {maximumFractionDigits: 2});
    const gap = aspect.deviation ? `${degrees.format(aspect.deviation)}°` : "менее 0,01°";
    details.append(
      readingParagraph(`${aspect.transit} · ${aspect.aspect} ${aspect.degrees}° к натальной точке «${aspect.natal}».`),
      readingParagraph(`Угол ${degrees.format(aspect.separation)}°. Отклонение от точного угла · ${gap}.`, "muted"),
    );
  } else {
    details.append(readingParagraph(`Сейчас нет аспектов с отклонением до ${sky.threshold_degrees}°.`));
  }
  if (sky.practice && journal?.profileId === profileId) {
    const note = document.createElement("button");
    note.type = "button";
    note.className = "action secondary";
    note.dataset.transitJournal = sky.local_time.slice(0, 10);
    note.textContent = "К наблюдению в дневнике";
    note.disabled = journal.busy;
    note.addEventListener("click", () => openObservationJournal(sky, profileId));
    details.append(readingParagraph(sky.practice.action), note);
  }
  if (sky.sky_query) details.append(skyEventLink(sky.sky_query, "Небо на минуту расчёта"));
}

function drawPersonalWeek(snapshot, profileId, requested) {
  const {events, periods, stable_signs: signs, timezone, source, calendar_ics: calendar} = snapshot;
  const hasCalendar = Boolean(events || periods);
  const hasDates = Boolean(events?.length || periods?.some(period => period.events.length || period.closest));
  byId("week-period").textContent = `${weekDate(snapshot.start_date, reviewDateFormat)} — ${weekDate(snapshot.end_date, reviewDateFormat)}`;
  weekReviewRange = {profileId: Number(profileId), start: snapshot.start_date, end: snapshot.end_date, hasCalendar, requested};
  drawCalendarReviews(upcomingPracticeReviews());
  byId("week-zone").textContent = `Часовой пояс места рождения · ${timezone}`;
  byId("week-source").textContent = hasCalendar
    ? `Расчёт · ${source}. Вопросы рядом с датами — для самонаблюдения.`
    : `Расчёт · ${source}. Показаны знаки, которые сохранялись весь день рождения.`;
  drawCurrentSkyAspect(snapshot.current_sky, timezone, profileId);
  byId("week-signs").hidden = !signs?.length;
  byId("week-signs").replaceChildren(...(signs || []).map(position => {
    const item = document.createElement("li");
    item.textContent = `${position.name} · ${position.sign}`;
    return item;
  }));
  byId("week-events").replaceChildren(...transitEventItems(events || [], profileId));
  byId("week-events").hidden = !events?.length;
  byId("week-overview").replaceChildren(...transitOverviewPeriods(periods || [], profileId));
  byId("week-overview").hidden = !periods?.length;
  byId("week-edit").hidden = hasCalendar;
  const download = byId("week-calendar");
  download.hidden = !calendar;
  byId("week-calendar-help").hidden = !calendar;
  download.onclick = calendar ? () => {
    saveBrowserFile(new Blob([calendar], {type: "text/calendar;charset=utf-8"}),
      `astro-ai-transits-${snapshot.start_date}.ics`);
  } : null;
  byId("week-content").hidden = false;
  return hasCalendar
    ? (hasDates ? "" : "В выбранном периоде нет точных аспектов из календаря.")
    : "Для расчёта времени аспектов нужны часы и минуты рождения.";
}

async function updatePersonalWeek() {
  weekRequest?.abort();
  weekRequest = null;
  const panel = byId("personal-week");
  const profileId = byId("month-profile").value;
  const exactTime = Boolean(profiles.find(profile => String(profile.id) === profileId)?.birth_time);
  byId("week-range-label").hidden = !exactTime;
  const refresh = byId("week-refresh");
  refresh.disabled = false;
  if (!signed || !profileId || byId("sky").hidden || panel.hidden || !panel.open) return;
  const dateInput = byId("week-start");
  const statusLine = byId("week-status");
  byId("week-reset").hidden = !dateInput.value && dateInput.validity.valid;
  if (exactTime && !dateInput.validity.valid) {
    weekReviewRange = null;
    byId("week-content").hidden = true;
    statusLine.hidden = false;
    statusLine.textContent = dateInput.validity.badInput
      ? "Выбери существующую дату."
      : "Выбери дату с 1900 по 2100 год.";
    return;
  }
  const pending = new AbortController();
  weekRequest = pending;
  const query = new URLSearchParams({period: exactTime ? byId("week-range").value : "current"});
  if (exactTime && dateInput.value) query.set("on", dateInput.value);
  const requested = `${profileId}?${query}`;
  if (weekReviewRange?.requested !== requested) {
    weekReviewRange = null;
    byId("week-content").hidden = true;
    byId("week-reviews-more").open = false;
  }
  refresh.disabled = true;
  statusLine.hidden = false;
  statusLine.textContent = "Считаем транзиты…";
  try {
    const response = await request(`/transits/${profileId}?${query}`, {signal: pending.signal});
    const snapshot = await response.json();
    if (weekRequest !== pending) return;
    statusLine.textContent = drawPersonalWeek(snapshot, profileId, requested);
    const target = transitFocus;
    transitFocus = null;
    if (target?.profileId === profileId && target.from === query.get("on") && target.range === query.get("period")) {
      const card = panel.querySelector(`[data-transit-event="${target.key}"]`);
      if (card) {
        card.closest("details").open = true;
        card.focus({preventScroll: true});
        card.scrollIntoView({block: "start"});
      } else {
        statusLine.textContent = "Событие из ссылки недоступно. Проверь расчёт на выбранную дату.";
      }
    }
    statusLine.hidden = !statusLine.textContent;
  } catch (error) {
    if (weekRequest === pending) statusLine.textContent = error.message;
  } finally {
    if (weekRequest === pending) {
      weekRequest = null;
      refresh.disabled = false;
    }
  }
}

function setJournalProfile(profileId, cycle) {
  if (journal?.profileId === profileId && journal.current === cycle?.period) return;
  journal = cycle ? {
    profileId, current: cycle.period, selected: cycle.period, entries: new Map(),
    dailyPeriods: [], before: null, ready: false, busy: false, canReload: false, prompt: null, exporting: false,
  } : null;
  journalStatus("");
  drawJournal();
  if (journal && byId("month-journal").open) loadJournal();
}

function journalStatus(message, canReload = false) {
  const target = byId("journal-status");
  target.textContent = message;
  target.hidden = !message;
  if (journal) journal.canReload = canReload;
}

function journalKey(state) {
  return `${state.profileId}:${state.selected}`;
}

function journalEvidence(value) {
  return `Что записать · ${value}`;
}

function insertJournalDay(entry) {
  const editor = byId("journal-text");
  if (editor.disabled) return;
  if (editor.value.includes(entry)) {
    journalStatus("Это наблюдение уже есть в записи.");
    return;
  }
  const text = editor.value ? `${editor.value}\n\n${entry}` : entry;
  if (text.length > editor.maxLength) {
    journalStatus("В записи не хватает места. Сократи черновик и попробуй снова.");
    return;
  }
  editor.value = text;
  editor.dispatchEvent(new Event("input"));
  journalStatus("Наблюдение в черновике. Нажми «Сохранить», чтобы записать итог месяца.");
  editor.focus();
  editor.setSelectionRange(text.length, text.length);
}

async function refreshJournalDailyNotes(force = false) {
  const panel = byId("journal-daily-notes");
  const state = journal;
  panel.hidden = !state?.ready;
  const key = state?.ready && panel.open && byId("month-journal").open ? journalKey(state) : null;
  if (!force && (journalDailyNotes?.key || null) === key) return;
  journalDailyNotes?.controller.abort();
  journalDailyNotes = null;
  const list = byId("journal-daily-entries");
  const status = byId("journal-daily-status");
  const question = byId("journal-daily-question");
  list.replaceChildren();
  question.hidden = status.hidden = true;
  if (!key) return;
  const pending = {key, controller: new AbortController()};
  journalDailyNotes = pending;
  status.textContent = "Загружаем дневные записи…";
  status.hidden = false;
  try {
    const query = new URLSearchParams({period: state.selected});
    const response = await request(`/daily-notes/${state.profileId}/month?${query}`, {
      signal: pending.controller.signal, cache: "no-store",
    });
    const review = await response.json();
    if (journalDailyNotes !== pending) return;
    question.textContent = review.question;
    question.hidden = !review.days.length;
    status.textContent = "За этот месяц пока нет дневных записей.";
    status.hidden = Boolean(review.days.length);
    list.replaceChildren(...review.days.map(note => {
      const label = weekDate(note.day, reviewDateFormat);
      const item = document.createElement("li");
      const card = document.createElement("details");
      const heading = document.createElement("summary");
      heading.textContent = label;
      const original = document.createElement("p");
      original.className = "muted";
      original.textContent = note.question;
      const observation = document.createElement("p");
      observation.className = "day-observation";
      observation.textContent = note.entry.text;
      const insert = document.createElement("button");
      insert.type = "button";
      insert.className = "action secondary";
      insert.textContent = "Вставить в черновик";
      insert.addEventListener("click", () => insertJournalDay(note.month_excerpt));
      card.append(heading, original, observation, insert);
      item.append(card);
      return item;
    }));
  } catch (error) {
    if (journalDailyNotes === pending) status.textContent = error.message;
  }
}

function drawJournal() {
  const picker = byId("journal-period");
  const editor = byId("journal-text");
  const usable = Boolean(journal?.ready && !journal.busy);
  const prompt = journal?.prompt;
  const showPrompt = Boolean(prompt && prompt.period === journal.selected);
  const original = journal?.entries.get(journal.selected)?.practice;
  byId("journal-original-practice").hidden = !original;
  if (original) {
    byId("journal-original-theme").textContent = `Число ${original.number} · ${original.theme}`;
    byId("journal-original-formula").textContent = `Год · ${original.year_formula}. Месяц · ${original.formula}.`;
    byId("journal-original-action").textContent = original.action;
    byId("journal-original-question").textContent = original.question;
  }
  byId("journal-transit").hidden = !showPrompt;
  byId("journal-add-question").disabled = !usable;
  const comparison = byId("journal-comparison-source");
  const source = showPrompt ? prompt.reference : null;
  comparison.hidden = !source;
  const sourceKey = source ? `${journal.profileId}:${journal.selected}:${source.period}` : "";
  if (comparison.dataset.source !== sourceKey) comparison.open = Boolean(source);
  comparison.dataset.source = sourceKey;
  byId("journal-comparison-label").textContent = source ? `Запись за ${source.label.toLocaleLowerCase("ru")}` : "";
  byId("journal-comparison-original").textContent = source?.practice ?
    `Исходное задание. ${source.practice.action} ${source.practice.question}` : "";
  byId("journal-comparison-original").hidden = !source?.practice;
  byId("journal-comparison-text").textContent = source?.text || "";
  const promptSky = byId("journal-prompt-sky");
  promptSky.hidden = !showPrompt || !prompt.skyQuery;
  promptSky.replaceChildren(...(promptSky.hidden ? [] : [skyEventLink(prompt.skyQuery, "Небо на минуту наблюдения")]));
  if (showPrompt) {
    byId("journal-transit-title").textContent = prompt.title;
    byId("journal-prompt-action").textContent = prompt.action && prompt.reference ?
      `Задание этого месяца. ${prompt.action}` : prompt.action || "";
    byId("journal-prompt-action").hidden = !prompt.action;
    byId("journal-transit-question").textContent = prompt.question;
    byId("journal-prompt-evidence").textContent = prompt.evidence ? journalEvidence(prompt.evidence) : "";
    byId("journal-prompt-evidence").hidden = !prompt.evidence;
    byId("journal-add-question").textContent = prompt.action ? "Вставить шаблон заметки" : "Вставить вопрос в заметку";
  }
  for (const button of document.querySelectorAll("[data-transit-journal]")) {
    button.disabled = Boolean(journal?.busy);
  }
  picker.disabled = editor.disabled = !usable;
  byId("journal-save").disabled = !usable;
  byId("journal-older").hidden = !journal?.before;
  byId("journal-older").disabled = !usable;
  byId("journal-reload").hidden = !journal?.canReload;
  byId("journal-reload").disabled = !journal || journal.busy;
  byId("journal-delete").hidden = !journal?.entries.has(journal.selected);
  byId("journal-delete").disabled = !usable;
  byId("journal-export").hidden = !journal?.entries.size;
  byId("journal-export").disabled = !usable || journal.exporting;
  byId("month-write-result").disabled = !journal || journal.busy;
  byId("number-plan-write-result").disabled = !journal || journal.busy;
  if (!journal) {
    picker.replaceChildren();
    editor.value = "";
    journalStatus("");
    refreshJournalDailyNotes();
    return;
  }
  const periods = [...new Set([journal.current, prompt?.period, ...journal.entries.keys(), ...journal.dailyPeriods])]
    .filter(Boolean).sort().reverse();
  if (!periods.includes(journal.selected)) journal.selected = journal.current;
  picker.replaceChildren(...periods.map(period => {
    const date = new Date(`${period}-01T00:00:00Z`);
    const label = new Intl.DateTimeFormat("ru", {month: "long", year: "numeric", timeZone: "UTC"}).format(date);
    return new Option(label, period);
  }));
  picker.value = journal.selected;
  editor.value = journalDrafts.get(journalKey(journal))?.text ?? journal.entries.get(journal.selected)?.text ?? "";
  refreshJournalDailyNotes();
}

async function loadJournal(before = null, discardKey = null) {
  const state = journal;
  if (!state || state.busy) return;
  state.busy = true;
  journalStatus("Загружаем записи…");
  drawJournal();
  try {
    const query = new URLSearchParams();
    if (before) query.set("before", before);
    else if (state.selected !== state.current) query.set("period", state.selected);
    const data = await (await request(`/journal/${state.profileId}?${query}`)).json();
    if (journal !== state) return;
    if (!before) {
      state.entries.clear();
      state.dailyPeriods = data.daily_periods || [];
    }
    for (const entry of data.entries) state.entries.set(entry.period, entry);
    const selected = data.selected_entry;
    if (selected) state.entries.set(selected.period, selected);
    state.before = data.next_before;
    state.ready = true;
    if (discardKey) journalDrafts.delete(discardKey);
    journalStatus("");
  } catch (error) {
    if (journal === state) journalStatus(error.message, true);
  } finally {
    state.busy = false;
    if (journal === state) drawJournal();
  }
}

async function saveJournal(remove = false) {
  const state = journal;
  if (!state?.ready || state.busy) return;
  const key = journalKey(state);
  const existing = state.entries.get(state.selected);
  const draft = journalDrafts.get(key);
  const text = remove ? "" : byId("journal-text").value.trim();
  if (!remove && !text) {
    journalStatus("Напиши заметку. Чтобы удалить запись, используй кнопку «Удалить».");
    return;
  }
  if (remove && !window.confirm("Удалить заметку за выбранный месяц?")) return;
  state.busy = true;
  journalStatus(remove ? "Удаляем запись…" : "Сохраняем запись…");
  drawJournal();
  try {
    const revision = remove ? existing?.revision : draft ? draft.revision : existing?.revision;
    const data = await (await request(`/journal/${state.profileId}/${state.selected}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text, revision: revision ?? null}),
    })).json();
    if (journalDrafts.get(key) === draft) journalDrafts.delete(key);
    if (journal !== state) return;
    if (data.entry) state.entries.set(state.selected, data.entry);
    else state.entries.delete(state.selected);
    journalStatus(remove ? "Запись удалена." : "Запись сохранена.");
    loadPersonalYear();
    for (const panel of [byId("month-overview"), byId("number-plan-overview")]) {
      const [profileId, period] = (panel.dataset.overviewKey || "").split(":");
      if (profileId !== state.profileId || period < state.selected) continue;
      delete panel.dataset.overviewKey;
      loadMonthOverview(panel, profileId, period);
    }
  } catch (error) {
    if (journal === state) journalStatus(error.message, error.status === 409);
  } finally {
    state.busy = false;
    if (journal === state) drawJournal();
  }
}

async function downloadMonthJournal() {
  const state = journal;
  if (!state?.ready || !state.entries.size || state.busy || state.exporting) return;
  const button = byId("journal-export");
  state.exporting = button.disabled = true;
  try {
    const response = await request(`/journal/${state.profileId}/export.txt?include_practice=1`, {cache: "no-store"});
    const file = await response.blob();
    if (journal === state) saveBrowserFile(file, "astro-ai-month-journal.txt");
  } catch (error) {
    if (journal === state) journalStatus(error.message, state.canReload);
  } finally {
    state.exporting = false;
    if (journal === state) button.disabled = state.busy;
  }
}

async function downloadPublicCalendar(url, file, errorMessage) {
  const secure = url.protocol === "https:";
  if (secure && typeof telegram?.downloadFile === "function" && telegram.isVersionAtLeast?.("8.0")) {
    try {
      telegram.downloadFile({url: url.href, file_name: file});
      return;
    } catch {
      // Если клиент не принял запрос, используем обычное открытие файла.
    }
  }
  if (secure && typeof telegram?.openLink === "function") {
    telegram.openLink(url.href);
    return;
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error(errorMessage);
  saveBrowserFile(await response.blob(), file);
}

async function downloadPracticeCalendar(day) {
  const url = new URL(`${base}/calendar/practice.ics`, window.location.origin);
  url.searchParams.set("day", day);
  await downloadPublicCalendar(url, "astro-ai-review.ics", "Не удалось скачать дату. Проверь выбранный день.");
}

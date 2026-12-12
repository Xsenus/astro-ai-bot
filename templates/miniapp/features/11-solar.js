
function openSolarJournal(report, period = null, opener = null, {cycleDrafts = new Map(), measurement = false} = {}) {
  const drafts = cycleDrafts.get(report.id) ?? {notes: new Map(), measurements: new Map()};
  cycleDrafts.set(report.id, drafts);
  solarJournal = {report, opener, path: "/reports/" + report.id + "/solar-journal", selected: period,
    drafts: drafts.notes, measurementDrafts: drafts.measurements, cycleDrafts, measurement, busy: false};
  byId("solar-journal-report").textContent = report.title;
  byId("solar-journal-content").hidden = true;
  byId("solar-quarter-overview").open = false;
  byId("solar-journal-review").open = false;
  byId("solar-review-history").open = false;
  byId("solar-goal-journal-example").open = false;
  byId("solar-measurement").open = false;
  if (!solarJournalDialog.open) solarJournalDialog.showModal();
  loadSolarJournal(solarJournal);
}

function updateSolarReviewQueue(report, journal) {
  const entry = reportSolarReviews.get(report.id);
  if (!entry) return;
  const period = journal.periods.find(item => item.number === journal.review.upcoming);
  const summary = period ? {period: period.number, next_review_on: period.review_date, next_title: period.personal_month.theme} : null;
  const measurement = journal.measurement_reviews?.[0] ?? null;
  const sameReview = ["period", "next_review_on", "next_title"].every(key => entry.summary?.[key] === summary?.[key]);
  const sameMeasurement = ["period", "next_review_on", "progress"].every(key => entry.measurement?.[key] === measurement?.[key]);
  if (sameReview && sameMeasurement) return;
  entry.summary = summary;
  entry.measurement = measurement;
  drawPracticeQueue();
}

function solarJournalStatus(message, reload = false) {
  const output = byId("solar-journal-status");
  output.textContent = message;
  output.hidden = !message;
  byId("solar-journal-reload").hidden = !reload;
}

function toggleSolarJournalEditor(state, busy) {
  state.busy = busy;
  byId("solar-journal-period").disabled = busy || state.stale;
  byId("solar-journal-note").disabled = busy;
  byId("solar-journal-save").disabled = busy || state.stale;
  byId("solar-journal-delete").disabled = busy || state.stale;
  byId("solar-priority-insert").disabled = busy || state.stale;
  byId("solar-quarter-insert").disabled = busy || state.stale;
  byId("solar-quarter-next").disabled = busy || state.stale;
  for (const id of ["solar-cycle-source", "solar-cycle-carry", "solar-cycle-next", "solar-trial-carry"]) {
    byId(id).disabled = busy || state.stale;
  }
  byId("solar-journal-reload").disabled = busy;
  byId("solar-reminders-toggle").disabled = busy;
  byId("solar-cycle-compare-open").disabled = busy || state.stale || Boolean(state.cycleComparison?.pending);
  for (const input of byId("solar-measurement-form").elements) {
    input.disabled = busy || state.stale || state.measurementStale;
  }
}

function drawSolarJournal(state) {
  const journal = state.data;
  const select = byId("solar-journal-period");
  select.replaceChildren(...journal.periods.map(period => new Option(
    period.number + " · " + weekDate(period.start_date, shortCalendarDate) +
    (period.current ? " · сейчас" : "") + (period.observation ? " ✓" : ""), period.number,
  )));
  const period = journal.periods[state.selected - 1];
  select.value = state.selected;
  drawSolarCycleLinks(journal.cycles, period.number, journal.periods[0].active_priority);
  drawSolarCyclePeriodComparison(state);
  drawSolarGoalExample(journal.goal_example, period.number);
  drawSolarMeasurement(state, period.number);
  drawSolarMeasurementReviews(state);
  drawSolarTrialPriority(journal.trial_priority, journal.periods[0].active_priority);
  const meter = byId("solar-journal-meter");
  meter.max = journal.periods.length;
  meter.value = journal.count;
  byId("solar-journal-count").textContent = journal.count + " из " + journal.periods.length + " с наблюдениями";
  const focus = byId("solar-journal-focus");
  focus.textContent = journal.annual_focus ? `Тема соляра · ${journal.annual_focus}` : "";
  focus.hidden = !journal.annual_focus;
  byId("solar-journal-dates").textContent = weekDate(period.start_date, shortCalendarDate) + " — " +
    weekDate(period.end_date, shortCalendarDate) + " · сверка " + weekDate(period.review_date, shortCalendarDate);
  byId("solar-journal-theme").textContent = "Личный месяц " + period.personal_month.number + " · " + period.personal_month.theme;
  const step = period.roadmap_step;
  byId("solar-journal-step").hidden = !step;
  byId("solar-journal-step-title").textContent = step?.title || "";
  byId("solar-journal-step-action").textContent = step?.action || "";
  byId("solar-journal-step-record").textContent = step?.record || "";
  const priority = period.active_priority;
  byId("solar-priority").hidden = !priority;
  if (priority) {
    byId("solar-priority-goal").textContent = priority.goal;
    for (const field of ["indicator", "baseline"]) {
      byId(`solar-priority-${field}-row`).hidden = !priority[field];
      byId(`solar-priority-${field}`).textContent = priority[field];
    }
    const source = byId("solar-priority-source");
    source.hidden = priority.period === period.number;
    source.textContent = `К записи приоритета · период ${priority.period}`;
  }
  byId("solar-priority-insert").hidden = priority?.period === period.number;
  byId("solar-journal-action").textContent = period.personal_month.action;
  byId("solar-journal-question").textContent = period.personal_month.question;
  const note = byId("solar-journal-note");
  note.maxLength = journal.entry_limit;
  note.value = state.drafts.get(period.number) ?? period.entry?.text ?? "";
  byId("solar-journal-delete").hidden = !period.entry;
  const previous = byId("solar-journal-previous");
  previous.hidden = state.compare !== period.number;
  previous.textContent = previous.hidden ? "" : "Сохранённый вариант\n" + (period.entry?.text || "Запись удалена.");
  drawSolarReview(state);
  drawSolarQuarterOverview(state);
  drawSolarReminders(journal.reminders);
  byId("solar-journal-content").hidden = false;
}

function drawSolarCycleLinks(cycles, period, firstPriority) {
  const previous = cycles?.previous;
  const next = cycles?.next;
  byId("solar-cycle-links").hidden = !previous && !next;
  byId("solar-previous-cycle").hidden = !previous;
  byId("solar-previous-cycle-title").textContent = previous ? `Из предыдущего цикла · ${previous.year}` : "";
  byId("solar-previous-cycle-goal").textContent = previous?.goal || "";
  byId("solar-previous-cycle-goal").hidden = !previous?.goal;
  byId("solar-cycle-carry").hidden = !previous?.priority_template || Boolean(firstPriority);
  byId("solar-cycle-carry").textContent = period === 1 ? "Взять в черновик приоритета" : "Взять в первый период";
  byId("solar-cycle-next").hidden = !next;
  byId("solar-cycle-next").textContent = next ? `К циклу ${next.year}` : "";
}

function drawSolarGoalExample(example, period) {
  const panel = byId("solar-goal-journal-example");
  panel.hidden = !example || period !== 1;
  if (panel.hidden) {
    panel.open = false;
    return;
  }
  byId("solar-goal-example-heading").textContent = example.heading;
  byId("solar-goal-example-intro").textContent = example.intro;
  byId("solar-goal-example-case").textContent = `${example.title} · ${example.focus}`;
  byId("solar-goal-example-stages").replaceChildren(...example.stages.map(stage => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.className = "action secondary";
    button.type = "button";
    button.textContent = `${stage.label} · ${weekDate(stage.date, shortCalendarDate)}`;
    button.addEventListener("click", () => selectSolarPeriod(stage.period, true));
    item.append(button, readingParagraph(stage.text));
    return item;
  }));
}

function drawSolarMeasurement(state, period) {
  const panel = byId("solar-measurement");
  if (Number(panel.dataset.period) !== period) panel.open = false;
  panel.dataset.period = period;
  const sheets = state.data.measurements || [];
  const saved = sheets.find(item => item.period === period);
  const draft = state.measurementDrafts.get(period) ?? saved;
  const previous = [...sheets].reverse().find(item => item.period < period);
  const jump = byId("solar-measurement-previous");
  jump.hidden = !previous;
  jump.dataset.period = previous?.period ?? "";
  jump.textContent = previous ? `К замерам периода ${previous.period}` : "";
  byId("solar-measurement-title").textContent = saved ? "Личные замеры · сохранены" : "Личные замеры";
  byId("solar-measurement-metric").value = draft?.metric ?? "";
  byId("solar-measurement-form").querySelectorAll("[data-solar-measurement]").forEach((input, index) => {
    input.value = draft?.values[index] ?? "";
  });
  byId("solar-measurement-delete").hidden = !saved;
  byId("solar-measurement-results").hidden = !saved || (!saved.before && !saved.after);
  byId("solar-measurement-summary-metric").textContent = saved?.metric || "";
  for (const label of ["before", "after", "difference"]) {
    byId(`solar-measurement-${label}`).textContent = saved?.[label] || "—";
  }
  const notice = state.measurementMessage?.period === period ? state.measurementMessage : null;
  const status = byId("solar-measurement-status");
  status.textContent = notice?.text ?? "";
  status.hidden = !status.textContent;
  const current = byId("solar-measurement-saved");
  current.hidden = !notice?.conflict;
  current.textContent = notice?.conflict
    ? saved ? "Сохранённый вариант\n" + saved.metric + " · " + saved.values.map(value => value || "—").join(" / ")
      : "Лист в другом окне удалён."
    : "";
}

function openSolarMeasurement(period) {
  if (solarJournal?.busy || solarJournal?.stale) return;
  selectSolarPeriod(period);
  byId("solar-measurement").open = true;
  byId("solar-measurement-title").focus();
}

function drawSolarMeasurementReviews(state) {
  const reviews = state.data.measurement_reviews || [];
  byId("solar-measurement-reviews").hidden = !reviews.length;
  byId("solar-measurement-review-items").replaceChildren(...reviews.map(item => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = `Период ${item.period} · заполнено ${item.progress}`;
    button.addEventListener("click", () => openSolarMeasurement(item.period));
    row.append(button);
    return row;
  }));
}

function readSolarMeasurementDraft(state) {
  const period = state.selected;
  const draft = state.measurementDrafts.get(period);
  const saved = state.data.measurements?.find(item => item.period === period);
  return {
    metric: byId("solar-measurement-metric").value,
    values: [...byId("solar-measurement-form").querySelectorAll("[data-solar-measurement]")].map(input => input.value),
    revision: draft ? draft.revision : saved?.revision ?? null,
  };
}

function refreshSolarMeasurements(state, journal) {
  state.data.measurements = journal.measurements;
  state.data.measurement_reviews = journal.measurement_reviews;
  state.data.has_notes = journal.has_notes;
  updateSolarReviewQueue(state.report, journal);
}

function rebaseSolarMeasurementDraft(state, period) {
  const draft = state.measurementDrafts.get(period);
  if (!draft) return;
  const saved = state.data.measurements?.find(item => item.period === period);
  draft.revision = saved?.revision ?? null;
}

async function submitSolarMeasurement(deleting = false) {
  const state = solarJournal;
  if (!state?.data || state.busy || state.stale || state.measurementStale) return;
  const period = state.selected;
  const stored = state.data.measurements?.find(item => item.period === period);
  const draft = readSolarMeasurementDraft(state);
  if (deleting && !window.confirm("Удалить сохранённые замеры этого периода?")) return;
  const data = deleting ? {metric: "", values: ["", "", "", ""], revision: stored?.revision ?? null} : draft;
  state.measurementDrafts.set(period, draft);
  state.measurementMessage = {period, text: "Сохраняем замеры…"};
  drawSolarMeasurement(state, period);
  toggleSolarJournalEditor(state, true);
  try {
    const response = await request(`${state.path}/${period}/measurement`, {
      method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
    });
    const journal = await response.json();
    if (solarJournal !== state) return;
    refreshSolarMeasurements(state, journal);
    state.measurementDrafts.delete(period);
    state.measurementMessage = {period, text: deleting ? "Замеры удалены." : "Замеры сохранены."};
    drawSolarJournal(state);
  } catch (error) {
    if (solarJournal !== state) return;
    const conflict = error.status === 409;
    state.measurementMessage = {period, text: error.message, conflict};
    if (conflict) {
      state.measurementStale = true;
      try {
        const latest = await (await request(state.path)).json();
        if (solarJournal !== state) return;
        refreshSolarMeasurements(state, latest);
        drawSolarMeasurementReviews(state);
        rebaseSolarMeasurementDraft(state, period);
        state.measurementStale = false;
      } catch {
        if (solarJournal === state) {
          solarJournalStatus("Переоткрой сохранённые записи, чтобы сверить версии.", true);
        }
      }
    }
    drawSolarMeasurement(state, period);
  } finally {
    if (solarJournal === state) toggleSolarJournalEditor(state, false);
  }
}

function drawSolarTrialPriority(source, firstPriority) {
  const section = byId("solar-trial-priority");
  section.hidden = !source;
  if (!source) {
    section.open = false;
    byId("solar-trial-priority-fields").replaceChildren();
    return;
  }
  const fields = [["Приоритет", source.goal], ["Признак результата", source.indicator],
    ["Первый шаг", source.first_step], ["Дата сверки из пробы", source.checkin]];
  byId("solar-trial-priority-fields").replaceChildren(...fields.filter(([, value]) => value).flatMap(([label, value]) => {
    const term = document.createElement("dt");
    const detail = document.createElement("dd");
    term.textContent = label;
    detail.textContent = value;
    return [term, detail];
  }));
  byId("solar-trial-carry").hidden = !source.priority_template || Boolean(firstPriority);
}

function drawSolarCyclePeriodComparison(state) {
  const section = byId("solar-cycle-period-comparison");
  section.hidden = !state.data.cycles?.previous;
  const comparison = section.hidden ? null : state.cycleComparison;
  const result = comparison?.data;
  const button = byId("solar-cycle-compare-open");
  button.disabled = state.busy || state.stale || Boolean(comparison?.pending);
  button.setAttribute("aria-expanded", String(Boolean(result)));
  button.textContent = result ? "Обновить сравнение" : "Сравнить с прошлым циклом";
  const status = byId("solar-cycle-compare-status");
  status.textContent = comparison?.pending ? "Загружаем сравнение…" : comparison?.error || "";
  status.hidden = !status.textContent;
  byId("solar-cycle-compare-results").hidden = !result;
  const cards = byId("solar-cycle-compare-cards");
  cards.replaceChildren();
  if (!result) return;
  byId("solar-cycle-compare-title").textContent = `Период ${result.period} в двух циклах`;
  byId("solar-cycle-compare-question").textContent = result.question;
  for (const side of ["previous", "current"]) {
    const item = result[side];
    const card = document.createElement("article");
    card.className = "report-practice-week";
    const title = document.createElement("h5");
    title.textContent = `Цикл ${item.year} · ${item.theme}`;
    const dates = `${weekDate(item.start_date, shortCalendarDate)} — ${weekDate(item.end_date, shortCalendarDate)}`;
    card.append(
      title,
      readingParagraph(`${dates} · ${item.place}`, "muted"),
      readingParagraph("Задача · " + item.action),
      readingParagraph(item.observation ? "Моё наблюдение\n" + item.observation : "Пока без наблюдения.", "practice-result-saved"),
    );
    if (side === "previous") {
      const open = document.createElement("button");
      open.type = "button";
      open.className = "action secondary";
      open.textContent = "К записи прошлого цикла";
      open.addEventListener("click", () => {
        if (solarJournal !== state || state.busy || state.stale) return;
        openSolarJournal({id: item.report_id, title: item.title}, result.period, state.opener, {cycleDrafts: state.cycleDrafts});
      });
      card.append(open);
    }
    cards.append(card);
  }
}

function drawSolarQuarterOverview(state) {
  const quarters = state.data.quarters || [];
  byId("solar-quarter-overview").hidden = !quarters.length;
  const template = quarters.find(item => item.review_period === state.selected);
  byId("solar-quarter-template").hidden = !template;
  if (!quarters.length) return;

  const selected = state.data.periods[state.selected - 1].quarter;
  const quarter = quarters.find(item => item.number === (state.viewQuarter || selected)) || quarters[0];
  const picker = byId("solar-quarter-select");
  picker.replaceChildren(...quarters.map(item => new Option(`Квартал ${item.number}`, item.number)));
  picker.value = quarter.number;
  byId("solar-quarter-title").textContent = quarter.title;
  byId("solar-quarter-dates").textContent =
    `${weekDate(quarter.start_date, shortCalendarDate)} — ${weekDate(quarter.end_date, shortCalendarDate)}`;
  byId("solar-quarter-action").textContent = quarter.action;
  const question = byId("solar-quarter-question");
  question.textContent = quarter.question || "";
  question.hidden = !quarter.question;
  const transit = byId("solar-quarter-transit");
  transit.replaceChildren();
  appendTransitDetails(transit, quarter.transit_details, true);
  const recap = quarter.recap;
  byId("solar-quarter-count").textContent = `Наблюдения за ${recap.recorded.length} из ${quarter.periods.length} периодов.`;
  byId("solar-quarter-priorities").replaceChildren(...recap.priority_periods.map(source => {
    const priority = state.data.periods[source - 1].active_priority;
    const card = document.createElement("article");
    card.className = "solar-journal-step";
    const heading = document.createElement("h4");
    heading.textContent = source === recap.start_priority_period ? "Приоритет на первый период" : `Приоритет с периода ${source}`;
    card.append(heading, readingParagraph(priority.goal, "practice-result-saved"));
    if (priority.indicator) card.append(readingParagraph(`Признак результата · ${priority.indicator}`));
    if (priority.baseline) card.append(readingParagraph(`Исходная точка · ${priority.baseline}`));
    const original = document.createElement("button");
    original.type = "button";
    original.className = "action secondary";
    original.textContent = `К приоритету · период ${source}`;
    original.addEventListener("click", () => selectSolarPeriod(source, true));
    card.append(original);
    return card;
  }));
  const entries = byId("solar-quarter-periods");
  const opened = new Set(Array.from(entries.querySelectorAll("details[open]"), item => item.dataset.period));
  entries.replaceChildren(...quarter.periods.map(number => {
    const period = state.data.periods[number - 1];
    const item = document.createElement("li");
    const open = document.createElement("button");
    open.type = "button";
    open.className = "action secondary";
    open.textContent = number === quarter.review_period
      ? `Сверка квартала · ${weekDate(period.review_date)}`
      : `Период ${number} · ${period.personal_month.theme}`;
    open.addEventListener("click", () => selectSolarPeriod(number, true));
    const status = document.createElement("p");
    status.className = "muted";
    status.textContent = period.observation ? "Наблюдение сохранено" : "Сверка открыта";
    item.append(open, status);
    if (period.observation) {
      const entry = document.createElement("details");
      entry.dataset.period = String(number);
      entry.open = opened.has(entry.dataset.period);
      const label = document.createElement("summary");
      label.textContent = `Открыть наблюдение за период ${number}`;
      entry.append(label, readingParagraph(period.observation, "practice-result-saved"));
      item.append(entry);
    }
    return item;
  }));
  const reflection = byId("solar-quarter-reflection");
  reflection.textContent = recap.question;
  reflection.hidden = !recap.recorded.length;
  const next = byId("solar-quarter-next");
  next.dataset.period = recap.next_period || "";
  next.hidden = !recap.next_period;
  next.disabled = state.busy || state.stale;
  if (template) {
    byId("solar-quarter-template-title").textContent = `Сверка квартала ${template.number}`;
    byId("solar-quarter-template-fields").textContent = template.fields.join(" · ");
  }
}

function drawSolarReminders(reminders = {}) {
  const {available, timezone, from_hour: fromHour, until_hour: untilHour} = reminders;
  byId("solar-journal-reminders").hidden = !available && !timezone;
  if (!available && !timezone) return;
  const hour = value => String(value).padStart(2, "0") + ":00";
  byId("solar-reminders-description").textContent = available
    ? "В день сверки с " + hour(fromHour) + " до " + hour(untilHour) + ", пока нет записи."
    : "Сейчас уведомления приостановлены.";
  const zone = byId("solar-reminders-zone");
  zone.hidden = !timezone;
  zone.textContent = timezone ? "Часовой пояс · " + timezone : "";
  const button = byId("solar-reminders-toggle");
  button.textContent = timezone ? "Выключить напоминания" : "Включить напоминания";
}

async function toggleSolarReminders() {
  const state = solarJournal;
  if (!state?.data || state.busy) return;
  const timezone = state.data.reminders.timezone ? null : (Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  toggleSolarJournalEditor(state, true);
  try {
    const response = await request(state.path + "/reminders", {
      method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({timezone}),
    });
    const data = await response.json();
    if (solarJournal !== state) return;
    state.data = data;
    drawSolarJournal(state);
    solarJournalStatus(timezone ? "Напоминания включены." : "Напоминания выключены.");
  } catch (error) {
    if (solarJournal === state) solarJournalStatus(error.message);
  } finally {
    if (solarJournal === state) toggleSolarJournalEditor(state, false);
  }
}

function fillReviewChoices(recorded, preferred, firstPicker, secondPicker, label) {
  const [preferredFirst, preferredSecond] = preferred || [];
  const availableSecond = recorded.includes(preferredSecond) ? preferredSecond : null;
  const first = recorded.includes(preferredFirst) ? preferredFirst
    : recorded.find(number => number !== availableSecond) ?? recorded[0];
  const latest = recorded.at(-1);
  const fallbackSecond = latest === first ? recorded.at(-2) : latest;
  const second = availableSecond !== first && availableSecond !== null ? availableSecond : fallbackSecond;
  for (const [select, value, other] of [
    [firstPicker, first, second], [secondPicker, second, first],
  ]) {
    select.replaceChildren(...recorded.map(number => {
      const option = new Option(label(number), number);
      option.disabled = number === other;
      return option;
    }));
    select.value = value ?? "";
  }
  return [first, second].filter(Boolean);
}

function drawSolarComparison(state) {
  const journal = state.data;
  const {recorded} = journal.review;
  byId("solar-review-controls").hidden = recorded.length < 3;
  const compared = fillReviewChoices(recorded, state.reviewPair, byId("solar-review-first"), byId("solar-review-second"),
    number => `Период ${number} · ${journal.periods[number - 1].personal_month.theme}`);
  byId("solar-review-comparison").replaceChildren(...compared.map(number => {
    const period = journal.periods[number - 1];
    const card = document.createElement("article");
    card.className = "report-practice-week";
    card.dataset.solarComparisonPeriod = number;
    const title = document.createElement("h3");
    title.textContent = "Период " + number + " · " + period.personal_month.theme;
    const date = document.createElement("p");
    date.className = "muted";
    date.textContent = weekDate(period.start_date, shortCalendarDate) + " — " + weekDate(period.end_date, shortCalendarDate);
    const planLabel = document.createElement("strong");
    planLabel.textContent = "Задача из отчёта";
    const plan = document.createElement("p");
    plan.textContent = period.personal_month.action;
    const noteLabel = document.createElement("strong");
    noteLabel.textContent = "Моя запись";
    const note = document.createElement("p");
    note.className = "practice-result-saved";
    note.textContent = period.observation;
    const open = document.createElement("button");
    open.type = "button";
    open.className = "action secondary";
    open.textContent = "К записи";
    open.setAttribute("aria-label", "К записи за период " + number);
    open.addEventListener("click", () => selectSolarPeriod(number, true));
    card.append(title, date, planLabel, plan);
    if (period.active_priority) {
      card.append(readingParagraph(`Приоритет периода · ${period.active_priority.goal}`, "muted"));
    }
    card.append(noteLabel, note, open);
    return card;
  }));
}

function drawSolarReview(state) {
  const journal = state.data;
  const {recorded, upcoming, question} = journal.review;
  const history = byId("solar-review-recorded");
  byId("solar-journal-review").hidden = !journal.has_notes;
  byId("solar-review-history").hidden = !recorded.length;
  drawSolarComparison(state);
  history.replaceChildren(...recorded.map(number => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = "Период " + number + " · " + journal.periods[number - 1].personal_month.theme;
    button.addEventListener("click", () => selectSolarPeriod(number, true));
    item.append(button);
    return item;
  }));
  byId("solar-review-question").textContent = recorded.length ? question : "";
  const next = journal.periods[upcoming - 1];
  byId("solar-review-upcoming").hidden = !next;
  if (next) {
    byId("solar-review-upcoming-date").textContent = "Период " + upcoming + " · " + weekDate(next.review_date, shortCalendarDate);
    byId("solar-review-upcoming-action").textContent = next.personal_month.action;
  }
}

function selectSolarPeriod(number, focusNote = false) {
  const state = solarJournal;
  if (!state?.data || state.busy || state.stale) return;
  if (state.selected !== number) state.cycleComparison = null;
  state.selected = number;
  state.viewQuarter = null;
  drawSolarJournal(state);
  solarJournalStatus("");
  if (focusNote) {
    byId("solar-journal-review").open = false;
    byId("solar-journal-note").focus();
  }
}

async function downloadSolarNotes(button) {
  const state = solarJournal;
  if (!state?.data?.has_notes) return;
  button.disabled = true;
  try {
    const file = await (await request(state.path + ".txt")).blob();
    if (solarJournal === state) saveBrowserFile(file, "astro-ai-solar-notes.txt");
  } catch (error) {
    if (solarJournal === state) solarJournalStatus(error.message);
  } finally {
    button.disabled = false;
  }
}

async function loadSolarJournal(state) {
  solarJournalStatus("Загружаем дневник…");
  toggleSolarJournalEditor(state, true);
  try {
    const journal = await (await request(state.path)).json();
    if (solarJournal !== state) return;
    state.data = journal;
    state.selected ??= journal.selected;
    state.cycleComparison = null;
    if (state.measurementStale && state.measurementMessage?.conflict) {
      rebaseSolarMeasurementDraft(state, state.measurementMessage.period);
    }
    state.measurementStale = false;
    state.stale = false;
    drawSolarJournal(state);
    updateSolarReviewQueue(state.report, journal);
    solarJournalStatus(state.compare ? "Сравни варианты перед сохранением." : "");
  } catch (error) {
    if (solarJournal === state) solarJournalStatus(error.message, true);
  } finally {
    if (solarJournal === state) {
      toggleSolarJournalEditor(state, false);
      if (state.measurement && state.data) {
        state.measurement = false;
        openSolarMeasurement(state.selected);
      }
    }
  }
}

async function submitSolarNote(deleting = false) {
  const state = solarJournal;
  if (!state?.data || state.busy || state.stale) return;
  const number = state.selected;
  const period = state.data.periods[number - 1];
  const text = deleting ? "" : byId("solar-journal-note").value;
  toggleSolarJournalEditor(state, true);
  solarJournalStatus("Сохраняем запись…");
  try {
    const response = await request(state.path + "/" + number, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text, revision: period.entry?.revision ?? null}),
    });
    const journal = await response.json();
    if (solarJournal !== state) return;
    state.data = journal;
    state.drafts.delete(number);
    state.compare = null;
    state.cycleComparison = null;
    drawSolarJournal(state);
    updateSolarReviewQueue(state.report, journal);
    solarJournalStatus(text.trim() ? "Запись сохранена." : (period.entry ? "Запись удалена." : "Запись пуста."));
  } catch (error) {
    if (solarJournal !== state) return;
    state.stale = error.status === 409;
    if (state.stale) state.compare = number;
    solarJournalStatus(error.message, state.stale);
  } finally {
    if (solarJournal === state) toggleSolarJournalEditor(state, false);
  }
}

solarJournalDialog.addEventListener("close", () => {
  if (solarJournalDialog.open) return;
  const state = solarJournal;
  solarJournal = null;
  if (state?.opener && !state.opener.isConnected) {
    const id = state.report.id;
    const attribute = state.opener.hasAttribute("data-solar-measurement-queue")
      ? "data-solar-measurement-queue" : "data-solar-review-queue";
    const queue = byId("practice-queue").querySelector(`[${attribute}="${id}"]`);
    const card = byId("reports").querySelector(`[data-solar-journal-report="${id}"]`);
    (queue?.getClientRects().length ? queue : card)?.focus();
  }
});
byId("solar-journal-period").addEventListener("change", event => {
  selectSolarPeriod(Number(event.target.value));
});
byId("solar-measurement-previous").addEventListener("click", event => {
  openSolarMeasurement(Number(event.currentTarget.dataset.period));
});
byId("solar-goal-example-measure").addEventListener("click", () => openSolarMeasurement(2));
byId("solar-measurement-form").addEventListener("input", () => {
  if (solarJournal?.data) solarJournal.measurementDrafts.set(solarJournal.selected, readSolarMeasurementDraft(solarJournal));
});
byId("solar-measurement-form").addEventListener("submit", event => {
  event.preventDefault();
  void submitSolarMeasurement();
});
byId("solar-measurement-delete").addEventListener("click", () => void submitSolarMeasurement(true));
byId("solar-cycle-compare-open").addEventListener("click", async () => {
  const state = solarJournal;
  if (!state?.data?.cycles?.previous || state.busy || state.stale || state.cycleComparison?.pending) return;
  const comparison = {pending: true};
  state.cycleComparison = comparison;
  drawSolarCyclePeriodComparison(state);
  try {
    const response = await request(state.path + "?compare_period=" + state.selected);
    comparison.data = await response.json();
  } catch (error) {
    comparison.error = error.message;
  } finally {
    comparison.pending = false;
    if (solarJournal === state && state.cycleComparison === comparison) drawSolarCyclePeriodComparison(state);
  }
});
byId("solar-quarter-select").addEventListener("change", event => {
  if (!solarJournal?.data) return;
  solarJournal.viewQuarter = Number(event.target.value);
  drawSolarQuarterOverview(solarJournal);
});
byId("solar-quarter-next").addEventListener("click", event =>
  selectSolarPeriod(Number(event.currentTarget.dataset.period), true));
byId("solar-quarter-insert").addEventListener("click", () => {
  const state = solarJournal;
  if (!state?.data || state.busy || state.stale) return;
  const quarter = state.data.quarters?.find(item => item.review_period === state.selected);
  if (quarter) solarJournalStatus(fillNoteTemplate(byId("solar-journal-note"), quarter));
});
byId("solar-priority-insert").addEventListener("click", () => {
  const state = solarJournal;
  if (!state?.data?.priority_template || state.busy || state.stale) return;
  solarJournalStatus(fillNoteTemplate(byId("solar-journal-note"), state.data.priority_template));
});
for (const [button, relation] of [["solar-cycle-source", "previous"], ["solar-cycle-next", "next"]]) {
  byId(button).addEventListener("click", () => {
    const state = solarJournal;
    const target = state?.data?.cycles?.[relation];
    if (!target || state.busy || state.stale) return;
    openSolarJournal({id: target.report_id, title: target.title}, target.period ?? 1, state.opener, {cycleDrafts: state.cycleDrafts});
  });
}
for (const [button, source] of [
  ["solar-cycle-carry", journal => journal.cycles?.previous],
  ["solar-trial-carry", journal => journal.trial_priority],
]) {
  byId(button).addEventListener("click", () => {
    const state = solarJournal;
    if (!state?.data || state.busy || state.stale) return;
    const template = source(state.data)?.priority_template;
    if (!template) return;
    selectSolarPeriod(1, true);
    if (state.data.periods[0].active_priority) {
      solarJournalStatus("В первом периоде уже есть приоритет.");
      return;
    }
    solarJournalStatus(fillNoteTemplate(byId("solar-journal-note"), template));
  });
}
byId("solar-priority-source").addEventListener("click", () => {
  if (!solarJournal?.data || solarJournal.busy || solarJournal.stale) return;
  const priority = solarJournal.data.periods[solarJournal.selected - 1].active_priority;
  if (priority) selectSolarPeriod(priority.period, true);
});
byId("solar-review-controls").addEventListener("change", () => {
  if (!solarJournal?.data) return;
  solarJournal.reviewPair = [Number(byId("solar-review-first").value), Number(byId("solar-review-second").value)];
  drawSolarComparison(solarJournal);
});
byId("solar-journal-note").addEventListener("input", event => {
  solarJournal.drafts.set(solarJournal.selected, event.target.value);
});
byId("solar-journal-form").addEventListener("submit", event => {
  event.preventDefault();
  submitSolarNote();
});
byId("solar-journal-delete").addEventListener("click", () => submitSolarNote(true));
byId("solar-journal-reload").addEventListener("click", () => loadSolarJournal(solarJournal));
byId("solar-review-open-upcoming").addEventListener("click", () => selectSolarPeriod(solarJournal.data.review.upcoming, true));
byId("solar-review-download").addEventListener("click", event => downloadSolarNotes(event.currentTarget));
byId("solar-reminders-toggle").addEventListener("click", toggleSolarReminders);


function reportMonthNotice(message = "") {
  const notice = byId("report-months-status");
  notice.textContent = message;
  notice.hidden = !message;
}

function selectReportMonth(period, focusId) {
  const state = reportMonths;
  if (!period || !state?.data || state.busy || state.stale) return;
  state.selected = period;
  reportMonthNotice("");
  drawReportMonths(state);
  if (focusId) byId(focusId).focus();
}

function drawReportMonthOverview(state) {
  if (!state.data.year_plan) return;
  const {periods, review} = state.data;
  const upcoming = review.upcoming;
  byId("report-months-upcoming").hidden = !upcoming;
  if (upcoming) {
    const date = byId("report-months-upcoming-date");
    date.dateTime = upcoming.next_review_on;
    date.textContent = `Сверка ${weekDate(upcoming.next_review_on, reviewDateFormat)}`;
    byId("report-months-open-upcoming").disabled = state.busy || state.stale;
  }
  byId("report-months-overview-title").textContent = `Обзор года · ${review.recorded.length} из ${periods.length} с записями`;
  byId("report-months-tiles").replaceChildren(...periods.map(month => {
    const button = document.createElement("button");
    const badge = document.createElement("span");
    button.type = "button";
    button.className = "report-month-tile";
    button.dataset.period = month.period;
    button.disabled = state.busy || state.stale;
    if (month.period === state.selected) button.setAttribute("aria-current", "true");
    badge.textContent = month.overview_status;
    button.append(month.label, badge);
    button.addEventListener("click", () => selectReportMonth(month.period, "report-months-theme"));
    return button;
  }));
}

function drawQuarterReviewExample(example) {
  const panel = byId("quarter-review-example");
  panel.hidden = !example;
  if (!example) {
    panel.open = false;
    return;
  }
  panel.querySelector("[data-quarter-example-title]").textContent = example.title;
  panel.querySelector("[data-quarter-example-observations]").replaceChildren(...example.observations.map(text => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
  panel.querySelector("[data-quarter-example-summary]").textContent = example.summary;
  panel.querySelector("[data-quarter-example-step]").textContent = example.next_step;
}

function drawReportMonthBlocks(state) {
  const panel = byId("report-month-blocks");
  const list = byId("report-month-block-items");
  const {blocks = [], reflection, example} = state.data.review;
  drawQuarterReviewExample(example);
  panel.hidden = !blocks.length;
  if (!blocks.length) {
    panel.open = false;
    list.replaceChildren();
    return;
  }
  const initial = !list.childElementCount;
  const open = new Set([...list.querySelectorAll("details[open]")].map(group => group.dataset.reviewBlock));
  const months = new Map(state.data.periods.map(month => [month.period, month]));
  const disabled = state.busy || state.stale;
  list.replaceChildren(...blocks.map(block => {
    const group = document.createElement("details");
    group.className = "practice-result practice-overview";
    group.dataset.reviewBlock = block.periods[0];
    group.open = open.has(group.dataset.reviewBlock) || (initial && block.periods.includes(state.selected));
    const heading = document.createElement("summary");
    heading.textContent = `${block.label} · ${block.recorded} из 3 итогов`;
    group.append(heading);
    for (const period of block.periods) {
      const month = months.get(period);
      const record = month.entry;
      const card = document.createElement("article");
      card.className = "report-practice-week";
      card.dataset.reviewPeriod = period;
      const title = document.createElement("h3");
      title.textContent = month.label;
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "action secondary";
      edit.textContent = record ? "К записи" : "Открыть месяц";
      edit.setAttribute("aria-label", `${edit.textContent} · ${month.label}`);
      edit.disabled = disabled;
      edit.addEventListener("click", () => selectReportMonth(period, "report-months-note"));
      card.append(title);
      if (record?.intention) card.append(readingParagraph(`Шаг\n${record.intention}`, "practice-result-saved"));
      card.append(record?.text ? readingParagraph(`Итог\n${record.text}`, "practice-result-saved")
        : readingParagraph("Итог пока не записан.", "muted"), edit);
      group.append(card);
    }
    group.append(readingParagraph(reflection), reportPeriodReviewEditor(state, block.periods[0], block.entry, {
      kind: "quarter", label: `Вывод за ${block.label}`,
    }));
    if ((block.recorded || block.entry) && block.next_period) {
      const month = months.get(block.next_period);
      const next = document.createElement("button");
      next.type = "button";
      next.className = "action secondary";
      next.textContent = `${month.entry?.intention ? "К шагу" : "Наметить шаг"} · ${month.label}`;
      next.disabled = disabled;
      next.addEventListener("click", () => selectReportMonth(month.period, "report-months-intention"));
      group.append(next);
    }
    return group;
  }));
}

function reportYearSourceCard(state, source) {
  const card = document.createElement("article");
  card.className = "report-practice-week";
  const title = document.createElement("h3");
  title.textContent = source.label;
  const open = document.createElement("button");
  open.type = "button";
  open.className = "action secondary";
  open.textContent = source.kind === "quarter" ? "К сверке" : "К записи";
  open.setAttribute("aria-label", `${open.textContent} за ${source.label}`);
  open.disabled = state.busy || state.stale;
  open.addEventListener("click", () => {
    if (source.kind === "quarter") openReportQuarter(source.period);
    else selectReportMonth(source.period, "report-months-note");
  });
  card.append(title, readingParagraph(source.text, "practice-result-saved"), open);
  return card;
}

function drawReportYearHistory(state, groups) {
  const history = byId("report-year-history");
  const list = byId("report-year-history-items");
  history.hidden = !groups.length;
  if (history.hidden) history.open = false;
  const open = new Set([...list.querySelectorAll("details[open]")].map(group => group.dataset.yearHistoryPeriod));
  const months = new Map(state.data.periods.map(month => [month.period, month]));
  const quarters = new Map(state.data.review.blocks.map(block => [block.periods[0], block]));
  list.replaceChildren(...groups.map(group => {
    const details = document.createElement("details");
    details.className = "practice-result";
    details.dataset.yearHistoryPeriod = group.period;
    details.open = open.has(group.period);
    const summary = document.createElement("summary");
    summary.textContent = `${group.label} · ${group.months.length} из 3 итогов`
      + (group.has_review ? " · Есть запись сверки" : "");
    details.append(summary);
    for (const period of group.months) {
      const month = months.get(period);
      details.append(reportYearSourceCard(state, {period, label: month.label, text: month.entry.text, kind: "month"}));
    }
    if (group.has_review) {
      const {summary, next_step: step} = quarters.get(group.period).entry;
      const text = [summary && `Вывод\n${summary}`, step && `Следующий шаг\n${step}`].filter(Boolean).join("\n\n");
      details.append(reportYearSourceCard(state, {
        period: group.period, label: `Сверка · ${group.label}`, text, kind: "quarter",
      }));
    }
    return details;
  }));
}

function drawReportYearReview(state) {
  const panel = byId("report-year-review");
  const year = state.data.review.year;
  panel.hidden = !year;
  byId("report-year-review-open").hidden = !year || state.selected !== year.period;
  if (!year) return;
  if (["report-year-review-heading", "report-year-followup-heading"].includes(state.initialFocus)
      || (!panel.querySelector("[data-year-review-editor]").childElementCount && state.selected === year.period)) {
    panel.open = true;
  }
  panel.querySelector("[data-year-review-period]").textContent =
    `${year.label} · ${state.data.review.recorded.length} из 12 месячных итогов`;
  panel.querySelector("[data-year-review-question]").textContent = year.question;
  const sources = year.sources.map(source => reportYearSourceCard(state, source));
  if (!sources.length) {
    sources.push(readingParagraph("Здесь появятся сохранённые наблюдения и выводы из этого отчёта.", "muted"));
  }
  panel.querySelector("[data-year-review-sources]").replaceChildren(...sources);
  panel.querySelector("[data-year-review-editor]").replaceChildren(reportPeriodReviewEditor(
    state, year.period, year.entry, {kind: "year", label: "Итог года отчёта"},
  ));
  drawReportYearFollowup(state, year);
  drawReportYearHistory(state, year.history || []);
}

function drawReportYearFollowup(state, year) {
  const panel = byId("report-year-followup");
  const form = byId("report-year-followup-form");
  const step = year.followup?.step || year.entry?.next_step;
  panel.hidden = !step && !state.followupNotice;
  form.hidden = !step;
  panel.querySelector("[data-year-followup-step]").textContent = step || "";
  const draft = state.followupDraft;
  const conflict = draft && (draft.revision !== (year.followup?.revision || null)
    || (!year.followup && draft.source_revision !== (year.entry?.revision || null)));
  const status = panel.querySelector("[data-year-followup-status]");
  status.textContent = state.followupNotice || "";
  status.hidden = !status.textContent;
  const saved = panel.querySelector("[data-year-followup-saved]");
  saved.hidden = !conflict || !year.followup;
  saved.textContent = saved.hidden ? "" : [
    `Сохранённая дата · ${weekDate(year.followup.review_on, reviewDateFormat)}`, year.followup.result,
  ].filter(Boolean).join("\n");
  for (const name of ["review_on", "result"]) {
    const field = form.elements.namedItem(name);
    field.value = (draft || year.followup)?.[name] || "";
    field.disabled = state.busy || state.stale;
  }
  form.elements.namedItem("result").maxLength = state.data.entry_limit;
  const save = form.querySelector('[type="submit"]');
  save.textContent = conflict ? "Сохранить мой вариант" : year.followup ? "Сохранить сверку" : "Назначить сверку";
  save.disabled = state.busy || state.stale;
  const remove = byId("report-year-followup-remove");
  remove.hidden = !year.followup || Boolean(conflict);
  remove.disabled = save.disabled;
  const calendar = byId("report-year-followup-calendar");
  calendar.hidden = !year.followup_review;
  calendar.disabled = state.calendarBusy || state.stale || state.busy;
  drawReportYearReminder(state, year);
}

function drawReportYearReminder(state, year) {
  const reminder = year.reminder;
  const panel = byId("report-year-reminder");
  const section = byId("report-year-reminder-toggle");
  panel.hidden = !reminder || !(reminder.available || reminder.enabled || reminder.attempted || state.followupReminderNotice);
  if (panel.hidden) return;
  const draft = state.followupDraft;
  const dirty = draft && (draft.review_on !== year.followup.review_on || draft.result.trim() !== year.followup.result);
  const hours = `${String(reminder.from_hour).padStart(2, "0")}:00–${String(reminder.until_hour).padStart(2, "0")}:00`;
  const status = reminder.sent ? "Напоминание отправлено." : reminder.attempted ? "Доставка напоминания не подтверждена."
    : reminder.enabled ? `Напоминание включено · ${hours} (${reminder.timezone}).`
    : `Напоминание придёт в выбранный день · ${hours} (${reminder.timezone}).`;
  byId("report-year-reminder-status").textContent = state.followupReminderNotice
    || (dirty ? "Сохрани дату и результат перед настройкой напоминания." : status);
  section.textContent = reminder.enabled ? "Отключить напоминание" : "Напомнить в Telegram";
  section.hidden = !reminder.available && !reminder.enabled;
  section.disabled = state.busy || state.stale || Boolean(dirty);
}

async function toggleReportYearReminder() {
  const state = reportMonths;
  const year = state?.data?.review.year;
  if (!year?.reminder || state.busy || state.stale || byId("report-year-reminder-toggle").disabled) return;
  const enabled = !year.reminder.enabled;
  state.busy = true;
  state.followupReminderNotice = "";
  drawReportMonths(state);
  try {
    const response = await request(`${state.path}/${year.period}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({kind: "year_followup_reminder", revision: year.followup.revision, enabled}),
    });
    const data = await response.json();
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    state.data = data;
    state.followupReminderNotice = enabled ? "" : "Напоминание отключено.";
    updateReportMonthReview(state);
  } catch (error) {
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    if (error.status === 409 || error.status === 422) await loadReportMonths(state);
    state.followupReminderNotice = error.message;
  } finally {
    if (reportMonths === state) {
      state.busy = false;
      drawReportMonths(state);
    }
  }
}

function reportYearFollowupValues(state) {
  const year = state.data.review.year;
  const form = byId("report-year-followup-form");
  return {
    review_on: form.elements.namedItem("review_on").value || null, result: form.elements.namedItem("result").value,
    revision: year.followup?.revision || null, source_revision: year.entry?.revision || null,
  };
}

async function saveReportYearFollowup(remove = false) {
  const state = reportMonths;
  if (!state?.data?.review.year || state.busy || state.stale) return;
  const {period} = state.data.review.year;
  state.followupDraft = reportYearFollowupValues(state);
  state.followupNotice = "";
  state.followupReminderNotice = "";
  state.busy = true;
  drawReportMonths(state);
  try {
    const response = await request(`${state.path}/${period}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({kind: "year_followup", ...state.followupDraft, remove}),
    });
    const data = await response.json();
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    state.data = data;
    state.followupDraft = null;
    state.followupNotice = remove ? "Сверка удалена." : "Сверка сохранена.";
    updateReportMonthReview(state);
  } catch (error) {
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    if (error.status === 409) await loadReportMonths(state);
    state.followupNotice = error.message;
  } finally {
    if (reportMonths === state) {
      state.busy = false;
      drawReportMonths(state);
    }
  }
}

function reportPeriodReviewEditor(state, period, stored, {kind, label}) {
  const year = kind === "year";
  const form = byId("report-quarter-editor").content.firstElementChild.cloneNode(true);
  form.setAttribute("aria-label", label);
  const draft = state.periodReviewDrafts.get(period);
  const revision = stored?.revision || null;
  const conflict = Boolean(draft && draft.revision !== revision);
  for (const name of ["summary", "next_step"]) {
    const field = form.elements.namedItem(name);
    field.maxLength = state.data.entry_limit;
    field.value = (draft || stored)?.[name] || "";
    field.disabled = state.busy;
  }
  const warning = form.querySelector("[data-quarter-conflict]");
  warning.hidden = !conflict;
  if (conflict) {
    warning.append(readingParagraph("Итог изменился в другом окне."));
    if (stored?.summary) warning.append(readingParagraph(`Сохранённый вывод\n${stored.summary}`, "practice-result-saved"));
    if (stored?.next_step) warning.append(readingParagraph(`Сохранённый шаг\n${stored.next_step}`, "practice-result-saved"));
  }
  const save = form.querySelector('[type="submit"]');
  if (year) {
    form.querySelector("[data-review-summary-label]").textContent = "Вывод за год";
    form.elements.namedItem("summary").setAttribute("aria-describedby", "report-year-review-question");
  }
  save.textContent = conflict ? "Сохранить мой вариант" : year ? "Сохранить итог года" : "Сохранить итог сверки";
  save.disabled = state.busy || state.stale;
  const remove = form.querySelector("[data-quarter-delete]");
  if (year) remove.textContent = "Очистить итог года";
  remove.hidden = !stored || conflict;
  remove.disabled = save.disabled;
  const feedback = form.querySelector("[data-quarter-status]");
  feedback.textContent = state.periodReviewNotice?.period === period ? state.periodReviewNotice.text : "";
  feedback.hidden = !feedback.textContent;
  const values = () => ({
    summary: form.elements.namedItem("summary").value,
    next_step: form.elements.namedItem("next_step").value,
  });
  form.addEventListener("input", () => {
    state.periodReviewDrafts.set(period, {...values(), revision: draft ? draft.revision : revision});
    reportPeriodReviewDrafts.set(state.reportId, state.periodReviewDrafts);
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    saveReportPeriodReview(state, period, values(), revision, kind);
  });
  remove.addEventListener("click", () => saveReportPeriodReview(state, period, {summary: "", next_step: ""}, revision, kind));
  return form;
}

async function saveReportPeriodReview(state, period, values, revision, kind) {
  if (reportMonths !== state || state.busy || state.stale) return;
  state.busy = true;
  state.periodReviewNotice = null;
  state.periodReviewDrafts.set(period, {...values, revision});
  reportPeriodReviewDrafts.set(state.reportId, state.periodReviewDrafts);
  drawReportMonths(state);
  try {
    const response = await request(`${state.path}/${period}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({kind, revision, ...values}),
    });
    const data = await response.json();
    state.periodReviewDrafts.delete(period);
    if (!state.periodReviewDrafts.size) reportPeriodReviewDrafts.delete(state.reportId);
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    state.data = data;
    updateReportMonthReview(state);
    const label = kind === "year" ? "Итог года" : "Итог сверки";
    state.periodReviewNotice = {period, text: `${label} ${values.summary.trim() || values.next_step.trim() ? "сохранён" : "очищен"}.`};
  } catch (error) {
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    if (error.status === 409) await loadReportMonths(state);
    state.periodReviewNotice = {period, text: error.message};
  } finally {
    if (reportMonths === state) {
      state.busy = false;
      drawReportMonths(state);
    }
  }
}

function drawUnfinishedReportMonths(state) {
  const panel = byId("report-months-unfinished");
  const unfinished = state.data.review.unfinished || [];
  panel.hidden = !unfinished.length;
  if (panel.hidden) panel.open = false;
  byId("report-months-unfinished-count").textContent = `Шаги без итога · ${unfinished.length}`;
  byId("report-months-unfinished-items").replaceChildren(...unfinished.map(month => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = month.next_title;
    button.disabled = state.busy || state.stale;
    button.addEventListener("click", () => selectReportMonth(month.period, "report-months-note"));
    row.append(button);
    return row;
  }));
}

function drawReportMonthComparison(state) {
  const review = byId("report-month-review");
  const {recorded, compared: initial} = state.data.review || {recorded: [], compared: []};
  const {year, blocks} = state.data.review;
  const hasPeriodNotes = year?.entry || year?.followup || blocks?.some(block => block.entry);
  review.hidden = !hasPeriodNotes && !state.data.periods.some(month => month.entry?.text || month.entry?.intention);
  byId("report-month-review-title").textContent = recorded.length || hasPeriodNotes ? "Сохранённые итоги" : "Сохранённые шаги";
  byId("report-month-notes-download").disabled = state.archiveBusy || state.busy || state.stale;
  byId("report-month-review-controls").hidden = recorded.length < 3;
  const months = new Map(state.data.periods.map(month => [month.period, month]));
  const compared = fillReviewChoices(recorded, state.reviewPair || initial, byId("report-month-review-first"),
    byId("report-month-review-second"), period => months.get(period).label);
  byId("report-month-review-cards").replaceChildren(...compared.map(period => {
    const month = months.get(period);
    const card = document.createElement("article");
    card.className = "report-practice-week";
    card.dataset.monthComparisonPeriod = period;
    const title = document.createElement("h3");
    title.textContent = month.label;
    const questions = document.createElement("ol");
    for (const text of month.questions) {
      const item = document.createElement("li");
      item.textContent = text;
      questions.append(item);
    }
    const note = document.createElement("p");
    note.className = "practice-result-saved";
    note.textContent = month.entry.text;
    const open = document.createElement("button");
    open.type = "button";
    open.className = "action secondary";
    open.textContent = "К записи";
    open.setAttribute("aria-label", `К записи за ${month.label}`);
    open.disabled = state.busy || state.stale;
    open.addEventListener("click", () => selectReportMonth(period, "report-months-note"));
    card.append(title, questions);
    if (month.entry.intention) card.append(readingParagraph(`Шаг · ${month.entry.intention}`, "practice-result-saved"));
    card.append(note, open);
    return card;
  }));
  byId("report-month-review-question").textContent = state.data.periods[0].paired
    ? "Что изменилось? Какой шаг вы готовы повторить вместе?" : "Что изменилось? Какой шаг стоит повторить?";
  byId("report-month-review-question").hidden = compared.length < 2;
}

function updateReportMonthReview(state) {
  const entry = reportMonthReviews.get(state.reportId);
  const summary = state.data.review?.upcoming;
  const unfinished = state.data.review?.unfinished?.[0];
  const yearDue = state.data.review?.year_due;
  const yearFollowup = state.data.review?.year?.followup_review;
  if (!entry || (entry.summary?.period === summary?.period
      && entry.summary?.next_review_on === summary?.next_review_on
      && entry.unfinished?.period === unfinished?.period && entry.yearDue?.period === yearDue?.period
      && entry.yearFollowup?.next_review_on === yearFollowup?.next_review_on)) return;
  entry.summary = summary;
  entry.unfinished = unfinished;
  entry.yearDue = yearDue;
  entry.yearFollowup = yearFollowup;
  drawPracticeQueue();
}

function drawReportMonthReference(state, month, panel, sourcePeriod, title, question) {
  const source = state.data.periods.find(item => item.period === sourcePeriod);
  const renderedSource = source?.period || "";
  if (panel.dataset.period !== month.period || panel.dataset.source !== renderedSource) panel.open = false;
  panel.dataset.period = month.period;
  panel.dataset.source = renderedSource;
  panel.hidden = !source?.entry;
  panel.querySelector("summary").textContent = source ? `${title} · ${source.label}` : "";
  const step = source?.entry?.intention || "";
  const stepLine = panel.querySelector("[data-month-source-step]");
  stepLine.hidden = !step;
  stepLine.textContent = step ? `${month.paired ? "Наш шаг" : "Мой шаг"}\n${step}` : "";
  panel.querySelector("[data-month-source-result]").textContent = source?.entry
    ? `${month.paired ? "Общий итог" : "Моё наблюдение"}\n${source.entry.text}` : "";
  panel.querySelector("[data-review-question]").textContent = question;
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !step || Boolean(month.entry?.intention);
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
  const compare = panel.querySelector("[data-compare-month-result]");
  compare.hidden = !source?.entry?.text || !month.entry?.text;
  compare.disabled = state.busy || state.stale;
  compare.dataset.source = sourcePeriod || "";
}

function drawPersonalReportMonth(state, month) {
  const panel = byId("report-month-personal");
  const source = month.personal_observation;
  const revision = source?.revision || "";
  if (panel.dataset.period !== month.period || panel.dataset.revision !== revision) panel.open = false;
  panel.dataset.period = month.period;
  panel.dataset.revision = revision;
  panel.hidden = !source;
  panel.querySelector("[data-personal-text]").textContent = source?.text || "";
  panel.querySelector("[data-personal-question]").textContent = source?.question || "";
  panel.querySelector("[data-personal-limit]").hidden = !source || Boolean(source.draft);
  const copy = byId("report-month-personal-copy");
  copy.hidden = !source?.draft || Boolean(month.entry?.text);
  copy.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.text?.trim());
}

function drawReportDailyObservations(state, month) {
  const panel = byId("report-month-daily");
  if (panel.dataset.period !== month.period) {
    panel.open = false;
    panel.dataset.period = month.period;
    panel.querySelector("[data-daily-list]").replaceChildren();
    panel.querySelector("[data-daily-status]").textContent = "";
    panel.querySelector("[data-daily-question]").hidden = true;
  }
  panel.hidden = !month.can_view_daily_observations;
  const canInsert = !state.busy && !state.stale && !month.entry?.text && !byId("report-months-note").value.trim();
  panel.querySelectorAll("[data-use-daily-observation]").forEach(button => {
    button.disabled = !canInsert;
  });
}

const reportDailyPanel = byId("report-month-daily");
reportDailyPanel.addEventListener("toggle", async () => {
  const state = reportMonths;
  const period = state?.selected;
  const month = state?.data?.periods.find(item => item.period === period);
  if (!reportDailyPanel.open || reportDailyPanel.hidden || state?.stale || !month?.can_view_daily_observations) return;
  const requestId = state.dailyRequest = (state.dailyRequest || 0) + 1;
  const stillOpen = () => reportMonths === state && state.dailyRequest === requestId && state.selected === period
    && reportMonthsDialog.open && reportDailyPanel.open;
  const status = reportDailyPanel.querySelector("[data-daily-status]");
  const prompt = reportDailyPanel.querySelector("[data-daily-question]");
  const list = reportDailyPanel.querySelector("[data-daily-list]");
  status.textContent = "Загружаем дневные наблюдения…";
  prompt.hidden = true;
  list.replaceChildren();
  try {
    const query = new URLSearchParams({period, view: "daily-observations"});
    const response = await request(`${state.path}?${query}`, {cache: "no-store"});
    const {observations, question} = await response.json();
    if (!stillOpen()) return;
    status.textContent = observations.length ? "" : "За этот месяц пока нет подходящих дневных наблюдений.";
    prompt.textContent = question;
    prompt.hidden = !observations.length;
    for (const source of observations) {
      const item = document.createElement("li");
      const details = document.createElement("details");
      const heading = document.createElement("summary");
      const clock = document.createElement("time");
      clock.dateTime = source.day;
      clock.textContent = source.label;
      heading.append(clock);
      const copy = document.createElement("button");
      copy.type = "button";
      copy.className = "action secondary";
      copy.dataset.useDailyObservation = "";
      copy.textContent = "Подставить в черновик итога";
      copy.addEventListener("click", () => {
        const editor = byId("report-months-note");
        if (!stillOpen() || copy.disabled || editor.value.trim()) return;
        editor.value = source.draft;
        editor.dispatchEvent(new Event("input"));
        reportMonthNotice("Дневное наблюдение подставлено в черновик. Можно изменить его перед сохранением.");
        editor.focus();
      });
      details.append(heading, readingParagraph(source.question, "muted"),
        readingParagraph(source.text, "practice-result-saved"), copy);
      item.append(details);
      list.append(item);
    }
    const current = state.data.periods.find(item => item.period === period);
    drawReportDailyObservations(state, current);
  } catch (error) {
    if (stillOpen()) status.textContent = error.message;
  }
});

function drawPreviousReportMonth(state, month) {
  const recentPeriod = month.last_recorded_period !== month.previous_period ? month.last_recorded_period : null;
  drawReportMonthReference(state, month, byId("report-month-recent"), recentPeriod, "Предыдущая запись", month.paired
    ? "Какой шаг из этой записи хотите повторить? Как заметите, что он помогает вам обоим?"
    : "Какой шаг из этой записи стоит повторить? По чему поймёшь, что он помогает?");
  drawReportMonthReference(state, month, byId("report-month-previous"), month.previous_period, "Прошлая сверка", month.paired
    ? "Что изменилось с той сверки? Что хотите повторить вместе?" : "Что изменилось с той сверки? Что стоит повторить?");
  byId("report-month-previous-basis").textContent = month.paired
    ? "Тогда у обоих были те же числа месяца." : "Тогда у тебя было то же число месяца.";
  const panel = byId("report-month-week-reference");
  const options = month.has_week_reference ? state.data.week_references || [] : [];
  const selector = byId("report-month-source-week");
  const monthChanged = panel.dataset.period !== month.period;
  const selectedWeek = monthChanged ? null : Number(selector.value);
  const week = options.find(item => item.week === selectedWeek) || options.at(-1);
  if (monthChanged) panel.open = false;
  panel.dataset.period = month.period;
  panel.hidden = !week;
  byId("report-month-week-choice").hidden = options.length < 2;
  selector.replaceChildren(...options.map(item => new Option(`Неделя ${item.week}`, item.week)));
  selector.value = week ? String(week.week) : "";
  if (week && state.initialFocus === "report-month-week-reference-title") panel.open = true;
  panel.querySelector("[data-week-title]").textContent = week
    ? options.length > 1 ? week.title : `Неделя ${week.week} · ${week.title}` : "";
  panel.querySelector(".practice-result-saved").textContent = week?.text || "";
  panel.querySelector("[data-review-question]").textContent = week?.question || "";
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !week?.reuse_token || Boolean(month.entry?.intention);
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonthFinance(state, month) {
  const panel = byId("report-month-finance");
  const finance = state.data.finance_reference;
  panel.hidden = !finance;
  if (!finance) return;
  panel.dataset.period = month.period;
  panel.querySelector("[data-finance-rows]").replaceChildren(...financeComparisonCards(finance.rows));
  const control = finance.control_rows || [];
  panel.querySelector("[data-finance-control]").hidden = !control.length;
  panel.querySelector("[data-finance-control-rows]").replaceChildren(...financeComparisonCards(control, "Повторный", "Контрольный"));
  const choice = [["Следующий шаг", finance.step], ["Признак для сверки", finance.criterion],
    ["Когда проверить", finance.timing], ["Результат проверки", finance.outcome]];
  panel.querySelector("[data-finance-choice]").replaceChildren(...choice.filter(([, value]) => value).map(([label, value]) =>
    readingParagraph(`${label}\n${value}`, "practice-result-saved")));
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !finance.revision || Boolean(month.entry?.intention);
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonthPair(state, month) {
  const panel = byId("report-month-pair");
  const source = state.data.pair_reference;
  panel.hidden = !source;
  if (!source) return;
  if (panel.dataset.period !== month.period) panel.open = false;
  panel.dataset.period = month.period;
  if (state.initialFocus === "report-month-pair-title") panel.open = true;
  panel.querySelector("[data-pair-step]").textContent = source.step;
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !source.can_reuse;
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonthChild(state, month) {
  const panel = byId("report-month-support");
  const source = state.data.child_reference;
  panel.hidden = !source;
  if (!source) return;
  if (panel.dataset.period !== month.period) panel.open = false;
  panel.dataset.period = month.period;
  if (state.initialFocus === "report-month-support-title") panel.open = true;
  byId("report-month-support-title").textContent = `Из сверки поддержки · ${weekDate(source.day, shortCalendarDate)}`;
  panel.querySelector("[data-child-observed]").textContent = source.observed;
  panel.querySelector("[data-child-decision]").hidden = !source.step;
  panel.querySelector("[data-child-step]").textContent = source.step;
  panel.querySelector("[data-child-question]").textContent = source.question;
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !source.can_reuse;
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonthCareer(state, month) {
  const panel = byId("report-month-career");
  const source = state.data.career_reference;
  panel.hidden = !source;
  if (!source) return;
  if (panel.dataset.period !== month.period) panel.open = false;
  panel.dataset.period = month.period;
  if (state.initialFocus === "report-month-career-title") panel.open = true;
  byId("report-month-career-title").textContent = `Из карьерной сверки · ${weekDate(source.day, shortCalendarDate)}`;
  byId("report-month-career-observation").hidden = !source.observed;
  byId("report-month-career-observed").textContent = source.observed;
  byId("report-month-career-intention").textContent = source.intention;
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !source.can_reuse;
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonthBirthday(state, month) {
  const panel = byId("report-month-birthday");
  const trial = month.birthday;
  if (panel.dataset.period !== month.period) panel.open = false;
  panel.dataset.period = month.period;
  panel.hidden = !trial;
  if (!trial) return;
  if (state.initialFocus === "report-month-birthday-title") panel.open = true;
  panel.querySelector("[data-birthday-actions]").replaceChildren(...trial.actions.map(text => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
  panel.querySelector("[data-birthday-instruction]").textContent = trial.instruction;
  panel.querySelector("[data-birthday-question]").textContent = trial.question;
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = Boolean(month.entry?.intention);
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonthYear(state, month) {
  const panel = byId("report-month-year-practice");
  const practice = month.year_practice;
  if (panel.dataset.period !== month.period) panel.open = false;
  panel.dataset.period = month.period;
  panel.hidden = !practice;
  if (!practice) return;
  if (state.initialFocus === "report-month-year-title") panel.open = true;
  byId("report-month-year-title").textContent = `Шаг личного года · ${practice.year} · ${practice.theme}`;
  for (const field of ["formula", "action", "evidence", "question"]) {
    panel.querySelector(`[data-year-${field}]`).textContent = practice[field];
  }
  const personal = month.personal_year_step;
  panel.querySelector("[data-personal-year-step]").hidden = !personal;
  panel.querySelector("[data-personal-year-text]").textContent = personal?.text || "";
  for (const reuse of panel.querySelectorAll("[data-reuse-month-step]")) {
    reuse.hidden = Boolean(month.entry?.intention) || (reuse.dataset.reuseMonthStep === "personal-year" && !personal);
    reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
  }
}

function drawPreviousReportQuarter(state, month) {
  const blocks = state.data.review.blocks || [];
  const prior = [...blocks].reverse().find(block => block.entry && block.periods.at(-1) < month.period);
  const panel = byId("report-month-previous-quarter");
  const source = prior?.periods[0] || "";
  if (panel.dataset.source !== source) panel.open = false;
  panel.dataset.period = month.period;
  panel.dataset.source = source;
  panel.hidden = !prior;
  if (!prior) return;
  const content = byId("report-month-previous-quarter-content");
  content.replaceChildren(readingParagraph(prior.label, "muted"));
  if (prior.entry.summary) content.append(readingParagraph(`Вывод\n${prior.entry.summary}`, "practice-result-saved"));
  if (prior.entry.next_step) content.append(readingParagraph(`Следующий шаг\n${prior.entry.next_step}`, "practice-result-saved"));
  const reuse = panel.querySelector("[data-reuse-month-step]");
  reuse.hidden = !prior.reuse_step_token || Boolean(month.entry?.intention);
  reuse.disabled = state.busy || state.stale || Boolean(state.drafts.get(month.period)?.intention?.trim());
}

function drawReportMonths(state) {
  const picker = byId("report-months-period");
  const note = byId("report-months-note");
  const intention = byId("report-months-intention");
  const review = byId("report-months-review-on");
  const month = state.data?.periods.find(item => item.period === state.selected);
  const focus = byId("report-months-focus");
  focus.hidden = !month || !state.data?.focus_label;
  focus.textContent = focus.hidden ? "" : `Тема заданий · ${state.data.focus_label}`;
  byId("report-months-reload").hidden = !state.stale;
  byId("report-months-reload").disabled = state.busy;
  byId("report-months-content").hidden = !month;
  if (!month) return;
  byId("report-months-heading").textContent = state.data.additional ? "Дополнительный план" : "Месяцы отчёта";
  picker.replaceChildren(...state.data.periods.map(item =>
    new Option(item.label + (item.entry?.text ? " · есть запись" : item.entry?.intention ? " · шаг намечен" : ""), item.period)
  ));
  picker.value = month.period;
  byId("report-months-year").hidden = !state.data.year_plan;
  const starts = state.data.additional ? "с месяца подключения" : month.paired ? "с начала парного отчёта" : "с месяца выпуска";
  byId("report-months-year-label").textContent = `12 месяцев ${starts}. Для каждой сверки можно выбрать день.`;
  byId("report-months-calendar").disabled = state.calendarBusy || state.stale;
  drawUnfinishedReportMonths(state);
  drawReportMonthOverview(state);
  drawReportMonthBlocks(state);
  drawReportYearReview(state);
  drawPreviousReportQuarter(state, month);
  const reminders = state.data.reminders;
  const reminderToggle = byId("report-months-reminders-toggle");
  byId("report-months-reminders").hidden = !reminders?.enabled && !reminders?.available;
  if (reminders?.enabled || reminders?.available) {
    const from = String(reminders.from_hour).padStart(2, "0");
    const until = String(reminders.until_hour).padStart(2, "0");
    byId("report-months-reminders-time").textContent =
      `Для месяцев без итога. В день сверки с ${from}:00 до ${until}:00 · ${reminders.timezone}.`;
    reminderToggle.textContent = reminders.enabled ? "Отключить напоминания" : "Включить напоминания";
    reminderToggle.disabled = state.busy || state.stale;
  }
  byId("report-months-theme").textContent = month.title;
  byId("report-months-action").textContent = month.action;
  const source = byId("report-months-source");
  source.hidden = !state.data.year_plan;
  const origin = state.data.additional ? "Дополнительный план" : month.from_pdf ? "Месяц из PDF"
    : (month.paired ? "Продолжение парного плана" : "Продолжение личного плана");
  source.textContent = `${month.label} · ${origin}`;
  const calculations = month.calculations || [];
  const formulaList = byId("report-months-formula");
  formulaList.hidden = !calculations.length;
  formulaList.replaceChildren(...calculations.map(({label, formula}) => {
    const row = document.createElement("div");
    const name = document.createElement("dt");
    const value = document.createElement("dd");
    name.textContent = label;
    value.textContent = formula;
    row.append(name, value);
    return row;
  }));
  const questions = month.questions.map((text, index) => {
    const item = document.createElement("li");
    const person = month.people?.[index];
    if (person?.number && person.theme) {
      const heading = document.createElement("strong");
      heading.textContent = `Число месяца ${person.number} · ${person.theme}`;
      item.append(heading);
      item.append(document.createElement("br"));
    }
    item.append(text);
    return item;
  });
  byId("report-months-questions").replaceChildren(...questions);
  const invitation = byId("report-month-invitation");
  if (invitation.querySelector("textarea")?.value !== month.pair_invitation) {
    invitation.replaceChildren();
    if (month.pair_invitation) {
      const card = pairCardPreview(month.pair_invitation, "Приглашение на сверку");
      card.querySelector("textarea").rows = 7;
      invitation.append(card);
    }
  }
  intention.rows = month.year_practice ? 6 : 2;
  drawPreviousReportMonth(state, month);
  drawReportMonthFinance(state, month);
  drawReportMonthPair(state, month);
  drawReportMonthChild(state, month);
  drawReportMonthCareer(state, month);
  drawReportMonthBirthday(state, month);
  drawReportMonthYear(state, month);
  byId("report-months-intention-label").textContent = month.paired ? "Наш шаг на месяц" : "Мой шаг на месяц";
  byId("report-months-intention-hint").textContent = month.paired
    ? "Что хотите попробовать вместе? Когда сравните, что получилось?"
    : "Что хочешь попробовать? Когда проверишь, что получилось?";
  byId("report-months-label").textContent = month.paired ? "Общий итог" : "Моё наблюдение";
  byId("report-months-hint").textContent = month.paired ? "Что заметил каждый? Какой шаг хотите повторить?"
    : "Что удалось попробовать? Какой результат заметил? Что стоит повторить?";
  const draft = state.drafts.get(month.period);
  const comparing = state.comparePeriod === month.period || Boolean(draft && draft.revision !== (month.entry?.revision ?? null));
  for (const [field, editor] of [["intention", intention], ["text", note]]) {
    editor.maxLength = state.data.entry_limit;
    editor.value = draft?.[field] ?? month.entry?.[field] ?? "";
    editor.disabled = state.busy;
  }
  drawPersonalReportMonth(state, month);
  drawReportDailyObservations(state, month);
  review.min = `${month.period}-01`;
  review.max = month.default_review_on;
  review.value = draft?.review_on ?? month.entry?.review_on ?? "";
  review.disabled = state.busy;
  picker.disabled = state.busy || state.stale;
  const save = byId("report-months-save");
  save.disabled = state.busy || state.stale;
  save.textContent = comparing ? "Сохранить мой вариант" : "Сохранить запись";
  byId("report-months-delete").disabled = state.busy || state.stale;
  byId("report-months-delete").hidden = !month.entry;
  const stored = byId("report-months-saved");
  stored.hidden = !comparing;
  if (stored.hidden) stored.textContent = "";
  else {
    const saved = [
      month.entry?.intention && `Шаг · ${month.entry.intention}`,
      month.entry?.review_on && `Дата сверки · ${weekDate(month.entry.review_on, reviewDateFormat)}`,
      month.entry?.text && `Итог · ${month.entry.text}`,
    ].filter(Boolean).join("\n");
    stored.textContent = `Сохранённый вариант\n${saved || "Запись удалена."}`;
  }
  drawReportMonthComparison(state);
}

async function loadReportMonths(state) {
  state.busy = true;
  reportMonthNotice("Загружаем месяцы отчёта…");
  drawReportMonths(state);
  try {
    const query = state.selected ? `?${new URLSearchParams({period: state.selected})}` : "";
    const data = await (await request(state.path + query)).json();
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    if (state.stale) state.comparePeriod = data.selected;
    state.data = data;
    state.selected = data.selected;
    state.stale = false;
    updateReportMonthReview(state);
    reportMonthNotice("");
  } catch (error) {
    if (reportMonths === state) {
      state.stale = true;
      reportMonthNotice(error.message);
    }
  } finally {
    if (reportMonths === state) {
      state.busy = false;
      drawReportMonths(state);
      if (state.initialFocus && !state.stale) {
        byId(state.initialFocus).focus();
        state.initialFocus = null;
      }
    }
  }
}

function openReportMonths(report, period = null, onClose = null, initialFocus = null) {
  const selected = /^\d{4}-\d{2}$/.test(period || "") ? period : null;
  reportMonths = {
    path: `/reports/${report.id}/months`, report, reportId: report.id, selected, data: null,
    drafts: reportMonthDrafts.get(report.id) || new Map(),
    periodReviewDrafts: reportPeriodReviewDrafts.get(report.id) || new Map(),
    busy: false, stale: false, comparePeriod: null, calendarBusy: false, archiveBusy: false, onClose, initialFocus,
  };
  byId("report-months-heading").textContent = report.additional_month_plan ? "Дополнительный план" : "Месяцы отчёта";
  byId("report-months-title").textContent = report.title;
  byId("report-months-focus").hidden = true;
  byId("report-month-invitation").replaceChildren();
  const close = byId("report-months-close");
  const returningToReading = reportReaderDialog.open;
  close.classList.toggle("report-months-back", returningToReading);
  close.textContent = returningToReading ? "К отчёту" : "×";
  close.setAttribute("aria-label", returningToReading ? "Назад к отчёту" : "Закрыть");
  byId("report-month-week-reference").dataset.period = "";
  byId("report-month-week-reference").open = false;
  byId("report-month-birthday").open = false;
  byId("report-month-year-practice").open = false;
  byId("report-month-finance").open = false;
  byId("report-month-pair").open = false;
  byId("report-month-career").open = false;
  byId("report-month-recent").open = false;
  byId("report-month-previous").open = false;
  byId("report-month-personal").open = false;
  reportDailyPanel.open = false;
  reportDailyPanel.dataset.period = "";
  byId("report-month-review").open = false;
  byId("report-months-overview").open = false;
  byId("report-month-blocks").open = false;
  byId("report-year-review").open = false;
  byId("report-year-review").hidden = true;
  byId("report-year-review").querySelector("[data-year-review-editor]").replaceChildren();
  byId("report-year-history").open = false;
  byId("report-year-history-items").replaceChildren();
  byId("quarter-review-example").open = false;
  byId("report-month-previous-quarter").open = false;
  byId("report-month-previous-quarter").dataset.source = "";
  byId("report-month-block-items").replaceChildren();
  byId("report-months-unfinished").open = false;
  reportMonthsDialog.showModal();
  loadReportMonths(reportMonths);
}

async function saveReportMonth(remove = false) {
  const state = reportMonths;
  if (!state?.data || state.busy || state.stale) return;
  const month = state.data.periods.find(item => item.period === state.selected);
  const draft = state.drafts.get(month.period);
  const text = remove ? "" : byId("report-months-note").value;
  const intention = remove ? "" : byId("report-months-intention").value;
  const reviewOn = remove ? null : byId("report-months-review-on").value || null;
  state.busy = true;
  drawReportMonths(state);
  try {
    const response = await request(`${state.path}/${month.period}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text, intention, review_on: reviewOn, revision: month.entry?.revision || null}),
    });
    const data = await response.json();
    if (state.drafts.get(month.period) === draft) {
      state.drafts.delete(month.period);
      if (!state.drafts.size && reportMonthDrafts.get(state.reportId) === state.drafts) {
        reportMonthDrafts.delete(state.reportId);
      }
    }
    if (reportMonths !== state || !reportMonthsDialog.open) return;
    state.comparePeriod = null;
    state.data = data;
    updateReportMonthReview(state);
    const saved = data.periods.find(item => item.period === month.period);
    const message = text.trim() ? "Запись сохранена."
      : `Шаг сохранён. Сверка ${weekDate(saved.review_on, reviewDateFormat)}.`;
    reportMonthNotice(text.trim() || intention.trim() ? message : "Запись очищена.");
  } catch (error) {
    if (reportMonths === state) {
      state.stale = error.status === 409;
      reportMonthNotice(error.message);
    }
  } finally {
    if (reportMonths === state) {
      state.busy = false;
      drawReportMonths(state);
    }
  }
}

reportMonthsDialog.addEventListener("close", () => {
  if (reportMonthsDialog.open) return;
  const state = reportMonths;
  reportMonths = null;
  state?.onClose?.(state.data);
});
function openReportQuarter(period) {
  const group = byId("report-month-block-items").querySelector(`[data-review-block="${period}"]`);
  if (!group) return;
  byId("report-month-blocks").open = group.open = true;
  group.querySelector("summary").focus({preventScroll: true});
  group.scrollIntoView({block: "start"});
}
byId("report-month-previous-quarter-open").addEventListener("click", () => {
  openReportQuarter(byId("report-month-previous-quarter").dataset.source);
});
byId("report-year-review-open").addEventListener("click", () => {
  const panel = byId("report-year-review");
  panel.open = true;
  const heading = panel.querySelector("summary");
  heading.focus({preventScroll: true});
  heading.scrollIntoView({block: "center"});
});
byId("report-year-followup-form").addEventListener("input", () => {
  if (reportMonths?.data?.review.year) {
    reportMonths.followupDraft = reportYearFollowupValues(reportMonths);
    reportMonths.followupReminderNotice = "";
    drawReportYearReminder(reportMonths, reportMonths.data.review.year);
  }
});
byId("report-year-reminder-toggle").addEventListener("click", toggleReportYearReminder);
byId("report-year-followup-form").addEventListener("submit", event => {
  event.preventDefault();
  saveReportYearFollowup();
});
byId("report-year-followup-remove").addEventListener("click", () => saveReportYearFollowup(true));
byId("report-months-reminders-toggle").addEventListener("click", async () => {
  const state = reportMonths;
  const reminders = state?.data?.reminders;
  if (!reminders || state.busy || state.stale || (!reminders.enabled && !reminders.available)) return;
  state.busy = true;
  drawReportMonths(state);
  try {
    const response = await request(`${state.path}/reminders`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({enabled: !reminders.enabled}),
    });
    const updated = await response.json();
    if (reportMonths === state && reportMonthsDialog.open) {
      state.data.reminders = updated;
      reportMonthNotice(updated.enabled ? "Напоминания включены." : "Напоминания отключены.");
    }
  } catch (error) {
    if (reportMonths === state) reportMonthNotice(error.message);
  } finally {
    if (reportMonths === state) {
      state.busy = false;
      drawReportMonths(state);
    }
  }
});
async function downloadReportMonthCalendar(button, followup = false) {
  const state = reportMonths;
  if (!state?.data?.year_plan || state.calendarBusy || state.busy || state.stale) return;
  if (followup && !state.data.review.year?.followup_review) return;
  button.disabled = state.calendarBusy = true;
  try {
    const path = `${state.path}.ics${followup ? "?year_followup=1" : ""}`;
    const response = await request(path, {cache: "no-store"});
    const file = await response.blob();
    const filename = followup ? "astro-ai-year-followup.ics" : state.data.periods[0].paired
      ? "astro-ai-pair-months.ics" : "astro-ai-report-months.ics";
    if (reportMonths === state) saveBrowserFile(file, filename);
  } catch (error) {
    if (reportMonths === state) reportMonthNotice(error.message);
  } finally {
    state.calendarBusy = false;
    if (reportMonths === state) {
      byId("report-months-calendar").disabled = state.stale || state.busy;
      byId("report-year-followup-calendar").disabled = state.stale || state.busy;
    }
  }
}
byId("report-months-calendar").addEventListener("click", event => downloadReportMonthCalendar(event.currentTarget));
byId("report-year-followup-calendar").addEventListener("click", event => downloadReportMonthCalendar(event.currentTarget, true));
byId("report-month-notes-download").addEventListener("click", async event => {
  const state = reportMonths;
  if (!state?.data || byId("report-month-review").hidden || state.archiveBusy || state.busy || state.stale) return;
  const button = event.currentTarget;
  state.archiveBusy = button.disabled = true;
  try {
    const response = await request(`${state.path}.txt`, {cache: "no-store"});
    const file = await response.blob();
    if (reportMonths === state && reportMonthsDialog.open) saveBrowserFile(file, "astro-ai-report-month-notes.txt");
  } catch (error) {
    if (reportMonths === state && reportMonthsDialog.open) reportMonthNotice(error.message);
  } finally {
    state.archiveBusy = false;
    if (reportMonths === state) button.disabled = state.busy || state.stale;
  }
});
byId("report-months-period").addEventListener("change", event => selectReportMonth(event.currentTarget.value));
byId("report-months-open-upcoming").addEventListener("click", () =>
  selectReportMonth(reportMonths?.data?.review?.upcoming?.period, "report-months-theme"));
for (const [id, field] of [["report-months-note", "text"], ["report-months-intention", "intention"],
  ["report-months-review-on", "review_on"]]) {
  byId(id).addEventListener("input", event => {
    if (reportMonths?.data && reportMonths.selected) {
      const {data, drafts, selected, reportId} = reportMonths;
      const month = data.periods.find(item => item.period === selected);
      const previous = drafts.get(selected) ?? {revision: month.entry?.revision ?? null};
      drafts.set(selected, {...previous, [field]: event.currentTarget.value});
      reportMonthDrafts.set(reportId, drafts);
      if (field === "intention") {
        drawPreviousReportQuarter(reportMonths, month);
        drawPreviousReportMonth(reportMonths, month);
        drawReportMonthFinance(reportMonths, month);
        drawReportMonthPair(reportMonths, month);
        drawReportMonthChild(reportMonths, month);
        drawReportMonthCareer(reportMonths, month);
        drawReportMonthBirthday(reportMonths, month);
        drawReportMonthYear(reportMonths, month);
      } else if (field === "text") {
        drawPersonalReportMonth(reportMonths, month);
        drawReportDailyObservations(reportMonths, month);
      }
    }
  });
}
byId("report-month-personal-copy").addEventListener("click", event => {
  const state = reportMonths;
  const month = state?.data?.periods.find(item => item.period === state.selected);
  const source = month?.personal_observation;
  const editor = byId("report-months-note");
  if (!source?.draft || event.currentTarget.disabled || event.currentTarget.hidden || editor.value.trim()) return;
  editor.value = source.draft;
  editor.dispatchEvent(new Event("input"));
  reportMonthNotice("Наблюдение подставлено в черновик. Можно изменить его перед сохранением.");
  editor.focus();
});
for (const button of reportMonthsDialog.querySelectorAll("[data-reuse-month-step]")) {
  button.addEventListener("click", async () => {
    const state = reportMonths;
    const panel = button.closest("details");
    const editor = byId("report-months-intention");
    if (!state?.data || button.disabled || button.hidden || state.selected !== panel.dataset.period || editor.value.trim()) return;
    const source = state.data.periods.find(item => item.period === panel.dataset.source);
    let step = source?.entry?.intention;
    let reviewDay;
    if (panel.id === "report-month-previous-quarter") {
      step = state.data.review.blocks.find(block => block.periods[0] === panel.dataset.source
        && block.reuse_step_token)?.entry.next_step;
    }
    if (panel.id === "report-month-week-reference") {
      const week = Number(byId("report-month-source-week").value);
      step = state.data.week_references.find(item => item.week === week && item.reuse_token)?.text;
    }
    if (panel.id === "report-month-finance") step = state.data.finance_reference?.step;
    const reference = {
      "report-month-pair": "pair_reference", "report-month-support": "child_reference", "report-month-career": "career_reference",
    }[panel.id];
    if (reference) {
      const token = state.data[reference]?.reuse_token;
      const period = state.selected;
      await loadReportMonths(state);
      if (reportMonths !== state || !reportMonthsDialog.open || state.selected !== period || state.stale) return;
      const latest = state.data[reference];
      if (!latest?.can_reuse || latest.reuse_token !== token || editor.value.trim()) {
        reportMonthNotice("Сверка изменилась или шаг уже записан. Посмотри актуальные данные.");
        return;
      }
      step = latest.intention || latest.step;
      if (reference === "career_reference") reviewDay = latest.day;
    }
    if (panel.id === "report-month-birthday") {
      step = state.data.periods.find(item => item.period === state.selected)?.birthday?.step;
    }
    if (panel.id === "report-month-year-practice") {
      const month = state.data.periods.find(item => item.period === state.selected);
      step = button.dataset.reuseMonthStep === "personal-year" ? month?.personal_year_step?.text : month?.year_practice?.step;
    }
    if (!step) return;
    const dateEditor = byId("report-months-review-on");
    if (reviewDay && dateEditor.value && dateEditor.value !== reviewDay) {
      reportMonthNotice("В черновике уже выбрана другая дата. Очисти поле даты, чтобы подставить дату из сверки.");
      return;
    }
    editor.value = step;
    editor.dispatchEvent(new Event("input"));
    if (reviewDay) {
      dateEditor.value = reviewDay;
      dateEditor.dispatchEvent(new Event("input"));
      reportMonthNotice("Шаг и дата подставлены в черновик. Сохрани запись после проверки.");
    } else {
      reportMonthNotice("Шаг подставлен в черновик. Можно изменить его перед сохранением.");
    }
    editor.focus();
  });
}
byId("report-month-source-week").addEventListener("change", () => {
  const state = reportMonths;
  const month = state?.data?.periods.find(item => item.period === state.selected);
  if (month) drawPreviousReportMonth(state, month);
});
byId("report-months-form").addEventListener("submit", event => {
  event.preventDefault();
  saveReportMonth();
});
byId("report-months-delete").addEventListener("click", () => saveReportMonth(true));
byId("report-months-reload").addEventListener("click", () => {
  if (reportMonths && !reportMonths.busy) loadReportMonths(reportMonths);
});
byId("report-month-review-controls").addEventListener("change", () => {
  const state = reportMonths;
  if (!state?.data) return;
  state.reviewPair = [byId("report-month-review-first").value, byId("report-month-review-second").value];
  drawReportMonthComparison(state);
});
for (const button of reportMonthsDialog.querySelectorAll("[data-compare-month-result]")) {
  button.addEventListener("click", () => {
    const state = reportMonths;
    if (!state?.data || state.busy || state.stale) return;
    const compare = [button.dataset.source, state.selected];
    if (!compare.every(period => state.data.review.recorded.includes(period))) return;
    state.reviewPair = compare;
    drawReportMonthComparison(state);
    const review = byId("report-month-review");
    review.open = true;
    review.querySelector("summary").focus({preventScroll: true});
    review.scrollIntoView({block: "start"});
  });
}

function openMonthJournal() {
  const panel = byId("month-journal");
  panel.open = true;
  panel.querySelector("summary").focus({preventScroll: true});
  panel.scrollIntoView({block: "start"});
}

function openJournalPrompt(prompt) {
  if (!journal || journal.profileId !== prompt.profileId || journal.busy || prompt.period > journal.current) return;
  const needsLookup = !journal.ready || (prompt.period !== journal.current && !journal.entries.has(prompt.period));
  journal.prompt = prompt;
  journal.selected = prompt.period;
  journalStatus("");
  openMonthJournal();
  if (needsLookup) {
    journal.ready = false;
    loadJournal();
  } else {
    drawJournal();
  }
}

async function openDayJournalPrompt(profileId, period, prompt) {
  if (journal?.profileId === profileId && period > journal.current) await refreshAccount();
  if (byId("sky").hidden || byId("month-profile").value !== profileId) return;
  openJournalPrompt({profileId, period, ...prompt});
}

function openMonthlyPracticeJournal(cycle) {
  if (!journal || !cycle || cycle.period > journal.current) return;
  openJournalPrompt({
    profileId: journal.profileId, period: cycle.period, title: `${cycle.label} · ${cycle.theme}`,
    action: cycle.action, question: cycle.question,
  });
}

function insertJournalPrompt() {
  const editor = byId("journal-text");
  const prompt = journal?.prompt;
  if (editor.disabled || !prompt || prompt.period !== journal.selected) return;
  const question = `${prompt.title}\n${prompt.question}`;
  if (editor.value.includes(question)) {
    journalStatus(prompt.action ? "Этот шаблон уже есть в заметке." : "Этот вопрос уже есть в заметке.");
    return;
  }
  const prefix = editor.value ? editor.value + "\n\n" : "";
  const observation = prompt.evidence ? `\n${journalEvidence(prompt.evidence)}` : "";
  const promptText = prompt.action ? `${question}\n${prompt.action}${observation}\n\nЧто получилось\n` : question;
  const text = prefix + promptText + (prompt.action ? "\nЧто хочу повторить" : "");
  if (text.length > editor.maxLength) {
    journalStatus("В заметке не хватает места. Освободи несколько строк и попробуй снова.");
    return;
  }
  editor.value = text;
  editor.dispatchEvent(new Event("input"));
  journalStatus("");
  editor.focus();
  const cursor = prefix.length + promptText.length;
  editor.setSelectionRange(cursor, cursor);
}

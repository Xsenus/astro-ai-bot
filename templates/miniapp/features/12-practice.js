
function practiceStatus(message, retry = false) {
  const line = byId("report-practice-status");
  line.textContent = message;
  line.hidden = !message;
  byId("report-practice-reload").hidden = !retry;
}

function setPracticeBusy(state, busy) {
  state.busy = busy;
  practiceDialog.querySelectorAll("#report-practice-schedule input, #report-practice-content button, #report-practice-content textarea, #finance-measurements input, #pair-checkin-date").forEach(element => {
    element.disabled = busy;
  });
}

function practiceEntryEditor(state, week) {
  const editor = byId("practice-result-editor").content.firstElementChild.cloneNode(true);
  const plan = state.snapshot.plan_key;
  const key = `${plan}:${week.number}`;
  const saved = week.entry;
  const revision = saved?.revision ?? null;
  const draft = state.entryDrafts.get(key);
  const conflict = draft && draft.revision !== revision;
  const summary = editor.querySelector("summary");
  const form = editor.querySelector("form");
  const input = form.querySelector("textarea");
  const save = form.querySelector('[type="submit"]');
  const remove = form.querySelector('[type="button"]');
  const feedback = form.querySelector('[role="status"]');
  editor.id = `practice-result-${week.number}`;
  editor.open = state.openEntries.has(key) || Boolean(draft);
  summary.textContent = saved ? "Мой результат · сохранён" : "Мой результат";
  form.querySelector("label").firstChild.textContent = `Запись за неделю ${week.number}`;
  input.maxLength = state.snapshot.entry_limit;
  input.value = draft?.text ?? saved?.text ?? "";
  editor.addEventListener("toggle", () => {
    if (editor.open) state.openEntries.add(key);
    else state.openEntries.delete(key);
  });
  input.addEventListener("input", () => {
    state.entryDrafts.set(key, {
      text: input.value, revision: draft ? draft.revision : revision, plan, week: week.number, title: week.title,
    });
  });
  if (conflict) {
    const comparison = form.querySelector(".practice-result-saved");
    comparison.textContent = saved ? `Сохранённый вариант\n${saved.text}` : "Сохранённая запись удалена.";
    comparison.hidden = false;
    save.textContent = "Сохранить мой вариант";
  }
  const entry = {week: week.number, plan_key: plan, revision};
  form.addEventListener("submit", event => {
    event.preventDefault();
    savePracticeEntry(state, entry, input.value, feedback);
  });
  remove.hidden = !saved;
  remove.addEventListener("click", () => savePracticeEntry(state, entry, "", feedback));
  const message = state.entryMessage?.key === key ? state.entryMessage.text : "";
  feedback.textContent = message;
  feedback.hidden = !message;
  return editor;
}

function drawPracticeArchive(state) {
  const archive = byId("report-practice-archive");
  const feedback = byId("report-practice-archive-status");
  const previousDrafts = Array.from(state.entryDrafts.values()).filter(draft => draft.plan !== state.snapshot.plan_key);
  const entryItems = (state.snapshot.archived_entries || []).map(entry => {
    const item = document.createElement("article");
    const title = document.createElement("h3");
    title.textContent = `${entry.title} · неделя ${entry.week}`;
    const text = document.createElement("p");
    text.className = "practice-result-saved";
    text.textContent = entry.text;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "action secondary";
    remove.textContent = "Удалить запись";
    remove.addEventListener("click", () => savePracticeEntry(state, entry, "", feedback));
    item.append(title, text, remove);
    return item;
  });
  for (const draft of previousDrafts) {
    const item = document.createElement("article");
    const title = document.createElement("h3");
    title.textContent = `Черновик · ${draft.title}`;
    const text = document.createElement("p");
    text.className = "practice-result-saved";
    text.textContent = draft.text;
    item.append(title, text);
    entryItems.push(item);
  }
  byId("report-practice-archive-items").replaceChildren(...entryItems);
  archive.hidden = !entryItems.length;
  if (previousDrafts.length) archive.open = true;
  feedback.textContent = "";
}

async function savePracticeEntry(state, entry, text, feedback) {
  if (state.busy) return;
  const key = `${entry.plan_key}:${entry.week}`;
  const current = entry.plan_key === state.snapshot.plan_key;
  feedback.hidden = false;
  feedback.textContent = "Сохраняем…";
  setPracticeBusy(state, true);
  try {
    const snapshot = await (await request(`/reports/${state.report.id}/practice/${entry.week}/result`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({plan_key: entry.plan_key, revision: entry.revision, text}),
    })).json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.entryDrafts.delete(key);
    state.entryMessage = {key, text: text.trim() ? "Запись сохранена." : "Запись удалена."};
    delete state.checkinReminderMessages.pair_checkin_reminder;
    state.snapshot = snapshot;
    drawReportPractice(state);
    if (current) byId(`practice-result-${entry.week}`).querySelector("summary").focus({preventScroll: true});
    else practiceStatus(state.entryMessage.text);
  } catch (error) {
    if (reportPractice !== state || !practiceDialog.open) return;
    if (error.status === 409) {
      state.entryMessage = {key, text: error.message};
      await loadReportPractice(state);
      if (!current) practiceStatus(error.message);
    } else {
      feedback.textContent = error.message;
    }
  } finally {
    if (reportPractice === state && practiceDialog.open) setPracticeBusy(state, false);
  }
}

async function downloadPracticeAttachment(state, button, path, filename) {
  button.disabled = true;
  try {
    const blob = await (await request(`/reports/${state.report.id}/${path}`)).blob();
    if (reportPractice === state && practiceDialog.open) saveBrowserFile(blob, filename);
  } catch (error) {
    if (reportPractice === state && practiceDialog.open) practiceStatus(error.message);
  } finally {
    if (reportPractice === state && practiceDialog.open) button.disabled = state.busy;
  }
}

function downloadReportPracticeCalendar(state, button, week) {
  const path = week ? `practice-calendar.ics?week=${week}` : "practice-calendar.ics";
  const filename = week ? `astro-ai-practice-week-${week}.ics` : "astro-ai-practice.ics";
  return downloadPracticeAttachment(state, button, path, filename);
}

function drawPracticeComparison(state) {
  const {weeks, comparison_question: question} = state.snapshot;
  const comparison = byId("practice-comparison");
  const cards = byId("practice-comparison-cards");
  const recorded = weeks.filter(week => week.entry).map(week => week.number);
  const enabled = recorded.length > 1;
  if (!enabled || comparison.hidden) byId("practice-results-list").open = !enabled;
  comparison.hidden = byId("practice-results-list-heading").hidden = !enabled;
  if (!enabled) {
    cards.replaceChildren();
    return;
  }
  byId("practice-comparison-controls").hidden = recorded.length < 3;
  const compared = fillReviewChoices(recorded, state.reviewPair, byId("practice-comparison-first"),
    byId("practice-comparison-second"), number => `Неделя ${number} · ${weeks[number - 1].title}`);
  byId("practice-comparison-question").textContent = question;
  cards.replaceChildren(...compared.map(number => {
    const week = weeks[number - 1];
    const card = document.createElement("article");
    card.className = "report-practice-week";
    card.dataset.comparedWeek = number;
    const title = document.createElement("h4");
    title.textContent = `Неделя ${number} · ${week.title}`;
    card.append(title);
    if (week.starts_on) {
      const dates = document.createElement("p");
      dates.className = "muted";
      dates.textContent = `${weekDate(week.starts_on)} — ${weekDate(week.review_on)}`;
      card.append(dates);
    }
    const exercise = document.createElement("p");
    exercise.textContent = week.action;
    const prompt = document.createElement("p");
    prompt.className = "muted";
    prompt.textContent = `Что записать · ${week.result}`;
    const noteHeading = document.createElement("strong");
    noteHeading.textContent = "Моя запись";
    const note = document.createElement("p");
    note.className = "practice-result-saved";
    note.textContent = week.entry.text;
    const open = document.createElement("button");
    open.type = "button";
    open.className = "action secondary";
    open.textContent = "К записи";
    open.setAttribute("aria-label", `К записи за неделю ${number}`);
    open.addEventListener("click", () => {
      const editor = byId(`practice-result-${number}`);
      editor.open = true;
      editor.querySelector("textarea").focus();
    });
    card.append(exercise, prompt, noteHeading, note, open);
    return card;
  }));
}

byId("practice-comparison-controls").addEventListener("change", () => {
  if (!reportPractice?.snapshot) return;
  reportPractice.reviewPair = [Number(byId("practice-comparison-first").value), Number(byId("practice-comparison-second").value)];
  drawPracticeComparison(reportPractice);
});

function drawPracticeMonthContinuation(state) {
  const month = state.snapshot.month_continuation;
  const card = byId("practice-month-continuation");
  if (month && card.hidden) byId("report-practice-results").open = true;
  card.hidden = !month;
  if (!month) return;
  byId("practice-month-heading").textContent = month.period ? "Следующая сверка" : "Дневник отчёта";
  const caption = byId("practice-month-caption");
  caption.hidden = !month.period;
  caption.textContent = month.period
    ? `${month.next_title} · сверка ${shortCalendarDate.format(new Date(`${month.next_review_on}T12:00:00Z`))}`
    : "";
  byId("practice-month-action").textContent = month.action || "Посмотри прошлые упражнения и записи в дневнике.";
  byId("practice-month-prompt").hidden = !month.period;
  byId("practice-month-open").textContent = month.period
    ? (month.paired ? "Открыть месяц для двоих" : "Открыть личный месяц") : "Открыть дневник отчёта";
}

byId("practice-month-open").addEventListener("click", () => {
  const state = reportPractice;
  const month = state?.snapshot?.month_continuation;
  if (!month || state.busy) return;
  const focus = month.period && state.snapshot.weeks.some(week => week.entry)
    ? "report-month-week-reference-title" : null;
  openPracticeLinkedMonth(state, month, focus);
});

byId("pair-agreement-month").addEventListener("click", () => {
  const state = reportPractice;
  const month = state?.snapshot?.pair_month;
  if (month && !state.busy) openPracticeLinkedMonth(state, month, "report-month-pair-title");
});

byId("child-support-month").addEventListener("click", () => {
  const state = reportPractice;
  const month = state?.snapshot?.child_month;
  if (month && !state.busy) openPracticeLinkedMonth(state, month, "report-month-support-title");
});

function drawCareerCheckin(state) {
  const {career_checkin: checkin, career_month: month} = state.snapshot;
  byId("practice-career-continuation").hidden = !checkin;
  byId("practice-career-open").hidden = !month;
  if (!checkin) return;
  byId("practice-career-caption").textContent = month ? weekDate(month.next_review_on, shortCalendarDate)
    : checkin.day ? "Дата выходит за период этого отчёта."
      : "Чтобы открыть месяц сверки, запиши полную дату в поле «Дата и признак».";
}

byId("practice-career-open").addEventListener("click", () => {
  const state = reportPractice;
  const month = state?.snapshot?.career_month;
  if (month && !state.busy) openPracticeLinkedMonth(state, month, "report-month-career-title");
});

byId("report-month-career-back").addEventListener("click", () => {
  const state = reportMonths;
  if (!state || state.busy) return;
  reportMonthsDialog.close();
  if (practiceDialog.open && reportPractice?.report?.id === state.reportId) {
    const editor = byId("practice-result-4");
    if (editor) {
      reportPractice.openEntries.add(4);
      editor.open = true;
      editor.querySelector("summary")?.focus();
    }
  } else {
    showReportPractice(state.report, null, null, null, "practice-result-4");
  }
});

function openPracticeLinkedMonth(state, month, focus) {
  openReportMonths(state.report, month.period, async () => {
    if (reportPractice !== state || !practiceDialog.open) return;
    const previous = state.snapshot;
    try {
      const current = await (await request(`/reports/${state.report.id}/practice`)).json();
      if (reportPractice !== state || state.snapshot !== previous || !practiceDialog.open) return;
      state.snapshot.month_continuation = current.month_continuation;
      state.snapshot.pair_month = current.pair_month;
      state.snapshot.child_month = current.child_month;
      state.snapshot.career_checkin = current.career_checkin;
      state.snapshot.career_month = current.career_month;
      drawPracticeMonthContinuation(state);
      drawCareerCheckin(state);
      byId("pair-agreement-month").hidden = !current.pair_month;
      byId("child-support-month").hidden = !current.child_month;
    } catch (error) {
      if (reportPractice === state && practiceDialog.open) practiceStatus(error.message);
    }
  }, focus);
}

function drawPracticeRepeat(state) {
  const {snapshot} = state;
  const active = snapshot.repeat_review;
  const history = snapshot.repeat_history || [];
  const eligible = snapshot.weeks.filter(week => week.completed || week.entry || week.number === active?.week);
  if (state.repeatPlanKey !== snapshot.plan_key || state.repeatRevision !== active?.revision) {
    state.repeatPlanKey = snapshot.plan_key;
    state.repeatRevision = active?.revision;
    state.repeatWeek = active ? String(active.week) : "";
    state.repeatDay = active?.day || "";
  }
  byId("report-practice-repeat").hidden = !eligible.length && !active && !history.length;
  byId("report-practice-repeat-form").hidden = !eligible.length;
  const picker = byId("report-practice-repeat-week");
  picker.replaceChildren(...eligible.map(week => new Option(`Неделя ${week.number} · ${week.title}`, String(week.number))));
  if (eligible.some(week => String(week.number) === state.repeatWeek)) picker.value = state.repeatWeek;
  byId("report-practice-repeat-day").value = state.repeatDay;
  byId("report-practice-repeat-save").textContent = active ? "Перенести повтор" : "Запланировать повтор";
  byId("report-practice-repeat-active").hidden = !active;
  const reminder = snapshot.repeat_reminder;
  const reminderPanel = byId("report-practice-repeat-reminder");
  reminderPanel.hidden = !active || !(reminder?.available || reminder?.attempted);
  if (!reminderPanel.hidden) {
    const button = byId("report-practice-repeat-reminder-toggle");
    button.hidden = !reminder.available;
    button.disabled = state.busy;
    button.textContent = reminder.enabled ? "Отключить напоминание" : "Напомнить в Telegram";
    const from = String(reminder.from_hour).padStart(2, "0");
    const until = String(reminder.until_hour).padStart(2, "0");
    byId("report-practice-repeat-reminder-time").textContent = reminder.available
      ? `В день повтора с ${from}:00 до ${until}:00 · ${reminder.timezone}`
      : reminder.sent ? "Напоминание отправлено." : "Попытка отправки завершена.";
  }
  const original = byId("report-practice-repeat-original");
  if (active) {
    const week = snapshot.weeks[active.week - 1];
    byId("report-practice-repeat-context").textContent =
      `Неделя ${active.week} · ${active.exercise_title || week.title} · ${weekDate(active.day, shortCalendarDate)}`;
    byId("report-practice-repeat-action").textContent = active.exercise_action || week.action;
    byId("report-practice-repeat-criterion").textContent = `Что записать · ${active.exercise_criterion || week.result}`;
    original.hidden = !active.first_result;
    original.textContent = active.first_result ? `Первый результат\n${active.first_result}` : "";
  }
  byId("report-practice-repeat-result").value = state.repeatResult || "";
  byId("report-practice-repeat-status").hidden = !state.repeatMessage;
  byId("report-practice-repeat-status").textContent = state.repeatMessage || "";
  byId("report-practice-repeat-history").hidden = !history.length;
  byId("report-practice-repeat-entries").replaceChildren(...history.map((entry, index) => {
    const item = document.createElement("li");
    const details = document.createElement("details");
    details.open = index === 0;
    const title = document.createElement("summary");
    title.textContent = [`Неделя ${entry.week}`, entry.exercise_title,
      weekDate(entry.day, shortCalendarDate)].filter(Boolean).join(" · ");
    details.append(title);
    if (entry.exercise_action) {
      details.append(readingParagraph(entry.exercise_action),
        readingParagraph(`Что записать · ${entry.exercise_criterion}`, "muted"));
    }
    if (entry.first_result) {
      details.append(readingParagraph("Первый результат", "muted"),
        readingParagraph(entry.first_result, "practice-result-saved"));
    }
    details.append(readingParagraph("Результат повтора", "muted"), readingParagraph(entry.result, "practice-result-saved"));
    item.append(details);
    return item;
  }));
}

function drawPracticeResults(state) {
  const {snapshot} = state;
  const eligible = snapshot.weeks.filter(week => week.completed || week.entry);
  byId("report-practice-results").hidden = !snapshot.has_results;
  drawPracticeMonthContinuation(state);
  drawCareerCheckin(state);
  byId("report-practice-export-archive").hidden = !snapshot.archived_entries?.length;
  drawPracticeRepeat(state);
  byId("report-practice-result-items").replaceChildren(...eligible.map(week => {
    const item = document.createElement("li");
    const label = document.createElement("p");
    label.className = "muted";
    label.textContent = `Неделя ${week.number} · ${week.completed ? "выполнено" : "ещё открыта"}`;
    const title = document.createElement("h4");
    title.textContent = week.title;
    item.append(label, title);
    if (week.entry) {
      const note = document.createElement("p");
      note.className = "practice-result-saved";
      note.textContent = week.entry.text;
      item.append(note);
    }
    return item;
  }));
  drawPracticeComparison(state);
}

function financePeriod(calendar) {
  return `${weekDate(calendar.start_date, shortCalendarDate)} — ${weekDate(calendar.end_date, shortCalendarDate)} · ${calendar.timezone}`;
}

function appendFinanceRepeat(container, day, target) {
  const label = `Предыдущая сверка · ${weekDate(day, shortCalendarDate)}`;
  if (!target) {
    container.append(readingParagraph(label, "muted"));
    return;
  }
  const link = document.createElement("a");
  link.href = `#${target}`;
  link.textContent = label;
  link.addEventListener("click", event => {
    event.preventDefault();
    const card = byId(target);
    card?.focus({preventScroll: true});
    card?.scrollIntoView({block: "center"});
  });
  container.append(link);
}

function financeEventItem(event, {collapseCalculation = false, previousTarget = null} = {}) {
  const item = document.createElement("li");
  const day = document.createElement("time");
  day.dateTime = event.day;
  day.textContent = weekDate(event.day, shortCalendarDate);
  const topic = document.createElement("h4");
  topic.textContent = event.topic;
  item.append(day, topic);
  if (event.repeat_of) appendFinanceRepeat(item, event.repeat_of, previousTarget);
  if (!collapseCalculation) appendTransitDetails(item, event.transit_details);
  item.append(readingParagraph(event.question));
  if (event.measure) item.append(readingParagraph(event.measure));
  if (collapseCalculation && event.transit_details) {
    const calculation = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Как рассчитана дата";
    calculation.append(summary);
    appendTransitDetails(calculation, event.transit_details);
    item.append(calculation);
  }
  return item;
}

function drawPracticeFinance(calendar, selectedDay) {
  const section = byId("report-practice-finance");
  section.hidden = !calendar;
  if (!calendar) {
    byId("report-practice-finance-details").open = false;
    byId("report-practice-finance-list").replaceChildren();
    return;
  }
  byId("report-practice-finance-range").textContent = financePeriod(calendar);
  byId("report-practice-finance-list").replaceChildren(...calendar.events.map(event => {
    const item = financeEventItem(event, {previousTarget: `finance-review-${event.repeat_of}`});
    item.id = `finance-review-${event.day}`;
    item.classList.toggle("finance-date-selected", event.day === selectedDay);
    item.tabIndex = -1;
    if (event.recorded) item.append(readingParagraph("Запись сохранена", "muted"));
    if (event.week) {
      const note = document.createElement("button");
      note.type = "button";
      note.className = "action secondary";
      note.textContent = event.recorded ? "Открыть запись" : "Записать наблюдение";
      note.setAttribute("aria-label", `${note.textContent} · ${event.topic} · неделя ${event.week}`);
      note.addEventListener("click", () => {
        if (event.recorded && !reportPractice.busy) {
          const editor = byId(`practice-result-${event.week}`);
          editor.open = true;
          editor.querySelector("textarea").focus();
        } else if (!event.recorded) insertPracticeTemplate(event);
      });
      item.append(note);
    }
    return item;
  }));
}

function openFinanceWorksheet() {
  const worksheet = byId("finance-worksheet");
  worksheet.open = true;
  worksheet.scrollIntoView({block: "start"});
  worksheet.querySelector("summary").focus({preventScroll: true});
}

function drawFinanceNoteComparison(state, notes) {
  const panel = byId("finance-note-compare");
  panel.replaceChildren();
  const byTopic = new Map();
  for (const note of notes) {
    if (!byTopic.has(note.topic)) byTopic.set(note.topic, []);
    byTopic.get(note.topic).push(note.day);
  }
  const available = [...byTopic].filter(([, days]) => days.length >= 2);
  if (!available.length) return;

  const editor = byId("finance-note-compare-template").content.firstElementChild.cloneNode(true);
  const form = editor.querySelector("form");
  const {topic, first, second} = form.elements;
  const submit = form.querySelector("button");
  const notice = editor.querySelector("[role=status]");
  const cards = editor.querySelector(".solar-review-comparison");
  const question = editor.querySelector("[data-compare-question]");
  topic.replaceChildren(...available.map(([name]) => new Option(name, name)));
  function updateDates(reset = false) {
    const days = [...byTopic.get(topic.value)].reverse();
    const selected = reset ? days.slice(-2) : [first.value, second.value];
    fillReviewChoices(days, selected, first, second, day => weekDate(day, shortCalendarDate));
    cards.replaceChildren();
    question.hidden = true;
    notice.textContent = "";
  }
  topic.addEventListener("change", () => updateDates(true));
  first.addEventListener("change", () => updateDates());
  second.addEventListener("change", () => updateDates());
  updateDates(true);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled || reportPractice !== state) return;
    const query = new URLSearchParams(new FormData(form)).toString();
    const stillSelected = () => form.isConnected && reportPractice === state && practiceDialog.open
      && query === new URLSearchParams(new FormData(form)).toString();
    submit.disabled = true;
    notice.textContent = "Загружаем итоги…";
    cards.replaceChildren();
    question.hidden = true;
    try {
      const data = await (await request(`/reports/${state.report.id}/practice/finance-compare?${query}`)).json();
      if (!stillSelected()) return;
      const result = data.entries.map(note => {
        const card = document.createElement("article");
        card.className = "report-practice-week";
        card.dataset.financeCompareDate = note.day;
        const title = document.createElement("h4");
        const day = weekDate(note.day, shortCalendarDate);
        title.textContent = day;
        const link = document.createElement("button");
        link.type = "button";
        link.className = "action secondary";
        link.textContent = `Открыть итог за ${day}`;
        link.addEventListener("click", () => loadCurrentFinance(state, {startOn: note.start_on, day: note.day}));
        card.append(title, readingParagraph(note.text, "practice-result-saved"), link);
        return card;
      });
      cards.replaceChildren(...result);
      question.textContent = data.question;
      question.hidden = false;
      notice.textContent = "";
    } catch (error) {
      if (stillSelected()) notice.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });
  panel.append(editor);
}

function drawFinanceNoteHistory(state, notes) {
  const history = byId("finance-note-history");
  history.hidden = !notes.length;
  history.querySelector("ul").replaceChildren(...notes.map(note => {
    const row = document.createElement("li");
    const link = document.createElement("button");
    link.type = "button";
    link.className = "action secondary";
    link.textContent = `${weekDate(note.day, shortCalendarDate)} · ${note.topic}`;
    link.addEventListener("click", () => loadCurrentFinance(state, {startOn: note.start_on, day: note.day}));
    row.append(link);
    return row;
  }));
  drawFinanceNoteComparison(state, notes);
}

function drawFinancePreviousNote(panel, previous) {
  panel.hidden = !previous;
  if (!previous) panel.open = false;
  panel.querySelector("summary").textContent = previous ? `Прошлый итог · ${weekDate(previous.day, shortCalendarDate)}` : "";
  panel.querySelector("[data-finance-previous-text]").textContent = previous?.text || "";
  panel.querySelector("[data-finance-previous-question]").textContent = previous?.question || "";
}

function financeDateNoteEditor(state, startOn, event) {
  const editor = byId("finance-date-note").content.firstElementChild.cloneNode(true);
  const field = editor.querySelector("textarea");
  const button = editor.querySelector("button");
  const notice = editor.querySelector("[role=status]");
  const summary = editor.querySelector("summary");
  const stored = editor.querySelector("[data-current-note]");
  const loadButton = byId("finance-current-load");
  let revision = event.note?.revision || null;
  field.setAttribute("aria-label", `Итог за ${weekDate(event.day, shortCalendarDate)}`);
  field.value = event.note?.text || "";
  if (event.note) summary.textContent = "Мой итог";
  editor.querySelector("form").addEventListener("submit", async save => {
    save.preventDefault();
    if (reportPractice !== state || button.disabled || loadButton.disabled) return;
    button.disabled = field.readOnly = loadButton.disabled = true;
    const text = field.value.trim();
    notice.textContent = "Сохраняем…";
    try {
      const path = `/reports/${state.report.id}/practice/finance-current/${event.day}`;
      const result = await request(path, {method: "PUT", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text, revision, start_on: startOn})});
      const {note, note_history, previous_notes} = await result.json();
      revision = note?.revision || null;
      field.value = note?.text || "";
      summary.textContent = note ? "Мой итог" : "Записать итог";
      stored.hidden = true;
      button.textContent = "Сохранить итог";
      notice.textContent = note ? "Итог сохранён." : "Запись очищена.";
      if (reportPractice === state && practiceDialog.open) {
        for (const panel of byId("finance-current-events").querySelectorAll("[data-finance-previous-day]")) {
          drawFinancePreviousNote(panel, previous_notes?.[panel.dataset.financePreviousDay]);
        }
        drawFinanceNoteHistory(state, note_history);
      }
    } catch (error) {
      notice.textContent = error.message;
      if (error.status === 409) {
        revision = error.financeNote?.revision || null;
        stored.textContent = error.financeNote?.text || "Сохранённая запись удалена.";
        stored.hidden = false;
        button.textContent = "Сохранить мой вариант";
      }
    } finally {
      button.disabled = field.readOnly = false;
      if (reportPractice === state) loadButton.disabled = false;
    }
  });
  return editor;
}

async function loadCurrentFinance(state, target = null) {
  const button = byId("finance-current-load");
  if (!state?.snapshot?.finance_current_available || button.disabled) return;
  const status = byId("finance-current-status");
  const events = byId("finance-current-events");
  const download = byId("finance-current-download");
  const worksheet = byId("finance-current-worksheet");
  button.disabled = true;
  byId("finance-current-title").textContent = target ? "Финансовые даты периода" : "Ближайшие 30 дней";
  status.textContent = "Рассчитываем даты…";
  events.hidden = download.hidden = worksheet.hidden = true;
  byId("finance-note-history").hidden = true;
  byId("finance-note-compare").replaceChildren();
  try {
    const query = target ? `?${new URLSearchParams({start_on: target.startOn})}` : "";
    const calendar = await (await request(`/reports/${state.report.id}/practice/finance-current${query}`)).json();
    if (reportPractice !== state || !practiceDialog.open) return;
    status.textContent = financePeriod(calendar);
    if (!calendar.events.length) status.textContent += ". На этот период подходящих аспектов нет.";
    let selected;
    const visibleDays = new Set(calendar.events.map(event => event.day));
    events.replaceChildren(...calendar.events.map(event => {
      const previousTarget = visibleDays.has(event.repeat_of) ? `finance-current-card-${event.repeat_of}` : null;
      const item = financeEventItem(event, {collapseCalculation: true, previousTarget});
      item.id = `finance-current-card-${event.day}`;
      item.tabIndex = -1;
      if (!event.published) {
        const previous = byId("finance-previous-note").content.firstElementChild.cloneNode(true);
        previous.dataset.financePreviousDay = event.day;
        drawFinancePreviousNote(previous, event.previous_note);
        const editor = financeDateNoteEditor(state, calendar.start_date, event);
        editor.open = target?.day === event.day;
        item.append(previous, editor);
      }
      if (target?.day === event.day) {
        selected = item;
        item.classList.add("finance-date-selected");
        if (state.snapshot.finance_worksheet) {
          const action = document.createElement("button");
          action.type = "button";
          action.className = "action secondary";
          action.textContent = "Открыть свои замеры";
          action.addEventListener("click", openFinanceWorksheet);
          item.append(action);
        }
      }
      return item;
    }));
    events.hidden = !calendar.events.length;
    download.dataset.startOn = calendar.start_date;
    download.hidden = !calendar.events.length;
    worksheet.hidden = !state.snapshot.finance_worksheet || Boolean(selected);
    drawFinanceNoteHistory(state, calendar.note_history);
    if (selected) {
      selected.scrollIntoView({block: "start"});
      selected.focus({preventScroll: true});
    } else if (target) {
      status.textContent += " Упражнение с этой датой недоступно.";
    }
  } catch (error) {
    if (reportPractice === state && practiceDialog.open) status.textContent = error.message;
  } finally {
    if (reportPractice === state) button.disabled = false;
  }
}

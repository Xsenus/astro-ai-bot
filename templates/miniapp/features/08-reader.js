
function orderHistoryStatus(text) {
  const hint = byId("order-history-status");
  hint.textContent = text;
  hint.hidden = !text;
}

function readReportButton(reportId, title) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "action secondary";
  button.textContent = "Читать";
  button.dataset.reportReading = reportId;
  button.setAttribute("aria-label", `Читать отчёт «${title}»`);
  button.addEventListener("click", () => openReportReading(reportId, title));
  return button;
}

async function refreshReadingQueue() {
  readingQueueRequest?.abort();
  const pending = new AbortController();
  readingQueueRequest = pending;
  try {
    const response = await request("/reading-queue", {signal: pending.signal, cache: "no-store"});
    const {items} = await response.json();
    if (pending.signal.aborted || byId("library").hidden || selectedOrderId !== null) return;
    const section = byId("reading-queue");
    const focused = document.activeElement?.dataset.readingQueue;
    const rows = items.map(item => {
      const row = document.createElement("li");
      const detail = document.createElement("div");
      const description = [item.title, item.profile_name].filter(Boolean).join(" · ");
      const chapter = document.createElement("h3");
      chapter.textContent = item.chapter;
      detail.append(readingParagraph(description), chapter,
        readingParagraph(`Глава ${item.number} из ${item.total} · заказ №${item.order_id}`));
      const open = document.createElement("button");
      open.className = "action secondary";
      open.type = "button";
      open.textContent = "Продолжить";
      open.dataset.readingQueue = item.report_id;
      open.setAttribute("aria-label", `Продолжить чтение «${item.chapter}» · ${description} · заказ №${item.order_id}`);
      open.addEventListener("click", () => openReportReading(item.report_id, item.title));
      row.append(detail, open);
      return row;
    });
    byId("reading-queue-items").replaceChildren(...rows);
    section.hidden = !rows.length;
    if (focused) {
      const button = rows.map(row => row.lastElementChild).find(item => item.dataset.readingQueue === focused);
      (button || byId(section.hidden ? "library-heading" : "reading-queue-heading")).focus({preventScroll: true});
    }
  } catch (error) {
    if (error.status === 401 && !pending.signal.aborted) byId("reading-queue").hidden = true;
  } finally {
    if (readingQueueRequest === pending) readingQueueRequest = null;
  }
}

function reportReadingStatus(message) {
  const status = byId("report-reading-status");
  status.textContent = message;
  status.hidden = !message;
}

function readingParagraph(text, className = "") {
  const paragraph = document.createElement("p");
  paragraph.className = className;
  paragraph.textContent = text;
  return paragraph;
}

function storeReadingHouseNote(state, key, entry) {
  const previous = state.reading.house_notes[key];
  if (previous?.revision !== entry?.revision) markChartArchiveDirty();
  state.houseDrafts.delete(key);
  if (entry) state.reading.house_notes[key] = entry;
  else delete state.reading.house_notes[key];
  if (reportReading === state) drawReadingHouseNotes(state);
  const previousReview = previous?.initial && !previous.follow_up ? previous.review_on || "" : null;
  const nextReview = entry?.initial && !entry.follow_up ? entry.review_on || "" : null;
  if (previousReview !== nextReview) {
    if (accountRequest) accountRequest.then(refreshAccount);
    else refreshAccount();
  }
}

async function saveReadingHouseNote(state, key) {
  const {id} = state.reading.report;
  if (reportHouseNoteWrites.has(id)) throw new Error("Подожди, пока сохранится предыдущее наблюдение.");
  const draft = state.houseDrafts.get(key) || state.reading.house_notes[key] || {initial: "", follow_up: "", revision: null};
  const saving = request(`/reports/${id}/reading-house-notes/${key}`, {
    method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(draft),
  }).then(response => response.json());
  reportHouseNoteWrites.set(id, saving);
  try {
    const {house_note: note, house_reminder: reminder} = await saving;
    const reminders = state.reading.house_reminders ??= {};
    if (reminder) reminders[key] = reminder;
    else delete reminders[key];
    storeReadingHouseNote(state, key, note);
    return note;
  } finally {
    reportHouseNoteWrites.delete(id);
  }
}

function readingChartView(state) {
  const container = byId("report-reading-chart-content");
  const bookmarks = {
    info(key) {
      return {
        saved: state.reading.bookmarks.includes(key),
        pending: reportBookmarkWrites.has(state.reading.report.id),
        message: state.houseBookmarkStatus?.key === key ? state.houseBookmarkStatus.message : "",
      };
    },
    toggle: key => toggleReadingBookmark(key),
  };
  const notes = state.reading.house_notes && {
    entry: key => state.houseDrafts.get(key) || state.reading.house_notes[key],
    scheduled(key) {
      const note = state.reading.house_notes[key];
      return note?.initial && !note.follow_up ? note.review_on : null;
    },
    reminder: key => state.reading.house_reminders?.[key],
    async toggleReminder(key, day, enabled) {
      const response = await request(`/reports/${state.reading.report.id}/reading-house-notes/${key}/reminder`, {
        method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({review_on: day, enabled}),
      });
      const {house_reminder: reminder} = await response.json();
      const note = state.reading.house_notes[key];
      if (note?.review_on === day && !note.follow_up) (state.reading.house_reminders ??= {})[key] = reminder;
      return reminder;
    },
    edit(key, text) {
      state.houseDrafts.set(key, {...text, revision: state.reading.house_notes[key]?.revision ?? null});
    },
    save: key => saveReadingHouseNote(state, key),
    async calendar(key) {
      const response = await request(`/reports/${state.reading.report.id}/reading-house-notes/${key}/review.ics`, {cache: "no-store"});
      saveBrowserFile(await response.blob(), "astro-ai-house-review.ics");
    },
    refresh: (key, entry) => storeReadingHouseNote(state, key, entry),
  };
  const aspectNotes = state.reading.aspect_notes && {
    entries: state.reading.aspect_notes,
    reminder: key => state.reading.aspect_reminders?.[key],
    async toggleReminder(key, day, enabled) {
      const response = await request(`/reports/${state.reading.report.id}/reading-aspect-notes/${key}/reminder`, {
        method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({review_on: day, enabled}),
      });
      const {aspect_reminder: reminder} = await response.json();
      (state.reading.aspect_reminders ??= {})[key] = reminder;
      return reminder;
    },
    downloadCalendar(key) {
      const query = new URLSearchParams({report_id: state.reading.report.id, aspect: key});
      return downloadAspectReviewCalendar(`?${query}`, state.controller.signal);
    },
    async save(key, draft) {
      const reportId = state.reading.report.id;
      const previousRevision = state.reading.aspect_notes[key]?.revision;
      const response = await request(`/reports/${reportId}/reading-aspect-notes/${key}`, {
        method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(draft),
      }).catch(error => {
        if ("aspectReminder" in error) (state.reading.aspect_reminders ??= {})[key] = error.aspectReminder;
        throw error;
      });
      const {aspect_note: note, aspect_review: review, aspect_reminder: reminder} = await response.json();
      (state.reading.aspect_reminders ??= {})[key] = reminder;
      if (note) state.reading.aspect_notes[key] = note;
      else delete state.reading.aspect_notes[key];
      if (previousRevision !== note?.revision) markChartArchiveDirty();
      const queueKey = `${reportId}:${key}`;
      aspectReviewVersion += 1;
      if (review) aspectReviews.set(queueKey, review);
      else aspectReviews.delete(queueKey);
      drawPracticeQueue();
      return note;
    },
  };
  return state.chartView ??= window.renderChartReview(container, state.reading.charts, [], {
    bookmarks, notes, aspectNotes, relationshipWheel: state.reading.relationship_wheel,
  });
}

function drawReadingHouseNotes(state) {
  const panel = byId("report-reading-house-notes");
  const chartPanel = byId("report-reading-chart");
  const list = byId("report-reading-house-notes-list");
  const charts = chartPanel.hidden ? [] : state.reading.charts;
  list.replaceChildren();
  charts?.forEach((chart, index) => {
    for (const house of chart.houses || []) {
      if (!state.reading.house_notes?.[house.bookmark_key]) continue;
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "action secondary";
      button.textContent = `${chart.title} · дом ${house.number} · ${house.theme}`;
      button.addEventListener("click", () => {
        panel.open = false;
        chartPanel.open = true;
        readingChartView(state).openHouse(index, house.number, true);
      });
      item.append(button);
      list.append(item);
    }
  });
  panel.hidden = list.childElementCount === 0;
}

function drawReadingBookmarks(state) {
  const {chapters, bookmarks} = state.reading;
  const toggle = byId("report-reading-bookmark");
  const panel = byId("report-reading-bookmarks");
  toggle.hidden = !Array.isArray(bookmarks);
  if (toggle.hidden) {
    panel.hidden = true;
    return;
  }
  const keys = new Set(bookmarks);
  const saved = keys.has(chapters[state.index].key);
  toggle.textContent = saved ? "Убрать закладку" : "Добавить закладку";
  toggle.dataset.saved = String(saved);
  toggle.disabled = reportBookmarkWrites.has(state.reading.report.id);
  const list = byId("report-reading-bookmarks-list");
  list.replaceChildren();
  function addBookmark(label, open) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = label;
    button.addEventListener("click", () => {
      panel.open = false;
      open();
    });
    item.append(button);
    list.append(item);
  }
  chapters.forEach((chapter, index) => {
    if (keys.has(chapter.key)) addBookmark(chapter.heading, () => navigateReadingChapter(index));
  });
  const chartPanel = byId("report-reading-chart");
  const charts = chartPanel.hidden ? [] : state.reading.charts;
  charts?.forEach((chart, index) => {
    for (const house of chart.houses || []) {
      if (!keys.has(house.bookmark_key)) continue;
      addBookmark(`${chart.title} · дом ${house.number} · ${house.theme}`, () => {
        chartPanel.open = true;
        readingChartView(state).openHouse(index, house.number);
      });
    }
  });
  panel.hidden = list.childElementCount === 0;
  byId("report-reading-bookmarks-label").textContent = `Мои закладки · ${list.childElementCount}`;
  state.chartView?.refreshBookmark();
}

function readingBookmarkStatus(message) {
  const hint = byId("report-reading-bookmark-status");
  hint.textContent = message;
  hint.hidden = !message;
}

async function toggleReadingBookmark(houseKey = null) {
  const state = reportReading;
  const reading = state?.reading;
  if (!Array.isArray(reading?.bookmarks) || reportBookmarkWrites.has(reading.report.id)) return;
  const reportId = reading.report.id;
  const key = houseKey ?? reading.chapters[state.index].key;
  const bookmark = !reading.bookmarks.includes(key);
  function status(message) {
    if (reportReading !== state) return;
    if (houseKey) state.houseBookmarkStatus = {key, message};
    else readingBookmarkStatus(message);
  }
  const saving = request(`/reports/${reportId}/reading-bookmarks/${key}`, {
    method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({bookmark}),
  }).then(response => response.json());
  reportBookmarkWrites.set(reportId, saving);
  state.houseBookmarkStatus = null;
  readingBookmarkStatus("");
  status("Обновляем закладки…");
  drawReadingBookmarks(state);
  try {
    reading.bookmarks = (await saving).bookmarks;
    status(bookmark ? "Закладка сохранена." : "Закладка удалена.");
  } catch (error) {
    status(error.message);
  } finally {
    reportBookmarkWrites.delete(reportId);
    if (reportReading === state) drawReadingBookmarks(state);
  }
}

function openReadingMonth(period, trigger, focus = null) {
  const state = reportReading;
  if (!state?.reading?.month_journal || reportMonthsDialog.open) return;
  openReportMonths(state.reading.report, period, data => {
    if (reportReading !== state || !reportReaderDialog.open) return;
    const dates = state.reading.month_journal.review_dates;
    if (dates && data) {
      for (const month of data.periods) {
        if (dates[month.period]) dates[month.period] = month.review_on;
      }
      for (const time of byId("report-reading-body").querySelectorAll("[data-reading-review-period]")) {
        drawReadingMonthDate(time, dates[time.dataset.readingReviewPeriod]);
      }
    }
    trigger.focus({preventScroll: true});
  }, focus);
}

function drawReadingMonthDate(time, day) {
  time.dateTime = day;
  time.textContent = `Сверка ${weekDate(day, reviewDateFormat)}`;
}

function openReadingPractice(section, trigger, financeDay = null, noteTemplate = null) {
  const state = reportReading;
  if (!state?.reading?.has_practice || practiceDialog.open) return;
  const {report} = state.reading;
  const entry = reportPractices.get(report.id);
  showReportPractice(entry?.report || report, entry?.updateSummary, entry?.summary, trigger,
    section, financeDay, noteTemplate);
}

function drawReadingFirstStep(state) {
  const feedback = state.reading.first_step_feedback;
  const panel = byId("report-first-step");
  panel.hidden = !feedback;
  if (!feedback) return;
  const choices = byId("report-first-step-choices");
  const active = choices.contains(document.activeElement) ? document.activeElement.dataset.firstStepAnswer : null;
  byId("report-first-step-title").textContent = feedback.question;
  const buttons = Object.entries(feedback.choices);
  if (feedback.answer) buttons.push(["clear", "Убрать ответ"]);
  choices.replaceChildren(...buttons.map(([answer, label]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.dataset.firstStepAnswer = answer;
    const selected = feedback.answer === answer;
    if (answer !== "clear") button.setAttribute("aria-pressed", String(selected));
    button.textContent = selected ? "✓ " + label : label;
    return button;
  }));
  if (active) {
    const focus = [...choices.children].find(button => button.dataset.firstStepAnswer === active);
    (focus || choices.firstElementChild)?.focus({preventScroll: true});
  }
  const help = byId("report-first-step-help");
  help.textContent = feedback.answer === "example" ? "Пример. " + feedback.message : feedback.message || "";
  help.hidden = !feedback.message;
  byId("report-first-step-open").textContent = feedback.action;
  byId("report-first-step-open").hidden = !feedback.answer;
}

async function saveReadingFirstStep(state, answer) {
  if (!state?.reading?.first_step_feedback || state.firstStepBusy) return;
  state.firstStepBusy = true;
  const choices = byId("report-first-step-choices");
  for (const button of choices.children) button.disabled = true;
  const status = byId("report-first-step-status");
  status.hidden = false;
  status.textContent = "Сохраняем ответ…";
  try {
    const response = await request(`/reports/${state.reading.report.id}/reading-first-step`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({answer: answer === "clear" ? null : answer}),
    });
    const feedback = await response.json();
    if (reportReading !== state || !reportReaderDialog.open) return;
    state.reading.first_step_feedback = feedback;
    drawReadingFirstStep(state);
    status.textContent = answer === "clear" ? "Ответ убран." : "Ответ сохранён.";
  } catch (error) {
    if (reportReading === state && reportReaderDialog.open) status.textContent = error.message;
  } finally {
    state.firstStepBusy = false;
    if (reportReading === state) for (const button of choices.children) button.disabled = false;
  }
}

function appendReadingBullets(container, bullets) {
  if (!bullets?.length) return;
  const list = document.createElement("ul");
  for (const text of bullets) {
    const item = document.createElement("li");
    item.textContent = text;
    list.append(item);
  }
  container.append(list);
}

function pairCardPreview(text, title = null) {
  const card = byId("pair-card-preview").content.firstElementChild.cloneNode(true);
  const field = card.querySelector("textarea");
  if (title) {
    card.querySelector("summary").textContent = title;
    field.setAttribute("aria-label", `Текст карточки для партнёра · ${title}`);
  }
  field.value = text;
  if (typeof enablePairCardCopy === "function") enablePairCardCopy(card);
  return card;
}

function setupReadingMonthPicker(state) {
  const journal = state.reading.month_journal;
  state.monthChapters = new Map();
  if (journal) {
    const periods = new Set(journal.periods);
    state.reading.chapters.forEach((chapter, index) => {
      for (const entry of chapter.entries || []) {
        if (!entry.birthday_trial && !entry.year_practice && periods.has(entry.month_period)) {
          state.monthChapters.set(entry.month_period, {index, entry});
        }
      }
    });
  }
  byId("report-reading-month-caption").textContent = journal?.paired ? "Месяц для двоих" : "Личный месяц";
  byId("report-reading-month-label").hidden = !state.monthChapters.size;
  byId("report-reading-month").replaceChildren(
    new Option("Выбрать месяц", ""),
    ...Array.from(state.monthChapters, ([period, {entry}]) => new Option(entry.month_label || entry.heading, period)),
  );
}

function drawReadingChapter(index, focusHeading = false) {
  const state = reportReading;
  const chapter = state?.reading?.chapters[index];
  if (!chapter) return;
  state.index = index;
  byId("report-reading-chapter").value = String(index);
  byId("report-reading-month").value = "";
  const unit = state.samplePdf ? "Фрагмент" : "Глава";
  byId("report-reading-position").textContent = `${unit} ${index + 1} из ${state.reading.chapters.length}`;
  drawReadingBookmarks(state);
  const heading = byId("report-reading-heading");
  heading.textContent = chapter.heading;
  const body = byId("report-reading-body");
  body.replaceChildren(...chapter.paragraphs.map(text => readingParagraph(text)));
  appendReadingBullets(body, chapter.bullets);
  for (const entry of chapter.entries || []) {
    const tile = document.createElement("section");
    tile.className = "reading-entry";
    const title = document.createElement("h4");
    title.textContent = entry.heading;
    tile.append(title);
    if (entry.finance_day) {
      tile.id = `reading-finance-${entry.finance_day}`;
      tile.tabIndex = -1;
    }
    if (entry.repeat_of) appendFinanceRepeat(tile, entry.repeat_of, `reading-finance-${entry.repeat_of}`);
    if (entry.month_period?.endsWith("-01") && entry.year_formula) {
      const label = entry.year_from_snapshot ? "Год по сохранённому числу" : "Личный год";
      tile.append(readingParagraph(`${label} · ${entry.year_formula}`, "muted"));
    }
    if (entry.formula) tile.append(readingParagraph(entry.month_label ? `Личный месяц · ${entry.formula}` : entry.formula, "muted"));
    if (entry.calculation_detail) tile.append(readingParagraph(entry.calculation_detail, "muted"));
    tile.append(...entry.paragraphs.map(text => readingParagraph(text)));
    if (state.monthChapters.get(entry.month_period)?.entry === entry) {
      tile.dataset.readingMonthCard = entry.month_period;
      title.tabIndex = -1;
      const day = state.reading.month_journal.review_dates?.[entry.month_period];
      if (day) {
        const time = document.createElement("time");
        time.className = "muted";
        time.dataset.readingReviewPeriod = entry.month_period;
        drawReadingMonthDate(time, day);
        tile.append(time);
      }
    }
    if (entry.question) tile.append(readingParagraph(entry.question, "reading-question"));
    appendTransitDetails(tile, entry.transit_details);
    for (const person of entry.people || []) {
      const block = document.createElement("div");
      block.className = "reading-month-person";
      const who = document.createElement("h5");
      who.textContent = [person.label, person.number, person.theme].filter(Boolean).join(" · ");
      block.append(who);
      if (entry.month_period?.endsWith("-01") && person.year_formula) {
        const label = person.year_from_snapshot ? "Год по сохранённому числу" : "Личный год";
        block.append(readingParagraph(`${label} · ${person.year_formula}`, "muted"));
      }
      if (person.formula) block.append(readingParagraph(person.formula, "muted"));
      block.append(readingParagraph(person.question, "reading-question"));
      tile.append(block);
    }
    appendReadingBullets(tile, entry.bullets);
    if (state.reading.has_solar_months && Number.isInteger(entry.solar_period)) {
      const button = document.createElement("button");
      button.className = "action secondary reading-month-link";
      button.type = "button";
      button.textContent = "К своей сверке";
      button.setAttribute("aria-label", `К своей сверке · ${entry.heading}`);
      button.addEventListener("click", () =>
        openSolarJournal(state.reading.report, entry.solar_period, button));
      tile.append(button);
    }
    if (state.reading.month_journal?.periods.includes(entry.month_period)) {
      const button = document.createElement("button");
      button.className = "action secondary reading-month-link";
      button.type = "button";
      let focus = null;
      button.textContent = "Открыть запись";
      if (entry.birthday_trial) {
        button.textContent = "Открыть пробу";
        focus = "report-month-birthday-title";
      } else if (entry.year_practice) {
        button.textContent = "К шагу личного года";
        focus = "report-month-year-title";
      }
      button.setAttribute("aria-label", `${button.textContent} · ${entry.heading}`);
      button.dataset.readingMonth = entry.month_period;
      button.addEventListener("click", () => openReadingMonth(entry.month_period, button, focus));
      const actions = document.createElement("div");
      actions.className = "report-actions";
      actions.append(button);
      const previous = state.monthChapters.get(entry.previous_month);
      if (previous) {
        const repeat = document.createElement("button");
        repeat.className = "action secondary reading-month-link";
        repeat.type = "button";
        repeat.textContent = "К предыдущей пробе";
        repeat.setAttribute("aria-label", `К предыдущей пробе · ${previous.entry.month_label}`);
        repeat.addEventListener("click", () => navigateReadingMonth(entry.previous_month));
        actions.append(repeat);
      }
      tile.append(actions);
    }
    if (state.reading.has_practice && (entry.finance_day || Number.isInteger(entry.practice_week))) {
      const button = document.createElement("button");
      button.className = "action secondary reading-month-link";
      button.type = "button";
      const exercise = entry.practice_exercise === "request" ? "relationship-practice"
        : entry.practice_exercise === "requestreview" ? "relationship-request-review" : null;
      button.textContent = entry.finance_day ? "К наблюдению на эту дату"
        : exercise ? "Открыть рабочий лист" : entry.pair_note ? "Добавить в черновик" : "К записи недели";
      button.setAttribute("aria-label", `${button.textContent} · ${entry.heading}`);
      if (entry.finance_day) {
        button.dataset.readingFinanceDay = entry.finance_day;
        button.addEventListener("click", () => openReadingPractice("finance-dates", button, entry.finance_day));
      } else {
        button.dataset.readingWeek = entry.practice_week;
        button.addEventListener("click", () => openReadingPractice(
          exercise || `practice-result-${entry.practice_week}`, button, null, entry.pair_note,
        ));
      }
      tile.append(button);
    }
    if (state.samplePdf && Number.isInteger(entry.page) && entry.page > 0) {
      const button = document.createElement("button");
      button.className = "action secondary reading-month-link";
      button.type = "button";
      button.textContent = `Страница ${entry.page} в PDF`;
      button.setAttribute("aria-label", `${button.textContent} · ${entry.heading}`);
      button.addEventListener("click", () => openSamplePdf(state.samplePdf, entry.page, state.reading.fileVersion));
      tile.append(button);
    }
    if (entry.share_card) tile.append(pairCardPreview(entry.share_card));
    body.append(tile);
  }
  byId("report-reading-prev").disabled = index === 0;
  byId("report-reading-start").hidden = Boolean(state.samplePdf) || index === 0;
  byId("report-reading-next").disabled = index + 1 === state.reading.chapters.length;
  if (state.samplePdf) {
    byId("report-reading-sample-pdf").textContent = Number.isInteger(chapter.page) && chapter.page > 0
      ? `Открыть страницу ${chapter.page} в PDF` : "Открыть пример PDF";
  }
  if (state.key) {
    try {
      localStorage.setItem(state.key, JSON.stringify({version: state.reading.version, index}));
    } catch {
      // В некоторых WebView хранилище отключено.
    }
  }
  if (focusHeading) {
    heading.focus({preventScroll: true});
    heading.scrollIntoView({block: "start"});
  }
}

function readingPositionStatus(message) {
  const hint = byId("report-reading-position-status");
  hint.textContent = message;
  hint.hidden = !message;
}

function navigateReadingChapter(index, period = null) {
  const state = reportReading;
  const chapter = state?.reading?.chapters[index];
  if (!chapter) return;
  const changed = index !== state.index;
  drawReadingChapter(index, !period);
  if (period) {
    byId("report-reading-month").value = period;
    byId("report-reading-body").querySelector(`[data-reading-month-card="${period}"] h4`)?.focus();
  }
  if (!changed) return;
  readingPositionStatus("");
  if (state.samplePdf || !chapter.key) return;
  state.positionTouched = true;

  const {id} = state.reading.report;
  const previous = reportPositionWrites.get(id);
  const saving = Promise.resolve(previous).then(() =>
    request(`/reports/${id}/reading-position/${chapter.key}`, {method: "PUT", keepalive: true}),
  ).catch(() => {
    if (reportReading === state && reportPositionWrites.get(id) === saving) {
      readingPositionStatus("Место чтения пока не синхронизировалось.");
    }
  }).finally(() => {
    if (reportPositionWrites.get(id) === saving) reportPositionWrites.delete(id);
  });
  reportPositionWrites.set(id, saving);
}

function navigateReadingMonth(period) {
  const target = reportReading?.monthChapters?.get(period);
  if (target) navigateReadingChapter(target.index, period);
}

async function openReading(title, load, {key = null, samplePdf = null, sample = null, resume = null, chartTarget = null} = {}) {
  reportReading?.controller.abort();
  const state = {controller: new AbortController(), key, samplePdf, sample, reading: null, index: 0,
    screen: samplePdf ? "catalog" : chartTarget?.fromCalendar ? "sky" : "library", houseDrafts: new Map(), chartTarget};
  reportReading = state;
  const content = byId("report-reading-content");
  content.hidden = true;
  byId("report-reading-title").textContent = title;
  reportReadingStatus(samplePdf ? "Открываем пример…" : "Открываем отчёт…");
  if (!reportReaderDialog.open) reportReaderDialog.showModal();
  try {
    const reading = await load(state.controller.signal);
    if (reportReading !== state || !reportReaderDialog.open) return;
    state.reading = reading;
    byId("report-reading-bookmarks").open = false;
    readingBookmarkStatus("");
    readingPositionStatus("");
    const select = byId("report-reading-chapter");
    select.replaceChildren(...reading.chapters.map((chapter, index) => new Option(chapter.heading, index)));
    setupReadingMonthPicker(state);
    const validIndex = saved => saved && saved.version === reading.version && Number.isInteger(saved.index)
      && Boolean(reading.chapters[saved.index]);
    const syncedIndex = reading.resume_chapter ? reading.chapters.findIndex(chapter => chapter.key === reading.resume_chapter) : -1;
    let index = validIndex(resume) ? resume.index : syncedIndex;
    if (index < 0 && state.key) {
      try {
        const saved = JSON.parse(localStorage.getItem(state.key));
        if (validIndex(saved)) index = saved.index;
      } catch {
        // Отчёт остаётся доступен при выключенном хранилище.
      }
    }
    if (index < 0 && reading.firstHeading) index = reading.chapters.findIndex(chapter => chapter.heading === reading.firstHeading);
    byId("report-reading-title").textContent = reading.report.title;
    byId("report-reading-example").hidden = !samplePdf;
    byId("report-reading-sample-worksheet").hidden = !reading.worksheetVersion;
    byId("report-reading-sample-trial").hidden = !sample?.product.has_trial || (!signed && !sample.trialUrl);
    const calculation = byId("report-reading-calculation");
    const facts = reading.calculation || [];
    calculation.open = false;
    calculation.hidden = facts.length === 0;
    byId("report-reading-calculation-title").textContent = samplePdf ? "Как рассчитан этот пример" : "Как рассчитан этот отчёт";
    byId("report-reading-current").hidden = !reading.has_live_transits;
    byId("report-reading-sky").hidden = !reading.calculation_sky;
    byId("report-reading-solar-sky").hidden = !reading.solar_return_sky;
    byId("report-reading-birth-sky").hidden = !reading.birth_sky?.natal;
    byId("report-reading-partner-sky").hidden = !reading.birth_sky?.partner;
    byId("report-reading-positions").disabled = false;
    byId("report-reading-positions").hidden = !reading.has_positions_csv;
    byId("report-reading-calculation-facts").replaceChildren(...facts.flatMap(([label, value]) => {
      const term = document.createElement("dt");
      term.textContent = label;
      const detail = document.createElement("dd");
      detail.textContent = value;
      return [term, detail];
    }));
    const chart = byId("report-reading-chart");
    chart.open = false;
    chart.hidden = !reading.charts?.length || typeof window.renderChartReview !== "function";
    const chartContent = byId("report-reading-chart-content");
    chartContent.replaceChildren();
    chart.ontoggle = () => {
      if (chart.open) readingChartView(state);
    };
    byId("report-reading-house-notes").open = false;
    drawReadingHouseNotes(state);
    byId("report-reading-pdf").hidden = !reading.has_pdf;
    byId("report-reading-practice").hidden = !reading.has_practice;
    byId("report-first-step-status").hidden = true;
    drawReadingFirstStep(state);
    const monthPlan = byId("report-reading-month-plan");
    monthPlan.hidden = !reading.month_journal && !reading.has_month_plan;
    monthPlan.textContent = reading.month_journal?.paired ? "Дневник для двоих"
      : reading.month_journal ? "Месяцы отчёта" : "Личный план по анкете";
    byId("report-reading-solar").hidden = !reading.has_solar_months;
    content.hidden = false;
    reportReaderDialog.scrollTop = 0;
    drawReadingChapter(Math.max(index, 0), !chartTarget && (Boolean(resume) || index > 0));
    reportReadingStatus("");
    if (!samplePdf && !chartTarget) {
      void request(`/reports/${reading.report.id}/reading-open`, {method: "PUT", keepalive: true}).catch(() => {});
    }
    if (chartTarget?.aspect_key) {
      if (!chart.hidden) {
        chart.open = true;
        const key = chartTarget.aspect_key;
        const openRecord = Boolean(chartTarget.aspect_queue_key || chartTarget.fromArchive || reading.aspect_notes?.[key]);
        if (readingChartView(state).openAspect(key, openRecord)) return;
      }
      reportReadingStatus("Этот аспект недоступен в сохранённой карте.");
    } else if (chartTarget?.house_key && !chart.hidden) {
      const chartIndex = reading.charts.findIndex(item => item.houses?.some(house => house.bookmark_key === chartTarget.house_key));
      if (chartIndex >= 0) {
        const house = reading.charts[chartIndex].houses.find(item => item.bookmark_key === chartTarget.house_key);
        chart.open = true;
        readingChartView(state).openHouse(chartIndex, house.number, true);
      }
    }
  } catch (error) {
    if (reportReading === state && !state.controller.signal.aborted) reportReadingStatus(error.message);
  }
}

function openReportReading(reportId, title, resume = null, chartTarget = null) {
  return openReading(title, async signal => {
    await Promise.allSettled([reportBookmarkWrites.get(reportId), reportHouseNoteWrites.get(reportId),
      reportPositionWrites.get(reportId)]);
    const response = await request(`/reports/${reportId}/reading`, {signal, cache: "no-store"});
    return response.json();
  }, {key: `astro-reading:${base}:${reportId}`, resume, chartTarget});
}

function openSamplePdf(path, page, version) {
  const url = new URL(path, location.origin);
  const code = document.documentElement.lang.split("-")[0];
  if (code && code !== "ru") url.searchParams.set("lang", code);
  if (typeof version === "string" && /^[a-f0-9]{64}$/.test(version)) url.searchParams.set("v", version.slice(0, 12));
  if (Number.isInteger(page) && page > 0) url.hash = `page=${page}`;
  if (signed && typeof telegram.openLink === "function") telegram.openLink(url.href);
  else window.open(url.href, "_blank", "noopener");
}

function openSampleReading(product, code, samplePdf, task = null) {
  const title = task ? `${product.title} · ${task.label}` : product.title;
  const childFocus = product.code === "child_report" ? task?.focus : null;
  const financeFocus = product.code === "finance_report" ? task?.focus : null;
  return openReading(title, async signal => {
    const response = await fetch("/report-assets/samples/reading.json", {signal, cache: "no-cache"});
    if (!response.ok) throw new Error("Пример временно недоступен. Открой PDF из карточки отчёта.");
    const sample = (await response.json())[code];
    if (!sample?.chapters?.length) throw new Error("Пример временно недоступен. Открой PDF из карточки отчёта.");
    return {report: {title: task ? title : sample.title}, chapters: sample.chapters,
      calculation: sample.calculation, fileVersion: sample.pdf_sha256,
      worksheetVersion: /^[a-f0-9]{64}$/.test(sample.worksheet_sha256) ? sample.worksheet_sha256 : null,
      firstHeading: childFocus ? "Как сравнить четыре эпизода" : financeFocus ? "Рабочий лист проверки" : null};
  }, {samplePdf, sample: {
    code, product, paired: code.startsWith("relationship_pair_report"), financeFocus, childFocus,
    trialUrl: task?.trial_url || product.trial_url,
  }});
}

reportReaderDialog.addEventListener("close", () => {
  if (reportReaderDialog.open) return;
  const chartTarget = reportReading?.chartTarget;
  const archiveKey = chartTarget?.fromArchive ? `${chartTarget.report_id}:${chartTarget.house_key || chartTarget.aspect_key}` : null;
  const positionTouched = reportReading?.positionTouched;
  const lastWrite = reportPositionWrites.get(reportReading?.reading?.report.id);
  reportReading?.controller.abort();
  reportReading = null;
  byId("report-reading-chart").ontoggle = null;
  for (const id of ["report-reading-chapter", "report-reading-heading", "report-reading-body", "report-reading-calculation-facts",
    "report-reading-chart-content", "report-reading-bookmarks-list", "report-reading-house-notes-list"]) {
    byId(id).replaceChildren();
  }
  byId("report-reading-content").hidden = true;
  if (archiveKey && !byId("library").hidden) {
    focusChartArchive(archiveKey);
  } else if (chartTarget?.house_key && !byId("library").hidden) {
    focusHouseReview(`${chartTarget.report_id}:${chartTarget.house_key}`);
  }
  if (chartTarget?.aspect_queue_key && !byId("library").hidden) {
    const button = document.querySelector(`[data-aspect-queue="${chartTarget.aspect_queue_key}"]`);
    const heading = byId("practice-queue").hidden ? "library-heading" : "practice-queue-heading";
    (button || byId(heading)).focus({preventScroll: true});
  }
  if (chartArchiveDirty && chartArchive.open && !byId("library").hidden) {
    loadChartArchive({focus: archiveKey, refresh: true});
  }
  if (positionTouched && selectedOrderId === null && !byId("library").hidden) {
    Promise.resolve(lastWrite).then(() => {
      if (!byId("library").hidden) refreshReadingQueue();
    });
  }
});
byId("report-reading-chapter").addEventListener("change", event => navigateReadingChapter(Number(event.currentTarget.value)));
byId("report-reading-month").addEventListener("change", event => navigateReadingMonth(event.currentTarget.value));
byId("report-reading-bookmark").addEventListener("click", () => toggleReadingBookmark());
byId("report-reading-start").addEventListener("click", () => navigateReadingChapter(0));
byId("report-reading-prev").addEventListener("click", () => navigateReadingChapter(reportReading.index - 1));
byId("report-reading-next").addEventListener("click", () => navigateReadingChapter(reportReading.index + 1));
byId("report-reading-sample-pdf").addEventListener("click", () => {
  const state = reportReading;
  if (state?.samplePdf) openSamplePdf(state.samplePdf, state.reading?.chapters[state.index]?.page, state.reading?.fileVersion);
});
byId("report-reading-sample-worksheet").addEventListener("click", () => {
  const state = reportReading;
  if (state?.sample && state.reading?.worksheetVersion) {
    openSamplePdf(`/report-assets/samples/worksheets/${state.sample.code}.pdf`, null, state.reading.worksheetVersion);
  }
});
byId("report-reading-sample-trial").addEventListener("click", () => {
  const sample = reportReading?.sample;
  if (!sample?.product.has_trial) return;
  if (!signed) {
    if (sample.trialUrl) window.open(sample.trialUrl, "_blank", "noopener");
    return;
  }
  reportReaderDialog.close();
  openProductTrial(sample.product, {paired: sample.paired, financeFocus: sample.financeFocus, childFocus: sample.childFocus});
});
byId("report-reading-pdf").addEventListener("click", () => {
  const state = reportReading;
  downloadReportPdf(state.reading.report.id).catch(error => {
    if (reportReading === state) reportReadingStatus(error.message);
  });
});
byId("report-reading-positions").addEventListener("click", async event => {
  const state = reportReading;
  const reading = state?.reading;
  if (!reading?.has_positions_csv) return;
  const button = event.currentTarget;
  const reportId = reading.report.id;
  button.disabled = true;
  reportReadingStatus("");
  try {
    const response = await request(`/reports/${reportId}/positions.csv`, {signal: state.controller.signal, cache: "no-store"});
    const file = await response.blob();
    if (reportReading === state) saveBrowserFile(file, `astro-report-${reportId}-positions.csv`);
  } catch (error) {
    if (reportReading === state) reportReadingStatus(error.message);
  } finally {
    if (reportReading === state) button.disabled = false;
  }
});
byId("report-reading-practice").addEventListener("click", () => {
  const {report} = reportReading.reading;
  const entry = reportPractices.get(report.id);
  reportReaderDialog.close();
  showReportPractice(entry?.report || report, entry?.updateSummary, entry?.summary);
});
byId("report-first-step-choices").addEventListener("click", event => {
  const button = event.target.closest("button[data-first-step-answer]");
  if (button) void saveReadingFirstStep(reportReading, button.dataset.firstStepAnswer);
});
byId("report-first-step-open").addEventListener("click", event =>
  openReadingPractice("practice-result-1", event.currentTarget));
byId("report-reading-month-plan").addEventListener("click", event => {
  if (reportReading.reading.month_journal) {
    openReadingMonth(null, event.currentTarget);
    return;
  }
  const {profile_id: profileId} = reportReading.reading.report;
  if (!profileId) return;
  monthDestination = {profileId, openPlan: true};
  reportReaderDialog.close();
  location.hash = "sky";
});
byId("report-reading-current-calendar").addEventListener("click", () => {
  const state = reportReading;
  const reading = state?.reading;
  if (!reading?.has_live_transits) return;
  transitReading = {report: reading.report, chapter: {version: reading.version, index: state.index}};
  monthDestination = {profileId: reading.report.profile_id, openWeek: true};
  reportReaderDialog.close();
  location.hash = "sky";
});
const reportSkyLinks = {
  "report-reading-sky": reading => [reading.calculation_sky?.query, reading.calculation_sky?.is_transit ? "transit" : "report"],
  "report-reading-solar-sky": reading => [reading.solar_return_sky, "solar"],
  "report-reading-birth-sky": reading => [reading.birth_sky?.natal, "birth"],
  "report-reading-partner-sky": reading => [reading.birth_sky?.partner, "birth"],
};
for (const [id, skyLink] of Object.entries(reportSkyLinks)) {
  byId(id).addEventListener("click", () => {
    const state = reportReading;
    const reading = state?.reading;
    if (!reading) return;
    const [query, source] = skyLink(reading);
    if (!query) return;
    transitReading = {report: reading.report, chapter: {version: reading.version, index: state.index}, sky: {query, source}};
    reportReaderDialog.close();
    location.hash = "sky";
  });
}
byId("report-reading-solar").addEventListener("click", () => {
  const {report} = reportReading.reading;
  reportReaderDialog.close();
  openSolarJournal(report);
});

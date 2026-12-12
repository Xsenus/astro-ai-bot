
async function downloadReportPdf(reportId) {
  const file = await (await request(`/reports/${reportId}`)).blob();
  saveBrowserFile(file, `astro-report-${reportId}.pdf`);
}

function drawOrderHistory() {
  const labels = {
    awaiting_payment: "Ждём подтверждения оплаты", preparing: "Готовим отчёт", ready: "PDF готов",
    restore_pdf: "Текст готов, PDF можно собрать повторно", refunded: "Деньги возвращены",
    resume_report: "Оплата подтверждена, подготовку можно продолжить",
    closed: "Заказ закрыт", needs_help: "Нужна помощь с отчётом",
  };
  const dates = new Intl.DateTimeFormat("ru", {day: "numeric", month: "short", year: "numeric"});
  const deliveryDates = new Intl.DateTimeFormat("ru", {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"});
  const list = byId("order-history-list");
  byId("order-history-heading").textContent = selectedOrderId ? `Заказ №${selectedOrderId}` : "Мои заказы";
  list.replaceChildren(...orderHistory.map(order => {
    const card = document.createElement("li");
    card.className = "order-entry";
    card.dataset.orderId = order.id;
    card.dataset.state = order.status;
    const title = document.createElement("h3");
    title.textContent = order.title;
    const detail = document.createElement("p");
    const amount = priceLabel({price: order.amount, currency: order.currency,
      stars: order.currency === "XTR" ? Number(order.amount) : null});
    const orderNumber = selectedOrderId ? "" : `Заказ №${order.id} · `;
    detail.textContent = `${orderNumber}${dates.format(new Date(order.created_at))} · ${amount}`;
    const state = document.createElement("strong");
    state.className = "order-state";
    state.textContent = order.payment_resume ? "Ожидает оплаты" : (labels[order.status] || labels.needs_help);
    card.append(title, detail, state);
    if (order.delivery_unconfirmed || order.delivery_failed || order.delivery_retry_at || order.status === "needs_help") {
      const next = document.createElement("p");
      if (order.delivery_retry_at) {
        next.textContent = `Бот повторит отправку после ${deliveryDates.format(new Date(order.delivery_retry_at))}. PDF уже доступен здесь.`;
      } else if (order.delivery_unconfirmed) {
        next.textContent = "Подтверждение доставки от Telegram ещё не получено. PDF доступен здесь.";
      } else if (order.delivery_failed) {
        next.textContent = "Telegram недоступен после нескольких попыток. PDF доступен здесь.";
      } else {
        next.textContent = "Напиши в поддержку бота и укажи номер заказа.";
      }
      card.append(next);
    }
    const retry = order.status === "restore_pdf" || order.status === "resume_report";
    const actions = document.createElement("div");
    actions.className = "report-actions";
    if (order.payment_resume?.url) {
      const link = document.createElement("a");
      link.className = "action primary";
      link.href = order.payment_resume.url;
      link.textContent = order.payment_resume.test ? "Продолжить тестовую оплату" : "Продолжить оплату в Telegram";
      if (typeof telegram.openTelegramLink === "function") {
        link.addEventListener("click", event => {
          telegram.openTelegramLink(link.href);
          event.preventDefault();
        });
      }
      actions.append(link);
    }
    if (order.reading_report_id) actions.append(readReportButton(order.reading_report_id, order.title));
    if (order.status === "ready" || retry) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `action ${retry ? "primary" : "secondary"}`;
      button.textContent = {
        ready: "Скачать PDF", restore_pdf: "Собрать PDF", resume_report: "Продолжить подготовку",
      }[order.status];
      button.disabled = ordersBusy && retry;
      button.addEventListener("click", () => {
        if (retry) recoverOrderReport(order.id, order.status);
        else downloadReportPdf(order.report_id).catch(error => orderHistoryStatus(error.message));
      });
      actions.append(button);
    }
    if (actions.childElementCount) card.append(actions);
    return card;
  }));
  byId("order-history-refresh").disabled = ordersBusy;
  byId("order-history-list-all").hidden = selectedOrderId === null;
  byId("order-history-list-all").disabled = ordersBusy;
  byId("order-history-older").hidden = orderHistoryCursor === null;
  byId("order-history-older").disabled = ordersBusy;
}

async function loadOrderHistory(older = false) {
  if (!signed || ordersBusy || (older && orderHistoryCursor === null)) return;
  ordersBusy = true;
  drawOrderHistory();
  orderHistoryStatus("Загружаем заказы…");
  try {
    const path = selectedOrderId ? `/orders?order=${selectedOrderId}`
      : older ? `/orders?before=${orderHistoryCursor}` : "/orders";
    const page = await (await request(path)).json();
    orderHistory = older ? [...orderHistory, ...page.orders] : page.orders;
    orderHistoryCursor = page.next_before;
    ordersLoaded = true;
    const empty = selectedOrderId ? "Заказ не найден в этом аккаунте." : "Пока у тебя нет заказов.";
    orderHistoryStatus(orderHistory.length ? "" : empty);
  } catch (error) {
    orderHistoryStatus(error.message);
  } finally {
    ordersBusy = false;
    drawOrderHistory();
    if (focusLinkedOrder && ordersLoaded && !byId("library").hidden) {
      byId("order-history-heading").focus();
      focusLinkedOrder = false;
    }
  }
}

async function recoverOrderReport(orderId, state, showStatus = orderHistoryStatus) {
  if (ordersBusy) return;
  ordersBusy = true;
  drawOrderHistory();
  const resume = state === "resume_report";
  const path = resume ? "resume-report" : "restore-pdf";
  showStatus(resume ? "Готовим отчёт по сохранённому заказу…" : "Собираем PDF из текста отчёта…");
  try {
    const result = await (await request(`/orders/${orderId}/${path}`, {method: "POST"})).json();
    const status = result.status || "ready";
    orderHistory = orderHistory.map(order => order.id === orderId
      ? {...order, status, report_id: result.report_id,
          reading_report_id: status === "ready" ? result.report_id : order.reading_report_id} : order);
    if (status === "ready") {
      showStatus("PDF готов к скачиванию.");
      if (accountRequest) await accountRequest;
      refreshAccount();
    } else {
      showStatus("");
    }
  } catch (error) {
    showStatus(error.message);
  } finally {
    ordersBusy = false;
    drawOrderHistory();
    byId("order-history-list").querySelector(`[data-order-id="${orderId}"] button`)?.focus();
  }
}

function focusHouseReview(key) {
  const queue = byId("house-review-queue");
  const target = [...queue.querySelectorAll("[data-house-review]")].find(button => button.dataset.houseReview === key);
  const extra = target?.closest("details");
  if (extra) extra.open = true;
  (target || byId(queue.hidden ? "library-heading" : "house-review-heading")).focus();
}

const chartArchive = byId("house-observation-archive");
const chartArchiveList = byId("house-observation-results");
const chartArchiveMore = byId("house-observation-more");
const chartArchiveExport = byId("chart-observation-export");
let chartArchiveRequest = null;
let chartArchiveExportRequest = null;
let chartArchiveSearch = null;
let chartArchiveDirty = false;
chartArchive.hidden = !signed || typeof window.renderChartReview !== "function";

function focusChartArchive(key) {
  const button = [...chartArchiveList.querySelectorAll("button")].find(item => item.dataset.observation === key);
  (button || byId("house-observation-heading")).focus({preventScroll: true});
}

function chartArchiveRow(observation) {
  const item = document.createElement("li");
  const detail = document.createElement("div");
  const title = document.createElement("h3");
  title.textContent = observation.title;
  const source = `${observation.report_title} · ${observation.chart_title} · заказ №${observation.order_id}`;
  detail.append(readingParagraph(source), title);
  if (observation.initial) {
    const label = observation.kind === "aspect" ? "Что попробовал" : "Первая запись";
    detail.append(readingParagraph(`${label} · ${observation.initial}`, "observation-excerpt"));
  }
  if (observation.follow_up) detail.append(readingParagraph("Итог сверки · " + observation.follow_up, "observation-excerpt"));
  if (observation.review_on && !observation.follow_up) {
    const date = document.createElement("time");
    date.className = "practice-queue-date";
    date.dateTime = observation.review_on;
    date.textContent = `Сверка ${weekDate(observation.review_on, reviewDateFormat)}`;
    detail.append(date);
  }
  const button = document.createElement("button");
  button.type = "button";
  button.className = "action secondary";
  button.textContent = "Открыть запись";
  button.dataset.observation = `${observation.report_id}:${observation.key}`;
  button.setAttribute("aria-label", `Открыть запись «${title.textContent}» · ${source}`);
  button.addEventListener("click", () => {
    const key = observation.kind === "aspect" ? "aspect_key" : "house_key";
    openReportReading(observation.report_id, observation.report_title, null,
      {report_id: observation.report_id, [key]: observation.key, fromArchive: true});
  });
  item.append(detail, button);
  return item;
}

function markChartArchiveDirty() {
  chartArchiveDirty = true;
  if (!reportReaderDialog.open && chartArchive.open && !byId("library").hidden) loadChartArchive({refresh: true});
}

async function loadChartArchive({more = false, focus = null, refresh = false} = {}) {
  const hint = byId("house-observation-status");
  chartArchiveRequest?.abort();
  const pending = new AbortController();
  chartArchiveRequest = pending;
  if (!more) {
    chartArchiveDirty = false;
    chartArchiveList.replaceChildren();
    chartArchiveExportRequest?.abort();
    chartArchiveExport.hidden = true;
    const existing = refresh && chartArchiveSearch;
    chartArchiveSearch = existing ? {...existing, after: null} : {
      query: byId("house-observation-query").value.trim(),
      state: byId("house-observation-state").value,
      kind: byId("chart-observation-kind").value,
      after: null,
    };
  }
  const form = chartArchiveSearch;
  chartArchiveMore.hidden = true;
  hint.textContent = "Ищем наблюдения…";
  hint.hidden = false;
  try {
    const response = await request("/chart-observations", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(form),
      signal: pending.signal, cache: "no-store",
    });
    const {items, next} = await response.json();
    if (pending.signal.aborted || !chartArchive.open) return;
    const results = items.map(chartArchiveRow);
    chartArchiveList.append(...results);
    form.after = next;
    chartArchiveMore.hidden = !next;
    chartArchiveExport.hidden = !chartArchiveList.childElementCount;
    hint.textContent = form.query || form.state !== "all" || form.kind !== "all"
      ? "Совпадений нет." : "Здесь появятся наблюдения из твоих отчётов.";
    hint.hidden = chartArchiveList.childElementCount > 0;
    if (focus) focusChartArchive(focus);
    else if (more) (results[0]?.querySelector("button") || byId("house-observation-heading")).focus();
  } catch (error) {
    if (pending.signal.aborted) return;
    if (error.status === 401) {
      chartArchiveList.replaceChildren();
      chartArchiveExport.hidden = true;
      hint.textContent = "Открой приложение из личного чата с ботом.";
    } else {
      hint.textContent = "Не удалось загрузить наблюдения. Попробуй ещё раз.";
      if (more) chartArchiveMore.hidden = false;
    }
  } finally {
    if (chartArchiveRequest === pending) chartArchiveRequest = null;
  }
}

chartArchive.addEventListener("toggle", () => {
  if (chartArchive.open) loadChartArchive();
  else {
    chartArchiveRequest?.abort();
    chartArchiveExportRequest?.abort();
    chartArchiveList.replaceChildren();
    chartArchiveExport.hidden = true;
  }
});
byId("house-observation-form").addEventListener("submit", event => {
  event.preventDefault();
  loadChartArchive();
});
byId("house-observation-state").addEventListener("change", () => loadChartArchive());
byId("chart-observation-kind").addEventListener("change", () => loadChartArchive());
chartArchiveMore.addEventListener("click", () => loadChartArchive({more: true}));
chartArchiveExport.addEventListener("click", async () => {
  if (!chartArchiveSearch || chartArchiveExportRequest) return;
  const {query, state, kind} = chartArchiveSearch;
  const controller = new AbortController();
  chartArchiveExportRequest = controller;
  chartArchiveExport.disabled = true;
  try {
    const response = await request("/chart-observations/export.txt", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({query, state, kind}),
      signal: controller.signal, cache: "no-store",
    });
    const file = await response.blob();
    if (!controller.signal.aborted) saveBrowserFile(file, "astro-ai-chart-observations.txt");
  } catch (error) {
    if (!controller.signal.aborted) {
      const hint = byId("house-observation-status");
      hint.textContent = error.message;
      hint.hidden = false;
    }
  } finally {
    chartArchiveExportRequest = null;
    chartArchiveExport.disabled = false;
  }
});

function drawHouseReviewQueue(reviews) {
  const queue = byId("house-review-queue");
  const focused = document.activeElement?.dataset.houseReview;
  const items = typeof window.renderChartReview === "function" ? reviews.map(review => {
    const item = document.createElement("li");
    const detail = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = `Дом ${review.house_number} · ${review.theme}`;
    const subtitle = [review.report_title, `заказ №${review.order_id}`, review.profile_name, review.chart_title]
      .filter(Boolean).join(" · ");
    detail.append(readingParagraph(subtitle), title);
    if (review.review_on) {
      const due = readingParagraph("Сверка · ", "muted");
      const time = document.createElement("time");
      time.dateTime = review.review_on;
      time.textContent = weekDate(review.review_on, shortCalendarDate);
      due.append(time);
      detail.append(due);
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = "Продолжить";
    button.dataset.houseReview = review.report_id + ":" + review.house_key;
    button.setAttribute("aria-label", `Продолжить наблюдение «${title.textContent}» · ${subtitle}`);
    button.addEventListener("click", () => openReportReading(review.report_id, review.report_title, null, review));
    item.append(detail, button);
    return item;
  }) : [];
  queue.hidden = items.length === 0;
  byId("house-review-items").replaceChildren(...items.slice(0, 3));
  const extra = items.slice(3);
  const more = byId("house-review-details");
  more.hidden = !extra.length;
  if (!extra.length) more.open = false;
  byId("house-review-more").textContent = `Показать остальные (${extra.length})`;
  byId("house-review-extra").replaceChildren(...extra);
  if (focused && !reportReaderDialog.open) focusHouseReview(focused);
}

async function downloadAspectReviewCalendar(query = "", signal) {
  const response = await request(`/calendar/aspect-reviews.ics${query}`, {cache: "no-store", signal});
  const file = await response.blob();
  if (!signal?.aborted) saveBrowserFile(file, "astro-ai-aspect-reviews.ics");
}

byId("aspect-review-calendar").addEventListener("click", async event => {
  const button = event.currentTarget;
  const message = byId("aspect-review-calendar-status");
  button.disabled = true;
  message.hidden = true;
  try {
    await downloadAspectReviewCalendar();
  } catch (error) {
    message.textContent = error.message;
    message.hidden = false;
  } finally {
    button.disabled = false;
  }
});

byId("trial-review-calendar").addEventListener("click", async event => {
  const button = event.currentTarget;
  const message = byId("trial-review-calendar-status");
  button.disabled = true;
  message.hidden = true;
  try {
    const response = await request("/calendar/trial-reviews.ics", {cache: "no-store"});
    saveBrowserFile(await response.blob(), "astro-ai-trial-reviews.ics");
  } catch (error) {
    message.textContent = error.message;
    message.hidden = false;
  } finally {
    button.disabled = false;
  }
});

function updatePracticeTrialReview(id, record) {
  trialReviewVersion++;
  if (record?.review_on && !record.review_done) trialReviews.set(id, record);
  else trialReviews.delete(id);
  drawPracticeQueue();
  if (accountRequest) accountRequest.then(refreshAccount);
}

function upcomingPracticeReviews() {
  const upcoming = [];
  for (const entry of reportPractices.values()) {
    const {summary, repeat} = entry;
    const repeatWeek = repeat?.review_on ? repeat.week : null;
    if (summary?.started && summary.next_week && summary.next_week !== repeatWeek) upcoming.push(entry);
    if (entry.finance) upcoming.push({...entry, summary: entry.finance, kind: "finance"});
    if (entry.followup) upcoming.push({...entry, summary: entry.followup, kind: "finance-followup"});
    if (entry.support) upcoming.push({...entry, summary: entry.support, kind: "child-support"});
    if (entry.pairCheckin) upcoming.push({...entry, summary: entry.pairCheckin, kind: "pair-checkin"});
    if (entry.revisit) upcoming.push({...entry, kind: "practice-revisit", summary: {
      next_review_on: entry.revisit.day, next_title: `Повтор упражнения · неделя ${entry.revisit.week}`,
    }});
    if (repeatWeek) {
      upcoming.push({...entry, kind: "finance-repeat", summary: {
        next_week: repeatWeek, next_title: "Повторный замер", next_review_on: repeat.review_on,
      }});
    }
  }
  for (const entry of reportSolarReviews.values()) {
    if (entry.summary) upcoming.push(entry);
    if (entry.measurement) upcoming.push({...entry, summary: entry.measurement, kind: "solar-measurement"});
  }
  for (const entry of reportMonthReviews.values()) {
    if (entry.summary) upcoming.push(entry);
    if (entry.unfinished) upcoming.push({...entry, kind: "unfinished-month", summary: entry.unfinished});
    if (entry.yearDue) upcoming.push({...entry, kind: "report-year", summary: entry.yearDue});
    if (entry.yearFollowup) upcoming.push({...entry, kind: "report-year-followup", summary: entry.yearFollowup});
  }
  for (const [queueKey, summary] of aspectReviews) {
    upcoming.push({kind: "aspect", report: {id: summary.report_id, title: summary.report_title}, summary, queueKey});
  }
  for (const trial of trialReviews.values()) {
    upcoming.push({kind: "trial", trial, summary: {next_title: trial.step_title, next_review_on: trial.review_on}});
  }
  upcoming.sort((a, b) => {
    const first = a.summary.next_review_on || "9999-99-99";
    const second = b.summary.next_review_on || "9999-99-99";
    return first.localeCompare(second) || Number(a.kind === "trial") - Number(b.kind === "trial")
      || (b.report?.id ?? b.trial.id) - (a.report?.id ?? a.trial.id);
  });
  return upcoming;
}

function calendarReviewFocus(key) {
  if (byId("sky").hidden || !byId("personal-week").open) return;
  const section = byId("week-reviews");
  const button = [...section.querySelectorAll("[data-calendar-review]")].find(item => item.dataset.calendarReview === key);
  const extra = button?.closest("details");
  if (extra && extra.id === "week-reviews-more") extra.open = true;
  const fallback = section.hidden ? byId("personal-week").querySelector("summary") : byId("week-reviews-heading");
  (button || fallback).focus({preventScroll: Boolean(button)});
}

function practiceQueueRow(entry, {inCalendar = false, scoped = false} = {}) {
  const {report, summary, updateSummary} = entry;
  const unfinished = entry.kind === "unfinished-month";
  const item = document.createElement("li");
  const detail = document.createElement("div");
  const subtitle = document.createElement("p");
  const period = Number.isInteger(summary.period) ? `Период ${summary.period}` : "";
  subtitle.textContent = entry.trial ? `Бесплатная проба · ${entry.trial.title}`
    : [scoped ? null : report.title, summary.chart_title, report.profile_name, report.partner_name, period]
        .filter(Boolean).join(" · ");
  const title = document.createElement(inCalendar ? "h5" : "h3");
  title.textContent = summary.next_title;
  const date = document.createElement(unfinished || !summary.next_review_on ? "p" : "time");
  date.className = "practice-queue-date";
  if (date.tagName === "TIME") date.dateTime = summary.next_review_on;
  date.textContent = unfinished ? "Шаг без итога"
    : summary.next_review_on ? `Сверка ${weekDate(summary.next_review_on, reviewDateFormat)}` : "Дата не выбрана";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "action secondary";
  let dialog, open;
  if (entry.trial) {
    button.dataset.trialReviewQueue = entry.trial.id;
    button.textContent = "К сверке пробы";
    dialog = savedTrialDialog;
    open = () => openSavedTrial(entry.trial.id, null, true, true);
  } else if (entry.kind === "aspect") {
    button.dataset.aspectQueue = entry.queueKey;
    button.textContent = "К сверке аспекта";
    dialog = reportReaderDialog;
    open = () => openReportReading(report.id, report.title, null, {
      aspect_key: summary.aspect_key, aspect_queue_key: entry.queueKey, fromCalendar: inCalendar,
    });
  } else if (unfinished) {
    button.dataset.unfinishedMonthReview = report.id;
    button.textContent = "Дописать итог";
    dialog = reportMonthsDialog;
    open = () => openReportMonths(report, summary.period, () => {
      const returnButton = document.querySelector(`[data-unfinished-month-review="${report.id}"]`)
        || document.querySelector(`[data-report-months="${report.id}"]`);
      (returnButton || byId("library-heading")).focus({preventScroll: true});
    }, "report-months-note");
  } else if (entry.kind === "report-month") {
    const paired = report.paired_months || Boolean(report.pair_next_review);
    if (paired) button.dataset.pairMonthReview = report.id;
    else button.dataset.personalMonthReview = report.id;
    button.textContent = paired ? "К сверке месяца" : "К личному месяцу";
    dialog = reportMonthsDialog;
    open = () => openReportMonths(report, summary.period);
  } else if (entry.kind === "report-year" || entry.kind === "report-year-followup") {
    const followup = entry.kind === "report-year-followup";
    button.dataset[followup ? "reportYearFollowup" : "reportYearReview"] = report.id;
    button.textContent = followup ? "К сверке шага" : "К итогу года";
    dialog = reportMonthsDialog;
    open = () => openReportMonths(report, summary.period, () => {
      const queue = byId("practice-queue");
      const scheduled = queue.querySelector(`[data-report-year-followup="${report.id}"]`);
      const annual = queue.querySelector(`[data-report-year-review="${report.id}"]`);
      const returnButton = (followup ? scheduled || annual : annual || scheduled)
        || document.querySelector(`[data-report-months="${report.id}"]`);
      const extra = returnButton?.closest("#practice-queue-details");
      if (extra) extra.open = true;
      (returnButton || byId("library-heading")).focus({preventScroll: true});
    }, followup ? "report-year-followup-heading" : "report-year-review-heading");
  } else if (summary.period) {
    const measurement = entry.kind === "solar-measurement";
    button.dataset[measurement ? "solarMeasurementQueue" : "solarReviewQueue"] = report.id;
    button.textContent = measurement ? "Дополнить замеры" : "К годовой сверке";
    dialog = solarJournalDialog;
    open = () => openSolarJournal(report, summary.period, button, {measurement});
  } else if (entry.kind === "finance") {
    button.dataset.financeReviewQueue = report.id;
    button.textContent = "К финансовой сверке";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, null, button, "finance-dates", summary.next_review_on);
  } else if (entry.kind === "finance-followup") {
    button.dataset.financeFollowupQueue = report.id;
    button.textContent = "К сверке своего шага";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, null, button, "finance-followup");
  } else if (entry.kind === "finance-repeat") {
    button.dataset.financeRepeatQueue = report.id;
    button.textContent = "К повторному замеру";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, null, button, `finance-measurement-${summary.next_week}`);
  } else if (entry.kind === "child-support") {
    button.dataset.childSupportQueue = report.id;
    button.textContent = "К сверке поддержки";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, null, button, "child-support-outcome");
  } else if (entry.kind === "pair-checkin") {
    button.dataset.pairCheckinQueue = report.id;
    button.textContent = "К сверке договорённости";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, null, button, "pair-checkin");
  } else if (entry.kind === "practice-revisit") {
    button.textContent = "К сверке повтора";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, null, button, "report-practice-repeat");
  } else {
    button.dataset.reportQueue = report.id;
    button.textContent = "К упражнению";
    dialog = practiceDialog;
    open = () => showReportPractice(report, updateSummary, entry.summary, button);
  }
  if (inCalendar) button.dataset.calendarReview = `${entry.kind || "practice"}:${entry.trial?.id ?? entry.queueKey ?? report.id}`;
  button.addEventListener("click", () => {
    open();
    if (inCalendar && dialog.open) {
      dialog.addEventListener("close", () => calendarReviewFocus(button.dataset.calendarReview), {once: true});
    }
  });
  const buttonLabel = `${button.textContent} «${summary.next_title}»`;
  button.setAttribute("aria-label", subtitle.textContent ? `${buttonLabel} · ${subtitle.textContent}` : buttonLabel);
  if (subtitle.textContent) detail.append(subtitle);
  detail.append(title);
  if (entry.kind === "solar-measurement") detail.append(readingParagraph(`Заполнено ${summary.progress}`));
  detail.append(date);
  item.append(detail, button);
  return item;
}

function drawCalendarReviews(upcoming) {
  const range = weekReviewRange;
  const selectedProfile = Number(byId("month-profile").value);
  const rows = range?.profileId === selectedProfile ? upcoming.filter(({kind, report, trial, summary}) => {
    const data = kind === "aspect" ? summary : trial || report;
    const day = summary.next_review_on;
    return day && day >= range.start && day <= range.end
      && (data.profile_id === selectedProfile || data.partner_profile_id === selectedProfile);
  }) : [];
  byId("week-period").hidden = !range?.hasCalendar && !rows.length;
  byId("week-reviews").hidden = !rows.length;
  byId("week-reviews-items").replaceChildren(...rows.slice(0, 3).map(entry => practiceQueueRow(entry, {inCalendar: true})));
  const more = byId("week-reviews-more");
  more.hidden = rows.length <= 3;
  if (more.hidden) more.open = false;
  byId("week-reviews-extra").replaceChildren(...rows.slice(3).map(entry => practiceQueueRow(entry, {inCalendar: true})));
}

function drawPracticeQueue() {
  const upcoming = upcomingPracticeReviews();
  const scoped = practiceQueueReport;
  const visible = scoped ? upcoming.filter(entry => entry.report?.id === scoped.id) : upcoming;
  const rows = visible.map(entry => practiceQueueRow(entry, {scoped: Boolean(scoped)}));
  byId("practice-queue").hidden = !rows.length && !scoped;
  byId("practice-queue-heading").textContent = scoped ? "Сверки этого отчёта" : "Ближайшие сверки";
  byId("practice-queue-report").textContent = scoped?.title || "";
  byId("practice-queue-report").hidden = !scoped;
  byId("practice-queue-all").hidden = !scoped;
  byId("practice-queue-empty").hidden = !scoped || Boolean(rows.length);
  byId("aspect-review-calendar").hidden = Boolean(scoped) || !aspectReviews.size;
  if (byId("aspect-review-calendar").hidden) byId("aspect-review-calendar-status").hidden = true;
  byId("trial-review-calendar").hidden = Boolean(scoped) || !trialReviews.size;
  if (byId("trial-review-calendar").hidden) byId("trial-review-calendar-status").hidden = true;
  byId("practice-queue-items").replaceChildren(...rows.slice(0, 3));
  const extra = rows.slice(3);
  byId("practice-queue-details").hidden = !extra.length;
  if (!extra.length) byId("practice-queue-details").open = false;
  byId("practice-queue-more").textContent = `Показать остальные (${extra.length})`;
  byId("practice-queue-extra").replaceChildren(...extra);
  drawCalendarReviews(upcoming);
}

function openPracticeQueueForReport(report) {
  practiceQueueReport = report;
  if (byId("library").hidden) location.hash = "library";
  drawPracticeQueue();
  requestAnimationFrame(() => {
    const heading = byId("practice-queue-heading");
    heading.scrollIntoView({block: "start"});
    heading.focus({preventScroll: true});
  });
  refreshAccount();
}

async function account() {
  const path = linkedReportId ? `/account?report=${linkedReportId}` : "/account";
  const reviewVersion = aspectReviewVersion;
  const trialVersion = trialReviewVersion;
  const data = await (await request(path)).json();
  if (data.brand) byId("brand").textContent = data.brand;
  if (reviewVersion === aspectReviewVersion) {
    aspectReviews.clear();
    for (const review of data.aspect_reviews || []) {
      aspectReviews.set(`${review.report_id}:${review.aspect_key}`, review);
    }
  }
  if (trialVersion === trialReviewVersion) {
    trialReviews.clear();
    for (const trial of data.trial_reviews || []) trialReviews.set(trial.id, trial);
  }
  profiles = data.profiles || [];
  showProfiles();
  if (linkedMonthPending && !byId("sky").hidden) {
    linkedMonthPending = false;
    showMonthDestination({profileId: linkedMonthProfile, openPlan: true, period: linkedMonthPeriod});
  }
  if (linkedDayPending && !byId("sky").hidden) {
    linkedDayPending = false;
    const day = launchOptions.get("day") || "";
    if (/^\d{4}-\d{2}-\d{2}$/.test(day)) showMonthDestination({profileId: linkedMonthProfile, day});
  }
  if (linkedTransitPending && !byId("sky").hidden) {
    linkedTransitPending = false;
    showMonthDestination({profileId: transitLaunch.profileId, openWeek: true, transit: transitLaunch});
  }
  if (personalCalendarPending && !byId("sky").hidden) {
    personalCalendarPending = false;
    const observe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z$/.test(linkedObservationMinute) && linkedMonthProfile;
    const profileId = observe ? linkedMonthProfile : byId("month-profile").value;
    if (observe && ![...byId("month-profile").options].some(option => option.value === profileId)) {
      status("Анкета для наблюдения недоступна.");
    } else if (profileId) {
      showMonthDestination({profileId, openWeek: true});
      if (observe) loadLinkedObservation(profileId, linkedObservationMinute);
    } else {
      const setup = byId("month-setup");
      setup.focus({preventScroll: true});
      setup.scrollIntoView({block: "start"});
    }
  }
  const target = byId("reports");
  const library = {nextBefore: data.next_report_before ?? null, pinnedId: null, cards: new Map()};
  const earlier = [];
  let historyError = "";
  if (!byId("library").hidden && reportPagesWanted) {
    try {
      for (let i = 0; i < reportPagesWanted && library.nextBefore; i++) {
        const page = await nextReportPage(library.nextBefore);
        earlier.push(page.reports);
        library.nextBefore = page.next_report_before;
      }
    } catch (error) {
      historyError = error.message;
    }
    reportPagesWanted = earlier.length;
  }
  reportLibrary = library;
  reportPractices.clear();
  reportSolarReviews.clear();
  reportMonthReviews.clear();
  target.replaceChildren();
  if (!data.reports.length) {
    const empty = document.createElement("p");
    empty.textContent = "Пока здесь нет готовых PDF.";
    target.append(empty);
  }
  appendReportCards(library, data.reports);
  library.pinnedId = data.linked_report_id;
  for (const page of earlier) appendReportCards(library, page);
  reportLibraryNotice(historyError);
  drawPracticeQueue();
  drawHouseReviewQueue(data.house_reviews || []);
  openLinkedLibraryReport(data.reports);
}

function reportLibraryNotice(message) {
  const notice = byId("report-library-page-status");
  notice.textContent = message;
  notice.hidden = !message;
}

function updateReportLibraryControls() {
  const button = byId("report-library-older");
  button.hidden = !reportLibrary?.nextBefore;
  button.disabled = Boolean(accountRequest) || olderReportsBusy;
  button.textContent = olderReportsBusy ? "Загружаем отчёты…" : "Показать более ранние отчёты";
}

async function nextReportPage(before) {
  return (await request(`/account?before_report=${encodeURIComponent(before)}`)).json();
}

async function loadOlderReports() {
  const library = reportLibrary;
  if (!library?.nextBefore || olderReportsBusy || accountRequest) return;
  olderReportsBusy = true;
  updateReportLibraryControls();
  reportLibraryNotice("");
  try {
    const page = await nextReportPage(library.nextBefore);
    if (reportLibrary !== library || accountRequest) return;
    library.nextBefore = page.next_report_before;
    reportPagesWanted++;
    const first = appendReportCards(library, page.reports);
    drawPracticeQueue();
    if (first && !byId("library").hidden) {
      first.scrollIntoView({block: "center"});
      first.querySelector("h3").focus({preventScroll: true});
    }
    reportLibraryNotice(page.reports.length ? `Загружено отчётов: ${page.reports.length}.` : "Более ранних отчётов больше нет.");
  } catch (error) {
    if (reportLibrary === library && !accountRequest) {
      reportLibraryNotice(error.message);
      if (error.status === 404) refreshAccount();
    }
  } finally {
    olderReportsBusy = false;
    updateReportLibraryControls();
  }
}

function appendReportCards(library, reports) {
  const cards = document.createDocumentFragment();
  let first = null;
  for (const report of reports) {
    const previous = library.cards.get(report.id);
    if (previous) {
      if (library.pinnedId !== report.id) continue;
      previous.remove();
      library.pinnedId = null;
    }
    const card = reportLibraryCard(report);
    library.cards.set(report.id, card);
    first ??= card;
    cards.append(card);
  }
  byId("reports").insertBefore(cards, library.cards.get(library.pinnedId) || null);
  return first;
}

function reportLibraryCard(report) {
  const card = document.createElement("article");
  card.className = "product";
  card.dataset.reportId = report.id;
  const title = document.createElement("h3");
  title.textContent = report.title;
  title.tabIndex = -1;
  const button = document.createElement("button");
  button.className = "action secondary";
  button.type = "button";
  button.disabled = !report.ready && !report.restore_order_id;
  button.textContent = report.ready ? "Скачать PDF" : report.restore_order_id ? "Собрать PDF" : "Готовится";
  button.addEventListener("click", async () => {
    if (report.restore_order_id) {
      button.disabled = true;
      await recoverOrderReport(report.restore_order_id, "restore_pdf", status);
      button.disabled = false;
      return;
    }
    downloadReportPdf(report.id).catch(error => status(error.message));
  });
  card.append(title);
  if (report.profile_name) {
    const subject = document.createElement("p");
    const birthday = report.profile_birth_date?.split("-").reverse().join(".");
    const partner = report.partner_name ? "Вторая анкета · " + report.partner_name : "";
    subject.textContent = [report.profile_name, birthday, report.profile_birth_utc_offset_label, partner].filter(Boolean).join(" · ");
    card.append(subject);
  }
  if (report.issued_on) {
    const date = document.createElement("time");
    date.dateTime = report.issued_on;
    date.textContent = "Выпущен " + weekDate(report.issued_on, shortCalendarDate);
    date.className = "muted";
    card.append(date);
  }
  const actions = document.createElement("div");
  actions.className = "report-actions";
  if (report.restore_order_id && report.has_report_months) {
    card.append(readingParagraph("Задания и записи доступны во время восстановления PDF.", "muted"));
  }
  if (report.readable) actions.append(readReportButton(report.id, report.title));
  if (report.has_practice) {
    const plan = document.createElement("button");
    plan.type = "button";
    plan.className = "action primary";
    const progress = document.createElement("p");
    progress.className = "muted report-practice-summary";
    const entry = {report, summary: report.practice_summary, finance: report.finance_next_review,
      followup: report.finance_followup_review, support: report.child_support_review,
      repeat: report.finance_repeat, revisit: report.practice_repeat_review, pairCheckin: report.pair_checkin_review,
      updateSummary, updateCard};
    plan.dataset.reportPlan = report.id;
    function updateCard(summary) {
      const started = Boolean(summary?.started);
      const upcoming = summary?.next_title ? `Далее · ${summary.next_title}` : "";
      const review = summary?.next_review_on ? `Сверка ${weekDate(summary.next_review_on)}` : "";
      progress.hidden = !started;
      progress.textContent = started
        ? [`${summary.completed} из 4 выполнено`, upcoming, review].filter(Boolean).join(". ")
        : "";
      plan.textContent = started && summary.next_week ? "Продолжить план"
        : summary?.source === "additional" && !started ? "Открыть практику" : "Открыть план";
    }
    function updateSummary(current, finance, followup, support, repeat, revisit, pairCheckin) {
      const latest = reportPractices.get(report.id);
      if (!latest) return;
      const previous = latest.summary;
      const previousFinance = latest.finance;
      const previousFollowup = latest.followup;
      const previousSupport = latest.support;
      const previousRepeat = latest.repeat;
      const previousRevisit = latest.revisit;
      const previousPairCheckin = latest.pairCheckin;
      latest.summary = current;
      latest.finance = finance;
      latest.followup = followup;
      latest.support = support;
      latest.repeat = repeat;
      latest.revisit = revisit;
      latest.pairCheckin = pairCheckin;
      latest.updateCard(current);
      if (["started", "next_week", "next_title", "next_review_on"].some(key => previous?.[key] !== current?.[key])
        || ["next_review_on", "next_title"].some(key =>
          previousFinance?.[key] !== finance?.[key] || previousFollowup?.[key] !== followup?.[key]
          || previousSupport?.[key] !== support?.[key] || previousPairCheckin?.[key] !== pairCheckin?.[key])
        || ["week", "review_on"].some(key => previousRepeat?.[key] !== repeat?.[key])
        || ["week", "day"].some(key => previousRevisit?.[key] !== revisit?.[key])) {
        drawPracticeQueue();
      }
    }
    reportPractices.set(report.id, entry);
    updateCard(entry.summary);
    plan.addEventListener("click", () => {
      const section = linkedReportPending && report.id === linkedReportId
        ? practicePanel || (linkedWeek ? `practice-result-${linkedWeek}` : null) : null;
      showReportPractice(
        report, updateSummary, entry.summary, null, section, section === "finance-dates" ? linkedFinanceDay : null,
        null, section === "finance-current" ? linkedFinanceTarget : null,
      );
    });
    card.append(progress);
    actions.append(plan);
  }
  actions.append(button);
  if (report.has_report_months) {
    reportMonthReviews.set(report.id, {
      report, summary: report.month_next_review ?? report.pair_next_review,
      unfinished: report.month_unfinished_review, yearDue: report.month_year_due,
      yearFollowup: report.month_year_followup, kind: "report-month"
    });
    const months = document.createElement("button");
    months.className = "action secondary";
    months.type = "button";
    months.textContent = report.additional_month_plan ? "Дополнительный план" : "Месяцы отчёта";
    months.dataset.reportMonths = report.id;
    months.addEventListener("click", () => {
      const period = linkedReportPending && linkedReportMonths && report.id === linkedReportId ? linkedMonthPeriod : null;
      let focus = null;
      if (period && linkedYearStep) focus = "report-month-year-title";
      else if (period && linkedBirthday) focus = "report-month-birthday-title";
      openReportMonths(report, period, null, focus);
    });
    actions.append(months);
  } else if (report.can_add_month_plan) {
    const add = document.createElement("button");
    add.className = "action secondary";
    add.type = "button";
    add.textContent = "Добавить план на 12 месяцев";
    add.setAttribute("aria-label", `${add.textContent} · ${report.title}`);
    const details = readingParagraph("Бесплатно, по анкете заказа, с текущего месяца.", "muted");
    details.setAttribute("role", "status");
    add.addEventListener("click", async () => {
      add.disabled = true;
      try {
        await request(`/reports/${report.id}/months`, {method: "POST"});
        await refreshAccount();
        openReportMonths(report);
      } catch (error) { details.textContent = error.message; }
      finally { add.disabled = false; }
    });
    card.append(details);
    actions.append(add);
  }
  if (report.has_solar_months) {
    reportSolarReviews.set(report.id, {
      report, kind: "solar", summary: report.solar_next_review, measurement: report.solar_measurement_review,
    });
    const journalButton = document.createElement("button");
    journalButton.type = "button";
    journalButton.className = "action secondary";
    journalButton.textContent = "Годовой дневник";
    journalButton.dataset.solarJournalReport = report.id;
    journalButton.addEventListener("click", () => {
      const period = linkedReportPending && linkedSolarJournal && report.id === linkedReportId ? linkedPeriod : null;
      openSolarJournal(report, period);
    });
    actions.append(journalButton);
  }
  const solarCalendars = [
    [report.has_solar_months, "Скачать 12 сверок (.ics)", "?period=month", "astro-ai-solar-months.ics"],
    [report.has_solar_reviews, "Скачать 4 сверки (.ics)", "", "astro-ai-solar-reviews.ics"],
  ];
  for (const [available, label, query, filename] of solarCalendars) {
    if (!available) continue;
    const calendar = document.createElement("button");
    calendar.className = "action secondary";
    calendar.type = "button";
    calendar.textContent = label;
    calendar.addEventListener("click", async () => {
      calendar.disabled = true;
      try {
        const blob = await (await request(`/reports/${report.id}/solar-calendar.ics${query}`)).blob();
        saveBrowserFile(blob, filename);
      } catch (error) { status(error.message); }
      finally { calendar.disabled = false; }
    });
    actions.append(calendar);
  }
  card.append(actions);
  return card;
}

function openLinkedLibraryReport(reports) {
  if (linkedReportPending && !byId("library").hidden && !practiceDialog.open && !solarJournalDialog.open
    && !reportMonthsDialog.open && !reportReaderDialog.open) {
    const attribute = linkedReportReading ? "data-report-reading" : linkedReportMonths ? "data-report-months"
      : linkedSolarJournal ? "data-solar-journal-report" : "data-report-plan";
    const action = byId("reports").querySelector(`[${attribute}="${linkedReportId}"]`);
    if (linkedAspect || linkedHouse) {
      const title = reports.find(report => report.id === linkedReportId)?.title || "Отчёт";
      const chartTarget = linkedAspect ? {aspect_key: linkedAspect} : {report_id: linkedReportId, house_key: linkedHouse};
      openReportReading(linkedReportId, title, null, chartTarget);
    } else if (action) action.click();
    else {
      const unavailable = linkedReportReading ? "Этот отчёт недоступен."
        : linkedSolarJournal || linkedReportMonths ? "Этот дневник недоступен." : "Этот план недоступен.";
      status(unavailable + " Проверь, что ты открыл ссылку с аккаунта покупки.");
    }
    linkedReportPending = false;
  }
}

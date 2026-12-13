
function priceLabel(product) {
  if (product.code === "free_mini_report") return "Бесплатно";
  if (product.stars != null) return `${product.stars} ⭐`;
  return new Intl.NumberFormat("ru", {style: "currency", currency: product.currency, minimumFractionDigits: 0, maximumFractionDigits: 2})
    .format(Number(product.price));
}

async function openCheckout(product, selection = null, onReady = () => {}) {
  const options = {method: "POST"};
  if (selection) {
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(selection);
  }
  const {invoice_url: url} = await (await request(`/checkout/${product.id}`, options)).json();
  onReady();
  await new Promise(resolve => {
    telegram.openInvoice(url, outcome => {
      if (outcome === "paid") status("Платёж принят. Готовый PDF появится в чате и в разделе «Мои PDF».");
      if (outcome === "failed") status("Оплата не прошла. Можно открыть счёт ещё раз.");
      resolve();
    });
  });
}

function checkoutStatus(text, places = [], afterPlace = () => checkoutForm.requestSubmit()) {
  const message = byId("checkout-message");
  message.textContent = text;
  message.hidden = !text;
  const choice = byId("solar-place-selection");
  choice.hidden = !places.length;
  const options = byId("solar-place-options");
  options.replaceChildren();
  for (const place of places) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = place.label;
    button.addEventListener("click", () => {
      solarPlaceId = place.id;
      afterPlace();
    });
    options.append(button);
  }
}

function profileLabel(profile, withDetails = true) {
  const parts = [profile.name, profile.birth_date.split("-").reverse().join(".")];
  if (withDetails) parts.push(profile.birth_time || "время неизвестно", profile.birth_utc_offset_label, profile.birth_city);
  return parts.filter(Boolean).join(" · ");
}

function showBirthDetails(select, target) {
  const selected = profiles.find(profile => String(profile.id) === select.value);
  const details = byId(target);
  details.hidden = !selected;
  details.textContent = selected
    ? [selected.birth_time ? `Время рождения ${selected.birth_time}` : "Время рождения неизвестно",
      selected.birth_utc_offset_label, selected.birth_city].filter(Boolean).join(" · ")
    : "";
}

function showProfiles() {
  byId("saved-profiles").hidden = profiles.length === 0;
  birthForm.hidden = profiles.length > 0 && !addingProfile;
  const list = byId("profile-list");
  list.replaceChildren();
  for (const profile of profiles) {
    const entry = document.createElement("li");
    const details = document.createElement("span");
    details.setAttribute("translate", "no");
    details.textContent = profileLabel(profile);
    const actions = document.createElement("div");
    actions.className = "profile-actions";
    if (profile.has_mini_report) {
      const open = document.createElement("button");
      open.type = "button";
      open.className = "action secondary";
      open.textContent = "Мини-разбор";
      open.setAttribute("aria-label", `Открыть мини-разбор анкеты «${profileLabel(profile)}»`);
      open.addEventListener("click", () => openSavedMiniReport(profile, open));
      actions.append(open);
      const week = document.createElement("button");
      week.type = "button";
      week.className = "action secondary";
      week.textContent = "Проба на 7 дней";
      week.setAttribute("aria-label", `Проба на 7 дней для анкеты «${profileLabel(profile)}»`);
      week.addEventListener("click", () => openSavedMiniReport(profile, week, true));
      actions.append(week);
    }
    const revise = document.createElement("button");
    revise.type = "button";
    revise.className = "action secondary";
    revise.textContent = "Уточнить";
    revise.setAttribute("aria-label", `Уточнить данные анкеты «${profile.name}»`);
    revise.addEventListener("click", () => addBirthProfile(profile));
    actions.append(revise);
    entry.append(details, actions);
    list.append(entry);
  }
  showPersonalMonth();
}

function renderMiniReport(report, profile, reportId, hasChart) {
  const target = byId("mini-result");
  const title = document.createElement("h2");
  title.id = "mini-result-heading";
  title.textContent = "Мини-разбор · " + profileLabel(profile);
  target.replaceChildren(title);
  if (hasChart && typeof window.renderChartReview === "function") {
    const chart = document.createElement("button");
    chart.type = "button";
    chart.className = "action secondary";
    chart.textContent = "Разобрать карту";
    chart.addEventListener("click", () => openMiniChart(reportId));
    target.append(chart);
  }
  for (const line of (report || "").split("\n").filter(line => line.trim())) {
    const item = document.createElement(line.startsWith("#") ? "h3" : "p");
    item.textContent = line.replace(/^#+\s*/, "")
      .replace("Мягкий CTA купить полный отчёт", "Если хочется продолжить")
      .replace(/^Мягкий дисклеймер:\s*/, "Об отчёте. ");
    target.append(item);
  }
  const actions = document.createElement("div");
  actions.className = "report-actions";
  if (Number.isInteger(reportId)) {
    const week = document.createElement("button");
    week.type = "button";
    week.className = "action primary";
    week.textContent = "Проба на 7 дней";
    week.addEventListener("click", () => openMiniWeek(reportId));
    actions.append(week);
  }
  if (profile.personal_month) {
    const month = document.createElement("a");
    month.href = "#sky";
    month.className = "action secondary";
    month.textContent = "Открыть личный месяц";
    month.addEventListener("click", () => { monthDestination = {profileId: profile.id, openJournal: false}; });
    actions.append(month);
  }
  const catalogue = document.createElement("a");
  catalogue.href = "#catalog";
  catalogue.className = "action secondary";
  catalogue.textContent = "Сравнить полные отчёты";
  catalogue.addEventListener("click", event => {
    event.preventDefault();
    if (byId("profile").hidden) return;
    reportPickerDestination = profile;
    location.hash = "catalog";
  });
  actions.append(catalogue);
  target.append(actions);
  target.hidden = false;
  target.focus({preventScroll: true});
  target.scrollIntoView({block: "start"});
}

async function openSavedMiniReport(profile, button, openWeek = false) {
  miniReportRequest?.abort();
  const pending = new AbortController();
  miniReportRequest = pending;
  button.disabled = true;
  byId("mini-result").hidden = true;
  status("Открываем мини-разбор…");
  try {
    const response = await request(`/mini-report/${profile.id}`, {signal: pending.signal, cache: "no-store"});
    const {mini_report: report, mini_report_id: reportId, has_mini_chart: hasChart} = await response.json();
    if (miniReportRequest !== pending || pending.signal.aborted) return;
    if (openWeek) await openMiniWeek(reportId);
    else renderMiniReport(report, profile, reportId, hasChart);
    status("");
  } catch (error) {
    if (miniReportRequest === pending && !pending.signal.aborted) status(error.message);
  } finally {
    if (miniReportRequest === pending) miniReportRequest = null;
    button.disabled = false;
  }
}

async function openMiniChart(reportId) {
  if (!Number.isInteger(reportId) || miniChartDialog.open) return;
  miniChartRequest?.abort();
  const pending = new AbortController();
  miniChartRequest = pending;
  const content = byId("mini-chart-content");
  const profile = byId("mini-chart-profile");
  const notice = byId("mini-chart-status");
  content.replaceChildren();
  profile.textContent = "";
  profile.hidden = true;
  notice.textContent = "Открываем карту…";
  notice.hidden = false;
  miniChartDialog.showModal();
  miniChartDialog.scrollTop = 0;
  try {
    const response = await request(`/mini-chart/${reportId}`, {signal: pending.signal, cache: "no-store"});
    const {profile_name, charts} = await response.json();
    if (miniChartRequest !== pending || !miniChartDialog.open) return;
    profile.setAttribute("translate", "no");
    profile.textContent = profile_name;
    profile.hidden = false;
    if (typeof window.renderChartReview !== "function") throw new Error("Просмотрщик карты не загрузился.");
    window.renderChartReview(content, charts, ["Солнце", "Луна", "Меркурий", "Марс"]);
    notice.hidden = true;
  } catch (error) {
    if (miniChartRequest === pending && miniChartDialog.open) notice.textContent = error.message;
  }
}

miniChartDialog.addEventListener("close", () => {
  if (miniChartDialog.open) return;
  miniChartRequest?.abort();
  miniChartRequest = null;
  byId("mini-chart-content").replaceChildren();
  byId("mini-chart-profile").textContent = "";
});

function miniWeekStatus(message) {
  const output = byId("mini-week-status");
  output.textContent = message;
  output.hidden = !message;
}

function drawMiniWeekReminder(reminder) {
  byId("mini-week-reminder").hidden = !reminder?.enabled && !reminder?.available;
  if (!reminder) return;
  const button = byId("mini-week-reminder-toggle");
  button.textContent = reminder.enabled ? "Отключить напоминание" : "Напомнить в Telegram";
  const hours = `${String(reminder.from_hour).padStart(2, "0")}:00–${reminder.until_hour}:00`;
  byId("mini-week-reminder-time").textContent = `Один раз в день сверки · ${hours} · ${reminder.timezone}`;
}

function drawMiniWeek(data) {
  byId("mini-week-profile").textContent = data.profile_name;
  byId("mini-week-action").textContent = data.action;
  const dates = byId("mini-week-dates");
  dates.hidden = !data.starts_on;
  dates.textContent = data.starts_on ? `Начало · ${weekDate(data.starts_on)}. Итоговая сверка · ${weekDate(data.review_on)}.` : "";
  byId("mini-week-start").hidden = Boolean(data.starts_on);
  byId("mini-week-form").hidden = !data.starts_on;
  byId("mini-week-repeat").hidden = !data.can_repeat;
  byId("mini-week-history").hidden = !data.history_count;
  byId("mini-week-history-label").textContent = `История проб · ${data.history_count}`;
  drawMiniWeekReminder(data.reminder);
  const fields = data.fields.map(item => {
    const label = document.createElement("label");
    const title = document.createElement("strong");
    title.textContent = item.label;
    const hint = document.createElement("span");
    hint.className = "muted";
    hint.textContent = item.prompt;
    const field = document.createElement("textarea");
    field.rows = 2;
    field.maxLength = data.field_limit;
    field.value = item.value;
    label.append(title, hint, field);
    return label;
  });
  byId("mini-week-takeaway").replaceChildren(fields.pop());
  byId("mini-week-fields").replaceChildren(...fields);
  byId("mini-week-timings").replaceChildren(...data.timings.map(item => {
    const label = document.createElement("label");
    const title = document.createElement("strong");
    title.textContent = item.label;
    const field = document.createElement("input");
    field.type = "number";
    field.inputMode = "numeric";
    field.min = "0";
    field.max = String(data.minute_limit);
    field.step = "1";
    field.value = item.value ?? "";
    label.append(title, field);
    return label;
  }));
  drawMiniWeekOutcome(data);
  byId("mini-week-stored").hidden = true;
  byId("mini-week-stored").textContent = "";
}

function drawMiniWeekOutcome(data) {
  const comparison = byId("mini-week-comparison");
  comparison.textContent = data.comparison || "";
  comparison.hidden = !data.comparison;
  byId("mini-week-compare-reports").hidden = !data.can_compare_reports;
}

async function openMiniWeek(reportId) {
  if (!Number.isInteger(reportId) || miniWeekDialog.open) return;
  const state = {path: `/mini-practice/${reportId}`, controller: new AbortController(), data: null, busy: false};
  miniWeek = state;
  miniWeekDialog.showModal();
  miniWeekStatus("Открываем пробную неделю…");
  try {
    state.data = await (await request(state.path, {signal: state.controller.signal, cache: "no-store"})).json();
    if (miniWeek !== state) return;
    drawMiniWeek(state.data);
    miniWeekStatus("");
  } catch (error) {
    if (miniWeek === state) miniWeekStatus(error.message);
  }
}

async function loadMiniWeekHistory(page = 0) {
  const state = miniWeek;
  if (!state?.data?.history_count || page < 0) return;
  const planKey = state.data.plan_key;
  const requestKey = Symbol();
  state.historyRequest = requestKey;
  const previous = byId("mini-week-history-newer");
  const next = byId("mini-week-history-older");
  const notice = byId("mini-week-history-status");
  const entries = byId("mini-week-history-entries");
  previous.disabled = next.disabled = true;
  notice.textContent = "Открываем историю…";
  notice.hidden = false;
  try {
    const response = await request(`${state.path}/history?page=${page}`, {signal: state.controller.signal, cache: "no-store"});
    const history = await response.json();
    if (miniWeek !== state || state.historyRequest !== requestKey || state.data.plan_key !== planKey) return;
    state.historyPage = history.page;
    entries.replaceChildren(...history.attempts.map(attempt => {
      const article = document.createElement("article");
      const heading = document.createElement("h3");
      heading.textContent = `${weekDate(attempt.starts_on)} — ${weekDate(attempt.review_on)}`;
      const list = document.createElement("dl");
      for (const item of attempt.fields) {
        const label = document.createElement("dt");
        const answer = document.createElement("dd");
        label.textContent = item.label;
        answer.textContent = item.value || "Без записи.";
        list.append(label, answer);
      }
      for (const item of attempt.timings) {
        if (item.value === null) continue;
        const label = document.createElement("dt");
        const answer = document.createElement("dd");
        label.textContent = item.label;
        answer.textContent = `${item.value} мин`;
        list.append(label, answer);
      }
      article.append(heading, list);
      if (attempt.comparison) {
        const comparison = document.createElement("p");
        comparison.textContent = attempt.comparison;
        article.append(comparison);
      }
      return article;
    }));
    previous.hidden = history.page === 0;
    next.hidden = !history.has_older;
    notice.hidden = true;
  } catch (error) {
    if (miniWeek === state && state.historyRequest === requestKey && state.data.plan_key === planKey) notice.textContent = error.message;
  } finally {
    if (miniWeek === state && state.historyRequest === requestKey) previous.disabled = next.disabled = false;
  }
}

function miniWeekDraft(form) {
  return {
    answers: [...form.querySelectorAll("textarea")].map(field => field.value),
    start_minutes: [...form.querySelectorAll("input[type=number]")].map(field => field.value ? field.valueAsNumber : null),
  };
}

function miniWeekHasChanges(data, draft) {
  return draft.answers.some((value, index) => value !== data.fields[index].value)
    || draft.start_minutes.some((value, index) => value !== data.timings[index].value);
}

async function updateMiniWeek(action) {
  const state = miniWeek;
  if (!state?.data || state.busy) return;
  const form = byId("mini-week-form");
  const draft = miniWeekDraft(form);
  const body = {plan_key: state.data.plan_key};
  if (action === "repeat" && (!form.reportValidity() || miniWeekHasChanges(state.data, draft))) {
    miniWeekStatus("Сохрани ответы, чтобы они попали в историю.");
    byId("mini-week-status").scrollIntoView({block: "nearest"});
    return;
  }
  if (action === "note") {
    Object.assign(body, draft, {revision: state.data.revision});
  }
  if (action === "reminders") body.enabled = !state.data.reminder.enabled;
  state.busy = true;
  const start = byId("mini-week-start");
  const save = byId("mini-week-save");
  const repeat = byId("mini-week-repeat");
  const reminderButton = byId("mini-week-reminder-toggle");
  start.disabled = save.disabled = repeat.disabled = reminderButton.disabled = true;
  try {
    const response = await request(`${state.path}/${action}`, {method: "PUT", signal: state.controller.signal,
      headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    const result = await response.json();
    if (miniWeek !== state) return;
    if (action === "reminders") {
      state.data.reminder = result;
      drawMiniWeekReminder(result);
      miniWeekStatus(body.enabled ? "Напоминание включено." : "Напоминание отключено.");
    } else {
      state.data = result;
      drawMiniWeek(state.data);
      if (action === "repeat") {
        byId("mini-week-history").open = false;
        byId("mini-week-history-entries").replaceChildren();
        miniWeekStatus("Новая неделя началась. Предыдущая в истории проб.");
        byId("mini-week-status").scrollIntoView({block: "nearest"});
      } else miniWeekStatus(action === "note" ? "Ответы сохранены." : "Пробная неделя началась.");
    }
  } catch (error) {
    if (miniWeek !== state) return;
    if (error.status === 409 && action !== "start") {
      try {
        const latest = await (await request(state.path, {signal: state.controller.signal, cache: "no-store"})).json();
        if (miniWeek !== state) return;
        drawMiniWeekReminder(latest.reminder);
        if (action === "note") {
          const stored = byId("mini-week-stored");
          stored.textContent = "Сохранённый вариант\n\n" + [
            ...latest.fields.map(item => `${item.label}\n${item.value || "Пусто"}`),
            ...latest.timings.map(item => `${item.label}\n${item.value === null ? "Пусто" : `${item.value} мин`}`),
          ].join("\n\n");
          stored.hidden = false;
          state.data = latest;
          drawMiniWeekOutcome(latest);
          miniWeekStatus("Ответы изменились в другом окне. Сверь варианты и сохрани нужный.");
        } else if (action === "repeat") {
          state.data = latest;
          drawMiniWeek(latest);
          miniWeekStatus(error.message);
        } else {
          state.data.reminder = latest.reminder;
          miniWeekStatus(error.message);
        }
      } catch (reloadError) {
        if (miniWeek === state) miniWeekStatus(reloadError.message);
      }
    } else miniWeekStatus(error.message);
  } finally {
    state.busy = false;
    if (miniWeek === state) start.disabled = save.disabled = repeat.disabled = reminderButton.disabled = false;
  }
}

async function downloadMiniWeek() {
  const state = miniWeek;
  if (!state?.data?.review_on) return;
  const button = byId("mini-week-calendar");
  button.disabled = true;
  try {
    const query = new URLSearchParams({starts_on: state.data.starts_on});
    const response = await request(`${state.path}/calendar.ics?${query}`, {signal: state.controller.signal, cache: "no-store"});
    if (miniWeek === state) saveBrowserFile(await response.blob(), "astro-ai-mini-week.ics");
  } catch (error) {
    if (miniWeek === state) miniWeekStatus(error.message);
  } finally {
    if (miniWeek === state) button.disabled = false;
  }
}

byId("mini-week-start").addEventListener("click", () => updateMiniWeek("start"));
byId("mini-week-repeat").addEventListener("click", () => updateMiniWeek("repeat"));
byId("mini-week-history").addEventListener("toggle", event => {
  if (event.currentTarget.open) loadMiniWeekHistory();
});
byId("mini-week-history-newer").addEventListener("click", () => loadMiniWeekHistory((miniWeek?.historyPage || 0) - 1));
byId("mini-week-history-older").addEventListener("click", () => loadMiniWeekHistory((miniWeek?.historyPage || 0) + 1));
byId("mini-week-reminder-toggle").addEventListener("click", () => updateMiniWeek("reminders"));
byId("mini-week-form").addEventListener("submit", event => {
  event.preventDefault();
  updateMiniWeek("note");
});
byId("mini-week-calendar").addEventListener("click", downloadMiniWeek);
byId("mini-week-compare-reports").addEventListener("click", () => {
  if (!miniWeek?.data?.can_compare_reports || miniWeek.busy) return;
  const form = byId("mini-week-form");
  if (!form.reportValidity() || miniWeekHasChanges(miniWeek.data, miniWeekDraft(form))) {
    miniWeekStatus("Сохрани изменения перед переходом к отчётам.");
    byId("mini-week-status").scrollIntoView({block: "nearest"});
    return;
  }
  const profile = profiles.find(item => item.id === miniWeek.data.profile_id);
  if (!profile) {
    miniWeekStatus("Анкета недоступна. Открой список анкет и попробуй снова.");
    return;
  }
  reportPickerDestination = profile;
  miniWeekDialog.close();
  location.hash = "catalog";
});
miniWeekDialog.addEventListener("close", () => {
  if (miniWeekDialog.open) return;
  miniWeek?.controller.abort();
  miniWeek = null;
  byId("mini-week-form").hidden = true;
  byId("mini-week-start").hidden = true;
  byId("mini-week-repeat").hidden = true;
  byId("mini-week-repeat").disabled = false;
  byId("mini-week-history").open = false;
  byId("mini-week-history").hidden = true;
  byId("mini-week-history-entries").replaceChildren();
  byId("mini-week-history-newer").hidden = true;
  byId("mini-week-history-older").hidden = true;
  byId("mini-week-reminder").hidden = true;
  byId("mini-week-profile").textContent = "";
  byId("mini-week-action").textContent = "";
  byId("mini-week-dates").hidden = true;
  byId("mini-week-fields").replaceChildren();
  byId("mini-week-timings").replaceChildren();
  byId("mini-week-takeaway").replaceChildren();
  drawMiniWeekOutcome({});
  byId("mini-week-stored").textContent = "";
  byId("mini-week-stored").hidden = true;
  byId("mini-week-calendar").disabled = false;
  byId("mini-week-start").disabled = false;
  byId("mini-week-save").disabled = false;
  byId("mini-week-reminder-toggle").disabled = false;
});

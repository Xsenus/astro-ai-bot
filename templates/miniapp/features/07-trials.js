
function launchId(parameter) {
  const value = launchOptions.get(parameter);
  return /^[1-9]\d{0,9}$/.test(value || "") && Number(value) <= 2147483647 ? Number(value) : null;
}

async function openLinkedReportTrial(products) {
  if (byId("catalog").hidden || checkoutDialog.open) return;
  if (!signed) {
    status("Открой пробу из личного чата с ботом в Telegram.");
    return;
  }
  await accountRequest;
  if (byId("catalog").hidden || checkoutDialog.open) return;
  const product = products.find(item => item.id === launchId("product") && item.has_trial);
  const profileId = launchId("profile");
  const partnerId = launchId("partner");
  const focusOptions = [["finance_focus", product?.finance_focuses], ["child_focus", product?.child_focuses]]
    .filter(([field]) => launchOptions.has(field));
  const validFocus = focusOptions.every(([field, labels]) => Object.hasOwn(labels || {}, launchOptions.get(field)));
  const savedOptions = Object.fromEntries(focusOptions.map(([field]) => [field, launchOptions.get(field)]));
  if (!product || !profileId || (launchOptions.has("partner") && !partnerId)
      || !validFocus || !openCheckoutOptions(product, {
        tryFirst: true, selection: {profileId, partnerId}, savedOptions,
      })) {
    status("Не удалось открыть эту пробу. Выбери отчёт и анкету заново.");
  }
}

function savedTrialRow(item, review = false) {
  const row = document.createElement("li");
  row.className = "saved-trial-item";
  row.dataset.trialId = item.id;
  const button = document.createElement("button");
  button.className = "secondary action";
  button.type = "button";
  button.textContent = item.title + " · " + item.step_title;
  button.addEventListener("click", () => openSavedTrial(item.id, null, review));
  const details = review ? [] : [new Date(item.created_at).toLocaleDateString("ru")];
  if (item.review_on) details.push("Сверка " + weekDate(item.review_on, shortCalendarDate));
  if (item.review_done) details.push("Итог записан");
  else if (!review && item.has_note) details.push("есть наблюдение");
  row.append(button, readingParagraph(details.join(" · "), "muted"));
  return row;
}

async function loadSavedTrials(older = false) {
  if (older && (!savedTrialsCursor || savedTrialsRequest)) return;
  savedTrialsRequest?.abort();
  const pending = new AbortController();
  savedTrialsRequest = pending;
  const notice = byId("saved-trials-status");
  const list = byId("saved-trials-list");
  const next = byId("saved-trials-more");
  next.disabled = true;
  notice.textContent = "Загружаем пробы…";
  notice.hidden = false;
  try {
    const page = older ? `?before=${savedTrialsCursor}` : "";
    const data = await (await request("/saved-trials" + page, {signal: pending.signal})).json();
    if (savedTrialsRequest !== pending) return;
    if (!older) {
      list.replaceChildren();
      const reviews = data.reviews || [];
      byId("saved-trial-reviews").hidden = !reviews.length;
      byId("saved-trial-review-list").replaceChildren(...reviews.map(item => savedTrialRow(item, true)));
    }
    const inReviews = new Set([...byId("saved-trial-review-list").children].map(row => row.dataset.trialId));
    list.append(...data.items.filter(item => !inReviews.has(String(item.id))).map(item => savedTrialRow(item)));
    savedTrialsCursor = data.next_before;
    next.hidden = !savedTrialsCursor;
    notice.textContent = list.childElementCount || inReviews.size ? "" : "Здесь будут сохранённые бесплатные пробы.";
    notice.hidden = !notice.textContent;
  } catch (error) {
    if (!pending.signal.aborted) notice.textContent = error.message;
  } finally {
    if (savedTrialsRequest === pending) {
      savedTrialsRequest = null;
      next.disabled = false;
    }
  }
}

function savedTrialMessage(message) {
  const status = byId("saved-trial-status");
  status.textContent = message;
  status.hidden = !message;
}

async function downloadTrialWorksheet(button, path, options, isCurrent, showError) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Готовим лист PDF…";
  try {
    const response = await request(path, {...options, cache: "no-store"});
    const file = await response.blob();
    if (isCurrent()) saveBrowserFile(file, "astro-ai-trial-worksheet.pdf");
  } catch (error) {
    if (isCurrent()) showError(error.message);
  } finally {
    button.textContent = label;
    button.disabled = false;
  }
}

function savedTrialBusy(busy) {
  const state = savedTrial;
  state.busy = busy;
  byId("saved-trial-practice-back").disabled = busy;
  savedTrialDialog.querySelector('form[method="dialog"] button').disabled = busy && Boolean(state.returnPractice);
  for (const id of ["saved-trial-save", "saved-trial-delete", "saved-trial-reload", "saved-trial-buy", "saved-trial-review-save"]) {
    byId(id).disabled = busy || (state.stale && id !== "saved-trial-reload");
  }
  for (const input of [byId("saved-trial-note"), byId("saved-trial-review-note"), ...state.answers]) input.readOnly = busy;
  byId("saved-trial-review-day").disabled = busy;
  byId("saved-trial-reload").hidden = !state.stale;
  updateTrialReviewControls();
}

function mergeTrialDraft(worksheet, saved, draft) {
  const local = readTrialNote(worksheet, draft.text);
  if (draft.base === undefined) return local;
  const base = readTrialNote(worksheet, draft.base);
  if (!local.values || !base.values || !saved.values) return draft.text === draft.base ? saved : local;
  const note = local.note === base.note ? saved.note : local.note;
  return {
    note, position: saved.position ?? local.position,
    values: local.values.map((value, index) => value === base.values[index] ? saved.values[index] : value),
  };
}

function drawSavedTrialRecord(state, draft = null) {
  const {trial, text} = state.record;
  const saved = readTrialNote(trial.worksheet, text);
  const shown = draft ? mergeTrialDraft(trial.worksheet, saved, draft) : saved;
  state.savedParts = saved;
  state.worksheetPosition = shown.position;
  state.answers = renderTrialExercise(byId("saved-trial-exercise"), trial, shown.values !== null, shown.values ?? []);
  byId("saved-trial-note").value = shown.note;
  byId("saved-trial-note-label").textContent = state.answers.length ? "Дополнительное наблюдение" : "Моё наблюдение";
  const current = byId("saved-trial-current");
  current.hidden = !draft;
  current.textContent = draft ? [
    text ? "Сохранённый вариант · " + text : "Сохранённая заметка пуста.",
    state.record.review_on ? "Дата сверки · " + weekDate(state.record.review_on, shortCalendarDate) : "",
    state.record.review_text ? "Сохранённый итог · " + state.record.review_text : "",
  ].filter(Boolean).join("\n") : "";
}

function savedTrialText(state) {
  const note = byId("saved-trial-note").value;
  const values = trialAnswerValues(state.answers);
  const previous = state.savedParts.values ?? [];
  if (note === state.savedParts.note && values.length === previous.length &&
    values.every((value, index) => value === previous[index])) return state.record.text;
  return writeTrialNote(state.record.trial.worksheet, note, values, state.worksheetPosition);
}

function trialReviewDraft(record) {
  return {
    on: byId("saved-trial-review-day").value || null, text: byId("saved-trial-review-note").value.trim(),
    baseOn: record.review_on || null, baseText: record.review_text || "",
  };
}

function updateTrialReviewControls() {
  const calendar = byId("saved-trial-review-calendar");
  const state = savedTrial;
  const record = state?.record;
  const pending = record?.review_on && !record.review_done && record.review_on === byId("saved-trial-review-day").value &&
    !byId("saved-trial-review-note").value.trim();
  calendar.hidden = !pending;
  calendar.disabled = !state || state.busy || state.stale;
  const reminder = pending && record.review_reminder;
  const button = byId("saved-trial-reminder");
  button.hidden = !(reminder?.enabled || reminder?.available);
  button.disabled = calendar.disabled;
  button.textContent = reminder?.enabled ? "Отключить напоминание" : "Напомнить в Telegram";
  const status = byId("saved-trial-reminder-status");
  status.hidden = !reminder || button.hidden && !reminder.attempted;
  if (status.hidden) {
    status.textContent = "";
  } else if (reminder.sent) {
    status.textContent = "Напоминание отправлено в личный чат.";
  } else if (reminder.attempted) {
    status.textContent = "Доставка напоминания не подтверждена.";
  } else {
    const hours = [reminder.from_hour, reminder.until_hour].map(hour => String(hour).padStart(2, "0") + ":00").join("–");
    const deliveryTime = `В день сверки, ${hours} по часовому поясу анкеты (${reminder.timezone}).`;
    status.textContent = reminder.enabled ? `Напоминание включено. ${deliveryTime}` : `Одно сообщение в личный чат. ${deliveryTime}`;
  }
}

function drawTrialReview(record, draft = null) {
  const selected = draft && draft.on !== draft.baseOn ? draft.on : record.review_on;
  const result = draft && draft.text !== draft.baseText ? draft.text : record.review_text;
  byId("saved-trial-review-day").value = selected || "";
  byId("saved-trial-review-note").value = result || "";
  updateTrialReviewControls();
}

async function openSavedTrial(id, draft = null, review = false, fromQueue = false, returnPractice = null) {
  const state = {id, record: null, answers: [], busy: true, stale: false, fromQueue, returnPractice};
  savedTrial = state;
  const back = byId("saved-trial-practice-back");
  back.hidden = !returnPractice;
  back.disabled = true;
  savedTrialDialog.querySelector('form[method="dialog"] button').disabled = false;
  if (returnPractice) back.textContent = `К неделе ${returnPractice.week} отчёта`;
  byId("saved-trial-title").textContent = "Сохранённая проба";
  byId("saved-trial-content").hidden = true;
  byId("saved-trial-current").hidden = true;
  savedTrialMessage("Открываем пробу…");
  if (!savedTrialDialog.open) savedTrialDialog.showModal();
  try {
    const record = await (await request(`/saved-trials/${id}`, {cache: "no-store"})).json();
    if (savedTrial !== state || !savedTrialDialog.open) return;
    state.record = record;
    if (fromQueue) updatePracticeTrialReview(id, record);
    byId("saved-trial-title").textContent = record.title;
    drawSavedTrialRecord(state, draft);
    drawTrialReview(record, draft?.review);
    const buy = byId("saved-trial-buy");
    buy.hidden = true;
    if (!returnPractice) {
      loadCatalogue().then(() => {
        if (savedTrial === state && savedTrialDialog.open) {
          buy.hidden = !catalogProducts.some(product => product.id === record.product_id);
        }
      });
    }
    byId("saved-trial-content").hidden = false;
    if (draft) byId("saved-trial-current").focus();
    else if (review) byId(record.review_on ? "saved-trial-review-note" : "saved-trial-review-day").focus();
    savedTrialMessage("");
  } catch (error) {
    if (savedTrial === state) savedTrialMessage(error.message);
  } finally {
    if (savedTrial === state) savedTrialBusy(false);
  }
}

async function changeSavedTrial(remove = false) {
  const state = savedTrial;
  if (!state?.record || state.busy || state.stale) return;
  const {id, revision} = state.record;
  const path = `/saved-trials/${id}`;
  const review = trialReviewDraft(state.record);
  const text = remove ? "" : savedTrialText(state);
  if (text.length > byId("saved-trial-note").maxLength) {
    savedTrialMessage("Сократи ответы и заметку. Вместе они должны уложиться в 600 символов.");
    return;
  }
  savedTrialBusy(true);
  try {
    if (remove) {
      await request(path + `?revision=${revision}`, {method: "DELETE"});
    } else {
      const response = await request(path, {method: "PUT", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text, revision})});
      state.record = await response.json();
    }
    if (savedTrial !== state || !savedTrialDialog.open) return;
    loadSavedTrials();
    if (remove) {
      updatePracticeTrialReview(state.id);
      savedTrialDialog.close();
    }
    else {
      drawSavedTrialRecord(state);
      drawTrialReview(state.record, review);
      savedTrialMessage("Заметка сохранена.");
    }
  } catch (error) {
    if (savedTrial === state) {
      state.stale = error.status === 409;
      savedTrialMessage(error.message);
    }
  } finally {
    if (savedTrial === state) savedTrialBusy(false);
  }
}

async function saveTrialReview(event) {
  event.preventDefault();
  const state = savedTrial;
  if (!state?.record || state.busy || state.stale) return;
  const {on, text} = trialReviewDraft(state.record);
  savedTrialBusy(true);
  try {
    const response = await request(`/saved-trials/${state.id}/review`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({review_on: on, text, revision: state.record.revision}),
    });
    const record = await response.json();
    if (savedTrial !== state || !savedTrialDialog.open) return;
    state.record = record;
    updatePracticeTrialReview(state.id, record);
    drawTrialReview(record);
    byId("saved-trial-current").hidden = true;
    loadSavedTrials();
    savedTrialMessage(text ? "Итог сверки сохранён." : on ? "Дата сверки сохранена." : "Дата сверки убрана.");
  } catch (error) {
    if (savedTrial === state) {
      state.stale = error.status === 409;
      savedTrialMessage(error.message);
    }
  } finally {
    if (savedTrial === state) savedTrialBusy(false);
  }
}

async function downloadTrialReview() {
  const state = savedTrial;
  if (!state?.record || state.busy || state.stale || byId("saved-trial-review-calendar").hidden) return;
  savedTrialBusy(true);
  try {
    const response = await request(`/saved-trials/${state.id}/review.ics`, {cache: "no-store"});
    const file = await response.blob();
    if (savedTrial === state && savedTrialDialog.open) saveBrowserFile(file, "astro-ai-trial-review.ics");
  } catch (error) {
    if (savedTrial === state) savedTrialMessage(error.message);
  } finally {
    if (savedTrial === state) savedTrialBusy(false);
  }
}

async function toggleTrialReminder() {
  const state = savedTrial;
  const record = state?.record;
  const button = byId("saved-trial-reminder");
  if (!record?.review_reminder || state.busy || state.stale || button.hidden) return;
  savedTrialBusy(true);
  try {
    const response = await request(`/saved-trials/${record.id}/reminder`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        review_on: record.review_on, revision: record.revision, enabled: !record.review_reminder.enabled,
      }),
    });
    const result = await response.json();
    if (savedTrial !== state || !savedTrialDialog.open) return;
    record.review_reminder = result.review_reminder;
    savedTrialMessage(record.review_reminder.enabled ? "" : "Напоминание отключено.");
  } catch (error) {
    if (savedTrial === state) {
      state.stale = error.status === 409;
      savedTrialMessage(error.message);
    }
  } finally {
    if (savedTrial === state) savedTrialBusy(false);
  }
}

savedTrialDialog.addEventListener("close", () => {
  if (savedTrialDialog.open) return;
  const state = savedTrial;
  savedTrial = null;
  const origin = state?.returnPractice;
  if (origin && origin.state === reportPractice && practiceDialog.open) {
    reportPractice.section = `practice-result-${origin.week}`;
    loadReportPractice(reportPractice);
    return;
  }
  if (state?.fromQueue) {
    const button = document.querySelector(`[data-trial-review-queue="${state.id}"]`);
    const details = button?.closest("details");
    if (details) details.open = true;
    (button || byId(byId("practice-queue").hidden ? "library-heading" : "practice-queue-heading")).focus({preventScroll: true});
  }
});
byId("saved-trial-practice-back").addEventListener("click", () => savedTrialDialog.close());
savedTrialDialog.addEventListener("cancel", event => {
  if (savedTrial?.returnPractice && savedTrial.record && savedTrial.busy) event.preventDefault();
});
byId("saved-trials").addEventListener("toggle", () => {
  if (byId("saved-trials").open) loadSavedTrials();
});
byId("saved-trials-more").addEventListener("click", () => loadSavedTrials(true));
byId("saved-trial-form").addEventListener("submit", event => {
  event.preventDefault();
  changeSavedTrial();
});
byId("saved-trial-delete").addEventListener("click", () => changeSavedTrial(true));
byId("saved-trial-review-form").addEventListener("submit", saveTrialReview);
byId("saved-trial-review-form").addEventListener("input", updateTrialReviewControls);
byId("saved-trial-review-calendar").addEventListener("click", downloadTrialReview);
byId("saved-trial-reminder").addEventListener("click", toggleTrialReminder);
byId("saved-trial-pdf").addEventListener("click", event => {
  const state = savedTrial;
  if (!state?.record) return;
  downloadTrialWorksheet(event.currentTarget, `/saved-trials/${state.id}/worksheet.pdf`, {},
    () => savedTrial === state && savedTrialDialog.open, savedTrialMessage);
});
byId("saved-trial-reload").addEventListener("click", () => {
  const state = savedTrial;
  if (state?.record) openSavedTrial(state.id, {
    base: state.record.text, text: savedTrialText(state), review: trialReviewDraft(state.record),
  }, state.fromQueue || Boolean(state.returnPractice), state.fromQueue, state.returnPractice);
});
byId("saved-trial-buy").addEventListener("click", () => {
  const record = savedTrial?.record;
  if (!record) return;
  const product = catalogProducts.find(item => item.id === record.product_id);
  const {birth_profile_id: profileId, partner_profile_id: partnerId} = record.selection;
  if (product && openCheckoutOptions(product, {selection: {profileId, partnerId}, savedOptions: record.selection, savedTrial: record})) {
    savedTrialDialog.close();
  } else savedTrialMessage("Анкеты или отчёт уже недоступны. Сохранённое упражнение можно прочитать здесь.");
});

function refreshAccount() {
  if (!accountRequest) {
    const initial = byId("report-library-state");
    const retry = byId("report-library-retry");
    if (initial) initial.textContent = "Загружаем отчёты…";
    retry.hidden = true;
    accountRequest = account().catch(error => {
      if (initial?.isConnected) {
        initial.textContent = "Не удалось загрузить отчёты.";
        retry.hidden = false;
      }
      status(error.message);
    }).finally(() => {
      accountRequest = null;
      updateReportLibraryControls();
    });
    updateReportLibraryControls();
  }
  return accountRequest;
}

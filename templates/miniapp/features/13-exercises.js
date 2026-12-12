
function drawPracticeFields(list, rows) {
  list.replaceChildren(...rows.map(row => {
    const item = document.createElement("li");
    const label = document.createElement("strong");
    label.textContent = row.label;
    const guidance = document.createElement("p");
    guidance.textContent = row.guidance;
    item.append(label, guidance);
    if (row.example) {
      const example = document.createElement("p");
      example.className = "muted";
      example.textContent = `Пример · ${row.example}`;
      item.append(example);
    }
    return item;
  }));
}

function drawPracticeNoteActions(target, templates) {
  target.replaceChildren(...templates.map(template => {
    const action = document.createElement("button");
    action.type = "button";
    action.className = "action secondary";
    action.textContent = template.action;
    action.addEventListener("click", () => insertPracticeTemplate(template));
    return action;
  }));
}

function drawRequestReview(review) {
  const section = byId("relationship-request-review");
  section.hidden = !review;
  if (!review) return;
  byId("relationship-request-review-heading").textContent = review.heading;
  byId("relationship-request-review-intro").textContent = review.intro;
  byId("relationship-request-previous").hidden = !review.previous.length;
  byId("relationship-request-review-empty").hidden = Boolean(review.previous.length);
  drawPracticeFields(byId("relationship-request-previous-fields"),
    review.previous.map(({label, value}) => ({label, guidance: value})));
  drawPracticeFields(byId("relationship-request-review-fields"), review.fields);
  const example = byId("relationship-request-review-case");
  example.hidden = !review.case_title;
  example.textContent = review.case_title ? `Продолжение примера · ${review.case_title}` : "";
  byId("relationship-request-review-decision").textContent = review.decision || "";
  drawPracticeNoteActions(byId("relationship-request-review-actions"), [review.activity]);
}

function drawFinanceWorksheet(sheet) {
  const section = byId("finance-worksheet");
  section.hidden = !sheet;
  if (!sheet) return;
  for (const field of ["label", "setup", "example", "decision"]) {
    byId(`finance-worksheet-${field}`).textContent = sheet[field];
  }
  const timeline = byId("finance-worksheet-timeline");
  timeline.textContent = sheet.timeline || "";
  timeline.hidden = !sheet.timeline;
  drawPracticeFields(byId("finance-worksheet-rows"), sheet.rows);
  drawPracticeNoteActions(byId("finance-worksheet-actions"), sheet.note_templates);
}

function financeComparisonCards(rows, firstLabel = "Первый", secondLabel = "Повторный") {
  return rows.filter(row => row.first !== "—" || row.second !== "—").map(row => {
    const card = document.createElement("article");
    const heading = document.createElement("h4");
    heading.textContent = row.label;
    const values = document.createElement("dl");
    for (const [label, value] of [[firstLabel, row.first], [secondLabel, row.second], ["Разница", row.delta]]) {
      const cell = document.createElement("div");
      const term = document.createElement("dt");
      const detail = document.createElement("dd");
      term.textContent = label;
      detail.textContent = value;
      cell.append(term, detail);
      values.append(cell);
    }
    card.append(heading, values);
    return card;
  });
}

function drawFinanceMeasurements(state, trial) {
  const view = state.snapshot.finance_measurements;
  const repeat = state.snapshot.finance_repeat;
  byId("finance-measurements").hidden = !view;
  byId("finance-repeat").hidden = !repeat;
  if (!view) return;
  if (repeat) {
    byId("finance-repeat-day").textContent = repeat.review_on
      ? `Повторный замер · ${weekDate(repeat.review_on, reviewDateFormat)} · неделя ${repeat.week}`
      : `Повторный замер · неделя ${repeat.week}. Дата появится после выбора начала плана.`;
    byId("finance-repeat-schedule").hidden = Boolean(repeat.review_on);
    byId("finance-repeat-calendar").hidden = !repeat.review_on;
  }
  const forms = view.phases.map(phase => financePracticeForm(
    state, phase, "measurements", trial?.week === phase.week ? trial : null,
  ));
  byId("finance-measurement-forms").replaceChildren(...forms);
  byId("finance-measurement-comparison").replaceChildren(...financeComparisonCards(view.comparison));
  const review = view.review;
  byId("finance-followup").hidden = !review;
  byId("finance-worksheet-decision").hidden = Boolean(review);
  if (!review) return;
  byId("finance-followup-title").textContent = review.heading;
  byId("finance-followup-question").textContent = review.question;
  const status = byId("finance-followup-status");
  status.textContent = review.completed ? "Результат проверки записан."
    : review.checkin ? `Сверка ${weekDate(review.checkin.day, reviewDateFormat)}` : "";
  status.hidden = !status.textContent;
  byId("finance-followup-fields").replaceChildren(financePracticeForm(state, review, "finance-followup"));
  const control = review.control;
  byId("finance-control").hidden = !control;
  byId("finance-control-fields").replaceChildren(...(control ? [financePracticeForm(state, control, "control")] : []));
  byId("finance-control-comparison").replaceChildren(...financeComparisonCards(control?.comparison || [], "Повторный", "Контрольный"));
  byId("finance-followup-calendar").hidden = !review.checkin;
  drawCheckinReminder(state, "finance-followup-reminder", "finance_followup_reminder");
}

function drawCheckinReminder(state, panel, key) {
  const reminder = state.snapshot[key];
  const section = byId(panel);
  section.hidden = !reminder || !(reminder.available || reminder.attempted);
  if (section.hidden) return;
  const button = byId(`${panel}-toggle`);
  button.hidden = !reminder.available;
  button.disabled = state.busy;
  const enableLabel = key === "pair_checkin_reminder" ? "Напомнить в Telegram" : "Напомнить о сверке";
  button.textContent = reminder.enabled ? "Отключить напоминание" : enableLabel;
  const time = byId(`${panel}-time`);
  const start = String(reminder.from_hour).padStart(2, "0");
  const end = String(reminder.until_hour).padStart(2, "0");
  time.textContent = reminder.available ? `В день сохранённой сверки с ${start}:00 до ${end}:00 · ${reminder.timezone}`
    : reminder.sent ? "Напоминание уже отправлено." : "Попытка напоминания уже была.";
  const status = byId(`${panel}-status`);
  status.textContent = state.checkinReminderMessages[key] || "";
  status.hidden = !status.textContent;
}

async function toggleCheckinReminder(panel, key, endpoint, extra = {}) {
  const state = reportPractice;
  const reminder = state?.snapshot?.[key];
  if (!state || state.busy || !reminder?.available) return;
  const enabled = !reminder.enabled;
  setPracticeBusy(state, true);
  try {
    const response = await request(`/reports/${state.report.id}/practice/${endpoint}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({day: reminder.review_on, revision: reminder.revision, enabled, ...extra}),
    });
    const updated = await response.json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.snapshot[key] = updated;
    state.checkinReminderMessages[key] = enabled ? "Напоминание включено." : "Напоминание отключено.";
  } catch (error) {
    if (reportPractice !== state || !practiceDialog.open) return;
    if (error.status === 409) {
      delete state.checkinReminderMessages[key];
      await loadReportPractice(state, key === "finance_followup_reminder");
    }
    if (reportPractice === state && practiceDialog.open) practiceStatus(error.message, true);
  } finally {
    if (reportPractice === state && practiceDialog.open) {
      setPracticeBusy(state, false);
      drawCheckinReminder(state, panel, key);
    }
  }
}

function financePracticeForm(state, phase, route, trial = null) {
  const followup = route === "finance-followup";
  const key = `${state.snapshot.plan_key}:${phase.week}:${route}`;
  const draft = state.measurementDrafts.get(key);
  const form = document.createElement("form");
  if (route === "measurements") {
    form.dataset.measurementWeek = String(phase.week);
    form.id = `finance-measurement-${phase.week}`;
    const heading = document.createElement("h4");
    heading.textContent = `${phase.title} · неделя ${phase.week}`;
    form.append(heading);
  }
  const inputs = phase.fields.map((field, index) => {
    const label = document.createElement("label");
    label.textContent = field.label;
    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = field.input_mode || "text";
    input.autocomplete = "off";
    input.maxLength = phase.field_limit || 25;
    input.value = draft?.values[index] ?? field.value;
    const hint = document.createElement("small");
    hint.className = "muted";
    hint.textContent = field.hint;
    label.append(input, hint);
    form.append(label);
    return input;
  });
  const save = document.createElement("button");
  save.type = "submit";
  save.className = "action secondary";
  save.textContent = draft && draft.revision !== phase.revision ? "Сохранить мой вариант"
    : followup ? "Сохранить сверку" : "Сохранить замер";
  const feedback = document.createElement("p");
  feedback.setAttribute("role", "status");
  feedback.className = "muted";
  feedback.textContent = state.measurementMessage?.key === key ? state.measurementMessage.text : "";
  feedback.hidden = !feedback.textContent;
  form.append(save, feedback);
  const values = () => inputs.map(input => input.value);
  function rememberDraft() {
    state.measurementDrafts.set(key, {values: values(), revision: draft ? draft.revision : phase.revision});
  }
  form.addEventListener("input", rememberDraft);
  const trialValues = trial?.measurement_answers;
  if (trialValues?.length === inputs.length && trialValues.some(Boolean)) {
    const transfer = document.createElement("button");
    transfer.type = "button";
    transfer.className = "action secondary";
    transfer.dataset.trialMeasurement = "";
    transfer.textContent = "Перенести замер из пробы";
    transfer.addEventListener("click", () => {
      if (state.busy) return;
      feedback.hidden = false;
      if (draft && draft.revision !== phase.revision) {
        feedback.textContent = "Сначала сверь черновик с сохранённым замером.";
        return;
      }
      const marker = trial.worksheet_marker;
      const entry = state.snapshot.weeks[phase.week - 1]?.entry?.text || "";
      const markers = entry.split(/\r?\n/).filter(line => line.trim() === marker).length;
      if (markers) {
        const worksheet = {note_template: [marker, ...phase.fields.map(field => `${field.label} —`)].join("\n")};
        if (markers !== 1 || readTrialNote(worksheet, entry).position === null) {
          feedback.textContent = "Проверь подписи полей замера в записи недели перед переносом.";
          return;
        }
      }
      let added = false;
      inputs.forEach((input, index) => {
        if (!input.value.trim() && trialValues[index]) {
          input.value = trialValues[index];
          added = true;
        }
      });
      if (!added) {
        feedback.textContent = "Подходящие поля уже заполнены.";
        return;
      }
      rememberDraft();
      feedback.textContent = "Данные добавлены в черновик. Нажми «Сохранить замер», чтобы увидеть их в сравнении.";
    });
    form.insertBefore(transfer, feedback);
  }
  form.addEventListener("submit", event => {
    event.preventDefault();
    saveFinancePracticeForm(state, phase, route, key, values(), feedback);
  });
  return form;
}

async function saveFinancePracticeForm(state, phase, route, key, values, feedback) {
  if (state.busy) return;
  const plan = state.snapshot.plan_key;
  const followup = route === "finance-followup";
  const control = route === "control";
  feedback.hidden = false;
  feedback.textContent = "Сохраняем…";
  setPracticeBusy(state, true);
  try {
    const response = await request(`/reports/${state.report.id}/practice/${phase.week}/${control ? "measurements" : route}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({plan_key: plan, revision: phase.revision, values, ...(control ? {control} : {})}),
    });
    const snapshot = await response.json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.measurementDrafts.delete(key);
    state.measurementMessage = {key, text: followup ? "Сверка сохранена." : "Замер сохранён."};
    delete state.checkinReminderMessages.finance_followup_reminder;
    state.snapshot = snapshot;
    drawReportPractice(state);
  } catch (error) {
    if (reportPractice !== state || !practiceDialog.open) return;
    if (error.status === 409) {
      state.measurementMessage = {key, text: error.message};
      await loadReportPractice(state, followup);
    } else feedback.textContent = error.message;
  } finally {
    if (reportPractice === state && practiceDialog.open) {
      setPracticeBusy(state, false);
      const selector = control ? "#finance-control-fields button" : followup ? "#finance-followup-fields button"
        : `[data-measurement-week="${phase.week}"] button`;
      practiceDialog.querySelector(selector)?.focus({preventScroll: true});
    }
  }
}

function drawRelationshipPractice(sheet, checkin, paired) {
  const section = byId("relationship-practice");
  section.hidden = !sheet;
  if (!sheet) return;
  for (const field of ["heading", "intro", "basis", "lead", "example"]) {
    byId(`relationship-practice-${field}`).textContent = sheet[field] || "";
  }
  byId("relationship-practice-basis").hidden = !sheet.basis;
  byId("relationship-practice-lead").hidden = !sheet.lead;
  if (sheet.lead) byId("relationship-practice-intro").textContent = `Тема из плана · ${sheet.intro}`;
  byId("relationship-practice-example").hidden = !sheet.example;
  const example = byId("relationship-practice-case");
  example.hidden = !sheet.worked_case?.title;
  example.textContent = sheet.worked_case?.title ? `Вымышленный пример · ${sheet.worked_case.title}` : "";
  byId("pair-checkin").hidden = !checkin;
  if (checkin) {
    const rows = [
      {label: "Договорились попробовать", guidance: checkin.step},
      {label: "Признак результата", guidance: checkin.criterion},
      {label: "Дата сверки", guidance: checkin.day
        ? weekDate(checkin.day, shortCalendarDate) : "Дата пока не выбрана."},
    ];
    drawPracticeFields(byId("pair-checkin-fields"), rows.filter(row => row.guidance));
    byId("pair-checkin-download").hidden = !checkin.day;
  }
  byId("relationship-practice-fields").hidden = Boolean(paired);
  if (!paired) drawPracticeFields(byId("relationship-practice-fields"), sheet.fields);
  drawPracticeNoteActions(byId("relationship-practice-actions"), paired ? [] : [sheet.activity]);
}

function drawPairCheckinDate(state, checkin, revision) {
  const form = byId("pair-checkin-date-form");
  const input = byId("pair-checkin-date");
  const status = byId("pair-checkin-date-status");
  form.hidden = !revision;
  status.textContent = state.pairDateMessage || "";
  status.hidden = !status.textContent;
  if (!revision) return;
  input.value = state.pairDateDraft?.day ?? checkin.day ?? "";
  form.oninput = () => {
    state.pairDateDraft = {day: input.value, revision: state.pairDateDraft?.revision ?? revision};
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (state.busy || !input.value) return;
    const day = input.value;
    const submittedRevision = state.pairDateDraft?.revision ?? revision;
    const hadReminder = state.snapshot.pair_checkin_reminder?.enabled;
    status.textContent = "Сохраняем дату…";
    status.hidden = false;
    setPracticeBusy(state, true);
    try {
      const result = await request(`/reports/${state.report.id}/practice/pair-checkin-date`, {
        method: "PUT", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({day, plan_key: state.snapshot.plan_key, revision: submittedRevision}),
      });
      const snapshot = await result.json();
      if (reportPractice !== state || !practiceDialog.open) return;
      state.snapshot = snapshot;
      state.pairDateDraft = null;
      state.pairDateMessage = hadReminder && day !== checkin.day
        ? "Дата сохранена. Напоминание на новый день можно включить ниже." : "Дата сверки сохранена.";
      delete state.checkinReminderMessages.pair_checkin_reminder;
      drawReportPractice(state);
    } catch (error) {
      if (reportPractice !== state || !practiceDialog.open) return;
      state.pairDateMessage = error.message;
      status.textContent = error.message;
      if (error.status === 409) {
        await loadReportPractice(state);
        if (state.pairDateDraft && state.snapshot?.pair_checkin_edit_revision !== submittedRevision) {
          state.pairDateDraft.revision = state.snapshot?.pair_checkin_edit_revision;
        }
      }
    } finally {
      if (reportPractice === state && practiceDialog.open) setPracticeBusy(state, false);
    }
  };
}

function drawPairAgreement(state, agreement) {
  byId("pair-agreement").hidden = !agreement;
  if (!agreement) return;
  byId("pair-agreement-month").hidden = !state.snapshot.pair_month;
  const legacy = byId("pair-agreement-legacy");
  legacy.hidden = !agreement.legacy;
  legacy.textContent = agreement.legacy ? `Ранее записали вместе · ${agreement.legacy}` : "";
  const form = byId("pair-agreement-form");
  const draft = state.agreementDraft;
  const feedback = byId("pair-agreement-status");
  feedback.textContent = state.agreementMessage || "";
  feedback.hidden = !feedback.textContent;
  const fields = agreement.fields.map((field, index) => {
    const label = document.createElement("label");
    label.textContent = field.label;
    const input = document.createElement("textarea");
    input.rows = 2;
    input.maxLength = agreement.field_limit;
    input.value = draft?.values[index] ?? field.value;
    const hint = document.createElement("small");
    hint.className = "muted";
    hint.textContent = field.guidance;
    label.append(input, hint);
    if (field.before) {
      const original = document.createElement("small");
      original.textContent = `В первом разговоре · ${field.before}`;
      input.before(original);
    }
    if (draft?.revision !== agreement.revision && draft && field.value !== input.value) {
      const saved = document.createElement("small");
      saved.textContent = `Сохранено сейчас · ${field.value || "пусто"}`;
      input.before(saved);
    }
    return {label, input};
  });
  byId("pair-agreement-fields").replaceChildren(...fields.map(field => field.label));
  const values = () => fields.map(field => field.input.value);
  form.oninput = () => { state.agreementDraft = {values: values(), revision: draft?.revision ?? agreement.revision}; };
  form.onsubmit = async event => {
    event.preventDefault();
    if (state.busy) return;
    state.agreementDraft = {values: values(), revision: agreement.revision};
    feedback.hidden = false;
    feedback.textContent = "Сохраняем…";
    setPracticeBusy(state, true);
    try {
      const result = await request(`/reports/${state.report.id}/practice/${agreement.week}/result`, {
        method: "PUT", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({plan_key: state.snapshot.plan_key, revision: agreement.revision,
          text: "", agreement_answers: values()}),
      });
      const snapshot = await result.json();
      if (reportPractice !== state || !practiceDialog.open) return;
      state.snapshot = snapshot;
      state.agreementDraft = null;
      state.agreementMessage = "Сверка сохранена.";
      delete state.checkinReminderMessages.pair_checkin_reminder;
      drawReportPractice(state);
    } catch (error) {
      if (reportPractice !== state || !practiceDialog.open) return;
      state.agreementMessage = error.message;
      feedback.textContent = error.message;
      if (error.status === 409) await loadReportPractice(state);
    } finally {
      if (reportPractice === state && practiceDialog.open) setPracticeBusy(state, false);
    }
  };
}

function drawPracticeConversation(conversation, topics = [], cards = {}) {
  byId("report-practice-conversation").hidden = !conversation;
  if (!conversation) return;
  const perspectives = byId("practice-pair-perspectives");
  perspectives.hidden = !topics.length;
  byId("practice-pair-topics").replaceChildren(...topics.map(topic => {
    const article = document.createElement("article");
    const title = document.createElement("h4");
    title.textContent = topic.title;
    const people = document.createElement("ul");
    people.replaceChildren(...topic.people.map((person, index) => {
      const item = document.createElement("li");
      const label = document.createElement("strong");
      const question = document.createElement("p");
      const card = index === 0 ? "Первая карта" : "Вторая карта";
      label.textContent = `${card} · ${person.basis || "Вопрос по вашему опыту"}`;
      question.textContent = person.question;
      item.append(label, question);
      return item;
    }));
    const trial = document.createElement("p");
    trial.textContent = `Попробуйте вместе · ${topic.trial}`;
    article.append(title, people, trial);
    return article;
  }));
  const pairCards = Object.entries(cards);
  byId("practice-pair-cards").hidden = !pairCards.length;
  byId("practice-pair-card-items").replaceChildren(...pairCards.map(([title, text]) => pairCardPreview(text, title)));
  byId("practice-conversation-topic").textContent = conversation.topic;
  byId("practice-conversation-basis").textContent = conversation.basis || "";
  byId("practice-conversation-basis").hidden = !conversation.basis;
  byId("practice-conversation-situation").textContent =
    conversation.situation + " Выберите спокойный момент, когда оба готовы поговорить.";
  byId("practice-conversation-question").textContent = conversation.question;
  byId("practice-conversation-result").textContent = conversation.result;
  const example = byId("practice-pair-example");
  example.open = false;
  example.hidden = !conversation.worked_example;
  if (conversation.worked_example) {
    example.querySelector("summary").textContent = `Пример разговора · ${conversation.worked_example.title}`;
    drawPracticeFields(example.querySelector("ul"), conversation.steps.map((step, index) => ({
      label: step.label, guidance: conversation.worked_example.conversation[index],
    })));
  }
  byId("practice-conversation-steps").replaceChildren(...conversation.steps.map(step => {
    const item = document.createElement("li");
    const label = document.createElement("strong");
    label.textContent = `${step.label} · ${step.minutes} мин`;
    const instruction = document.createElement("p");
    instruction.textContent = step.instruction;
    item.append(label, instruction);
    return item;
  }));
}

function drawChildObservations(observations, previous, checkin) {
  byId("child-observations").hidden = !observations;
  const comparison = observations?.comparison_example;
  const example = byId("child-comparison-example");
  example.hidden = !comparison;
  if (comparison) {
    example.querySelector("summary").textContent = comparison.heading;
    byId("child-comparison-intro").textContent = comparison.intro;
    byId("child-comparison-setting").textContent = comparison.setting;
    byId("child-comparison-summary").textContent = comparison.comparison;
    byId("child-comparison-step").textContent = comparison.next_step;
    byId("child-comparison-episodes").replaceChildren(...comparison.episodes.map(row => {
      const item = document.createElement("li");
      item.classList.toggle("different-setting", row.different_setting);
      const heading = document.createElement("strong");
      heading.textContent = row.heading;
      item.append(heading);
      if (row.different_setting) item.append(readingParagraph("Другая обстановка", "muted"));
      item.append(readingParagraph(`${row.context} ${row.action}`));
      return item;
    }));
  }
  if (!observations) return;
  for (const field of ["situation", "change", "observe", "example"]) {
    byId(`practice-observations-${field}`).textContent = observations[field];
  }
  byId("practice-observations-age").textContent = [observations.age_band, observations.focus_label].filter(Boolean).join(" · ");
  const review = observations.support_review;
  byId("child-support-review").hidden = !review;
  if (review) {
    byId("child-support-notes").hidden = !previous;
    if (previous) {
      byId("child-support-groups").replaceChildren(...previous.groups.map(group => {
        const article = document.createElement("article");
        const title = document.createElement("h5");
        title.textContent = group.title;
        article.append(title);
        if (!group.episodes.length) article.append(readingParagraph("Пока нет записей.", "muted"));
        else {
          const list = document.createElement("ol");
          list.replaceChildren(...group.episodes.map(episode => {
            const item = document.createElement("li");
            item.value = episode.number;
            item.textContent = episode.text;
            return item;
          }));
          article.append(list);
        }
        return article;
      }));
      byId("child-support-decision").hidden = !previous.decision;
      byId("child-support-decision").textContent = previous.decision ? `Что решили попробовать · ${previous.decision}` : "";
    }
    byId("child-support-action").textContent = review.action;
    byId("child-support-example").textContent = `Пример · ${review.example}`;
    const step = byId("child-support-step");
    step.hidden = !checkin?.step;
    step.textContent = checkin?.step ? `Что стоит повторить · ${checkin.step}` : "";
    const day = byId("child-support-day");
    day.hidden = !checkin?.day;
    day.textContent = checkin?.day ? `Повторная сверка · ${weekDate(checkin.day, reviewDateFormat)}` : "";
    byId("child-support-date-hint").hidden = Boolean(checkin?.day);
    byId("child-support-calendar").hidden = !checkin?.day;
    drawPracticeNoteActions(byId("child-support-actions"), [review.activity]);
  }
}

function drawVipStart(vip) {
  byId("vip-start").hidden = !vip;
  if (!vip) return;
  byId("practice-vip-choices").replaceChildren(...vip.choices.map(choice => {
    const card = document.createElement("details");
    card.className = "practice-vip-choice";
    card.name = "practice-vip-topics";
    const summary = document.createElement("summary");
    summary.textContent = choice.topic;
    const basis = document.createElement("p");
    basis.className = "muted";
    basis.textContent = choice.basis || "";
    basis.hidden = !choice.basis;
    const action = document.createElement("p");
    action.textContent = choice.action;
    const result = document.createElement("p");
    result.textContent = `Что записать · ${choice.result}`;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action secondary";
    button.textContent = "Запланировать этот шаг";
    button.addEventListener("click", () => insertPracticeTemplate(choice));
    card.append(summary, basis, action, result, button);
    return card;
  }));
  byId("practice-vip-month").hidden = !vip.month;
  if (vip.month) {
    byId("practice-vip-formula").textContent = `${vip.month.label} · ${vip.month.formula}`;
    byId("practice-vip-question").textContent = vip.month.question;
  }
  const goal = vip.goal;
  byId("vip-goal").hidden = !goal;
  if (!goal) return;
  byId("practice-vip-goal-action").textContent = goal.step.action;
  byId("practice-vip-goal-fields").replaceChildren(...goal.fields.flatMap(([label, hint]) => {
    const name = document.createElement("dt");
    name.textContent = label;
    const guidance = document.createElement("dd");
    guidance.textContent = hint;
    return [name, guidance];
  }));
  byId("practice-vip-goal-insert").onclick = () => insertPracticeTemplate(goal);
}

function fillNoteTemplate(input, activity) {
  const template = activity.note_template;
  const prefix = input.value ? `${input.value}\n\n` : "";
  const text = prefix + template;
  let caret;
  const lines = input.value.split(/\r?\n/).map(line => line.trim());
  const present = activity.note_marker ? lines.includes(activity.note_marker)
    : template.split("\n\n").every(label => lines.some(line => line.startsWith(label)));
  let message;
  if (present) {
    message = "Шаблон уже есть в заметке.";
  } else if (text.length > input.maxLength) {
    message = "Освободи место в заметке и попробуй снова.";
  } else {
    input.value = text;
    input.dispatchEvent(new Event("input"));
    caret = prefix.length + template.indexOf("\n") + 1;
    message = "Шаблон добавлен. Допиши ответы и сохрани запись.";
  }
  input.focus();
  if (caret !== undefined) input.setSelectionRange(caret, caret);
  return message;
}

function insertPracticeTemplate(activity) {
  if (!activity || reportPractice.busy) return;
  const editor = byId(`practice-result-${activity.week}`);
  if (!editor) return;
  editor.open = true;
  const feedback = editor.querySelector('[role="status"]');
  feedback.textContent = fillNoteTemplate(editor.querySelector("textarea"), activity);
  feedback.hidden = false;
}

function previousPracticeResult(week, snapshot) {
  const previous = snapshot.weeks[week.previous_result_week - 1];
  const details = document.createElement("details");
  details.className = "practice-result practice-previous-result";
  const summary = document.createElement("summary");
  summary.textContent = `Предыдущая запись · неделя ${previous.number}`;
  const title = document.createElement("strong");
  title.textContent = previous.title;
  const note = document.createElement("p");
  note.className = "practice-result-saved";
  note.textContent = previous.entry.text;
  const question = document.createElement("p");
  question.className = "muted";
  question.textContent = snapshot.previous_result_question;
  details.append(summary, title, note, question);
  return details;
}

function practiceTrialNote(note, editor, observations) {
  const details = byId("practice-trial-note").content.firstElementChild.cloneNode(true);
  const date = new Date(note.created_at).toLocaleDateString("ru");
  details.querySelector("[data-trial-created]").textContent = `Проба сохранена ${date}`;
  const initial = details.querySelector("[data-trial-initial]");
  initial.hidden = !note.text;
  initial.querySelector(".practice-result-saved").textContent = note.text;
  const plannedReview = details.querySelector("[data-trial-review-date]");
  if (note.review_on) {
    plannedReview.textContent = `Плановая дата сверки · ${weekDate(note.review_on, shortCalendarDate)}`;
    plannedReview.hidden = false;
  }
  const review = details.querySelector("[data-trial-review]");
  review.hidden = !note.review_text;
  review.querySelector(".practice-result-saved").textContent = note.review_text || "";
  const input = editor.querySelector("textarea");
  const hint = details.querySelector('[role="status"]');
  function addText(text, marker) {
    hint.hidden = true;
    const current = input.value;
    const alreadyAdded = `\n\n${current.trim()}\n\n`.includes(`\n\n${text}\n\n`);
    if (!alreadyAdded && marker && current.split(/\r?\n/).includes(marker)) {
      hint.textContent = "В черновике уже есть ответы на этот лист. Можно перенести нужные фразы из заметки вручную.";
      hint.hidden = false;
      return;
    }
    const next = current.trim() ? `${current.trimEnd()}\n\n${text}` : text;
    if (!alreadyAdded && next.length > input.maxLength) {
      hint.textContent = "Запись не помещается целиком. Можно скопировать нужную часть.";
      hint.hidden = false;
      return;
    }
    if (!alreadyAdded) {
      input.value = next;
      input.dispatchEvent(new Event("input"));
    }
    editor.open = true;
    input.focus();
  }
  const initialButton = initial.querySelector("button");
  const transfer = note.exercise_transfer ?? (observations && note.observation_answers && {
    values: note.observation_answers, note_template: observations.note_template,
  });
  if (transfer?.values.some(Boolean)) {
    initialButton.textContent = "Перенести ответы из пробы";
    initialButton.addEventListener("click", () => {
      const draft = readTrialNote(transfer, input.value);
      const marked = input.value.split(/\r?\n/).some(line => line.trim() === note.worksheet_marker);
      hint.hidden = false;
      if (draft.values?.length !== transfer.values.length || (marked && draft.position === null)) {
        hint.textContent = "Проверь подписи полей в черновике перед переносом.";
        return;
      }
      const answers = draft.values.map((value, field) => value || transfer.values[field]);
      const added = answers.filter((value, field) => value && !draft.values[field]).length;
      if (!added) {
        hint.textContent = "Подходящие поля уже заполнены.";
        return;
      }
      const next = writeTrialNote(transfer, draft.note, answers, draft.position);
      if (next.length > input.maxLength) {
        hint.textContent = "Для переноса мало места. Сократи текст в черновике.";
        return;
      }
      input.value = next;
      input.dispatchEvent(new Event("input"));
      editor.open = true;
      input.focus();
      hint.textContent = `Заполнено полей из пробы · ${added}. Сохрани запись, чтобы увидеть ответы при сверке.`;
    });
  } else {
    initialButton.addEventListener("click", () => addText(note.text, note.worksheet_marker));
  }
  if (note.measurement_answers?.some(Boolean)) {
    const shortcut = document.createElement("button");
    shortcut.type = "button";
    shortcut.className = "action secondary";
    shortcut.textContent = "К первому замеру";
    shortcut.addEventListener("click", () => {
      const transfer = byId("finance-measurement-forms").querySelector("[data-trial-measurement]");
      if (!transfer) return;
      byId("finance-worksheet").open = true;
      transfer.focus({preventScroll: true});
      transfer.scrollIntoView({block: "center"});
    });
    initialButton.after(shortcut);
  }
  review.querySelector("button").addEventListener("click", () => addText(note.review_text));
  return details;
}

function drawChildSupportComparison(outcome) {
  const comparison = outcome?.comparison;
  const section = byId("child-support-comparison");
  const cards = byId("child-support-comparison-results");
  const question = byId("child-support-comparison-question");
  section.hidden = !comparison;
  if (!comparison) {
    cards.replaceChildren();
    question.textContent = "";
    return;
  }
  const current = outcome.current;
  byId("child-support-comparison-title").textContent =
    current.observed ? "Две сверки одного способа" : "Прошлая сверка того же шага";
  const results = [comparison.previous];
  if (current.observed) results.push(current);
  cards.replaceChildren(...results.map(item => {
    const card = document.createElement("article");
    card.className = "practice-result";
    const title = document.createElement("time");
    title.dateTime = item.day;
    title.textContent = weekDate(item.day, reviewDateFormat);
    card.append(title, readingParagraph(item.observed, "practice-result-saved"));
    if (item.decision) card.append(readingParagraph(`Что дальше · ${item.decision}`));
    return card;
  }));
  question.textContent = comparison.question;
}

function drawChildSupportOutcome(state, outcome) {
  const current = outcome?.current;
  const history = outcome?.history || [];
  const draft = state.childSupportDraft;
  const same = current && draft?.key === current.key;
  const stale = same && draft.revision !== current.revision;
  const section = byId("child-support-outcome");
  section.hidden = !current && !history.length && !draft;
  const form = byId("child-support-outcome-form");
  form.hidden = !current;
  byId("child-support-month").hidden = !state.snapshot.child_month;
  byId("child-support-outcome-step").textContent = current ? `${weekDate(current.day, reviewDateFormat)} · ${current.step}` : "";
  drawChildSupportComparison(outcome);
  byId("child-support-outcome-status").textContent = state.childSupportMessage || "";
  const previous = byId("child-support-outcome-draft");
  previous.hidden = !stale && (!draft || same);
  if (!previous.hidden) {
    const text = stale ? current : draft;
    previous.replaceChildren(
      readingParagraph(stale ? "Сохранённый итог" : "Черновик прежней сверки", "muted"),
      readingParagraph(text.observed, "practice-result-saved"),
      readingParagraph(text.decision, "practice-result-saved"),
    );
  }
  if (current) {
    form.elements.observed.value = same ? draft.observed : current.observed;
    form.elements.decision.value = same ? draft.decision : current.decision;
    form.querySelector("button").textContent = stale ? "Сохранить мой вариант" : "Сохранить итог";
  }
  const archive = byId("child-support-outcome-history");
  archive.hidden = !history.length;
  archive.querySelector("div").replaceChildren(...history.map(item => {
    const card = document.createElement("article");
    card.className = "practice-result";
    card.append(readingParagraph(`${weekDate(item.day, reviewDateFormat)} · ${item.step}`),
      readingParagraph(item.observed, "practice-result-saved"));
    if (item.decision) card.append(readingParagraph(`Что дальше · ${item.decision}`));
    return card;
  }));
}

async function saveSupportOutcome(event) {
  event.preventDefault();
  const state = reportPractice;
  const current = state?.snapshot?.child_support_outcome?.current;
  if (!current || state.busy) return;
  const {observed, decision} = event.currentTarget.elements;
  const draft = {key: current.key, revision: current.revision, observed: observed.value, decision: decision.value};
  state.childSupportDraft = draft;
  setPracticeBusy(state, true);
  byId("child-support-outcome-status").textContent = "Сохраняем итог…";
  try {
    const result = await request(`/reports/${state.report.id}/practice/support-outcome`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({checkin_key: draft.key, revision: draft.revision, observed: draft.observed, decision: draft.decision}),
    });
    const snapshot = await result.json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.snapshot = snapshot;
    state.childSupportDraft = null;
    state.childSupportMessage = draft.observed.trim() ? "Итог сохранён." : "Итог очищен.";
    drawReportPractice(state);
  } catch (error) {
    if (reportPractice !== state || !practiceDialog.open) return;
    state.childSupportMessage = error.message;
    if (error.status === 409) {
      await loadReportPractice(state);
    } else {
      drawChildSupportOutcome(state, state.snapshot.child_support_outcome);
    }
  } finally {
    if (reportPractice === state) setPracticeBusy(state, false);
  }
}

function drawReportPractice(state) {
  const {weeks, summary, finance_calendar: financeCalendar, finance_worksheet: worksheet, pair_conversation: conversation,
    child_observations: observations, vip_start: vip} = state.snapshot;
  const trialData = state.trialNotes?.planKey === state.snapshot.plan_key ? state.trialNotes : null;
  const trialNotes = trialData?.items || [];
  state.updateSummary?.(summary, financeCalendar?.next_review || null, state.snapshot.finance_followup_review,
    state.snapshot.child_support_outcome?.next_review || null, state.snapshot.finance_repeat, state.snapshot.repeat_review,
    state.snapshot.pair_checkin_review);
  byId("report-practice-source").hidden = summary.source !== "additional";
  byId("report-practice-meter").value = summary.completed;
  byId("report-practice-count").textContent = `${summary.completed} из ${weeks.length} выполнено`;
  drawPracticeResults(state);
  drawPracticeConversation(conversation, state.snapshot.pair_perspectives || [], state.snapshot.pair_cards || {});
  drawChildObservations(observations, state.snapshot.child_support, state.snapshot.child_support_checkin);
  drawChildSupportOutcome(state, state.snapshot.child_support_outcome);
  drawVipStart(vip);
  drawPracticeFinance(financeCalendar, state.financeDay);
  byId("finance-current").hidden = !state.snapshot.finance_current_available;
  drawFinanceWorksheet(worksheet);
  drawFinanceMeasurements(state, trialNotes.find(note => note.measurement_answers?.some(Boolean)));
  const {relationship_practice: relationship, pair_checkin: pairCheckin, pair_agreement: agreement} = state.snapshot;
  drawRelationshipPractice(relationship, pairCheckin, agreement);
  drawPairCheckinDate(state, pairCheckin, state.snapshot.pair_checkin_edit_revision);
  drawPairAgreement(state, agreement);
  drawCheckinReminder(state, "pair-checkin-reminder", "pair_checkin_reminder");
  drawRequestReview(state.snapshot.request_review);
  byId("report-practice-export").hidden = !state.snapshot.starts_on;
  const {reminder_timezone: savedZone, reminders_available: available} = state.snapshot;
  byId("report-practice-reminders").hidden = !savedZone && !(available && state.snapshot.starts_on && summary.next_week);
  byId("reminders-timezone").textContent = available
    ? `После 09:00 по часовому поясу ${savedZone || Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"}.`
    : "Напоминания приостановлены.";
  byId("report-practice-reminder-toggle").textContent = savedZone ? "Выключить напоминания" : "Включить напоминания";
  const items = weeks.map(week => {
    const item = document.createElement("li");
    item.className = "report-practice-week";
    item.dataset.completed = String(week.completed);
    item.dataset.next = String(summary.started && summary.next_week === week.number);
    const label = document.createElement("p");
    label.className = "muted";
    label.textContent = week.starts_on
      ? `Неделя ${week.number} · ${weekDate(week.starts_on)} — ${weekDate(week.review_on)}`
      : `Неделя ${week.number}`;
    const title = document.createElement("h3");
    title.textContent = week.title;
    item.append(label, title);
    if (week.basis) {
      const basis = document.createElement("p");
      basis.className = "muted";
      basis.textContent = week.basis;
      item.append(basis);
    }
    const action = document.createElement("p");
    action.textContent = week.action;
    const result = document.createElement("p");
    result.className = "muted";
    result.textContent = `Что записать · ${week.result}`;
    const mark = document.createElement("button");
    mark.type = "button";
    mark.className = "action secondary";
    mark.dataset.week = String(week.number);
    mark.setAttribute("aria-pressed", String(week.completed));
    mark.setAttribute("aria-label", `Неделя ${week.number} выполнена`);
    mark.textContent = week.completed ? "✓ Выполнено" : "Отметить выполнение";
    mark.addEventListener("click", () => saveReportPractice(state, {completed: !week.completed}, week.number));
    const actions = document.createElement("div");
    actions.className = "report-actions";
    actions.append(mark);
    const trialSource = trialData?.sources[week.number];
    if (trialSource) {
      const trialButton = document.createElement("button");
      trialButton.type = "button";
      trialButton.className = "action secondary";
      trialButton.textContent = "Открыть исходную пробу";
      trialButton.addEventListener("click", () => openSavedTrial(trialSource, null, true, false, {
        state, week: week.number,
      }));
      actions.append(trialButton);
    }
    if (week.review_on && !week.completed) {
      const calendar = document.createElement("button");
      calendar.type = "button";
      calendar.className = "action secondary";
      calendar.textContent = "Сверка в календарь";
      calendar.addEventListener("click", () => downloadReportPracticeCalendar(state, calendar, week.number));
      actions.append(calendar);
    }
    const telegramUrl = state.telegramWeekLinks[week.number];
    if (telegramUrl) {
      const link = document.createElement("a");
      link.className = "action secondary";
      link.href = telegramUrl;
      link.textContent = "Открыть в чате";
      link.setAttribute("aria-label", `Открыть неделю ${week.number} в Telegram`);
      if (typeof telegram?.openTelegramLink === "function") {
        link.addEventListener("click", event => {
          event.preventDefault();
          telegram.openTelegramLink(link.href);
        });
      }
      actions.append(link);
    }
    item.append(action, result);
    if (week.previous_result_week) item.append(previousPracticeResult(week, state.snapshot));
    if (state.snapshot.entry_limit) {
      const editor = practiceEntryEditor(state, week);
      if (week.career_note) {
        const template = document.createElement("div");
        drawPracticeNoteActions(template, [{...week.career_note, action: "Вставить поля для записи"}]);
        item.append(template);
      }
      const note = trialNotes.find(item => item.week === week.number);
      if (note) item.append(practiceTrialNote(note, editor, state.snapshot.child_observations));
      item.append(editor);
    }
    item.append(actions);
    return item;
  });
  byId("report-practice-weeks").replaceChildren(...items);
  drawPracticeArchive(state);
  byId("report-practice-journal").hidden = !profiles.some(profile =>
    profile.id === state.report.profile_id && profile.personal_month
  );
  byId("report-practice-content").hidden = false;
}

async function loadReportPractice(state, openFollowup = state.section === "finance-followup") {
  byId("report-practice-content").hidden = true;
  practiceStatus("Загружаем план…");
  try {
    const query = openFollowup ? "?finance_followup=1" : "";
    const snapshot = await (await request(`/reports/${state.report.id}/practice${query}`)).json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.snapshot = snapshot;
    state.telegramWeekLinks = snapshot.telegram_week_links || {};
    state.trialNotes = {
      planKey: snapshot.plan_key,
      items: snapshot.trial_notes ?? (snapshot.trial_note ? [snapshot.trial_note] : []),
      sources: snapshot.trial_sources || {},
    };
    if (snapshot.summary.completed === snapshot.weeks.length) byId("report-practice-results").open = true;
    const today = new Date();
    const day = byId("report-practice-start");
    day.value = snapshot.starts_on || new Date(today - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    drawReportPractice(state);
    setPracticeBusy(state, false);
    practiceStatus("");
    const finance = state.section === "finance-dates";
    const week = state.section?.startsWith("practice-result-");
    const panel = state.section && byId(finance ? "report-practice-finance" : state.section);
    if (panel && !panel.hidden) {
      if (finance) byId("report-practice-finance-details").open = true;
      const followup = state.section === "finance-followup";
      const measurement = state.section.startsWith("finance-measurement-");
      if (followup || measurement) byId("finance-worksheet").open = true;
      const support = state.section === "child-support-outcome";
      if (support) byId("child-support-review").open = true;
      const pair = state.section === "pair-checkin";
      if (pair) byId("relationship-practice").open = true;
      const repeat = state.section === "report-practice-repeat";
      if (repeat) byId("report-practice-results").open = true;
      const request = state.section === "relationship-practice";
      const requestReview = state.section === "relationship-request-review";
      if (week || state.section === "vip-goal" || request) panel.open = true;
      const currentFinance = state.section === "finance-current";
      const command = requestReview ? "h3" : currentFinance ? "button:not([hidden])" : support ? "textarea"
        : followup || measurement ? "input" : request ? "summary"
        : week || finance || state.section.startsWith("vip-") ? "summary" : "#practice-observations-insert";
      const event = finance && state.financeDay && byId(`finance-review-${state.financeDay}`);
      const agreementInput = pair && byId("pair-agreement-fields").querySelector("textarea");
      (event || agreementInput || panel.querySelector(repeat ? "textarea" : command))?.focus({preventScroll: true});
      (event || (week ? panel.closest("li") : panel)).scrollIntoView({block: "start"});
      if (currentFinance) loadCurrentFinance(state, state.financeTarget);
      if (week && state.noteTemplate) insertPracticeTemplate(state.noteTemplate);
      state.noteTemplate = null;
      state.section = null;
      state.resume = false;
    } else if (state.resume && snapshot.summary.next_week) {
      const next = byId("report-practice-weeks").querySelector('[data-next="true"]');
      next?.scrollIntoView({block: "start"});
      next?.querySelector("[data-week]").focus({preventScroll: true});
      state.resume = false;
    }
  } catch (error) {
    if (reportPractice === state && practiceDialog.open) practiceStatus(error.message, true);
  }
}

function showReportPractice(
  report, updateSummary, summary, opener = null, section = null, financeDay = null, noteTemplate = null,
  financeTarget = null,
) {
  reportPractice = {report, updateSummary, opener, resume: Boolean(opener || (summary?.completed && summary.next_week)),
    section, financeDay, noteTemplate, financeTarget, snapshot: null, busy: false,
    entryDrafts: new Map(), openEntries: new Set(), entryMessage: null,
    measurementDrafts: new Map(), measurementMessage: null, checkinReminderMessages: {}, telegramWeekLinks: {}};
  byId("report-practice-title").textContent = [report.title, report.profile_name].filter(Boolean).join(" · ");
  const close = byId("report-practice-close");
  const fromReading = reportReaderDialog.open && reportReaderDialog.contains(opener);
  close.textContent = fromReading ? "К отчёту" : "×";
  close.classList.toggle("back-to-reader", fromReading);
  close.setAttribute("aria-label", fromReading ? "Назад к отчёту" : "Закрыть");
  byId("report-practice-source").hidden = true;
  byId("report-practice-archive").open = false;
  byId("report-practice-results").open = false;
  byId("practice-month-continuation").hidden = true;
  byId("practice-career-continuation").hidden = true;
  byId("practice-results-list").open = false;
  byId("report-practice-finance-details").open = false;
  byId("finance-current-load").disabled = false;
  byId("finance-current-status").textContent = "";
  byId("finance-current-events").hidden = true;
  byId("finance-current-events").replaceChildren();
  byId("finance-current-download").hidden = true;
  byId("finance-current-download").disabled = false;
  byId("finance-results-download").disabled = false;
  byId("finance-current-worksheet").hidden = true;
  byId("finance-note-history").hidden = true;
  byId("finance-note-history").open = false;
  byId("finance-note-compare").replaceChildren();
  byId("finance-worksheet").open = false;
  byId("relationship-practice").open = false;
  byId("relationship-request-previous").open = false;
  byId("child-support-review").open = false;
  practiceDialog.showModal();
  loadReportPractice(reportPractice);
}

async function saveReportPractice(state, changes, week) {
  if (!state?.snapshot || state.busy) return;
  setPracticeBusy(state, true);
  practiceStatus("Сохраняем…");
  let finished = false;
  try {
    const suffix = week ? `/${week}` : "";
    const response = await request(`/reports/${state.report.id}/practice${suffix}`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({plan_key: state.snapshot.plan_key, ...changes}),
    });
    const snapshot = await response.json();
    if (reportPractice !== state || !practiceDialog.open) return;
    if (snapshot.starts_on && snapshot.starts_on !== state.snapshot.starts_on) {
      byId("report-practice-start").value = snapshot.starts_on;
    }
    finished = snapshot.summary.completed > state.snapshot.summary.completed && snapshot.summary.completed === snapshot.weeks.length;
    if (finished) byId("report-practice-results").open = true;
    state.snapshot = snapshot;
    drawReportPractice(state);
    practiceStatus(week ? "Отметка сохранена." : "Дата начала сохранена.");
  } catch (error) {
    if (reportPractice !== state || !practiceDialog.open) return;
    practiceStatus(error.message, error.status === 409);
    if (error.status === 409) {
      byId("report-practice-content").hidden = true;
      byId("report-practice-reload").focus();
    }
  } finally {
    if (reportPractice === state && practiceDialog.open) {
      setPracticeBusy(state, false);
      const focus = finished ? byId("report-practice-results").querySelector("summary") :
        week ? byId("report-practice-weeks").querySelector(`[data-week="${week}"]`) : byId("report-practice-save");
      if (!byId("report-practice-content").hidden) focus?.focus();
    }
  }
}

const placeSelection = byId("place-selection");
const placeOptions = byId("place-options");
const offsetSelection = byId("birth-offset-selection");
const offsetOptions = byId("birth-offset-options");

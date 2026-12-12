
function addBirthProfile(profile = null) {
  miniReportRequest?.abort();
  addingProfile = true;
  birthForm.reset();
  birthFields.forEach(field => setBirthFieldError(field));
  birthPlaceId = null;
  birthTimeUnknown = false;
  birthOffset = profile?.birth_utc_offset_seconds ?? null;
  if (profile) {
    for (const field of ["name", "birth_date", "birth_time", "birth_city"]) {
      byId(field).value = profile[field] || (field === "birth_time" ? "не знаю" : "");
    }
  }
  placeSelection.hidden = true;
  placeOptions.replaceChildren();
  clearBirthOffsetOptions();
  byId("mini-result").hidden = true;
  birthForm.hidden = false;
  location.hash = "profile";
  showScreen();
  byId("name").focus();
}

function openCheckoutOptions(product, {tryFirst = false, selection = null, savedOptions = null, savedTrial = null} = {}) {
  let eligible = profiles;
  let hint = "Сначала добавь анкету рождения.";
  if (product.profile_requirement === "child") {
    eligible = profiles.filter(profile => profile.is_child);
    hint = "Добавь отдельную анкету ребёнка до 18 лет.";
  } else if (product.profile_requirement === "exact_time") {
    eligible = profiles.filter(profile => profile.birth_time);
    hint = "Добавь анкету с точным временем рождения.";
  }
  if (selection && (!eligible.some(profile => profile.id === selection.profileId)
      || (selection.partnerId && (!product.has_partner_option || selection.partnerId === selection.profileId
        || !profiles.some(profile => profile.id === selection.partnerId))))) return false;
  checkoutProduct = product;
  checkoutSavedTrial = savedTrial;
  checkoutFinanceTrial = savedTrial?.finance_continuation_title && product.finance_focuses ? savedTrial : null;
  solarPlaceId = savedOptions?.geonames_id ?? null;
  checkoutForm.reset();
  const focusOptions = Object.entries(product.finance_focuses || {});
  const automaticLabel = checkoutFinanceTrial ? "Подобрать заново по дате выпуска" : "Стандартный план";
  financeFocus.replaceChildren(new Option(automaticLabel, ""), ...focusOptions.map(([key, label]) => new Option(label, key)));
  byId("checkout-finance-focus-label").hidden = !focusOptions.length;
  const childOptions = Object.entries(product.child_focuses || {});
  childFocus.replaceChildren(new Option("Подобрать по возрасту", ""), ...childOptions.map(([key, label]) => new Option(label, key)));
  if (savedOptions) {
    financeFocus.value = savedOptions.finance_focus || "";
    childFocus.value = savedOptions.child_focus || "";
    byId("solar-year").value = savedOptions.year || "";
    byId("solar-city").value = savedOptions.city || "";
  }
  if (checkoutFinanceTrial) {
    financeFocus.add(new Option("Продолжить пробу · " + checkoutFinanceTrial.finance_continuation_title, continueFinanceTrial));
    financeFocus.value = continueFinanceTrial;
  }
  byId("checkout-child-focus-label").hidden = !childOptions.length;
  checkoutTermsWarning = false;
  byId("checkout-covers").open = false;
  showCoverPreview();
  byId("checkout-title").textContent = product.title;
  byId("solar-settings").hidden = !product.has_solar_options;
  byId("checkout-trial").hidden = !product.has_trial;

  const placeholder = new Option(eligible.length ? "Выбери анкету" : "Подходящих анкет пока нет", "", true, true);
  placeholder.disabled = true;
  checkoutProfile.replaceChildren(placeholder);
  for (const profile of eligible) {
    const sharedLabel = eligible.some(other => other.id !== profile.id
      && other.name === profile.name && other.birth_date === profile.birth_date);
    checkoutProfile.add(new Option(profileLabel(profile, sharedLabel), profile.id));
  }
  if (selection) checkoutProfile.value = String(selection.profileId);
  else if (profiles.length === 1 && eligible.length === 1) checkoutProfile.value = String(eligible[0].id);
  showBirthDetails(checkoutProfile, "checkout-profile-details");
  showPartnerOptions(selection?.partnerId);
  setCheckoutTerms(checkoutTerms);
  checkoutStatus(eligible.length ? "" : hint);
  clearSolarPreview();
  clearReportTrial();
  checkoutDialog.showModal();
  if (tryFirst && checkoutProfile.value) loadReportTrial();
  return true;
}

function showPartnerOptions(selectedPartner = null) {
  byId("partner-settings").hidden = !checkoutProduct.has_partner_option || !checkoutProfile.value;
  partnerProfile.replaceChildren(new Option("Личный разбор", ""));
  if (!byId("partner-settings").hidden) {
    for (const profile of profiles) {
      if (String(profile.id) !== checkoutProfile.value) {
        const sharedLabel = profiles.some(other => other.id !== profile.id
          && other.name === profile.name && other.birth_date === profile.birth_date);
        partnerProfile.add(new Option(profileLabel(profile, sharedLabel), profile.id));
      }
    }
    if (selectedPartner) partnerProfile.value = String(selectedPartner);
  }
  showBirthDetails(partnerProfile, "checkout-partner-details");
  showCheckoutContents();
}

function showCheckoutContents() {
  const profile = profiles.find(item => String(item.id) === checkoutProfile.value);
  const partner = profiles.find(item => String(item.id) === partnerProfile.value);
  const exact = profile?.birth_time && (!partner || partner.birth_time);
  const mode = `${partner ? "pair_" : ""}${exact ? "exact_time" : "date_only"}`;
  const description = profile ? checkoutProduct?.checkout_contents?.[mode] : "";
  byId("checkout-contents-description").textContent = description || "";
  byId("checkout-report-contents").hidden = !description;
  updateCheckoutBirthTimeLinks();
}

const checkoutBirthTimeLinks = [
  [checkoutProfile, byId("checkout-birth-time")],
  [partnerProfile, byId("checkout-partner-birth-time")],
];
let checkoutBirthTimeOpener = null;

function checkoutBirthTimeCandidates(select) {
  const selected = profiles.find(profile => String(profile.id) === select.value);
  const candidates = selected ? [selected] : [];
  if (select === checkoutProfile && checkoutProduct?.profile_requirement === "exact_time") {
    candidates.push(...profiles.filter(profile => !profile.birth_time && profile.id !== selected?.id));
  }
  return candidates;
}

function updateCheckoutBirthTimeLinks() {
  for (const [select, button] of checkoutBirthTimeLinks) {
    button.hidden = !birthTimeCheckEnabled || !checkoutBirthTimeCandidates(select).length;
    button.disabled = checkoutProfile.disabled;
  }
  byId("checkout-birth-time").textContent = checkoutProfile.value
    ? "Проверить время рождения" : "Проверить время по сохранённой анкете";
}

function selectCheckoutBirthTimeProfile() {
  const profile = profiles.find(saved => String(saved.id) === checkoutBirthTimeProfiles.value);
  const details = byId("checkout-birth-time-profile");
  details.hidden = !profile || checkoutBirthTimeProfiles.options.length > 1;
  details.textContent = profile ? profileLabel(profile) : "";
  setCheckoutBirthTimeProfile(profile);
  byId("checkout-birth-time-requirement").hidden =
    checkoutProduct?.profile_requirement !== "exact_time" || Boolean(profile?.birth_time);
}

for (const [select, button] of checkoutBirthTimeLinks) {
  button.addEventListener("click", () => {
    if (!checkoutDialog.open || checkoutBirthTimeDialog.open || button.hidden || button.disabled) return;
    const candidates = checkoutBirthTimeCandidates(select);
    if (!candidates.length) return;
    checkoutBirthTimeProfiles.replaceChildren(...candidates.map(profile => new Option(profileLabel(profile), profile.id)));
    byId("checkout-birth-time-profile-label").hidden = candidates.length === 1;
    selectCheckoutBirthTimeProfile();
    checkoutBirthTimeOpener = button;
    checkoutBirthTimeDialog.showModal();
    byId("checkout-birth-time-title").focus({preventScroll: true});
  });
}

checkoutBirthTimeProfiles.addEventListener("change", selectCheckoutBirthTimeProfile);
checkoutBirthTimeDialog.addEventListener("close", () => {
  if (checkoutBirthTimeDialog.open) return;
  setCheckoutBirthTimeProfile(null);
  if (checkoutDialog.open) checkoutBirthTimeOpener?.focus({preventScroll: true});
  checkoutBirthTimeOpener = null;
});

function canOpenCheckout(product) {
  return Boolean(signed && product?.stars != null && typeof telegram.openInvoice === "function"
    && (!checkoutTerms.required || checkoutTerms.url));
}

function updateCheckoutPay() {
  const available = canOpenCheckout(checkoutProduct);
  checkoutPay.textContent = available ? "Открыть счёт" : "Оплата пока недоступна";
  checkoutPay.disabled = !available || !checkoutProfile.value || (checkoutTerms.required && !termsAgreement.checked);
  updateCheckoutBirthTimeLinks();
}

function setCheckoutTerms(terms) {
  checkoutTerms = terms;
  byId("checkout-terms").hidden = !terms.url;
  if (terms.url) termsLink.href = terms.url;
  else termsLink.removeAttribute("href");
  termsAgreement.checked = false;
  termsAgreement.required = Boolean(terms.url);
  updateCheckoutPay();
}

termsAgreement.addEventListener("change", () => {
  if (checkoutTermsWarning && termsAgreement.checked) {
    checkoutTermsWarning = false;
    checkoutStatus("");
  }
  updateCheckoutPay();
});
termsLink.addEventListener("click", event => {
  if (signed && typeof telegram.openLink === "function" && checkoutTerms.url) {
    event.preventDefault();
    telegram.openLink(termsLink.href);
  }
});

function showCoverPreview() {
  const key = coverTheme.value;
  coverPreview.hidden = !key;
  if (key) {
    coverPreview.src = `/report-assets/covers/${key}.webp`;
    coverPreview.alt = coverTheme.selectedOptions[0].textContent;
  }
}

coverTheme.addEventListener("change", showCoverPreview);
byId("checkout-cancel").addEventListener("click", () => checkoutDialog.close());
byId("checkout-add-profile").addEventListener("click", () => {
  checkoutDialog.close();
  addBirthProfile();
});
byId("new-profile").addEventListener("click", () => addBirthProfile());
checkoutProfile.addEventListener("change", () => {
  if (checkoutFinanceTrial) {
    const sameProfile = checkoutProfile.value === String(checkoutFinanceTrial.profile_id);
    financeFocus.querySelector(`option[value="${continueFinanceTrial}"]`).disabled = !sameProfile;
    if (!sameProfile && financeFocus.value === continueFinanceTrial) financeFocus.value = "";
  }
  showBirthDetails(checkoutProfile, "checkout-profile-details");
  showPartnerOptions();
  updateCheckoutPay();
  solarPlaceId = null;
  checkoutStatus("");
  clearSolarPreview();
  clearReportTrial();
});
partnerProfile.addEventListener("change", () => {
  showBirthDetails(partnerProfile, "checkout-partner-details");
  showCheckoutContents();
  clearReportTrial();
  checkoutStatus("");
});
for (const input of [financeFocus, childFocus]) {
  input.addEventListener("change", () => {
    clearReportTrial();
    checkoutStatus("");
  });
}
byId("solar-city").addEventListener("input", () => {
  solarPlaceId = null;
  checkoutStatus("");
  clearSolarPreview();
  clearReportTrial();
});
byId("solar-year").addEventListener("input", () => {
  checkoutStatus("");
  clearSolarPreview();
  clearReportTrial();
});

const solarPreviewButton = byId("solar-preview");
let solarPreviewRequest = null;

function solarSelection() {
  const year = byId("solar-year").value.trim();
  const city = byId("solar-city").value.trim();
  return {year: year ? Number(year) : null, city: city || null, geonames_id: solarPlaceId};
}

function checkoutSelection() {
  const selection = {birth_profile_id: Number(checkoutProfile.value)};
  if (financeFocus.value === continueFinanceTrial) selection.finance_trial_id = checkoutFinanceTrial.id;
  else if (financeFocus.value) selection.finance_focus = financeFocus.value;
  if (childFocus.value) selection.child_focus = childFocus.value;
  if (partnerProfile.value) selection.partner_profile_id = Number(partnerProfile.value);
  if (checkoutProduct.has_solar_options) Object.assign(selection, solarSelection());
  return selection;
}

function clearReportTrial() {
  reportTrialRequest?.abort();
  reportTrialRequest = null;
  const result = byId("report-trial-result");
  result.replaceChildren();
  result.hidden = true;
  reportTrialButton.disabled = !checkoutProfile.value || checkoutProfile.disabled;
}

function readTrialNote(worksheet, source) {
  const text = source.replace(/\r\n/g, "\n");
  if (!worksheet?.note_template) return {note: text, values: null, position: null};
  const [marker, ...labels] = worksheet.note_template.split("\n");
  if (worksheet.fields && labels.length !== worksheet.fields.length) return {note: text, values: null, position: null};
  const blocks = text.split("\n\n");
  const matching = blocks.flatMap((block, index) => block.split("\n", 1)[0] === marker ? [index] : []);
  if (!matching.length) return {note: text, values: labels.map(() => ""), position: null};
  const [position] = matching;
  const lines = blocks[position].split("\n").slice(1);
  if (matching.length !== 1 || lines.length !== labels.length ||
    labels.some((label, index) => lines[index] !== label && !lines[index].startsWith(label + " "))) {
    return {note: text, values: null, position: null};
  }
  const values = lines.map((line, index) => line.slice(labels[index].length).trim());
  blocks.splice(position, 1);
  return {note: blocks.join("\n\n"), values, position};
}

function trialAnswerValues(inputs) {
  return inputs.map(input => input.value.replace(/\s*\r?\n\s*/g, " ").trim());
}

function writeTrialNote(worksheet, note, values, position = null) {
  const text = note.trim();
  if (!values.some(Boolean)) return text;
  const [marker, ...labels] = worksheet.note_template.split("\n");
  const block = [marker, ...labels.map((label, index) => values[index] ? label + " " + values[index] : label)].join("\n");
  const blocks = text ? text.split("\n\n") : [];
  blocks.splice(position ?? blocks.length, 0, block);
  return blocks.join("\n\n");
}

function renderTrialExercise(result, trial, editable = false, values = []) {
  const heading = document.createElement("h3");
  heading.textContent = trial.step.title;
  result.replaceChildren(heading);
  for (const line of [...trial.context, trial.step.basis].filter(Boolean)) {
    const element = document.createElement("p");
    element.className = "report-trial-context";
    element.textContent = line;
    result.append(element);
  }
  const action = document.createElement("p");
  action.textContent = trial.step.action;
  const record = document.createElement("p");
  const label = document.createElement("strong");
  label.textContent = "Что записать";
  record.append(label, document.createElement("br"), trial.step.result);
  result.append(action, record);
  const answers = [];
  if (trial.worksheet) {
    const panel = document.createElement("details");
    panel.className = "practice-result trial-worksheet";
    panel.open = true;
    const title = document.createElement("summary");
    const sheetTitle = document.createElement("span");
    sheetTitle.textContent = trial.worksheet.title;
    title.append(sheetTitle);
    const prompts = document.createElement("ol");
    for (const [heading, guidance] of trial.worksheet.fields) {
      const item = document.createElement("li");
      const hint = readingParagraph(guidance, "muted");
      if (editable) {
        const label = document.createElement("label");
        const input = document.createElement(trial.worksheet.measurement_focus ? "input" : "textarea");
        if (trial.worksheet.measurement_focus) input.inputMode = "decimal";
        else input.rows = 2;
        input.maxLength = 180;
        input.value = values[answers.length] ?? "";
        hint.id = `${result.id}-hint-${answers.length}`;
        input.setAttribute("aria-describedby", hint.id);
        label.append(heading, input);
        item.append(label, hint);
        answers.push(input);
      } else {
        const label = document.createElement("strong");
        label.textContent = heading;
        item.append(label, hint);
      }
      prompts.append(item);
    }
    if (answers.length) {
      const progress = document.createElement("span");
      progress.className = "trial-answer-progress";
      function updateProgress() {
        progress.textContent = `Заполнено ${trialAnswerValues(answers).filter(Boolean).length} из ${answers.length}`;
      }
      updateProgress();
      for (const input of answers) input.addEventListener("input", updateProgress);
      title.append(" ", progress);
    }
    panel.append(title, prompts);
    result.append(panel);
  }
  if (trial.month_practice) {
    const practice = document.createElement("details");
    practice.className = "practice-result trial-month-practice";
    const summary = document.createElement("summary");
    summary.textContent = "Задание личного месяца";
    const title = document.createElement("h4");
    title.textContent = trial.month_practice.title;
    practice.append(summary, title, readingParagraph(trial.month_practice.action));
    for (const question of trial.month_practice.questions) practice.append(readingParagraph(question));
    result.append(practice);
  }
  if (trial.calculation) {
    const calculation = document.createElement("details");
    calculation.className = "practice-result trial-calculation";
    const title = document.createElement("summary");
    title.textContent = "Как получились расчёты";
    calculation.append(title);
    for (const [index, [year, month]] of trial.calculation.month_formulas.entries()) {
      if (trial.calculation.month_formulas.length > 1) {
        const name = document.createElement("h4");
        name.textContent = ["Первая анкета", "Вторая анкета"][index];
        calculation.append(name);
      }
      const line = readingParagraph(`Личный год · ${year}`, "muted");
      line.append(document.createElement("br"), `Личный месяц · ${month}`);
      calculation.append(line);
    }
    appendTransitDetails(calculation, trial.calculation.transit, true);
    result.append(calculation);
  }
  result.hidden = false;
  return answers;
}

function drawReportTrial(trial) {
  const result = byId("report-trial-result");
  const answers = renderTrialExercise(result, trial, Boolean(trial.save_token));
  if (!trial.save_token) return;
  const editor = document.createElement("div");
  editor.className = "practice-result";
  const label = document.createElement("label");
  label.textContent = answers.length ? "Дополнительное наблюдение (по желанию)" : "Моё наблюдение (по желанию)";
  const note = document.createElement("textarea");
  note.maxLength = 600;
  note.rows = 3;
  label.append(note);
  const button = document.createElement("button");
  button.className = "action secondary";
  button.type = "button";
  button.textContent = "Сохранить пробу";
  const pdf = document.createElement("button");
  pdf.className = "action secondary";
  pdf.type = "button";
  pdf.textContent = "Скачать рабочий лист PDF";
  const feedback = document.createElement("p");
  feedback.setAttribute("role", "status");
  feedback.className = "muted";
  feedback.hidden = true;
  let existingId = null;
  let keepDraft = false;
  let draft = "";
  button.addEventListener("click", async () => {
    if (existingId !== null) {
      checkoutDialog.close();
      location.hash = "library";
      if (byId("saved-trials").open) loadSavedTrials();
      else byId("saved-trials").open = true;
      openSavedTrial(existingId, keepDraft ? {text: draft} : null);
      return;
    }
    draft = writeTrialNote(trial.worksheet, note.value, trialAnswerValues(answers));
    if (draft.length > note.maxLength) {
      feedback.textContent = "Сократи ответы и заметку. Вместе они должны уложиться в 600 символов.";
      feedback.hidden = false;
      return;
    }
    button.disabled = true;
    const editors = [note, ...answers];
    for (const input of editors) input.readOnly = true;
    try {
      const response = await request("/saved-trials", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({token: trial.save_token, text: draft}),
      });
      existingId = (await response.json()).id;
      feedback.textContent = "Проба сохранена в «Моих пробах».";
    } catch (error) {
      existingId = error.savedTrialId ?? null;
      keepDraft = existingId !== null;
      feedback.textContent = error.message;
    } finally {
      for (const input of editors) input.readOnly = existingId !== null;
      feedback.hidden = false;
      if (existingId !== null) button.textContent = "Открыть сохранённую пробу";
      button.disabled = false;
    }
  });
  pdf.addEventListener("click", () => downloadTrialWorksheet(pdf, "/report-trial/worksheet.pdf", {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({token: trial.save_token}),
  }, () => checkoutDialog.open && editor.isConnected, message => {
    feedback.textContent = message;
    feedback.hidden = false;
  }));
  const actions = document.createElement("div");
  actions.className = "dialog-actions";
  actions.append(button, pdf);
  editor.append(label, actions, feedback);
  result.append(editor);
}

async function loadReportTrial() {
  if (!checkoutProduct?.has_trial || reportTrialButton.disabled || !checkoutProfile.value) return;
  if (checkoutProduct.has_solar_options && !byId("solar-year").reportValidity()) return;
  clearReportTrial();
  clearSolarPreview();
  if (financeFocus.value === continueFinanceTrial) {
    drawReportTrial(checkoutFinanceTrial.trial);
    checkoutStatus("Показано упражнение из сохранённой пробы.");
    return;
  }
  const pending = new AbortController();
  reportTrialRequest = pending;
  reportTrialButton.disabled = true;
  checkoutStatus("Готовим бесплатную пробу…");
  try {
    const response = await request(`/report-trial/${checkoutProduct.id}`, {method: "POST", signal: pending.signal,
      headers: {"Content-Type": "application/json"}, body: JSON.stringify(checkoutSelection()),
    });
    const trial = await response.json();
    if (pending.signal.aborted || !checkoutDialog.open) return;
    if (trial.solar_year) byId("solar-year").value = String(trial.solar_year);
    drawReportTrial(trial);
    checkoutStatus("");
  } catch (error) {
    if (!pending.signal.aborted && checkoutDialog.open) checkoutStatus(error.message, error.places, loadReportTrial);
  } finally {
    if (reportTrialRequest === pending) {
      reportTrialRequest = null;
      reportTrialButton.disabled = !checkoutProfile.value || checkoutProfile.disabled;
    }
  }
}

function clearSolarPreview() {
  solarPreviewRequest?.abort();
  solarPreviewRequest = null;
  byId("solar-preview-result").replaceChildren();
  byId("solar-preview-result").hidden = true;
  solarPreviewButton.disabled = !checkoutProfile.value || checkoutProfile.disabled;
}

function drawSolarPreview(preview) {
  const result = byId("solar-preview-result");
  const heading = document.createElement("h3");
  heading.textContent = `Возвращение в ${preview.year} году`;
  const reference = document.createElement("p");
  reference.textContent = `${preview.utc} · ${preview.source}`;
  const cards = document.createElement("div");
  cards.className = "solar-review-comparison";
  cards.replaceChildren(...preview.places.map(place => {
    const card = document.createElement("article");
    card.className = "solar-review-note";
    const name = document.createElement("strong");
    name.textContent = `${place.heading} · ${place.city}`;
    card.append(name);
    const lines = [`${place.local_time} · ${place.timezone}`];
    if (place.sun_house) {
      lines.push(`Асцендент · ${place.ascendant}`, `Солнце · ${place.sun_house}-й дом`,
        `Тема для наблюдения · ${place.focus}`);
    }
    for (const text of lines) {
      const line = document.createElement("p");
      line.textContent = text;
      card.append(line);
    }
    return card;
  }));
  result.replaceChildren(heading, reference, cards);
  if (preview.places.length > 1) {
    const explanation = document.createElement("p");
    explanation.textContent = "Момент возвращения один. Местное время и горизонт рассчитываются для каждого города.";
    result.append(explanation);
  }
  result.hidden = false;
}

async function loadSolarPreview() {
  if (!checkoutProduct?.has_solar_options || !checkoutProfile.value || solarPreviewButton.disabled) return;
  if (!byId("solar-year").reportValidity()) return;
  clearReportTrial();
  clearSolarPreview();
  const pending = new AbortController();
  solarPreviewRequest = pending;
  solarPreviewButton.disabled = true;
  checkoutStatus("Рассчитываем момент возвращения…");
  try {
    const response = await request("/solar-preview", {method: "POST", signal: pending.signal,
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({birth_profile_id: Number(checkoutProfile.value), ...solarSelection()}),
    });
    const preview = await response.json();
    if (pending.signal.aborted || !checkoutDialog.open) return;
    if (!byId("solar-year").value) byId("solar-year").value = String(preview.year);
    drawSolarPreview(preview);
    checkoutStatus("");
  } catch (error) {
    if (!pending.signal.aborted && checkoutDialog.open) checkoutStatus(error.message, error.places, loadSolarPreview);
  } finally {
    if (solarPreviewRequest === pending) {
      solarPreviewRequest = null;
      solarPreviewButton.disabled = !checkoutProfile.value;
    }
  }
}

solarPreviewButton.addEventListener("click", loadSolarPreview);
reportTrialButton.addEventListener("click", loadReportTrial);
checkoutDialog.addEventListener("close", () => {
  if (checkoutDialog.open) return;
  if (checkoutBirthTimeDialog.open) checkoutBirthTimeDialog.close();
  clearSolarPreview();
  clearReportTrial();
});

checkoutForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (!checkoutProduct || !checkoutProfile.value || checkoutPay.disabled) return;
  const selection = checkoutSelection();
  if (checkoutSavedTrial?.profile_id === selection.birth_profile_id
      && (checkoutSavedTrial.partner_profile_id ?? null) === (selection.partner_profile_id ?? null)) {
    selection.source_trial_id = checkoutSavedTrial.id;
  }
  if (coverTheme.value) selection.cover_theme = coverTheme.value;
  if (termsAgreement.checked && checkoutTerms.url) selection.terms_accepted_url = checkoutTerms.url;
  clearSolarPreview();
  clearReportTrial();
  solarPreviewButton.disabled = true;
  reportTrialButton.disabled = true;
  checkoutPay.disabled = true;
  checkoutProfile.disabled = true;
  updateCheckoutBirthTimeLinks();
  termsAgreement.disabled = true;
  try {
    await openCheckout(checkoutProduct, selection, () => checkoutDialog.close());
  } catch (error) {
    if (error.terms) {
      setCheckoutTerms(error.terms);
      checkoutTermsWarning = true;
    }
    if (checkoutDialog.open) checkoutStatus(error.message, error.places);
    else status(error.message);
  } finally {
    termsAgreement.disabled = false;
    checkoutProfile.disabled = false;
    solarPreviewButton.disabled = !checkoutProfile.value;
    reportTrialButton.disabled = !checkoutProfile.value;
    updateCheckoutPay();
  }
});

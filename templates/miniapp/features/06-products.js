
async function openProductTrial(product, {paired = false, financeFocus: task = null, childFocus: situation = null} = {}) {
  await accountRequest;
  if (!byId("catalog").hidden && !checkoutDialog.open) {
    const options = reportPicker?.checkoutOptions(product, true) || {tryFirst: true};
    if (paired && !options.selection?.partnerId) options.tryFirst = false;
    if (task) options.savedOptions = {...options.savedOptions, finance_focus: task};
    if (situation) options.savedOptions = {...options.savedOptions, child_focus: situation};
    openCheckoutOptions(product, options);
  }
}

function attachDateOnlySamples(card, product) {
  const details = card.querySelector(".date-only-samples");
  for (const [selector, sample, readLabel, pdfLabel] of [
    [".date-only-personal", product.date_only_sample, "Читать по дате и городу", "PDF по дате и городу"],
    [".date-only-pair", product.pair_date_only_sample, "Читать для двоих без времени", "PDF для двоих без времени"],
  ]) {
    if (!sample?.pdf) continue;
    const row = details.querySelector(selector);
    appendSampleActions(row, product, sample, {readLabel, pdfLabel});
    row.hidden = false;
    details.hidden = false;
  }
}

function appendSampleActions(row, product, sample, {readLabel, pdfLabel, task = null}) {
  if (sample.reading) {
    const read = document.createElement("button");
    read.type = "button";
    read.className = "action sample-link";
    read.textContent = readLabel;
    if (task) read.setAttribute("aria-label", `${task.label} · ${readLabel}`);
    read.addEventListener("click", () => openSampleReading(product, sample.code, sample.pdf, task));
    row.append(read);
  }
  const pdf = document.createElement("a");
  pdf.className = "action sample-link";
  pdf.href = sample.pdf;
  pdf.target = "_blank";
  pdf.rel = "noopener";
  pdf.textContent = Number.isInteger(sample.pages) ? `${pdfLabel} · ${sample.pages} стр.` : pdfLabel;
  if (task) pdf.setAttribute("aria-label", `${task.label} · ${pdf.textContent}`);
  if (signed && typeof telegram.openLink === "function") {
    pdf.addEventListener("click", event => {
      event.preventDefault();
      openSamplePdf(pdf.href);
    });
  }
  row.append(pdf);
}

function attachFocusSamples(details, product, samples) {
  const list = details.querySelector(".focus-sample-list");
  for (const task of samples) {
    const section = document.createElement("section");
    section.setAttribute("aria-label", task.label);
    const title = document.createElement("h4");
    title.textContent = task.label;
    section.append(title);
    for (const [mode, sample, description] of [
      ["exact_time", task.exact, "с точным временем"],
      ["date_only", task.date_only, "по дате и городу"],
    ]) {
      if (!sample?.pdf) continue;
      const row = document.createElement("div");
      row.className = "product-actions";
      row.dataset.birthMode = mode;
      appendSampleActions(row, product, sample, {
        readLabel: `Читать ${description}`, pdfLabel: `PDF ${description}`, task,
      });
      section.append(row);
    }
    list.append(section);
  }
  details.hidden = false;
}

function attachChildExamples(card, product) {
  const panel = card.querySelector(".child-observation-samples");
  const age = panel.querySelector(".child-example-age");
  const situation = panel.querySelector(".child-example-focus");
  const button = panel.querySelector(".child-example-trial");
  const link = panel.querySelector(".child-example-trial-link");
  const groups = product.child_examples;
  age.replaceChildren(...groups.map((group, index) => new Option(group.label, index)));
  situation.replaceChildren(...groups[0].situations.map(item => new Option(item.label, item.focus)));
  const update = () => {
    const current = groups[Number(age.value)].situations.find(item => item.focus === situation.value);
    for (const element of panel.querySelectorAll("[data-child-example]")) {
      element.textContent = current[element.dataset.childExample];
    }
    const url = product.child_example_trial_urls?.[current.focus];
    link.hidden = signed || !url;
    if (url) link.href = url;
  };
  button.hidden = !signed;
  button.addEventListener("click", () => openProductTrial(product, {childFocus: situation.value}));
  age.addEventListener("change", update);
  situation.addEventListener("change", update);
  update();
  panel.hidden = false;
}

function addProduct(product, target, ephemerisEnabled) {
  const card = byId("product-card").content.cloneNode(true);
  const article = card.firstElementChild;
  article.dataset.topic = product.code;
  const financeSamples = Boolean(product.finance_samples?.length);
  const focusSamples = financeSamples ? product.finance_samples : product.child_samples;
  card.querySelector(".product-icon").textContent = product.edition?.icon || "✦";
  const price = card.querySelector(".tag");
  price.hidden = product.code !== "free_mini_report" && product.stars == null;
  if (!price.hidden) price.textContent = priceLabel(product);
  card.querySelector("h3").textContent = product.code === "free_mini_report" && product.title === "Бесплатный мини-отчёт"
    ? "Мини-разбор" : product.title;
  card.querySelector(".description").textContent = product.edition?.promise || product.description;
  if (product.edition) {
    for (const section of product.edition.sections) {
      const item = document.createElement("li");
      item.textContent = section;
      card.querySelector("ul").append(item);
    }
    card.querySelector(".result").textContent = product.edition.result;
    for (const [selector, value] of [
      [".birth-details", product.edition.birth_details],
      [".calculation-period", product.edition.calculation_period],
    ]) {
      if (!ephemerisEnabled || !value) continue;
      const details = card.querySelector(selector);
      details.querySelector("span").textContent = value;
      details.hidden = false;
    }
  } else card.querySelector("details").hidden = true;
  for (const [selector, href, label] of [
    [".sample-pdf", product.sample_pdf, "Пример PDF «" + product.title + "»"],
    [".pair-sample-link", product.pair_sample_pdf, "Пример для двоих"],
  ]) {
    if (!href) continue;
    const sample = card.querySelector(selector);
    sample.href = href;
    sample.setAttribute("aria-label", label);
    sample.hidden = false;
    if (signed && typeof telegram.openLink === "function") {
      sample.addEventListener("click", event => {
        event.preventDefault();
        openSamplePdf(sample.href);
      });
    }
  }
  if (product.sample_reading && product.sample_pdf) {
    const preview = card.querySelector(".sample-reading");
    preview.hidden = false;
    preview.setAttribute("aria-label", `Читать пример отчёта «${product.title}»`);
    preview.addEventListener("click", () => openSampleReading(product, product.code, product.sample_pdf));
  }
  if (product.pair_sample_reading && product.pair_sample_pdf) {
    const preview = card.querySelector(".pair-sample-reading");
    preview.hidden = false;
    preview.setAttribute("aria-label", "Читать пример отчёта для двоих");
    preview.addEventListener("click", () => openSampleReading(product, "relationship_pair_report", product.pair_sample_pdf));
  }
  if (focusSamples?.length) {
    const panel = card.querySelector(financeSamples ? ".finance-focus-samples" : ".child-focus-samples");
    attachFocusSamples(panel, product, focusSamples);
  } else {
    attachDateOnlySamples(card, product);
  }
  if (product.child_examples?.length) attachChildExamples(card, product);
  const button = card.querySelector(".product-checkout");
  if (product.code === "free_mini_report") {
    card.querySelector(".description").textContent = "Короткий текст по твоим данным рождения.";
    button.textContent = "Заполнить анкету";
    button.addEventListener("click", () => { location.hash = "profile"; });
  } else {
    const termsAvailable = !checkoutTerms.required || checkoutTerms.url;
    const checkoutAvailable = canOpenCheckout(product);
    if (signed && product.has_trial) {
      const trial = card.querySelector(".product-trial");
      trial.hidden = false;
      trial.setAttribute("aria-label", `Попробовать отчёт «${product.title}» бесплатно`);
      trial.addEventListener("click", () => openProductTrial(product));
    } else if (product.trial_url) {
      const trialLink = card.querySelector(".product-trial-link");
      trialLink.hidden = false;
      trialLink.href = product.trial_url;
      trialLink.setAttribute("aria-label", `Попробовать отчёт «${product.title}» в Telegram`);
    }
    button.hidden = !checkoutAvailable;
    if (checkoutAvailable) {
      button.textContent = product.has_solar_options ? "Настроить соляр" : "Выбрать анкету";
      button.addEventListener("click", async () => {
        await accountRequest;
        if (byId("catalog").hidden || checkoutDialog.open) return;
        if (!profiles.length) {
          location.hash = "profile";
          return;
        }
        openCheckoutOptions(product, reportPicker?.checkoutOptions(product, false));
      });
    } else {
      const note = card.querySelector(".product-payment-note");
      note.hidden = false;
      note.textContent = product.stars == null || !termsAvailable ? (product.sample_pdf ? "Оплата пока недоступна. Пример PDF можно открыть бесплатно." : "Оплата пока недоступна.")
        : "Для оплаты открой Mini App в Telegram.";
    }
  }
  const more = card.querySelector(".more-samples");
  if (focusSamples?.length) more.querySelector("summary").textContent = financeSamples
    ? "Примеры по финансовым задачам" : "Примеры по возрасту и ситуации";
  more.hidden = !more.querySelector(":scope > details:not([hidden]), :scope > .product-actions > :not([hidden])");
  target.append(card);
  return article;
}

function installReportPicker(cards) {
  const picker = byId("report-picker");
  const topic = byId("report-picker-topic");
  const format = byId("report-picker-format");
  const time = byId("report-picker-time");
  const timeLabel = byId("report-picker-time-label");
  const timeField = byId("report-picker-time-field");
  const formatLabel = byId("report-picker-format-label");
  const partnerSelect = byId("report-picker-partner");
  const partnerLabel = byId("report-picker-partner-label");
  const partnerTime = byId("report-picker-partner-time");
  const profileBlock = byId("report-picker-profile");
  let sourceProfile = null;
  const goals = {
    free_mini_report: "Попробовать бесплатно",
    finance_report: "Расходы, доход и работа",
    relationship_report: "Отношения и общение",
    child_report: "Поддержка ребёнка",
    solar_year_report: "План на год",
    vip_all_reports: "Финансы, отношения и план на год",
  };
  const choices = cards.filter(({product}) => Object.hasOwn(goals, product.code));
  if (!choices.length) return;
  const relationship = choices.find(({product}) => product.has_partner_option)?.product.code;
  function setProfile(profile) {
    sourceProfile = profile;
    profileBlock.hidden = !profile;
    byId("report-picker-profile-name").textContent = profile
      ? `${profileLabel(profile, false)} · ${profile.birth_time ? `время ${profile.birth_time}` : "время неизвестно"}` : "";
    const available = profile ? choices.filter(({product}) => product.code !== "free_mini_report") : choices;
    topic.replaceChildren(new Option(profile ? "Все полные отчёты" : "Все отчёты", ""), ...available.map(({product}) =>
      new Option(goals[product.code], product.code)));
    format.value = "personal";
    time.value = "";
    const otherProfiles = profile ? profiles.filter(other => other.id !== profile.id) : [];
    partnerSelect.replaceChildren(new Option(otherProfiles.length ? "Выбери вторую анкету" : "Пока есть только одна анкета", ""),
      ...otherProfiles.map(other => {
        const duplicate = otherProfiles.some(item => item.id !== other.id
          && item.name === other.name && item.birth_date === other.birth_date);
        return new Option(profileLabel(other, duplicate), other.id);
      }));
  }
  function update() {
    const selected = picker.open ? topic.value : "";
    const choosePair = Boolean(relationship && selected === relationship);
    const paired = choosePair && format.value === "pair";
    const partner = paired && partnerSelect.value ? profiles.find(other => String(other.id) === partnerSelect.value) : null;
    let timeMode = picker.open ? time.value : "";
    if (picker.open && sourceProfile) {
      if (paired && !partner) timeMode = "";
      else if (sourceProfile.birth_time && (!partner || partner.birth_time)) timeMode = "exact_time";
      else timeMode = "date_only";
    }
    formatLabel.hidden = !choosePair;
    partnerLabel.hidden = !paired || !sourceProfile;
    partnerTime.hidden = !partner;
    partnerTime.textContent = partner?.birth_time ? `Время рождения ${partner.birth_time}` : "Время рождения неизвестно";
    timeField.hidden = Boolean(sourceProfile);
    timeLabel.textContent = paired ? "Время рождения обоих" : "Время рождения";
    time.options[1].text = paired ? "Знаю точное время обоих" : "Знаю точное время";
    time.options[2].text = paired ? "У одного или обоих неизвестно" : "Только дата и город";

    for (const {product, article} of cards) {
      article.hidden = Boolean((selected && selected !== product.code)
        || (picker.open && sourceProfile && product.code === "free_mini_report"));
      const scoped = Boolean(selected && selected === product.code);
      const pairPreview = paired && scoped;
      const mode = pairPreview ? `pair_${timeMode}` : timeMode;
      const requirement = product.profile_requirement;
      const needsChild = picker.open && requirement === "child" && sourceProfile && !sourceProfile.is_child;
      const contents = needsChild ? null : product.checkout_contents?.[mode];
      let explanation = contents || (scoped || timeMode ? product.edition?.birth_details || "" : "");
      if (needsChild) {
        explanation = "Для этого отчёта выбери анкету ребёнка до 18 лет.";
      } else if (pairPreview && !contents) {
        explanation = "Для сравнения нужны две анкеты. Точное время обоих добавит сравнение углов между планетами.";
      } else if (contents && requirement === "child") {
        explanation = `Нужна анкета ребёнка до 18 лет. ${contents}`;
      }
      const preview = article.querySelector(".report-picker-preview");
      preview.hidden = !explanation;
      preview.querySelector(".report-picker-preview-heading").textContent = contents
        ? "Состав для выбранных данных" : "Данные для расчёта";
      preview.querySelector(".report-picker-preview-text").textContent = explanation;
      const personalPreview = !pairPreview;
      const pairVisible = !scoped || paired;
      const preferPersonalDate = timeMode === "date_only" && personalPreview && Boolean(product.date_only_sample?.pdf);
      const preferPairDate = timeMode === "date_only" && pairVisible && Boolean(product.pair_date_only_sample?.pdf);
      const focusSamples = article.querySelector(".focus-samples:not([hidden])");
      article.querySelector(".sample-pdf").hidden = Boolean(focusSamples) || !personalPreview || preferPersonalDate || !product.sample_pdf;
      article.querySelector(".sample-reading").hidden = Boolean(focusSamples) || !personalPreview || preferPersonalDate || !product.sample_pdf || !product.sample_reading;
      article.querySelector(".pair-sample-link").hidden = !pairVisible || preferPairDate || !product.pair_sample_pdf;
      article.querySelector(".pair-sample-reading").hidden = !pairVisible || preferPairDate
        || !product.pair_sample_pdf || !product.pair_sample_reading;
      const options = article.querySelector(".date-only-samples");
      const personal = options.querySelector(".date-only-personal");
      const pair = options.querySelector(".date-only-pair");
      personal.hidden = Boolean(focusSamples) || !personalPreview || timeMode === "exact_time" || !product.date_only_sample?.pdf;
      pair.hidden = !pairVisible || timeMode === "exact_time" || !product.pair_date_only_sample?.pdf;
      options.hidden = personal.hidden && pair.hidden;
      const preferred = preferPersonalDate || preferPairDate;
      if (preferred || options.dataset.pickerOpened === "true") options.open = preferred;
      options.dataset.pickerOpened = String(preferred);
      if (focusSamples) {
        for (const row of focusSamples.querySelectorAll("[data-birth-mode]")) {
          row.hidden = Boolean(timeMode && row.dataset.birthMode !== timeMode);
        }
        const focused = picker.open && scoped;
        if (focused || focusSamples.dataset.pickerOpened === "true") focusSamples.open = focused;
        focusSamples.dataset.pickerOpened = String(focused);
      }
    }
  }
  setProfile(null);
  for (const select of [topic, format, time, partnerSelect]) select.addEventListener("change", update);
  byId("report-picker-clear-profile").addEventListener("click", () => {
    setProfile(null);
    update();
    topic.focus();
  });
  picker.addEventListener("toggle", update);
  picker.hidden = false;
  return {
    open(profile, {focus = false} = {}) {
      setProfile(profile);
      picker.open = true;
      update();
      picker.scrollIntoView({block: "start"});
      if (focus) topic.focus({preventScroll: true});
    },
    checkoutOptions(product, tryFirst) {
      if (!picker.open || !sourceProfile) return {tryFirst};
      const profile = profiles.find(item => item.id === sourceProfile.id);
      if (!profile || (product.profile_requirement === "child" && !profile.is_child)
          || (product.profile_requirement === "exact_time" && !profile.birth_time)) return {tryFirst};
      const paired = product.code === relationship && topic.value === relationship && format.value === "pair";
      return {
        tryFirst: tryFirst && (!paired || Boolean(partnerSelect.value)),
        selection: {profileId: profile.id, partnerId: paired && partnerSelect.value ? Number(partnerSelect.value) : null},
      };
    },
  };
}

function installReportComparison(products, ephemerisEnabled) {
  const available = products.filter(product => product.edition && Number(product.price) > 0);
  if (available.length < 2) return;
  const left = available.find(product => product.code === "solar_year_report") || available[0];
  const right = available.find(product => product.code === "vip_all_reports" && product.id !== left.id)
    || available.find(product => product.id !== left.id);
  const selected = [left, right];
  const panel = byId("report-comparison");
  const table = panel.querySelector("table");
  const caption = panel.querySelector(".report-compare-caption");
  const selects = [byId("report-compare-left"), byId("report-compare-right")];

  function appendSamples(cell, product) {
    const examples = [[product.sample_pdf, product.sample_pages, product.pair_sample_pdf ? "Личный" : "PDF"],
      [product.pair_sample_pdf, product.pair_sample_pages, "Для двоих"]];
    for (const [path, pages, title] of examples) {
      if (!path) continue;
      const link = document.createElement("a");
      link.className = "report-compare-link";
      link.textContent = pages ? `${title} · ${pages}\u00a0стр.` : title;
      link.setAttribute("aria-label", `Открыть пример «${product.title}» · ${link.textContent}`);
      link.href = path;
      link.target = "_blank";
      link.rel = "noopener";
      if (signed && typeof telegram.openLink === "function") link.addEventListener("click", event => {
        event.preventDefault();
        openSamplePdf(link.href);
      });
      cell.append(link);
    }
    if (!cell.childElementCount) cell.textContent = "Пока готовится";
  }

  function appendTrial(cell, product) {
    if (!product.has_trial || (!signed && !product.trial_url)) {
      cell.textContent = "—";
      return;
    }
    const action = document.createElement(signed ? "button" : "a");
    action.className = "report-compare-link";
    action.textContent = "Открыть пробу";
    action.setAttribute("aria-label", `Открыть пробу «${product.title}»`);
    if (signed) {
      action.type = "button";
      action.addEventListener("click", () => openProductTrial(product));
    } else action.href = product.trial_url;
    cell.append(action);
  }

  function draw() {
    table.replaceChildren();
    const headings = table.createTHead().insertRow();
    selected.forEach((product, index) => {
      const heading = document.createElement("th");
      heading.scope = "col";
      heading.id = `compare-report-${index}`;
      heading.textContent = product.title;
      headings.append(heading);
      const control = selects[index];
      for (const option of control.options) option.disabled = option.value === String(selected[1 - index].id);
      control.value = String(product.id);
    });
    const fields = [
      ["price", "Оплата в Telegram", (cell, product) => {
        cell.textContent = product.stars != null && (!checkoutTerms.required || checkoutTerms.url)
          ? priceLabel(product) : "Пока недоступна";
        cell.classList.add("report-compare-cost");
      }],
      ["result", "Задача и результат", (cell, product) => { cell.textContent = product.edition.result; }],
      ["contents", "Что внутри", (cell, product) => {
        const list = document.createElement("ul");
        for (const text of product.edition.sections) {
          const item = document.createElement("li");
          item.textContent = text;
          list.append(item);
        }
        cell.append(list);
      }],
    ];
    if (ephemerisEnabled) {
      fields.push(
        ["birth", "Данные рождения", (cell, product) => { cell.textContent = product.edition.birth_details; }],
        ["period", "Период расчёта", (cell, product) => { cell.textContent = product.edition.calculation_period; }],
      );
    }
    if (selected.some(product => product.sample_pdf || product.pair_sample_pdf)) {
      fields.push(["sample", "Примеры PDF", appendSamples]);
    }
    if (selected.some(product => product.has_trial && (signed || product.trial_url))) {
      fields.push(["trial", "Бесплатная проба", appendTrial]);
    }
    caption.hidden = !selected.some(product => product.sample_pages || product.pair_sample_pages);
    for (const [key, title, renderCell] of fields) {
      const body = table.createTBody();
      const heading = document.createElement("th");
      heading.id = `compare-field-${key}`;
      heading.colSpan = 2;
      heading.scope = "rowgroup";
      heading.textContent = title;
      body.insertRow().append(heading);
      const row = body.insertRow();
      selected.forEach((product, index) => {
        const cell = row.insertCell();
        cell.headers = `${heading.id} compare-report-${index}`;
        renderCell(cell, product);
      });
    }
  }

  selects.forEach((control, index) => {
    control.replaceChildren(...available.map(product => new Option(product.title, product.id)));
    control.addEventListener("change", () => {
      const product = available.find(item => String(item.id) === control.value);
      if (!product || product.id === selected[1 - index].id) return;
      selected[index] = product;
      draw();
    });
  });
  draw();
  panel.hidden = false;
}

function loadCatalogue() {
  if (!catalogueRequest) {
    catalogueRequest = catalogue().catch(error => {
      catalogueRequest = null;
      status(error.message);
    });
  }
  return catalogueRequest;
}

async function catalogue() {
  const data = await (await request("/catalog")).json();
  catalogProducts = data.products;
  birthTimeCheckEnabled = Boolean(data.ephemeris_enabled);
  updateBirthTimeCheck(profiles.find(profile => String(profile.id) === byId("month-profile").value));
  byId("birth-time-unknown").hidden = !data.ephemeris_enabled;
  checkoutTerms = data.terms || {required: false, url: null};
  document.body.dataset.theme = data.interface_theme || "planets";
  byId("brand").textContent = data.brand;
  for (const [id, href] of [["buyer-support", data.support_url], ["buyer-terms", checkoutTerms.url],
                            ["buyer-privacy", data.privacy_url]]) {
    if (!href) continue;
    byId(id).href = href;
    byId(id).hidden = false;
    byId("buyer-info").hidden = false;
  }
  if (data.covers) {
    for (const [key, name] of Object.entries(data.covers)) {
      coverTheme.add(new Option(name, key));
    }
    byId("checkout-covers").hidden = false;
  }
  if (data.methodology?.length) {
    const steps = data.methodology.map(text => {
      const item = document.createElement("li");
      item.textContent = text;
      return item;
    });
    byId("methodology-steps").replaceChildren(...steps);
    byId("report-methodology").hidden = false;
    for (const [id, query, label] of [
      ["methodology-moon-comparison", data.methodology_moon_comparison, "Сравнить расстояние до Луны"],
      ["methodology-example-sky", data.methodology_example_sky, "Небо на дату примера"],
      ["methodology-example-comparison", data.methodology_example_comparison, "Проверить угол Венеры в примере"],
    ]) {
      if (!query) continue;
      const link = skyEventLink(query, label);
      link.className = "action secondary";
      const target = byId(id);
      target.replaceChildren(link);
      target.hidden = false;
    }
    byId("methodology-personal-calendar").hidden = !signed || !data.ephemeris_enabled;
    byId("methodology-birth-time").hidden = !signed || !birthTimeCheckEnabled;
  }
  const target = byId("products");
  target.replaceChildren();
  // Бесплатная анкета уже открывается с первого экрана.
  const ordered = [...data.products].sort((a, b) => (a.code === "free_mini_report") - (b.code === "free_mini_report"));
  const cards = ordered.map(product => ({product, article: addProduct(product, target, data.ephemeris_enabled)}));
  if (data.ephemeris_enabled) reportPicker = installReportPicker(cards);
  installReportComparison(data.products, data.ephemeris_enabled);
  for (const button of document.querySelectorAll(".topic-head [data-panel]")) {
    const panel = byId(button.dataset.panel);
    button.hidden = panel.hidden;
    button.setAttribute("aria-controls", panel.id);
    button.onclick = () => {
      panel.open = true;
      panel.querySelector("summary").focus({preventScroll: true});
      panel.scrollIntoView({block: "start"});
    };
  }
  if (!signed && /^[A-Za-z0-9_]+$/.test(data.username || "")) {
    byId("open-bot").href = `https://t.me/${data.username}`;
    byId("open-bot").hidden = false;
  }
  if (launchOptions.get("view") === "report-trial") await openLinkedReportTrial(data.products);
  if (reportPicker && launchOptions.get("view") === "choose-report") {
    const profileId = launchId("profile");
    if (signed && profileId) await accountRequest;
    if (!byId("catalog").hidden) reportPicker.open(profiles.find(profile => profile.id === profileId) || null);
  }
}

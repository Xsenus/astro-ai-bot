(() => {
  const svgNamespace = "http://www.w3.org/2000/svg";

  function node(tag, text = "", className = "") {
    const element = document.createElement(tag);
    element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function mark(tag, attributes, text = "") {
    const element = document.createElementNS(svgNamespace, tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    element.textContent = text;
    return element;
  }

  function line(segment, className) {
    return mark("line", {x1: segment.from[0], y1: segment.from[1],
      x2: segment.to[0], y2: segment.to[1], class: className});
  }

  function choice(container, name) {
    const label = node("label", name);
    const select = node("select");
    select.setAttribute("aria-label", name);
    label.append(select);
    container.append(label);
    return select;
  }

  function enhancePairReview(panel) {
    const list = panel.querySelector("[data-pair-aspects]");
    if (!list) return;
    const lines = Array.from(panel.querySelectorAll("[data-pair-line]"));
    const select = choice(panel, "Связь на схеме");
    select.append(new Option("Все связи", ""),
      ...Array.from(list.children, (item, index) => new Option(item.textContent, index + 1)));
    const selectedAspect = node("p", "", "pair-selected-aspect");
    selectedAspect.setAttribute("role", "status");
    selectedAspect.hidden = true;
    panel.querySelector(".pair-wheel-svg").before(select.closest("label"), selectedAspect);
    list.hidden = true;
    select.addEventListener("change", () => {
      selectedAspect.hidden = !select.value;
      selectedAspect.textContent = select.value ? select.selectedOptions[0].text : "";
      for (const segment of lines) {
        const selected = select.value === segment.dataset.pairLine;
        segment.classList.toggle("active-line", selected);
        segment.classList.toggle("muted-line", Boolean(select.value) && !selected);
      }
    });
  }

  function drawPairReview(data) {
    const panel = node("details", "", "pair-chart-review");
    const key = node("p", "", "pair-wheel-key");
    key.append(node("span", "Первая карта · внутри", "first"), node("span", "Вторая карта · снаружи", "second"));
    const wheel = mark("svg", {class: "pair-wheel-svg", viewBox: "0 0 420 420", role: "img",
      "aria-label": "Положения пяти точек в каждой карте и связи между картами"});
    wheel.append(mark("rect", {class: "pair-wheel-backdrop", width: 420, height: 420, rx: 22}));
    for (const [radius, name] of data.rings) {
      wheel.append(mark("circle", {cx: 210, cy: 210, r: radius, class: `pair-wheel-ring ${name}`}));
    }
    for (const sector of data.sectors) {
      const [x, y] = sector.label_point;
      wheel.append(line(sector, "pair-wheel-ring"), mark("text", {x, y, class: "pair-wheel-sign"}, sector.label));
    }
    const aspects = node("ul");
    aspects.dataset.pairAspects = "";
    for (const [index, aspect] of data.aspects.entries()) {
      const segment = line(aspect, `pair-wheel-aspect ${aspect.style}`);
      segment.dataset.pairLine = index + 1;
      segment.append(mark("title", {}, aspect.name));
      wheel.append(segment);
      aspects.append(node("li", aspect.name));
    }
    for (const body of data.points) {
      const [cx, cy] = body.point;
      const [x, y] = body.label_point;
      const group = mark("g", {class: `pair-wheel-point ${body.ring}`});
      group.append(mark("title", {}, body.name), line({from: body.point, to: body.label_point}, ""),
        mark("circle", {cx, cy, r: 4}), mark("rect", {x: x - 17, y: y - 10, rx: 7, width: 34, height: 20}),
        mark("text", {x, y}, body.label));
      wheel.append(group);
    }
    panel.append(node("summary", "Сравнить две карты"), key, wheel);
    if (data.aspects.length) panel.append(aspects);
    enhancePairReview(panel);
    return panel;
  }

  function drawWheel(chart, onPoint) {
    const wheel = mark("svg", {viewBox: "0 0 420 420", "aria-hidden": "true", class: "reading-wheel"});
    for (const radius of [194, 169, 158, 104]) {
      wheel.append(mark("circle", {cx: 210, cy: 210, r: radius, class: "reading-wheel-ring"}));
    }
    for (const sector of chart.wheel.sectors) {
      wheel.append(line(sector, "reading-wheel-ring"), mark("text", {
        x: sector.label_point[0], y: sector.label_point[1], class: "reading-wheel-sign",
      }, sector.label));
    }
    const chords = chart.wheel.aspects.map(aspect => {
      const segment = line(aspect, `reading-wheel-aspect ${aspect.style}`);
      wheel.append(segment);
      return {aspect, segment};
    });
    const points = chart.rows.map((row, index) => {
      const anchor = chart.wheel.leaders[row.name];
      wheel.append(line({from: anchor.point, to: anchor.label}, "reading-wheel-leader"));
      wheel.append(mark("circle", {cx: anchor.point[0], cy: anchor.point[1], r: 3, class: "reading-wheel-exact"}));
      const group = mark("g", {class: "reading-wheel-point", "data-point": row.name});
      group.append(mark("circle", {cx: anchor.label[0], cy: anchor.label[1], r: 13}),
        mark("text", {x: anchor.label[0], y: anchor.label[1]}, row.number));
      group.addEventListener("click", () => onPoint(index));
      wheel.append(group);
      return group;
    });
    return {wheel, highlight(name) {
      points.forEach(group => group.classList.toggle("current", group.dataset.point === name));
      chords.forEach(({aspect, segment}) => {
        segment.classList.toggle("related", aspect.first === name || aspect.second === name);
      });
    }};
  }

  function showAspectPractice(container, practice) {
    container.append(node("p", "Что попробовать", "chart-aspect-label"), node("p", practice.action),
      node("p", "Что записать", "chart-aspect-label"));
    const records = node("dl");
    for (const record of practice.records) {
      records.append(node("dt", `${record.point} · ${record.theme}`), node("dd", record.evidence));
    }
    container.append(records);
  }

  function reviewReminderText(setting) {
    if (setting.sent) return "Напоминание отправлено в Telegram.";
    if (setting.attempted) return "Отправка напоминания пока не подтверждена.";
    const hours = [setting.from_hour, setting.until_hour].map(hour => `${String(hour).padStart(2, "0")}:00`).join("–");
    return `Одно напоминание в Telegram в день сверки · ${hours} · ${setting.timezone}`;
  }

  function drawAspectJournal(charts, options, openNote) {
    const entries = new Map(Object.entries(options.entries));
    const aspects = charts.flatMap(chart => chart.aspects.filter(aspect => aspect.practice));
    const drafts = new Map();
    const conflicts = new Map();
    const pending = new Set();
    const reminderWrites = new Set();
    const index = node("details", "", "chart-aspect-index");
    const list = node("ul");
    index.append(node("summary", "Мои записи по аспектам"), list);
    if (options.exportUrl) {
      const exportLink = node("a", "Скачать наблюдения (.txt)", "action secondary");
      exportLink.href = options.exportUrl;
      index.append(exportLink);
    }
    const panel = node("section", "", "chart-aspect-note");
    const heading = node("h4", "Моя практика");
    const form = node("form");
    function field(label, tag, type = "") {
      const wrapper = node("label", label);
      const input = node(tag);
      if (type) {
        input.type = type;
        input.min = "0001-01-01";
        input.max = "9999-12-31";
      } else {
        input.maxLength = 600;
        input.rows = 3;
      }
      wrapper.append(input);
      form.append(wrapper);
      return input;
    }
    const initial = field("Что попробовал", "textarea");
    const review = field("Дата следующей сверки", "input", "date");
    const outcome = field("Что изменилось", "textarea");
    const save = node("button", "Сохранить практику", "action secondary");
    save.type = "submit";
    const calendar = node(options.calendarHref ? "a" : "button", "Скачать сохранённую дату (.ics)", "action secondary");
    if (options.downloadCalendar) {
      calendar.type = "button";
      calendar.addEventListener("click", async () => {
        const key = active;
        calendar.disabled = true;
        try {
          await options.downloadCalendar(key);
        } catch (error) {
          if (key === active) status.textContent = error.message;
        } finally {
          calendar.disabled = false;
        }
      });
    }
    const reload = node("button", "Загрузить сохранённую запись", "action secondary");
    reload.type = "button";
    const reminderPanel = node("div", "", "chart-aspect-reminder");
    const reminderText = node("p", "", "chart-review-note");
    const reminder = node("button", "", "action secondary");
    reminder.type = "button";
    reminderPanel.append(reminderText, reminder);
    const comparison = node("details", "", "chart-aspect-conflict");
    const savedVersion = node("dl");
    comparison.append(node("summary", "Сохранённая запись"), savedVersion);
    const status = node("p", "", "chart-review-note");
    status.setAttribute("role", "status");
    form.append(status, comparison, save, reload, calendar, reminderPanel);
    panel.append(heading, form);
    let active = null;

    function renderIndex() {
      const saved = aspects.filter(aspect => entries.has(aspect.key)).sort((first, second) => {
        const a = entries.get(first.key);
        const b = entries.get(second.key);
        return Number(Boolean(a.follow_up)) - Number(Boolean(b.follow_up)) ||
          (a.review_on || "9999-12-31").localeCompare(b.review_on || "9999-12-31");
      });
      list.replaceChildren(...saved.map(aspect => {
        const item = node("li");
        const entry = entries.get(aspect.key);
        const button = node("button", `${aspect.first} и ${aspect.second} · ${aspect.type}`, "action secondary");
        button.type = "button";
        button.addEventListener("click", () => openNote(aspect.key));
        item.append(button);
        if (entry.follow_up) item.append(node("span", "Итог записан", "chart-review-note"));
        else if (entry.review_on) {
          const [year, month, day] = entry.review_on.split("-");
          item.append(node("span", `Сверка ${day}.${month}.${year}`, "chart-review-note"));
        }
        return item;
      }));
      index.hidden = !saved.length;
    }

    function syncReminder() {
      const setting = options.reminder?.(active);
      const planned = setting && setting.review_on === review.value && !outcome.value.trim() && !conflicts.has(active);
      reminderPanel.hidden = !planned || !(setting.available || setting.enabled || setting.attempted);
      reminder.hidden = !planned || !(setting.available || setting.enabled);
      reminder.disabled = pending.has(active) || reminderWrites.has(active);
      save.disabled = pending.has(active) || reminderWrites.has(active);
      if (planned) {
        reminderText.textContent = reviewReminderText(setting);
        reminder.textContent = setting.enabled ? "Отключить напоминание" : "Включить напоминание";
      }
    }

    function refresh(message = "") {
      const entry = drafts.get(active) || entries.get(active);
      initial.value = entry?.initial || "";
      review.value = entry?.review_on || "";
      outcome.value = entry?.follow_up || "";
      save.disabled = initial.readOnly = review.disabled = outcome.readOnly = pending.has(active);
      reload.disabled = pending.has(active);
      const hasConflict = conflicts.has(active);
      comparison.hidden = reload.hidden = !hasConflict;
      if (!hasConflict) comparison.open = false;
      const current = conflicts.get(active);
      const saved = hasConflict ? current : entries.get(active);
      calendar.hidden = !(options.calendarHref || options.downloadCalendar) || !saved?.review_on || Boolean(saved.follow_up);
      if (!calendar.hidden && options.calendarHref) calendar.href = options.calendarHref(active);
      if (hasConflict) {
        savedVersion.replaceChildren(...[
          ["Что попробовал", current?.initial || "Запись пуста"],
          ["Дата следующей сверки", current?.review_on || "Дата не назначена"],
          ["Что изменилось", current?.follow_up || "Итог не записан"],
        ].flatMap(([label, value]) => [node("dt", label), node("dd", value)]));
      } else savedVersion.replaceChildren();
      save.textContent = hasConflict ? "Сохранить мой вариант" : "Сохранить практику";
      status.textContent = message || (pending.has(active) ? "Сохраняем практику…" :
        hasConflict ? "Запись уже изменилась в другом окне. Черновик остался в полях." : "");
      syncReminder();
    }

    function capture() {
      const previous = drafts.get(active) || entries.get(active);
      const draft = {initial: initial.value, review_on: review.value || null, follow_up: outcome.value,
        revision: previous?.revision ?? null};
      drafts.set(active, draft);
      return draft;
    }

    form.addEventListener("input", () => {
      capture();
      syncReminder();
    });
    reminder.addEventListener("click", async () => {
      const key = active;
      const setting = options.reminder?.(key);
      if (!setting || reminder.disabled || reminder.hidden) return;
      reminderWrites.add(key);
      syncReminder();
      try {
        const result = await options.toggleReminder(key, setting.review_on, !setting.enabled);
        if (key === active) status.textContent = result.enabled ? "Напоминание включено." : "Напоминание отключено.";
      } catch (error) {
        if (key === active) status.textContent = error.message;
      } finally {
        reminderWrites.delete(key);
        syncReminder();
      }
    });
    reload.addEventListener("click", () => {
      const entry = conflicts.get(active);
      if (entry) entries.set(active, entry);
      else entries.delete(active);
      conflicts.delete(active);
      drafts.delete(active);
      renderIndex();
      refresh("Загружена сохранённая версия.");
      initial.focus();
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const key = active;
      if (key === null || pending.has(key) || reminderWrites.has(key)) return;
      const write = capture();
      if (conflicts.has(key)) write.revision = conflicts.get(key)?.revision ?? null;
      pending.add(key);
      refresh();
      let message;
      try {
        const entry = await options.save(key, write);
        if (entry) entries.set(key, entry);
        else entries.delete(key);
        drafts.delete(key);
        conflicts.delete(key);
        renderIndex();
        message = entry ? "Практика сохранена." : "Запись очищена.";
      } catch (error) {
        if ("aspectNote" in error) conflicts.set(key, error.aspectNote);
        message = conflicts.has(key) ? `${error.message} Черновик остался в полях.` : error.message;
      } finally {
        pending.delete(key);
        if (key === active) refresh(message);
      }
    });
    renderIndex();
    return {index, open(aspect, container) {
      active = aspect.key;
      heading.textContent = `Моя практика · ${aspect.first} и ${aspect.second}`;
      container.append(panel);
      refresh();
      initial.focus({preventScroll: true});
      panel.scrollIntoView({block: "nearest"});
    }};
  }

  function drawHouseObservation(container, notes) {
    const panel = node("details", "", "chart-house-observation");
    panel.append(node("summary", "Моё наблюдение"));
    const prompt = node("div", "", "chart-aspect-practice");
    prompt.hidden = true;
    panel.append(prompt);
    const form = node("form");
    const fields = ["Что заметил в первый раз", "Что изменилось при повторной проверке"].map(text => {
      const label = node("label", text);
      const field = node("textarea");
      field.maxLength = 600;
      field.rows = 3;
      label.append(field);
      form.append(label);
      return field;
    });
    const [initial, followUp] = fields;
    const schedule = node("label", "Дата повторной проверки");
    const reviewOn = node("input");
    reviewOn.type = "date";
    reviewOn.min = "0001-01-01";
    reviewOn.max = "9999-12-31";
    schedule.append(reviewOn);
    form.insertBefore(schedule, followUp.parentElement);
    const save = node("button", "Сохранить наблюдение", "action secondary");
    const calendar = node("button", "Скачать дату в календарь (.ics)", "action secondary");
    calendar.type = "button";
    const reminderPanel = node("div", "", "chart-house-reminder");
    const reminderText = node("p", "", "chart-review-note");
    const reminder = node("button", "", "action secondary");
    reminder.type = "button";
    reminderPanel.append(reminderText, reminder);
    const reload = node("button", "Загрузить сохранённую запись", "action secondary");
    reload.type = "button";
    reload.hidden = true;
    const status = node("p", "", "chart-review-note");
    status.setAttribute("role", "status");
    form.append(save, calendar, reminderPanel, reload, status);
    panel.append(form);
    container.append(panel);
    let activeKey;
    let conflict;
    let pending = null;
    let reminderPending = false;

    function syncSchedule() {
      schedule.hidden = !initial.value.trim();
      const planned = !schedule.hidden && reviewOn.value && !followUp.value.trim() && notes.scheduled(activeKey) === reviewOn.value;
      calendar.hidden = !planned;
      const setting = planned ? notes.reminder(activeKey) : null;
      reminderPanel.hidden = !setting || !(setting.available || setting.enabled || setting.attempted);
      reminder.hidden = !setting || !(setting.available || setting.enabled);
      reminder.disabled = Boolean(pending) || reminderPending;
      if (setting) {
        reminderText.textContent = reviewReminderText(setting);
        reminder.textContent = setting.enabled ? "Отключить напоминание" : "Включить напоминание";
      }
    }

    function refresh(entry) {
      initial.value = entry?.initial || "";
      followUp.value = entry?.follow_up || "";
      reviewOn.value = entry?.review_on || "";
      syncSchedule();
      status.textContent = "";
      reload.hidden = true;
    }
    form.addEventListener("input", () => {
      notes.edit(activeKey, {initial: initial.value, follow_up: followUp.value, review_on: reviewOn.value || null});
      syncSchedule();
    });
    reload.addEventListener("click", () => {
      notes.refresh(activeKey, conflict);
      refresh(notes.entry(activeKey));
      initial.focus();
    });
    calendar.addEventListener("click", async () => {
      const key = activeKey;
      calendar.disabled = true;
      try {
        await notes.calendar(key);
        if (key === activeKey) status.textContent = "Открой скачанный файл в календаре.";
      } catch (error) {
        if (key === activeKey) status.textContent = error.message;
      } finally {
        calendar.disabled = false;
      }
    });
    reminder.addEventListener("click", async () => {
      const key = activeKey;
      const setting = notes.reminder(key);
      if (!setting || reminderPending || pending) return;
      reminderPending = true;
      syncSchedule();
      try {
        const result = await notes.toggleReminder(key, setting.review_on, !setting.enabled);
        if (key === activeKey) status.textContent = result.enabled ? "Напоминание включено." : "Напоминание отключено.";
      } catch (error) {
        if (key === activeKey) status.textContent = error.message;
      } finally {
        reminderPending = false;
        syncSchedule();
      }
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const key = activeKey;
      if (!key || pending) return;
      pending = key;
      save.disabled = initial.disabled = followUp.disabled = reviewOn.disabled = true;
      syncSchedule();
      status.textContent = "Сохраняем наблюдение…";
      reload.hidden = true;
      try {
        const entry = await notes.save(key);
        if (activeKey === key) {
          refresh(entry);
          status.textContent = entry ? "Наблюдение сохранено." : "Наблюдение очищено.";
        }
      } catch (error) {
        if (activeKey !== key) return;
        status.textContent = error.message;
        if (error.houseNote !== undefined) {
          conflict = error.houseNote;
          reload.hidden = false;
          status.textContent += " Черновик остался в полях.";
        }
      } finally {
        pending = null;
        save.disabled = initial.disabled = followUp.disabled = reviewOn.disabled = false;
        syncSchedule();
      }
    });
    return {select(key) {
      if (activeKey === key) return;
      activeKey = key;
      panel.hidden = !key;
      save.disabled = Boolean(pending);
      initial.disabled = followUp.disabled = reviewOn.disabled = pending === key;
      prompt.hidden = true;
      prompt.replaceChildren();
      refresh(notes.entry(key));
    }, open(aspect) {
      prompt.replaceChildren();
      prompt.hidden = !aspect?.practice;
      if (aspect?.practice) {
        prompt.append(node("p", `${aspect.first} и ${aspect.second} · ${aspect.type}`, "chart-aspect-label"));
        showAspectPractice(prompt, aspect.practice);
      }
      panel.open = true;
      initial.focus({preventScroll: true});
      panel.scrollIntoView({block: "nearest"});
    }};
  }

  function drawHouses(container, houses, {bookmarks, notes}) {
    const section = node("details", "", "chart-review-houses");
    section.append(node("summary", "12 домов карты"));
    const picker = choice(section, "Дом карты");
    picker.replaceChildren(...houses.map(house => new Option(`${house.number}. ${house.theme}`, house.number)));
    const selected = node("div", "", "chart-review-house");
    selected.setAttribute("aria-live", "polite");
    section.append(selected);
    container.append(section);
    const bookmark = bookmarks ? node("button", "", "action secondary chart-house-bookmark") : null;
    const status = bookmarks ? node("p", "", "chart-review-note") : null;
    const chosenHouse = () => houses[Number(picker.value) - 1];
    if (bookmark) {
      bookmark.type = "button";
      bookmark.addEventListener("click", () => bookmarks.toggle(chosenHouse().bookmark_key));
      status.setAttribute("role", "status");
      section.append(bookmark, status);
    }
    const observation = notes ? drawHouseObservation(section, notes) : null;
    function refreshBookmark() {
      if (!bookmark) return;
      const key = chosenHouse().bookmark_key;
      bookmark.hidden = !key;
      if (!key) {
        status.hidden = true;
        return;
      }
      const {saved, pending, message} = bookmarks.info(key);
      bookmark.textContent = saved ? "Убрать дом из закладок" : "Сохранить дом в закладки";
      bookmark.disabled = pending;
      status.textContent = message;
      status.hidden = !message;
    }
    function select(number) {
      picker.value = String(number);
      const house = chosenHouse();
      selected.replaceChildren(node("h3", `${house.number}-й дом · ${house.theme}`), node("p", `Знак дома · ${house.sign}`));
      if (house.points.length) selected.append(node("p", `Точки карты · ${house.points.join(", ")}`));
      selected.append(node("p", house.question));
      refreshBookmark();
      observation?.select(house.bookmark_key);
    }
    picker.addEventListener("change", () => select(Number(picker.value)));
    select(1);
    return {select, refreshBookmark, open(number, showObservation, aspect) {
      section.open = true;
      select(number);
      if (showObservation && observation) {
        observation.open(aspect);
        return;
      }
      const heading = selected.querySelector("h3");
      heading.tabIndex = -1;
      heading.focus({preventScroll: true});
      section.scrollIntoView({block: "nearest"});
    }};
  }

  function drawTimeComparison(comparison) {
    const panel = node("details", "", "chart-time-comparison");
    const contextClass = "chart-time-comparison-context";
    const context = ["Местное время", comparison.date, comparison.common_offset].filter(Boolean).join(" · ");
    const table = node("table");
    table.setAttribute("aria-label", "Сравнение карты по времени рождения");
    const heading = table.createTHead().insertRow();
    for (const title of ["Момент", "Асцендент", "Луна"]) {
      const cell = node("th", title);
      cell.scope = "col";
      heading.append(cell);
    }
    const body = table.createTBody();
    for (const [index, sample] of comparison.columns.entries()) {
      const row = body.insertRow();
      if (index === 1) row.className = "chart-time-reference";
      const when = node("th");
      when.scope = "row";
      when.append(node("strong", sample.clock), node("span", sample.label));
      if (!comparison.common_offset) when.append(node("span", sample.utc_offset, "chart-time-offset"));
      row.append(when);
      for (const point of [sample.ascendant, sample.moon]) {
        const cell = row.insertCell();
        if (point) {
          cell.append(node("strong", point.sign), node("span", point.angle));
          if (point === sample.moon && point.house) cell.append(node("span", `Дом ${point.house}`));
        } else cell.textContent = "—";
      }
    }
    const result = node("p", comparison.signs ? `Смена знака · ${comparison.signs}` : "Знаки в трёх снимках совпадают.",
      "chart-time-comparison-result");
    if (comparison.changed_houses) {
      result.append(node("br"), `Точек со сменой дома · ${comparison.changed_houses}`);
    }
    panel.append(node("summary", "Что меняют 15 минут"), node("p", context, contextClass), table, result,
      node("p", "Три снимка из отчёта. Долгота отсчитывается от 0° Овна.", contextClass));
    return panel;
  }

  function renderChart(container, chart, quickPoints, options) {
    container.replaceChildren();
    const shortcuts = [];
    const group = node("div", "", "chart-review-shortcuts");
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", "Быстрый выбор точки");
    function selectPoint(index) {
      point.value = String(index);
      point.dispatchEvent(new Event("change"));
    }

    for (const name of quickPoints) {
      const index = chart.rows.findIndex(row => row.name === name);
      if (index < 0) continue;
      const button = node("button", name);
      button.type = "button";
      button.addEventListener("click", () => selectPoint(index));
      group.append(button);
      shortcuts.push({name, button});
    }
    if (shortcuts.length) container.append(group);
    const point = choice(container, "Точка карты");
    point.replaceChildren(...chart.rows.map((row, index) => {
      const number = chart.wheel ? `${row.number} · ` : "";
      return new Option(`${number}${row.name} · ${row.sign}`, index);
    }));
    let drawing;
    if (chart.wheel) {
      drawing = drawWheel(chart, selectPoint);
      container.append(drawing.wheel);
    } else {
      container.append(node("p", "В этой анкете показаны знаки, устойчивые в течение суток рождения.", "chart-review-note"));
      if (chart.moon_transition) container.append(node("p", chart.moon_transition, "chart-review-note chart-moon-transition"));
    }
    const selected = node("div", "", "chart-review-position");
    selected.setAttribute("aria-live", "polite");
    container.append(selected);
    if (chart.time_comparison) container.append(drawTimeComparison(chart.time_comparison));
    const houses = chart.houses || [];
    const houseView = houses.length ? drawHouses(container, houses, options) : null;
    const connections = node("div", "", "chart-review-connections");
    const aspectCards = new Map();
    container.append(connections, node("p", `Источник положений · ${chart.source}`, "chart-review-note"));

    function displayPoint() {
      const row = chart.rows[Number(point.value)];
      drawing?.highlight(row.name);
      for (const {name, button} of shortcuts) button.setAttribute("aria-pressed", name === row.name ? "true" : "false");
      const coordinates = [row.sign, row.longitude && `долгота ${row.longitude}`, row.house && `дом ${row.house}`];
      selected.replaceChildren(node("h3", row.name), node("p", coordinates.filter(Boolean).join(" · ")),
        node("p", row.question));
      const houseNumber = row.name === "Асцендент" ? 1 : row.house;
      const house = houses[houseNumber - 1];
      if (house) {
        selected.append(node("p", `Тема дома · ${house.theme}`, "chart-review-note"));
        houseView.select(houseNumber);
      }
      connections.replaceChildren();
      aspectCards.clear();
      if (!drawing) return;
      connections.append(node("h3", "Связанные аспекты"));
      const aspects = chart.aspects.filter(aspect => aspect.first === row.name || aspect.second === row.name);
      if (!aspects.length) {
        connections.append(node("p", "Для этой точки в отчёте нет выделенных аспектов.", "chart-review-note"));
        return;
      }
      for (const aspect of aspects) {
        const item = node("details");
        const other = aspect.first === row.name ? aspect.second : aspect.first;
        item.append(node("summary", `${other} · ${aspect.type}`),
          node("p", `Отклонение от точного угла · ${aspect.orb}`));
        if (aspect.practice) {
          const practice = node("div", "", "chart-aspect-practice");
          showAspectPractice(practice, aspect.practice);
          if (options.aspectJournal) {
            const record = node("button", "Записать практику", "action secondary chart-aspect-write");
            record.type = "button";
            record.addEventListener("click", () => options.aspectJournal.open(aspect, practice));
            practice.append(record);
          }
          if (options.notes && house?.bookmark_key) {
            const record = node("button", "К наблюдению дома", "action secondary");
            record.type = "button";
            record.addEventListener("click", () => houseView.open(houseNumber, true, aspect));
            practice.append(record);
          }
          item.append(practice);
        } else item.append(node("p", aspect.question));
        connections.append(item);
        if (aspect.key) aspectCards.set(aspect.key, item);
      }
    }

    point.addEventListener("change", displayPoint);
    displayPoint();
    return {houseView, openAspect(aspect, record = false) {
      const index = chart.rows.findIndex(row => row.name === aspect.first);
      if (index < 0) return false;
      selectPoint(index);
      const selected = aspectCards.get(aspect.key);
      if (!selected) return false;
      selected.open = true;
      const edit = record && selected.querySelector(".chart-aspect-write");
      if (edit) edit.click();
      else {
        selected.querySelector("summary").focus({preventScroll: true});
        selected.scrollIntoView({block: "nearest"});
      }
      return true;
    }};
  }

  function renderChartReview(container, charts, quickPoints = [], options = {}) {
    container.replaceChildren();
    if (!charts?.length) return;
    if (options.relationshipWheel) container.append(drawPairReview(options.relationshipWheel));
    const current = node("div");
    const selector = charts.length > 1 ? choice(container, "Карта") : null;
    const aspectJournal = options.aspectNotes && drawAspectJournal(charts, options.aspectNotes, key => openAspect(key, true));
    let activeIndex;
    let chartView;
    function showChart(index) {
      if (index === activeIndex) return;
      activeIndex = index;
      if (selector) selector.value = String(index);
      chartView = renderChart(current, charts[index], quickPoints, {...options, aspectJournal});
    }
    if (selector) {
      selector.replaceChildren(...charts.map((chart, index) => new Option(chart.title, index)));
      selector.addEventListener("change", () => showChart(Number(selector.value)));
    }
    function openAspect(key, record = false) {
      const chartIndex = charts.findIndex(chart => chart.aspects.some(aspect => aspect.key === key));
      if (chartIndex < 0) return false;
      showChart(chartIndex);
      return chartView.openAspect(charts[chartIndex].aspects.find(aspect => aspect.key === key), record);
    }
    if (aspectJournal) container.append(aspectJournal.index);
    container.append(current);
    showChart(0);
    return {refreshBookmark() {
      chartView?.houseView?.refreshBookmark();
    }, openHouse(chartIndex, number, showObservation = false) {
      showChart(chartIndex);
      chartView?.houseView?.open(number, showObservation);
    }, openAspect};
  }

  window.renderChartReview = renderChartReview;
  for (const panel of document.querySelectorAll("[data-pair-review]")) enhancePairReview(panel);
  for (const container of document.querySelectorAll("[data-chart-review]")) {
    try {
      const {aspectNotes, aspectNotesUrl, aspectCsrf, aspectCalendarUrl, aspectExportUrl} = container.dataset;
      const notes = aspectNotesUrl && {
        entries: JSON.parse(aspectNotes),
        exportUrl: aspectExportUrl,
        calendarHref: aspectCalendarUrl ? key => `${aspectCalendarUrl}&aspect=${encodeURIComponent(key)}` : null,
        async save(key, fields) {
          const response = await fetch(`${aspectNotesUrl}/${key}`, {method: "POST", headers: {Accept: "application/json"},
            body: new URLSearchParams({csrf: aspectCsrf, initial: fields.initial, follow_up: fields.follow_up,
              review_on: fields.review_on || "", revision: fields.revision || ""})});
          const data = await response.json();
          if (!response.ok) {
            const error = new Error(data.message || (typeof data.detail === "string" ? data.detail : "Запись не сохранена."));
            if ("aspect_note" in data) error.aspectNote = data.aspect_note;
            throw error;
          }
          return data.aspect_note;
        },
      };
      const review = renderChartReview(container, JSON.parse(container.dataset.chartReview), [], {aspectNotes: notes});
      container.hidden = false;
      container.nextElementSibling.hidden = true;
      const key = container.dataset.chartAspect;
      if (key) review.openAspect(key, Boolean(notes?.entries?.[key]));
      delete container.dataset.chartReview;
    } catch {
      // Таблица остаётся доступна в веб-заказе.
    }
  }
})();

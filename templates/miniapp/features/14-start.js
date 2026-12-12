
function clearBirthOffsetOptions() {
  offsetSelection.hidden = true;
  byId("birth-offset-hint").textContent = "";
  offsetOptions.replaceChildren();
}

function addBirthChoice(container, label, applyChoice) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "action secondary";
  button.textContent = label;
  button.addEventListener("click", applyChoice);
  container.append(button);
}

function setBirthFieldError(field, message = "") {
  const input = byId(field);
  const feedback = byId(field + "-error");
  const suggestions = byId(field + "-suggestions");
  input.setAttribute("aria-invalid", message ? "true" : "false");
  feedback.textContent = message;
  feedback.hidden = !message;
  if (suggestions) {
    suggestions.replaceChildren();
    suggestions.hidden = true;
  }
}

birthForm.addEventListener("input", event => {
  addingProfile = true;
  if (birthFields.includes(event.target.name)) setBirthFieldError(event.target.name);
  if (event.target.name === "birth_date" || event.target.name === "birth_time") birthTimeUnknown = false;
  if (event.target.name === "birth_city") {
    birthPlaceId = null;
    placeSelection.hidden = true;
    placeOptions.replaceChildren();
  }
  if (birthFields.includes(event.target.name)) {
    birthOffset = null;
    clearBirthOffsetOptions();
  }
});

byId("birth-time-unknown").addEventListener("click", () => {
  const input = byId("birth_time");
  input.value = "не знаю";
  input.dispatchEvent(new Event("input", {bubbles: true}));
  birthTimeUnknown = true;
  byId("birth_city").focus();
});

async function saveBirthProfile() {
  if (!signed) { status("Открой приложение из чата с ботом, чтобы сохранить анкету."); return; }
  if (byId("save").disabled) return;
  miniReportRequest?.abort();
  byId("save").disabled = true;
  byId("birth-time-unknown").disabled = true;
  birthFields.forEach(field => setBirthFieldError(field));
  birthForm.querySelectorAll("fieldset button").forEach(button => { button.disabled = true; });
  const details = Object.fromEntries(new FormData(birthForm));
  try {
    if (birthTimeUnknown) details.use_unknown_time = true;
    if (birthPlaceId !== null) details.geonames_id = birthPlaceId;
    if (birthOffset !== null) details.birth_utc_offset_seconds = birthOffset;
    const response = await request("/profile", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(details),
    });
    const {mini_report: report, mini_report_id: reportId, has_mini_chart: hasChart, profile} = await response.json();
    placeSelection.hidden = true;
    placeOptions.replaceChildren();
    clearBirthOffsetOptions();
    profiles = [profile, ...profiles.filter(saved => saved.id !== profile.id)];
    addingProfile = false;
    birthTimeUnknown = false;
    showProfiles();
    renderMiniReport(report, profile, reportId, hasChart);
    status("");
  } catch (error) {
    if (error.birthValues) {
      if (birthFields.some(field => byId(field).value !== details[field])) return;
      for (const field of birthFields) {
        if (typeof error.birthValues[field] === "string") byId(field).value = error.birthValues[field];
      }
    }
    if (error.places?.length) {
      birthPlaceId = null;
      byId("place-hint").textContent = error.message;
      placeOptions.replaceChildren();
      for (const place of error.places) {
        addBirthChoice(placeOptions, place.label, () => {
          birthPlaceId = place.id;
          birthOffset = null;
          placeSelection.hidden = true;
          saveBirthProfile();
        });
      }
      placeSelection.hidden = false;
      placeOptions.querySelector("button").focus();
    } else if (error.timeOptions?.length) {
      birthOffset = null;
      byId("birth-offset-hint").textContent = error.message;
      offsetOptions.replaceChildren();
      for (const option of error.timeOptions) {
        addBirthChoice(offsetOptions, option.label, () => {
          birthOffset = option.seconds;
          saveBirthProfile();
        });
      }
      addBirthChoice(offsetOptions, "Не знаю смещение", () => {
        birthOffset = null;
        byId("birth_time").value = "не знаю";
        saveBirthProfile();
      });
      offsetSelection.hidden = false;
      offsetOptions.querySelector("button").focus();
    } else if (error.birthField) {
      birthOffset = null;
      clearBirthOffsetOptions();
      setBirthFieldError(error.birthField, error.message);
      const input = byId(error.birthField);
      const suggestions = byId(error.birthField + "-suggestions");
      if (suggestions) {
        for (const value of error.birthSuggestions || []) {
          addBirthChoice(suggestions, value, () => {
            input.value = value;
            input.dispatchEvent(new Event("input", {bubbles: true}));
            input.focus();
          });
        }
        suggestions.hidden = !suggestions.childElementCount;
      }
      (suggestions?.firstElementChild || input).focus();
    }
    status(error.places?.length || error.timeOptions?.length || error.birthField ? "" : error.message);
  } finally {
    byId("save").disabled = false;
    byId("birth-time-unknown").disabled = false;
    birthForm.querySelectorAll("fieldset button").forEach(button => { button.disabled = false; });
  }
}

birthForm.addEventListener("submit", event => {
  event.preventDefault();
  saveBirthProfile();
});

window.addEventListener("hashchange", showScreen);
byId("methodology-personal-calendar").addEventListener("click", () => {
  personalCalendarPending = true;
});
byId("month-profile").addEventListener("change", updatePersonalMonth);
byId("methodology-birth-time").addEventListener("click", () => {
  birthTimeCheckPending = true;
  updateBirthTimeCheck(profiles.find(profile => String(profile.id) === byId("month-profile").value));
});
byId("personal-year").addEventListener("toggle", () => loadPersonalYear());
byId("personal-year-comparison").addEventListener("toggle", () => loadPersonalYearComparison());
byId("personal-year-comparison-form").addEventListener("submit", event => {
  event.preventDefault();
  const first = byId("personal-year-compare-first").value;
  const second = byId("personal-year-compare-second").value;
  if (first === second) {
    const status = byId("personal-year-comparison-status");
    status.textContent = "Выбери два разных месяца.";
    status.hidden = false;
    return;
  }
  loadPersonalYearComparison([first, second]);
});
byId("personal-year-comparison-reflect").addEventListener("click", () => {
  byId("personal-year-reflection").open = true;
  byId("personal-year-summary").focus();
});
byId("personal-year-reflection-form").addEventListener("submit", event => {
  event.preventDefault();
  saveYearReflection();
});
byId("personal-year-summary").addEventListener("input", rememberYearReflectionDraft);
byId("personal-year-next-step").addEventListener("input", rememberYearReflectionDraft);
byId("personal-year-reflection-overwrite").addEventListener("click", () => saveYearReflection(true));
byId("personal-year-reflection-reload").addEventListener("click", () => {
  const state = selectedPersonalYear;
  if (!state || state.saving) return;
  yearReflectionDrafts.delete(state.key);
  byId("personal-year-summary").value = state.saved?.summary || "";
  byId("personal-year-next-step").value = state.saved?.next_step || "";
  updateYearReflectionControls(state, "Показана сохранённая версия.");
});
byId("personal-year-carry-step").addEventListener("click", () => {
  const state = selectedPersonalYear;
  const field = byId("personal-year-next-step");
  if (!state?.prior || state.saving || field.value.trim()) return;
  field.value = state.prior.next_step;
  rememberYearReflectionDraft();
  field.focus();
});
byId("personal-year-open-prior").addEventListener("click", () => {
  if (selectedPersonalYear?.prior) loadPersonalYear(`${selectedPersonalYear.prior.year}-12`);
});
byId("personal-year-reflection-export").addEventListener("click", downloadPersonalYearJournal);
byId("day-practice").addEventListener("toggle", loadDayPractices);
byId("day-practice-period").addEventListener("change", renderDayPractice);
byId("day-note-text").addEventListener("input", event => {
  const day = selectedDayPractice();
  if (!day) return;
  const key = dayNoteKey(dayJournal, day);
  const previous = dayDrafts.get(key);
  dayDrafts.set(key, {text: event.currentTarget.value, revision: previous ? previous.revision : day.entry?.revision ?? null});
});
byId("day-note-form").addEventListener("submit", event => {
  event.preventDefault();
  saveDayNote();
});
byId("day-note-delete").addEventListener("click", () => saveDayNote(true));
byId("day-note-reload").addEventListener("click", reloadDayNote);
byId("day-note-archive").addEventListener("toggle", event => {
  if (event.currentTarget.open && !dayJournal?.archiveLoaded) loadDayArchive(dayJournal);
});
byId("day-note-older").addEventListener("click", () => loadDayArchive(dayJournal, true));
byId("day-note-week").addEventListener("toggle", event => {
  if (event.currentTarget.open) loadDayWeek(dayJournal);
  else if (dayJournal?.weekRequest) {
    dayJournal.weekRequest.abort();
    dayJournal.weekRequest = null;
  }
});
byId("day-week-form").addEventListener("submit", event => {
  event.preventDefault();
  loadDayWeek(dayJournal, byId("day-week-on").value);
});
byId("day-week-previous").addEventListener("click", () => loadDayWeek(dayJournal, dayJournal?.week?.previous));
byId("day-week-next").addEventListener("click", () => loadDayWeek(dayJournal, dayJournal?.week?.next));
byId("day-week-earlier-notes").addEventListener("click", () => loadDayWeek(dayJournal, dayJournal?.week?.previous_with_notes));
byId("day-week-later-notes").addEventListener("click", () => loadDayWeek(dayJournal, dayJournal?.week?.next_with_notes));
byId("day-week-write").addEventListener("click", () => {
  const state = dayJournal;
  const month = state?.week?.review_month;
  if (!month) return;
  openDayJournalPrompt(state.profileId, month, {
    title: byId("day-week-period").textContent,
    action: "Вспомни один момент из записей недели. Выбери действие, которое хочешь попробовать ещё раз.",
    question: byId("day-week-question").textContent,
  });
});
byId("day-note-export").addEventListener("click", async () => {
  const state = dayJournal;
  if (!state) return;
  try {
    const response = await request(`/daily-notes/${state.profileId}/export.txt`);
    const file = await response.blob();
    if (dayJournal === state) saveBrowserFile(file, "astro-ai-day-journal.txt");
  } catch (error) {
    if (dayJournal === state) {
      const hint = byId("day-note-archive-status");
      hint.textContent = error.message;
      hint.hidden = false;
    }
  }
});
byId("day-practice-write-result").addEventListener("click", () => {
  const day = selectedDayPractice();
  if (!day) return;
  const profileId = byId("month-profile").value;
  openDayJournalPrompt(profileId, day.day.slice(0, 7), {
    title: `${weekDate(day.day, reviewDateFormat)} · ${day.theme}`, action: day.action, question: day.question,
  });
});
byId("month-write-result").addEventListener("click", () => {
  const selectedProfile = profiles.find(profile => String(profile.id) === journal?.profileId);
  openMonthlyPracticeJournal(selectedProfile?.personal_month);
});
byId("number-plan").addEventListener("toggle", event => {
  if (event.currentTarget.open) loadNumberPlan();
});
byId("number-plan-period").addEventListener("change", renderNumberPlanMonth);
byId("number-plan-write-result").addEventListener("click", () => {
  const period = byId("number-plan-period").value;
  openMonthlyPracticeJournal(numberPlanMonths.find(month => month.period === period));
});
async function downloadNumberPlanCalendar(button, hint, period = null, isCurrent = () => true) {
  const profileId = byId("month-profile").value;
  if (!profileId) return;
  button.disabled = true;
  hint.hidden = true;
  try {
    const query = period ? `?${new URLSearchParams({period})}` : "";
    const response = await request(`/numerology/${profileId}/calendar.ics${query}`, {cache: "no-store"});
    const file = await response.blob();
    if (isCurrent() && byId("month-profile").value === profileId) {
      saveBrowserFile(file, period ? `astro-ai-month-review-${period}.ics` : "astro-ai-personal-months.ics");
    }
  } catch (error) {
    if (isCurrent() && byId("month-profile").value === profileId) {
      hint.textContent = error.message;
      hint.hidden = false;
    }
  } finally {
    button.disabled = false;
  }
}
byId("number-plan-export").addEventListener("click", event =>
  downloadNumberPlanCalendar(event.currentTarget, byId("number-plan-status"))
);
byId("personal-week").addEventListener("toggle", updatePersonalWeek);
for (const id of ["week-return-report", "sky-return-report"]) {
  byId(id).addEventListener("click", () => {
    if (transitReading) transitReading.returning = true;
  });
}
byId("week-range").addEventListener("change", updatePersonalWeek);
byId("week-start").addEventListener("change", updatePersonalWeek);
byId("week-reset").addEventListener("click", () => {
  const input = byId("week-start");
  input.value = "";
  input.focus();
  updatePersonalWeek();
});
byId("week-refresh").addEventListener("click", updatePersonalWeek);
byId("week-edit").addEventListener("click", event => {
  const profile = profiles.find(item => String(item.id) === byId("month-profile").value);
  if (!profile) return;
  event.preventDefault();
  addBirthProfile(profile);
});
byId("journal-add-question").addEventListener("click", insertJournalPrompt);
byId("journal-export").addEventListener("click", downloadMonthJournal);
byId("month-journal").addEventListener("toggle", event => {
  if (event.target.open && journal && !journal.ready) loadJournal();
  refreshJournalDailyNotes();
});
byId("journal-daily-notes").addEventListener("toggle", () => refreshJournalDailyNotes());
byId("journal-period").addEventListener("change", event => {
  if (!journal) return;
  journal.selected = event.target.value;
  journalStatus("");
  if (journal.selected !== journal.current && !journal.entries.has(journal.selected)) loadJournal();
  else drawJournal();
});
byId("journal-text").addEventListener("input", event => {
  if (!journal?.ready) return;
  const key = journalKey(journal);
  const previous = journalDrafts.get(key);
  const existing = journal.entries.get(journal.selected);
  const revision = previous ? previous.revision : existing?.revision ?? null;
  journalDrafts.set(key, {text: event.target.value, revision});
});
byId("journal-form").addEventListener("submit", event => {
  event.preventDefault();
  saveJournal();
});
byId("journal-delete").addEventListener("click", () => saveJournal(true));
byId("journal-older").addEventListener("click", () => loadJournal(journal?.before));
byId("journal-reload").addEventListener("click", () => {
  if (!journal) return;
  const key = journalKey(journal);
  if (!journalDrafts.has(key) || window.confirm("Загрузить сохранённый текст и закрыть несохранённый черновик?")) {
    loadJournal(null, key);
  }
});
const practiceDate = new Date();
practiceDate.setDate(practiceDate.getDate() + 7);
byId("practice-day").value = [
  practiceDate.getFullYear(),
  String(practiceDate.getMonth() + 1).padStart(2, "0"),
  String(practiceDate.getDate()).padStart(2, "0"),
].join("-");
byId("practice-calendar").addEventListener("submit", event => {
  event.preventDefault();
  downloadPracticeCalendar(byId("practice-day").value).catch(error => status(error.message));
});
practiceDialog.addEventListener("close", () => {
  if (practiceDialog.open) return;
  const state = reportPractice;
  reportPractice = null;
  if (state?.opener?.isConnected && reportReaderDialog.open && reportReaderDialog.contains(state.opener)) {
    state.opener.focus({preventScroll: true});
  }
  if (state?.opener && !state.opener.isConnected) {
    const id = state.report.id;
    const selector = state.opener.dataset.childSupportQueue ? "data-child-support-queue"
      : state.opener.dataset.financeFollowupQueue ? "data-finance-followup-queue"
      : state.opener.dataset.financeRepeatQueue ? "data-finance-repeat-queue"
      : state.opener.dataset.financeReviewQueue ? "data-finance-review-queue" : "data-report-queue";
    const queue = byId("practice-queue").querySelector(`[${selector}="${id}"]`);
    const card = byId("reports").querySelector(`[data-report-plan="${id}"]`);
    (queue?.getClientRects().length ? queue : card)?.focus();
  }
});
byId("report-practice-reload").addEventListener("click", () => {
  if (reportPractice) loadReportPractice(reportPractice);
});
byId("report-practice-own-reviews").addEventListener("click", () => {
  if (!reportPractice) return;
  const {report} = reportPractice;
  practiceDialog.close();
  if (reportReaderDialog.open) reportReaderDialog.close();
  openPracticeQueueForReport(report);
});
byId("practice-queue-all").addEventListener("click", () => {
  practiceQueueReport = null;
  drawPracticeQueue();
  byId(byId("practice-queue").hidden ? "library-heading" : "practice-queue-heading").focus();
});
byId("report-practice-download").addEventListener("click", event => {
  if (reportPractice?.snapshot?.starts_on) downloadReportPracticeCalendar(reportPractice, event.currentTarget);
});
byId("finance-repeat-schedule").addEventListener("click", () => {
  const input = byId("report-practice-start");
  input.focus({preventScroll: true});
  input.scrollIntoView({block: "center"});
});
byId("finance-repeat-calendar").addEventListener("click", event => {
  const repeat = reportPractice?.snapshot?.finance_repeat;
  if (repeat?.review_on) downloadReportPracticeCalendar(reportPractice, event.currentTarget, repeat.week);
});
byId("finance-repeat-open").addEventListener("click", () => {
  const repeat = reportPractice?.snapshot?.finance_repeat;
  const form = repeat && byId(`finance-measurement-${repeat.week}`);
  if (form) {
    form.querySelector("input")?.focus({preventScroll: true});
    form.scrollIntoView({block: "start"});
  }
});
byId("practice-conversation-insert").addEventListener("click", () =>
  insertPracticeTemplate(reportPractice?.snapshot?.pair_conversation));
byId("pair-checkin-download").addEventListener("click", event => {
  if (!reportPractice?.snapshot?.pair_checkin?.day || reportPractice.busy) return;
  downloadPracticeAttachment(reportPractice, event.currentTarget,
    "practice-calendar.ics?period=pair", "astro-ai-pair-checkin.ics");
});
byId("practice-observations-insert").addEventListener("click", () =>
  insertPracticeTemplate(reportPractice?.snapshot?.child_observations));
byId("child-support-calendar").addEventListener("click", event => {
  if (!reportPractice?.snapshot?.child_support_checkin?.day || reportPractice.busy) return;
  downloadPracticeAttachment(reportPractice, event.currentTarget,
    "practice-calendar.ics?period=support", "astro-ai-support-checkin.ics");
});
byId("child-support-outcome-form").addEventListener("submit", saveSupportOutcome);
byId("child-support-outcome-form").addEventListener("input", event => {
  const state = reportPractice;
  const current = state?.snapshot?.child_support_outcome?.current;
  if (!current) return;
  const {observed, decision} = event.currentTarget.elements;
  state.childSupportDraft = {
    key: current.key, revision: state.childSupportDraft?.key === current.key
      ? state.childSupportDraft.revision : current.revision, observed: observed.value, decision: decision.value,
  };
});
byId("report-practice-finance-download").addEventListener("click", event => {
  if (!reportPractice?.snapshot?.finance_calendar || reportPractice.busy) return;
  downloadPracticeAttachment(reportPractice, event.currentTarget,
    "practice-calendar.ics?period=finance", "astro-ai-finance-dates.ics");
});
byId("finance-current-load").addEventListener("click", () => loadCurrentFinance(reportPractice));
byId("finance-current-download").addEventListener("click", event => {
  const button = event.currentTarget;
  if (!reportPractice?.snapshot?.finance_current_available || reportPractice.busy || button.hidden) return;
  const query = new URLSearchParams({period: "finance-current", day: button.dataset.startOn});
  downloadPracticeAttachment(reportPractice, button, `practice-calendar.ics?${query}`, "astro-ai-finance-next-30-days.ics");
});
byId("finance-current-worksheet").addEventListener("click", openFinanceWorksheet);
byId("finance-followup-calendar").addEventListener("click", event => {
  if (!reportPractice?.snapshot?.finance_measurements?.review?.checkin || reportPractice.busy) return;
  downloadPracticeAttachment(reportPractice, event.currentTarget,
    "practice-calendar.ics?period=finance-followup", "astro-ai-finance-followup.ics");
});
byId("finance-followup-reminder-toggle").addEventListener("click", () =>
  toggleCheckinReminder("finance-followup-reminder", "finance_followup_reminder", "finance-followup/reminder"));
byId("pair-checkin-reminder-toggle").addEventListener("click", () =>
  toggleCheckinReminder("pair-checkin-reminder", "pair_checkin_reminder", "reminders", {kind: "pair"}));
function downloadPracticeResults(event) {
  if (!reportPractice?.snapshot || reportPractice.busy) return;
  downloadPracticeAttachment(reportPractice, event.currentTarget, "practice-results.txt", "astro-ai-practice-results.txt");
}
byId("report-practice-results-download").addEventListener("click", downloadPracticeResults);
byId("finance-results-download").addEventListener("click", downloadPracticeResults);
byId("report-practice-repeat-week").addEventListener("change", event => {
  if (reportPractice) reportPractice.repeatWeek = event.target.value;
});
byId("report-practice-repeat-day").addEventListener("input", event => {
  if (reportPractice) reportPractice.repeatDay = event.target.value;
});
byId("report-practice-repeat-form").addEventListener("submit", event => {
  event.preventDefault();
  updatePracticeRepeat("schedule", {week: Number(byId("report-practice-repeat-week").value),
    day: byId("report-practice-repeat-day").value});
});
byId("report-practice-repeat-result").addEventListener("input", event => {
  if (reportPractice) reportPractice.repeatResult = event.currentTarget.value;
});
byId("report-practice-repeat-result-form").addEventListener("submit", event => {
  event.preventDefault();
  updatePracticeRepeat("finish", {result: byId("report-practice-repeat-result").value});
});
byId("report-practice-repeat-cancel").addEventListener("click", () => updatePracticeRepeat("cancel"));
byId("report-practice-repeat-reminder-toggle").addEventListener("click", () => {
  const reminder = reportPractice?.snapshot?.repeat_reminder;
  if (reminder?.available) updatePracticeRepeat("reminder", {day: reminder.review_on, enabled: !reminder.enabled});
});
byId("report-practice-repeat-download").addEventListener("click", event => {
  const state = reportPractice;
  if (!state?.snapshot?.repeat_review || state.busy) return;
  const {week, day} = state.snapshot.repeat_review;
  const query = new URLSearchParams({period: "repeat", week, day, plan_key: state.snapshot.plan_key});
  downloadPracticeAttachment(state, event.currentTarget, `practice-calendar.ics?${query}`, "astro-ai-practice-repeat.ics");
});
async function updatePracticeRepeat(action, fields = {}) {
  const state = reportPractice;
  if (!state?.snapshot || state.busy) return;
  const plan = state.snapshot;
  setPracticeBusy(state, true);
  try {
    const response = await request(`/reports/${state.report.id}/practice/repeat`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({action, plan_key: plan.plan_key, revision: plan.repeat_review?.revision ?? null, ...fields}),
    });
    const current = await response.json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.snapshot = current;
    if (action === "finish" || action === "cancel" ||
        (action === "schedule" && plan.repeat_review && plan.repeat_review.week !== fields.week)) {
      state.repeatResult = "";
    }
    state.repeatMessage = {
      schedule: "Дата сохранена в «Ближайших сверках».",
      finish: "Результат повтора сохранён.",
      cancel: "Дата повтора убрана.",
      reminder: fields.enabled ? "Напоминание включено." : "Напоминание отключено.",
    }[action];
    drawReportPractice(state);
  } catch (error) {
    if (reportPractice !== state || !practiceDialog.open) return;
    if (action === "reminder" && error.status === 409) await loadReportPractice(state);
    if (reportPractice !== state || !practiceDialog.open) return;
    state.repeatMessage = error.message;
    drawPracticeRepeat(state);
    if (error.status === 409) practiceStatus(error.message, true);
  } finally {
    if (reportPractice === state) setPracticeBusy(state, false);
  }
}
byId("report-practice-reminder-toggle").addEventListener("click", async event => {
  const state = reportPractice;
  if (!state?.snapshot || state.busy) return;
  const button = event.currentTarget;
  const timezone = state.snapshot.reminder_timezone ? null : Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  setPracticeBusy(state, true);
  try {
    const result = await request(`/reports/${state.report.id}/practice/reminders`, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({timezone, plan_key: state.snapshot.plan_key}),
    });
    const snapshot = await result.json();
    if (reportPractice !== state || !practiceDialog.open) return;
    state.snapshot = snapshot;
    drawReportPractice(state);
    practiceStatus(timezone ? "Напоминания включены." : "Напоминания выключены.");
  } catch (error) {
    if (reportPractice === state && practiceDialog.open) practiceStatus(error.message, error.status === 409);
  } finally {
    if (reportPractice === state && practiceDialog.open) {
      setPracticeBusy(state, false);
      if (!byId("report-practice-reminders").hidden) button.focus();
    }
  }
});
byId("report-practice-schedule").addEventListener("submit", event => {
  event.preventDefault();
  saveReportPractice(reportPractice, {day: byId("report-practice-start").value});
});
byId("report-practice-journal").addEventListener("click", () => {
  const profileId = reportPractice?.report.profile_id;
  monthDestination = profileId ? {profileId, openJournal: true} : null;
  practiceDialog.close();
  location.hash = "sky";
});
byId("sky-date-form").addEventListener("submit", event => {
  event.preventDefault();
  const day = byId("sky-date").value;
  const clock = byId("sky-clock").value;
  const offset = day === skyDate && clock === skyClock ? skyUtcOffset : null;
  loadSky(day, clock, offset);
});
byId("sky-refresh").addEventListener("click", () => loadSky(""));
byId("sky-tomorrow").addEventListener("click", () => {
  setSkyComparisonDate();
  const tomorrow = new Date();
  tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
  loadSky(tomorrow.toISOString().slice(0, 10), "", null, {compare: true});
});
byId("sky-previous-day").addEventListener("click", () => moveSkyDay(-1));
byId("sky-next-day").addEventListener("click", () => moveSkyDay(1));
skyPositionsExport.addEventListener("click", downloadSkyPositions);
async function copySkyLink(id) {
  const input = byId(id);
  const link = input.value;
  if (!link) return;
  const hint = byId(`${id}-status`);
  try {
    await navigator.clipboard.writeText(link);
    if (input.value === link) hint.textContent = "Ссылка скопирована.";
  } catch {
    if (input.value !== link) return;
    byId(`${id}-field`).hidden = false;
    input.focus();
    input.select();
    hint.textContent = "Скопируй выделенную ссылку.";
  }
}
byId("sky-copy-link").addEventListener("click", () => copySkyLink("sky-link"));
byId("sky-comparison-copy-link").addEventListener("click", () => copySkyLink("sky-comparison-link"));
byId("sky-city").addEventListener("input", () => {
  skyPlaceId = null;
  skyUtcOffset = null;
  byId("sky-city-options").hidden = true;
});
skyYearInput.value = new Date().getUTCFullYear();
skyYearCity.addEventListener("input", () => {
  skyYearPlaceId = null;
  skyYearCityOptions.hidden = true;
});
byId("sky-year").addEventListener("toggle", event => {
  if (event.currentTarget.open && !shownSkyYear) loadSkyYear();
});
byId("sky-year-form").addEventListener("submit", event => {
  event.preventDefault();
  loadSkyYear();
});
byId("sky-year-export").addEventListener("click", async event => {
  const button = event.currentTarget;
  const year = shownSkyYear;
  if (!year) return;
  const url = skyYearUrl(year);
  url.searchParams.set("format", "ics");
  button.disabled = true;
  try {
    await downloadPublicCalendar(url, `astro-ai-sky-${year}.ics`, "Не удалось скачать события.");
  } catch (error) {
    if (shownSkyYear !== year) return;
    const hint = byId("sky-year-status");
    hint.textContent = error.message;
    hint.hidden = false;
  } finally {
    button.disabled = false;
  }
});
byId("moon-calendar").addEventListener("toggle", () => {
  if (byId("moon-calendar").open && !moonSnapshot) loadMoonMonth(localMoonDay().slice(0, 7));
});
byId("moon-prev").addEventListener("click", () => shiftMoonMonth(-1));
byId("moon-next").addEventListener("click", () => shiftMoonMonth(1));
byId("moon-current").addEventListener("click", () => loadMoonMonth(localMoonDay().slice(0, 7)));
byId("moon-day-sky").addEventListener("click", () => {
  byId("sky-date-form").scrollIntoView({block: "start"});
  if (moonSelected) loadSky(moonSelected.day);
});
byId("moon-export").addEventListener("click", async () => {
  if (!moonSnapshot) return;
  const month = moonSnapshot.month;
  const url = moonMonthUrl(month);
  url.searchParams.set("format", "ics");
  try {
    await downloadPublicCalendar(url, `astro-ai-moon-${month}.ics`, "Не удалось скачать фазы Луны.");
  } catch (error) {
    const hint = byId("moon-status");
    hint.textContent = error.message;
    hint.hidden = false;
  }
});
if (signed) {
  byId("connection").textContent = "Telegram";
  byId("order-history").hidden = false;
  byId("saved-trials").hidden = false;
  refreshAccount();
}
byId("report-library-retry").addEventListener("click", () => {
  status("");
  refreshAccount();
});
byId("report-library-older").addEventListener("click", loadOlderReports);
byId("order-history").addEventListener("toggle", event => {
  if (event.currentTarget.open && !ordersLoaded) loadOrderHistory();
});
byId("order-history-refresh").addEventListener("click", () => loadOrderHistory());
byId("order-history-list-all").addEventListener("click", () => {
  selectedOrderId = null;
  focusLinkedOrder = false;
  orderHistory = [];
  const url = new URL(location.href);
  url.searchParams.delete("order");
  history.replaceState(history.state, "", url);
  byId("order-history-heading").focus();
  loadOrderHistory();
  refreshReadingQueue();
});
byId("order-history-older").addEventListener("click", () => loadOrderHistory(true));
if (launchOptions.get("view") === "sky") {
  byId("sky-date").value = launchOptions.get("on") ?? "";
  skyDate = byId("sky-date").value;
  if (skyDate) {
    linkedSkyDatePending = true;
    byId("sky-clock").value = launchOptions.get("at") ?? "";
    skyClock = byId("sky-clock").value;
    const city = launchOptions.get("city")?.trim() ?? "";
    if (city && city.length <= 255) {
      byId("sky-city").value = city;
      const place = Number(launchOptions.get("place_id"));
      if (Number.isInteger(place) && place > 0 && place <= 2147483647) skyPlaceId = place;
      const offset = launchOptions.get("utc_offset_seconds");
      if (skyClock && offset !== null && /^-?\d{1,5}$/.test(offset) && Math.abs(Number(offset)) < 86400) {
        skyUtcOffset = Number(offset);
      }
    }
  }
}
showScreen();

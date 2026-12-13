"use strict";

const telegram = window.Telegram?.WebApp;
const signed = telegram?.initData || "";
const base = window.location.pathname.replace(/\/$/, "");
const launchOptions = new URLSearchParams(location.search);
const linkedMoonCalendar = launchOptions.get("view") === "moon";
const linkedMonthPlan = launchOptions.get("view") === "month-plan";
const linkedMonthProfile = launchOptions.get("profile");
const linkedMonthPeriod = launchOptions.get("month");
let linkedMonthPending = linkedMonthPlan;
let linkedDayPending = launchOptions.get("view") === "day-practice";
let dayPracticeTarget = null;
let personalCalendarPending = launchOptions.get("view") === "personal-calendar";
const linkedObservationMinute = launchOptions.get("observe") || "";
let birthTimeCheckPending = launchOptions.get("view") === "birth-time";
const transitLaunch = {
  profileId: launchOptions.get("transit_profile") || "",
  from: launchOptions.get("transit_from") || "",
  range: launchOptions.get("transit_period") || "",
  key: launchOptions.get("transit_event") || "",
};
let linkedTransitPending = launchOptions.get("view") === "sky" && /^[1-9]\d{0,9}$/.test(transitLaunch.profileId)
  && Number(transitLaunch.profileId) <= 2147483647 && /^\d{4}-\d{2}-\d{2}$/.test(transitLaunch.from)
  && ["current", "four_weeks", "twelve_weeks"].includes(transitLaunch.range) && /^[a-f0-9]{12}$/.test(transitLaunch.key);
const reportParam = launchOptions.get("report") || "";
const linkedReportId = /^[1-9]\d{0,9}$/.test(reportParam) && Number(reportParam) <= 2147483647
  ? Number(reportParam) : null;
const miniChartParam = launchOptions.get("mini_chart") || "";
const linkedMiniChart = /^[1-9]\d{0,9}$/.test(miniChartParam) && Number(miniChartParam) <= 2147483647
  ? Number(miniChartParam) : null;
const linkedSolarJournal = launchOptions.get("section") === "solar-journal";
const linkedReportMonths = launchOptions.get("section") === "report-months";
const linkedBirthday = linkedReportMonths && launchOptions.get("birthday") === "1";
const linkedYearStep = linkedReportMonths && launchOptions.get("year_step") === "1";
const linkedReportReading = launchOptions.get("section") === "reading";
const aspectParam = launchOptions.get("aspect") || "";
const linkedAspect = linkedReportReading && /^[a-f0-9]{16}$/.test(aspectParam) ? aspectParam : null;
const houseParam = launchOptions.get("house") || "";
const linkedHouse = linkedReportReading && /^[a-f0-9]{24}$/.test(houseParam) ? houseParam : null;
const linkedWeek = /^[1-4]$/.test(launchOptions.get("week") || "") ? launchOptions.get("week") : null;
const practicePanel = [
  "child-observations", "child-support-outcome", "vip-start", "vip-goal", "finance-dates", "finance-followup",
  "finance-current", "finance-measurement-1", "finance-measurement-3", "finance-measurement-4",
  "relationship-practice", "relationship-request-review", "pair-checkin",
]
  .find(panel => panel === launchOptions.get("section"));
const financeDayParam = launchOptions.get("finance_day") || "";
const linkedFinanceDay = /^\d{4}-\d{2}-\d{2}$/.test(financeDayParam) ? financeDayParam : null;
const financeFromParam = launchOptions.get("finance_from") || "";
const linkedFinanceTarget = linkedFinanceDay && /^\d{4}-\d{2}-\d{2}$/.test(financeFromParam)
  ? {startOn: financeFromParam, day: linkedFinanceDay} : null;
const periodParam = launchOptions.get("period") || "";
const linkedPeriod = /^(?:[1-9]|1[0-2])$/.test(periodParam) ? Number(periodParam) : null;
let linkedReportPending = linkedReportId !== null;
let linkedMiniChartPending = linkedMiniChart !== null;
let ordersLinkPending = launchOptions.get("view") === "orders";
let trialsLinkPending = launchOptions.get("view") === "trials";
const linkedTrialId = trialsLinkPending ? launchId("trial") : null;
const byId = id => document.getElementById(id);
const birthForm = byId("birth-form");
const birthFields = ["birth_date", "birth_time", "birth_city"];
const checkoutDialog = byId("checkout-dialog");
const checkoutBirthTimeDialog = byId("checkout-birth-time-dialog");
const checkoutBirthTimeProfiles = byId("checkout-birth-time-profiles");
const savedTrialDialog = byId("saved-trial-dialog");
const miniWeekDialog = byId("mini-week-dialog");
const miniChartDialog = byId("mini-chart-dialog");
const reportReaderDialog = byId("report-reading-dialog");
const practiceDialog = byId("report-practice-dialog");
const solarJournalDialog = byId("solar-journal-dialog");
const reportMonthsDialog = byId("report-months-dialog");
const checkoutForm = byId("checkout-form");
const coverTheme = byId("checkout-cover-theme");
const financeFocus = byId("checkout-finance-focus");
const childFocus = byId("checkout-child-focus");
const coverPreview = byId("checkout-cover-preview");
const partnerProfile = byId("checkout-partner");
const checkoutProfile = byId("checkout-profile");
const checkoutPay = byId("checkout-pay");
const reportTrialButton = byId("report-trial");
const termsAgreement = byId("checkout-terms-accepted");
const termsLink = byId("checkout-terms-link");
const tabs = new Set(["catalog", "sky", "profile", "library"]);
const notice = byId("notice");
const journalDrafts = new Map();
let journal = null;
let journalDailyNotes = null;
let weekRequest = null;
let transitFocus = null;
let skyDate = "";
let skyClock = "";
let skyUtcOffset = null;
let skyPlaceId = null;
let linkedSkyDatePending = false;
const linkedSkyComparison = launchOptions.get("compare");
let moonSnapshot = null;
let moonSelected = null;
let moonLaunchPending = linkedMoonCalendar;
let moonLoading = false;
let numberPlanKey = "";
let numberPlanMonths = [];
let numberPlanRequest = null;
let dayJournal = null;
const dayDrafts = new Map();
let profiles = [];
let miniReportRequest = null;
let miniChartRequest = null;
let miniWeek = null;
let accountRequest = null;
let reportLibrary = null;
let olderReportsBusy = false;
let reportPagesWanted = 0;
const trialReviews = new Map();
let trialReviewVersion = 0;
let orderHistory = [];
let orderHistoryCursor = null;
let selectedOrderId = launchOptions.get("view") === "orders" ? launchId("order") : null;
let focusLinkedOrder = selectedOrderId !== null;
let ordersLoaded = false;
let ordersBusy = false;
const reportPractices = new Map();
const reportBookmarkWrites = new Map();
const reportPositionWrites = new Map();
let readingQueueRequest = null;
const reportHouseNoteWrites = new Map();
const reportSolarReviews = new Map();
const reportMonthReviews = new Map();
let practiceQueueReport = null;
const aspectReviews = new Map();
let aspectReviewVersion = 0;
let reportPractice = null;
let reportReading = null;
let solarJournal = null;
let reportMonths = null;
const reportMonthDrafts = new Map();
const reportPeriodReviewDrafts = new Map();
let monthDestination = null;
let transitReading = null;
let addingProfile = false;
let checkoutProduct = null;
let checkoutFinanceTrial = null;
let checkoutSavedTrial = null;
const continueFinanceTrial = "continue_trial";
let catalogProducts = [];
let catalogueRequest = null;
let reportPicker = null;
let reportPickerDestination = null;
let solarPlaceId = null;
let birthPlaceId = null;
let birthTimeUnknown = false;
let birthOffset = null;
let checkoutTerms = {required: false, url: null};
let checkoutTermsWarning = false;
let reportTrialRequest = null;
let savedTrial = null;
let savedTrialsRequest = null;
let savedTrialsCursor = null;

telegram?.ready();
telegram?.expand();
telegram?.setHeaderColor("#101424");
telegram?.setBackgroundColor("#101424");

function status(text) {
  notice.textContent = text;
  notice.hidden = !text;
}

async function request(path, options = {}) {
  const headers = {...options.headers};
  const languageSelect = document.querySelector("[data-astro-language] select");
  if (languageSelect) headers["X-Astro-Language"] = languageSelect.value;
  if (signed) headers["X-Telegram-Init-Data"] = signed;
  const response = await fetch(base + path, {...options, headers});
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.message || (typeof data.detail === "string" ? data.detail : "");
    const error = new Error(detail || "Проверь введённые данные и попробуй ещё раз.");
    error.status = response.status;
    if (Array.isArray(data.places)) error.places = data.places;
    if (Array.isArray(data.birth_time_options)) error.timeOptions = data.birth_time_options;
    if (Array.isArray(data.birth_suggestions)) error.birthSuggestions = data.birth_suggestions;
    if (data.birth_values) error.birthValues = data.birth_values;
    if (Number.isInteger(data.saved_trial_id)) error.savedTrialId = data.saved_trial_id;
    if ("terms_url" in data) error.terms = {required: true, url: data.terms_url};
    if ("house_note" in data) error.houseNote = data.house_note;
    if ("aspect_note" in data) error.aspectNote = data.aspect_note;
    if ("finance_note" in data) error.financeNote = data.finance_note;
    if ("aspect_reminder" in data) error.aspectReminder = data.aspect_reminder;
    if (birthFields.includes(data.birth_field)) error.birthField = data.birth_field;
    throw error;
  }
  return response;
}

function saveBrowserFile(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function showScreen() {
  const requested = location.hash.slice(1);
  const initial = launchOptions.get("view");
  const selected = tabs.has(requested) ? requested : ["sky", "moon", "month-plan", "personal-calendar", "day-practice", "birth-time"].includes(initial) ? "sky"
    : ["library", "orders", "trials"].includes(initial) ? "library" : initial === "profile" ? "profile" : "catalog";
  for (const tab of tabs) {
    byId(tab).hidden = tab !== selected;
    const link = document.querySelector(`nav [href="#${tab}"]`);
    if (tab === selected) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  status("");
  if (selected !== "library" && savedTrialDialog.open) savedTrialDialog.close();
  if (selected !== "profile") {
    miniReportRequest?.abort();
    if (miniWeekDialog.open) miniWeekDialog.close();
    if (miniChartDialog.open) miniChartDialog.close();
  } else if (linkedMiniChartPending) {
    linkedMiniChartPending = false;
    if (signed) openMiniChart(linkedMiniChart);
    else status("Открой ссылку из личного чата с ботом в Telegram.");
  }
  if (reportReaderDialog.open && selected !== reportReading?.screen) {
    if (reportMonthsDialog.open) reportMonthsDialog.close();
    reportReaderDialog.close();
  }
  window.scrollTo(0, 0);
  if (selected !== "library" || !signed) {
    loadCatalogue().then(() => {
      if (!reportPickerDestination || byId("catalog").hidden || !reportPicker) return;
      reportPicker.open(reportPickerDestination, {focus: true});
      reportPickerDestination = null;
    });
  }
  if (selected !== "sky" && transitReading) {
    const {report, chapter, returning} = transitReading;
    transitReading = null;
    if (selected === "library" && returning) openReportReading(report.id, report.title, chapter);
  }
  byId("week-return-report").hidden = !transitReading || Boolean(transitReading.sky);
  if (selected === "library") {
    if (signed) {
      refreshAccount();
      if (selectedOrderId === null) refreshReadingQueue();
      if (ordersLinkPending) {
        ordersLinkPending = false;
        byId("order-history").open = true;
      }
      if (trialsLinkPending) {
        trialsLinkPending = false;
        byId("saved-trials").open = true;
        if (linkedTrialId) openSavedTrial(linkedTrialId, null, true);
      }
    } else if (linkedReportPending || ordersLinkPending || trialsLinkPending) {
      status("Открой ссылку из личного чата с ботом в Telegram.");
    }
  } else {
    readingQueueRequest?.abort();
  }
  if (selected === "sky") {
    if (signed) refreshAccount();
    else if (linkedMonthPending || linkedTransitPending || personalCalendarPending || linkedDayPending || birthTimeCheckPending) {
      status("Открой ссылку из личного чата с ботом в Telegram.");
    }
    if (monthDestination) {
      const destination = monthDestination;
      monthDestination = null;
      showMonthDestination(destination);
    }
    if (transitReading?.sky && !transitReading.skyOpened) {
      const query = new URLSearchParams(transitReading.sky.query);
      transitReading.skyOpened = true;
      byId("sky-city").value = "";
      skyPlaceId = null;
      openReportSkyComparison(query.get("on"), query.get("at"), transitReading.sky.source);
    } else if (linkedSkyDatePending && skyClock && !byId("sky-city").value &&
               ["report", "transit", "solar", "birth"].includes(linkedSkyComparison)) {
      openReportSkyComparison(skyDate, skyClock, linkedSkyComparison);
    } else if (linkedSkyDatePending && launchOptions.has("compare_on")) {
      setSkyComparisonDate(launchOptions.get("compare_on"), launchOptions.get("compare_at") || "");
      const aspectBodies = {natal: launchOptions.get("compare_natal"), transit: launchOptions.get("compare_transit")};
      loadSky(skyDate, skyClock, skyUtcOffset, {compare: Boolean(skyComparisonDate.value), aspectBodies});
    } else {
      loadSky(skyDate, skyClock, skyUtcOffset);
    }
    if (linkedSkyDatePending) {
      linkedSkyDatePending = false;
      byId("sky-date-form").scrollIntoView({block: "start"});
    }
  } else {
    weekRequest?.abort();
    weekRequest = null;
    transitFocus = null;
  }
}

function showMonthDestination({profileId, openJournal, openPlan, openWeek, period = null, transit = null, day = null}) {
  const selector = byId("month-profile");
  if (![...selector.options].some(option => option.value === String(profileId))) {
    status("Эта анкета недоступна. Проверь, что ты открыл ссылку с нужного аккаунта.");
    return;
  }
  const plan = byId("number-plan");
  const calendar = byId("personal-week");
  if (openPlan) plan.open = false;
  if (openWeek) {
    byId("week-start").value = transit?.from || "";
    byId("week-range").value = transit?.range || "four_weeks";
    transitFocus = transit;
  }
  if (day) dayPracticeTarget = {profileId: String(profileId), day};
  selector.value = String(profileId);
  updatePersonalMonth();
  if (openPlan) {
    plan.open = true;
    loadNumberPlan(period);
    plan.querySelector("summary").focus({preventScroll: true});
    plan.scrollIntoView({block: "start"});
  } else if (openWeek) {
    calendar.open = true;
    calendar.querySelector("summary").focus({preventScroll: true});
    calendar.scrollIntoView({block: "start"});
  } else if (day) {
    const practice = byId("day-practice");
    practice.open = true;
    practice.querySelector("summary").focus({preventScroll: true});
    practice.scrollIntoView({block: "start"});
  } else if (openJournal) openMonthJournal();
  else byId("personal-month").scrollIntoView({block: "start"});
}

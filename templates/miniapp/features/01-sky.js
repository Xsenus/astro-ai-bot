
function renderDaylight(daylight, formatDate) {
  byId("sky-daylight").hidden = !daylight;
  if (!daylight) return;
  const date = formatDate.format(new Date(`${daylight.day}T12:00:00Z`));
  byId("sky-daylight-city").textContent = `${daylight.city} · ${date}`;
  const showTimes = (times = [], empty = "—") => times.map(at => {
    const [hour, minute, second] = at.slice(11, 19).split(":").map(Number);
    const rounded = Math.min(1439, 60 * hour + minute + Math.round(second / 60));
    return [Math.floor(rounded / 60), rounded % 60].map(value => String(value).padStart(2, "0")).join(":");
  }).join(", ") || empty;
  byId("sky-sunrise").textContent = showTimes(daylight.sunrises);
  byId("sky-sunset").textContent = showTimes(daylight.sunsets);
  byId("sky-moonrise").textContent = showTimes(daylight.moonrises, "Нет в этот день");
  byId("sky-moonset").textContent = showTimes(daylight.moonsets, "Нет в этот день");
  const hours = Math.floor(daylight.minutes / 60);
  const minutes = daylight.minutes % 60;
  byId("sky-daylight-duration").textContent = hours ? `${hours} ч ${minutes} мин` : `${minutes} мин`;
  const polar = byId("sky-daylight-polar");
  polar.hidden = Boolean(daylight.sunrises.length || daylight.sunsets.length);
  polar.textContent = daylight.minutes ? "Солнце над горизонтом весь день." : "Солнце не поднимается над горизонтом в этот день.";
  const twilight = byId("sky-twilight");
  twilight.hidden = !daylight.twilight?.length;
  for (const {altitude, dawns, dusks} of daylight.twilight ?? []) {
    const row = twilight.querySelector(`[data-altitude="${altitude}"]`);
    if (!row) continue;
    row.cells[1].textContent = showTimes(dawns);
    row.cells[2].textContent = showTimes(dusks);
  }
  const planets = daylight.planets ?? [];
  byId("sky-planet-hours").hidden = !planets.length;
  byId("sky-planet-hours-rows").replaceChildren(...planets.map(planet => {
    const row = document.createElement("tr");
    const name = document.createElement("th");
    name.scope = "row";
    name.textContent = planet.name;
    row.append(name);
    if (planet.above_all_day === null) {
      row.insertCell().textContent = showTimes(planet.rises);
      row.insertCell().textContent = showTimes(planet.sets);
    } else {
      const status = row.insertCell();
      status.colSpan = 2;
      status.textContent = planet.above_all_day ? "Над горизонтом весь день" : "Под горизонтом весь день";
    }
    return row;
  }));
}

const skyDegrees = new Intl.NumberFormat("ru", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const skyPercent = new Intl.NumberFormat("ru", {style: "percent", maximumFractionDigits: 1});
const skyAltitude = new Intl.NumberFormat("ru", {maximumFractionDigits: 2, signDisplay: "exceptZero"});
const skyDirections = ["С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"];

function renderSkyHorizon(positions = [], city = "") {
  const panel = byId("sky-horizon");
  panel.hidden = !positions.length;
  byId("sky-horizon-place").textContent = city;
  const rows = [...positions].sort((a, b) => b.altitude - a.altitude).map(position => {
    const row = document.createElement("tr");
    const name = document.createElement("th");
    const direction = document.createElement("td");
    const altitude = document.createElement("td");
    name.scope = "row";
    name.textContent = position.name;
    const bearing = skyDirections[Math.round(position.azimuth / 45) % 8];
    direction.textContent = `${bearing} · ${skyDegrees.format(position.azimuth)}°`;
    altitude.textContent = `${skyAltitude.format(position.altitude)}°`;
    row.classList.toggle("above-horizon", position.altitude > 0);
    row.append(name, direction, altitude);
    return row;
  });
  byId("sky-horizon-positions").replaceChildren(...rows);
}

function skyRetrogradeLabel(compact = false) {
  const label = document.createElement("small");
  label.className = "sky-retrograde";
  if (compact) {
    label.title = "Ретроградное движение";
    label.setAttribute("aria-label", label.title);
  }
  label.textContent = compact ? "Ретро" : "Ретроградное движение";
  return label;
}
const skyComparison = byId("sky-comparison");
const skyComparisonDate = byId("sky-comparison-date");
const skyComparisonClock = byId("sky-comparison-clock");
const skyLongitudeDifference = new Intl.NumberFormat("ru", {
  minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
});
const skySignedNumber = new Intl.NumberFormat("ru", {maximumFractionDigits: 1, signDisplay: "exceptZero"});
const skyDistance = new Intl.NumberFormat("ru");
const skyPositionsExport = byId("sky-positions-export");
let datedSky = null;
let displayedSky = null;
let skyComparisonRequest = null;
let skyAspectBodies = null;

function downloadSkyPositions() {
  if (!displayedSky) return;
  const {calculated_at: moment, positions, source} = displayedSky;
  const header = "Момент расчёта (UTC);Объект;Тропический знак;Долгота (°);Ретроградное движение;Источник";
  const lines = positions.map(({name, sign, longitude, retrograde}) => {
    const degrees = longitude.toFixed(6).replace(".", ",");
    const motion = retrograde == null ? "" : retrograde ? "Да" : "Нет";
    return [moment, name, sign, degrees, motion, source].join(";");
  });
  const csv = new Blob(["\uFEFF", [header, ...lines, ""].join("\r\n")], {type: "text/csv;charset=utf-8"});
  const stamp = new Date(moment).toISOString().slice(0, 19).replaceAll(":", "");
  saveBrowserFile(csv, `astro-sky-${stamp}Z.csv`);
}

function setSkyComparisonLink(link = "") {
  byId("sky-comparison-link").value = link;
  byId("sky-comparison-link-field").hidden = true;
  byId("sky-comparison-link-status").textContent = "";
  byId("sky-comparison-sharing").hidden = !link;
}

function setSkyComparisonDate(day = "", clock = "") {
  skyComparisonDate.value = day;
  if (!skyComparisonDate.validity.valid) skyComparisonDate.value = "";
  skyComparisonClock.disabled = !skyComparisonDate.value;
  skyComparisonClock.value = skyComparisonClock.disabled ? "" : clock;
  if (!skyComparisonClock.validity.valid) skyComparisonClock.value = "";
}

async function loadSkyComparison() {
  const selected = datedSky;
  const secondDate = skyComparisonDate.value;
  const secondClock = skyComparisonClock.value.slice(0, 5);
  const table = byId("sky-comparison-table");
  const explanation = byId("sky-comparison-difference-help");
  const aspect = byId("sky-comparison-aspect");
  const hint = byId("sky-comparison-status");
  skyComparisonRequest?.abort();
  setSkyComparisonLink();
  if (!skyComparison.open || !selected) return;
  const pending = new AbortController();
  skyComparisonRequest = pending;
  table.hidden = true;
  explanation.hidden = true;
  aspect.hidden = true;
  hint.hidden = false;
  hint.textContent = secondDate ? "Считаем положения на вторую дату…" : "Рассчитываем положения на текущий момент…";
  try {
    const params = new URLSearchParams();
    if (secondDate) params.set("on", secondDate);
    if (secondDate && secondClock) params.set("at", secondClock);
    const query = secondDate ? `?${params}` : "";
    const response = await fetch(`${base}/sky${query}`, {cache: "no-store", signal: pending.signal});
    if (!response.ok) throw new Error();
    const second = await response.json();
    if (pending.signal.aborted || !skyComparison.open || datedSky !== selected) return;
    const stamp = new Intl.DateTimeFormat("ru", {
      day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC",
    });
    byId("sky-comparison-moments").textContent = `${stamp.format(new Date(selected.calculated_at))} и ` +
      `${stamp.format(new Date(second.calculated_at))} по UTC`;
    byId("sky-comparison-second").textContent = secondDate ? "Вторая дата" : "Сейчас";
    byId("sky-comparison-first-light").textContent = skyPercent.format(selected.illuminated_percent / 100);
    byId("sky-comparison-second-light").textContent = skyPercent.format(second.illuminated_percent / 100);
    const lightDifference = second.illuminated_percent - selected.illuminated_percent;
    byId("sky-comparison-light-difference").textContent = `${skySignedNumber.format(lightDifference)} п. п.`;
    const firstDistance = selected.moon_distance_km;
    const secondDistance = second.moon_distance_km;
    const hasDistances = Number.isInteger(firstDistance) && Number.isInteger(secondDistance);
    byId("sky-comparison-distance").hidden = !hasDistances;
    if (hasDistances) {
      byId("sky-comparison-first-distance").textContent = skyDistance.format(firstDistance);
      byId("sky-comparison-second-distance").textContent = skyDistance.format(secondDistance);
      byId("sky-comparison-distance-difference").textContent = skySignedNumber.format(secondDistance - firstDistance);
    }
    const secondPositions = new Map(second.positions.map(position => [position.name, position]));
    const natal = secondDate && selected.positions.find(position => position.name === skyAspectBodies?.natal);
    const transit = secondDate && secondPositions.get(skyAspectBodies?.transit);
    if (natal && transit) {
      const angle = Math.abs(((transit.longitude - natal.longitude + 540) % 360) - 180);
      byId("sky-comparison-aspect-angle").textContent = `Угол между точками · ${skyDegrees.format(angle)}°`;
      byId("sky-comparison-aspect-points").textContent =
        `При рождении · ${natal.name} ${skyDegrees.format(natal.longitude)}°. ` +
        `Второй момент · ${transit.name} ${skyDegrees.format(transit.longitude)}°.`;
      aspect.hidden = false;
    }
    const rows = selected.positions.map(position => {
      const row = document.createElement("tr");
      const name = document.createElement("th");
      name.scope = "row";
      name.textContent = position.name;
      row.append(name);
      const secondPosition = secondPositions.get(position.name);
      for (const point of [position, secondPosition]) {
        const cell = row.insertCell();
        if (point) {
          const longitude = document.createElement("span");
          longitude.textContent = `${skyDegrees.format(point.longitude)}°`;
          cell.append(point.sign, longitude);
          if (point.retrograde) cell.append(skyRetrogradeLabel(true));
        } else {
          cell.textContent = "—";
        }
      }
      const difference = row.insertCell();
      if (secondPosition) {
        // Приводим разницу к диапазону от −180° до 180°, включая переход через 0°.
        const longitudeDifference = ((secondPosition.longitude - position.longitude + 540) % 360) - 180;
        difference.textContent = `${skyLongitudeDifference.format(longitudeDifference)}°`;
      } else {
        difference.textContent = "—";
      }
      return row;
    });
    byId("sky-comparison-positions").replaceChildren(...rows);
    hint.hidden = true;
    table.hidden = false;
    explanation.hidden = false;
    if (secondDate && secondDate === skyComparisonDate.value && secondClock === skyComparisonClock.value.slice(0, 5)
        && byId("sky-report-comparison").hidden) {
      const link = new URL(byId("sky-link").value);
      link.searchParams.set("compare_on", secondDate);
      if (secondClock) link.searchParams.set("compare_at", secondClock);
      if (natal && transit) {
        link.searchParams.set("compare_natal", natal.name);
        link.searchParams.set("compare_transit", transit.name);
      }
      link.searchParams.sort();
      setSkyComparisonLink(link.href);
    }
    if (natal && transit) aspect.scrollIntoView({block: "center"});
  } catch {
    if (!pending.signal.aborted) hint.textContent = "Сравнение недоступно. Нажми «Сравнить», чтобы попробовать ещё раз.";
  } finally {
    if (skyComparisonRequest === pending) skyComparisonRequest = null;
  }
}

skyComparison.addEventListener("toggle", loadSkyComparison);
skyComparisonDate.addEventListener("input", () => {
  skyComparisonClock.disabled = !skyComparisonDate.value;
  if (skyComparisonClock.disabled) skyComparisonClock.value = "";
  setSkyComparisonLink();
});
skyComparisonClock.addEventListener("input", () => setSkyComparisonLink());
byId("sky-comparison-form").addEventListener("submit", event => {
  event.preventDefault();
  loadSkyComparison();
});

const skyStations = byId("sky-stations");
const stationDate = new Intl.DateTimeFormat("ru", {
  day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit",
});
let stationsMoment = null;
let stationsRequest = null;
let stationsExportMoment = null;

function skyStationsUrl(after) {
  const url = new URL(`${base}/sky/stations`, window.location.origin);
  url.searchParams.set("after", after);
  return url;
}

function skyMotionEvent(label, at) {
  const item = document.createElement("li");
  const title = document.createElement("strong");
  title.textContent = label;
  const moment = document.createElement("time");
  moment.dateTime = at;
  moment.textContent = stationDate.format(new Date(Date.parse(at) + 30000));
  item.append(title, moment);
  return item;
}

async function loadSkyStations() {
  stationsRequest?.abort();
  const after = stationsMoment;
  if (!skyStations.open || !after) return;
  const pending = new AbortController();
  stationsRequest = pending;
  const status = byId("sky-stations-status");
  const content = byId("sky-stations-content");
  content.hidden = true;
  status.hidden = false;
  status.textContent = "Рассчитываем движение планет…";
  stationsExportMoment = null;
  try {
    const response = await fetch(skyStationsUrl(after), {cache: "no-store", signal: pending.signal});
    if (!response.ok) throw new Error();
    const calendar = await response.json();
    if (pending.signal.aborted) return;
    const {start, end, events, source, sign_changes: signChanges} = calendar;
    byId("sky-stations-range").textContent =
      `С ${stationDate.format(new Date(start))} по ${stationDate.format(new Date(end))} по времени устройства.`;
    byId("sky-sign-changes").replaceChildren(...signChanges.map(event => {
      const direction = event.retrograde ? " · ретроградное движение" : "";
      return skyMotionEvent(`${event.body} · ${event.from_sign} → ${event.to_sign}${direction}`, event.at);
    }));
    byId("sky-sign-changes-empty").hidden = Boolean(signChanges.length);
    byId("sky-stations-events").replaceChildren(...events.map(event => {
      const direction = event.retrograde ? "начало ретроградного движения" : "возврат к прямому движению";
      return skyMotionEvent(`${event.planet} · ${direction}`, event.at);
    }));
    byId("sky-stations-empty").hidden = Boolean(events.length);
    byId("sky-stations-source").textContent = `Расчёт ${source}. Время приблизительное.`;
    stationsExportMoment = events.length ? after : null;
    byId("sky-stations-export").hidden = !stationsExportMoment;
    content.hidden = false;
    status.hidden = true;
  } catch {
    if (!pending.signal.aborted) status.textContent = "Не удалось загрузить календарь. Закрой и открой этот блок ещё раз.";
  } finally {
    if (stationsRequest === pending) stationsRequest = null;
  }
}

skyStations.addEventListener("toggle", loadSkyStations);
byId("sky-stations-export").addEventListener("click", async event => {
  const button = event.currentTarget;
  const after = stationsExportMoment;
  if (!after) return;
  const url = skyStationsUrl(after);
  url.searchParams.set("format", "ics");
  button.disabled = true;
  try {
    await downloadPublicCalendar(url, "astro-ai-planet-stations.ics", "Не удалось скачать развороты.");
  } catch (error) {
    if (stationsExportMoment !== after) return;
    const status = byId("sky-stations-status");
    status.textContent = error.message;
    status.hidden = false;
  } finally {
    button.disabled = false;
  }
});

function moveSkyDay(step) {
  if (!skyDate || byId("sky-refresh").disabled) return;
  const picker = byId("sky-date");
  const adjacent = new Date(`${skyDate}T00:00:00Z`);
  adjacent.setUTCDate(adjacent.getUTCDate() + step);
  const day = adjacent.toISOString().slice(0, 10);
  if (day < picker.min || day > picker.max) return;
  picker.value = day;
  loadSky(day, skyClock);
}

function openReportSkyComparison(day, clock, source) {
  const caption = {transit: "момент среза транзитов", report: "момент расчёта отчёта",
    solar: "минута солнечного возвращения", birth: "минута рождения из отчёта"}[source];
  byId("sky-report-comparison-caption").textContent =
    `В первой колонке — ${caption}. В таблице сравниваются общие положения небесных тел.`;
  setSkyComparisonDate();
  loadSky(day, clock, null, {compare: true, reportTransit: true});
}

async function loadSky(day, clock = "", utcOffset = null, {compare = false, reportTransit = false, aspectBodies = null} = {}) {
  const refresh = byId("sky-refresh");
  if (refresh.disabled) return;
  const showDate = byId("sky-show-date");
  const tomorrow = byId("sky-tomorrow");
  const picker = byId("sky-date");
  const clockPicker = byId("sky-clock");
  const city = byId("sky-city");
  const choices = byId("sky-city-options");
  const hint = byId("sky-status");
  byId("sky-sharing").hidden = true;
  byId("sky-link-field").hidden = true;
  byId("sky-link").value = "";
  byId("sky-link-status").textContent = "";
  setSkyComparisonLink();
  skyAspectBodies = aspectBodies;
  datedSky = null;
  displayedSky = null;
  skyPositionsExport.disabled = true;
  skyComparisonRequest?.abort();
  skyComparison.open = false;
  skyComparison.hidden = true;
  byId("sky-report-comparison").hidden = true;
  stationsMoment = stationsExportMoment = null;
  stationsRequest?.abort();
  byId("sky-stations-content").hidden = true;
  if (skyStations.open) {
    const status = byId("sky-stations-status");
    status.textContent = "Обновляем период…";
    status.hidden = false;
  }
  refresh.disabled = showDate.disabled = picker.disabled = clockPicker.disabled = city.disabled = true;
  tomorrow.disabled = true;
  choices.hidden = true;
  choices.replaceChildren();
  hint.hidden = false;
  hint.textContent = "Обновляем расчёт…";
  try {
    const params = new URLSearchParams();
    if (day) params.set("on", day);
    if (day && clock) params.set("at", clock);
    if (city.value.trim()) {
      params.set("city", city.value.trim());
      if (skyPlaceId !== null) params.set("place_id", String(skyPlaceId));
      if (day && clock && utcOffset !== null) params.set("utc_offset_seconds", String(utcOffset));
    }
    const query = params.toString();
    const response = await fetch(`${base}/sky${query ? `?${query}` : ""}`, {cache: "no-store"});
    const sky = await response.json();
    if (!response.ok) {
      byId("sky-daylight").hidden = true;
      byId("sky-details").hidden = true;
      hint.textContent = sky.message || (typeof sky.detail === "string" ? sky.detail : "Не удалось обновить расчёт. Попробуй ещё раз.");
      for (const place of sky.places || []) {
        addBirthChoice(choices, place.label, () => {
          skyPlaceId = place.id;
          loadSky(day, clock, null, {compare});
        });
      }
      for (const offset of sky.utc_offsets || []) {
        addBirthChoice(choices, offset.label, () => loadSky(day, clock, offset.seconds, {compare}));
      }
      choices.hidden = !choices.childElementCount;
      choices.querySelector("button")?.focus();
      return;
    }
    const time = new Intl.DateTimeFormat("ru", {
      day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", timeZoneName: "short",
    });
    byId("sky-icon").textContent = sky.icon;
    byId("sky-phase").textContent = sky.phase;
    byId("sky-light").textContent = `Освещено ${skyPercent.format(sky.illuminated_percent / 100)} диска`;
    const distance = byId("sky-moon-distance");
    distance.hidden = !Number.isInteger(sky.moon_distance_km);
    if (!distance.hidden) distance.textContent = `До Луны около ${skyDistance.format(sky.moon_distance_km)} км от центра Земли`;
    const moment = new Date(sky.calculated_at);
    const utcDate = new Intl.DateTimeFormat("ru", {day: "numeric", month: "long", year: "numeric", timeZone: "UTC"});
    renderDaylight(sky.daylight, utcDate);
    renderSkyHorizon(sky.horizon, sky.daylight?.city);
    const utcClock = moment.toISOString().slice(11, moment.getUTCSeconds() ? 19 : 16);
    const utcMoment = `${utcDate.format(moment)}, ${utcClock} UTC`;
    const localDate = day && utcDate.format(new Date(`${day}T12:00:00Z`));
    byId("sky-time").textContent = !day ? `На текущий момент · ${time.format(moment)}` :
      sky.local_calculated_at ? `На ${localDate}, ${clock} по времени города · ${utcMoment}` : `На ${utcMoment}`;
    byId("sky-day-navigation").hidden = !day;
    byId("sky-previous-day").disabled = day === picker.min;
    byId("sky-next-day").disabled = day === picker.max;
    const moonChange = sky.moon_sign_change;
    byId("sky-moon-change").hidden = !moonChange;
    if (moonChange) {
      byId("sky-moon-next-sign").textContent = moonChange.sign;
      const nextSignTime = byId("sky-moon-next-time");
      nextSignTime.dateTime = moonChange.at;
      nextSignTime.textContent = time.format(new Date(moonChange.at));
    }
    const events = sky.events.map(event => {
      const item = document.createElement("li");
      const name = document.createElement("strong");
      const date = document.createElement("time");
      name.textContent = event.name;
      date.dateTime = event.at;
      date.textContent = time.format(new Date(event.at));
      item.append(name, date);
      return item;
    });
    byId("sky-events").replaceChildren(...events);
    const positions = sky.positions.map(position => {
      const item = document.createElement("div");
      const body = document.createElement("dt");
      const coordinates = document.createElement("dd");
      body.textContent = position.name;
      coordinates.textContent = position.sign + " · " + skyDegrees.format(position.longitude) + "°";
      if (position.retrograde) coordinates.append(skyRetrogradeLabel());
      item.append(body, coordinates);
      return item;
    });
    byId("sky-positions").replaceChildren(...positions);
    byId("sky-source").textContent = "Расчёт " + sky.source + " из центра Земли.";
    displayedSky = sky;
    skyPositionsExport.disabled = false;
    datedSky = day ? sky : null;
    skyPlaceId = sky.place_id ?? null;
    if (datedSky) {
      const link = new URL(base, location.origin);
      params.set("view", "sky");
      if (skyPlaceId !== null) params.set("place_id", String(skyPlaceId));
      params.sort();
      link.search = params.toString();
      byId("sky-link").value = link.href;
      byId("sky-sharing").hidden = false;
    }
    skyComparison.hidden = !datedSky;
    byId("sky-details").hidden = false;
    if (datedSky && compare && !byId("sky").hidden) {
      byId("sky-report-comparison").hidden = !reportTransit;
      skyComparison.open = true;
      skyComparison.querySelector("summary").focus();
    }
    stationsMoment = sky.calculated_at;
    if (skyStations.open) loadSkyStations();
    if (moonLaunchPending && !byId("sky").hidden) {
      moonLaunchPending = false;
      byId("moon-calendar").open = true;
      byId("moon-calendar").scrollIntoView({block: "start"});
    }
    picker.value = skyDate = day;
    clockPicker.value = skyClock = clock;
    skyUtcOffset = utcOffset;
    hint.hidden = true;
  } catch {
    byId("sky-daylight").hidden = true;
    byId("sky-details").hidden = true;
    hint.textContent = "Не удалось обновить расчёт. Попробуй ещё раз.";
  } finally {
    refresh.disabled = showDate.disabled = picker.disabled = clockPicker.disabled = city.disabled = false;
    tomorrow.disabled = false;
  }
}

function localMoonDay() {
  const now = new Date();
  const twoDigits = value => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${twoDigits(now.getMonth() + 1)}-${twoDigits(now.getDate())}`;
}

function moonMonthUrl(month) {
  const url = new URL(`${base}/sky/moon`, window.location.origin);
  url.searchParams.set("month", month);
  url.searchParams.set("timezone", Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  return url;
}

const skyYearInput = byId("sky-year-input");
const skyYearCity = byId("sky-year-city");
const skyYearCityOptions = byId("sky-year-cities");
const skyYearDateOptions = {day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"};
const skyYearDate = new Intl.DateTimeFormat("ru", skyYearDateOptions);
const eclipsePercent = new Intl.NumberFormat("ru", {style: "percent", maximumFractionDigits: 1});
let shownSkyYear = null;
let skyYearPlaceId = null;

function skyYearUrl(year) {
  const url = new URL(`${base}/sky/year`, window.location.origin);
  url.searchParams.set("year", year);
  return url;
}

function skyYearEvent(event, dateFormat) {
  const item = document.createElement("li");
  const name = document.createElement("strong");
  name.textContent = event.name;
  const time = document.createElement("time");
  time.dateTime = event.at;
  time.textContent = dateFormat.format(new Date(new Date(event.at).getTime() + 30000));
  item.append(name, time);
  if (event.detail) {
    const detail = document.createElement("span");
    detail.className = "muted";
    detail.textContent = event.detail;
    item.append(detail);
  }
  return item;
}

function showLocalEclipses(local) {
  const section = byId("sky-year-local");
  section.hidden = !local;
  if (!local) return;
  const dates = new Intl.DateTimeFormat("ru", {...skyYearDateOptions, timeZone: local.timezone});
  byId("sky-year-local-title").textContent = `Солнечные затмения · ${local.city}`;
  byId("sky-year-local-summary").textContent = local.events.length
    ? "Время местного максимума. Расчёт для центра города без учёта облачности и рельефа."
    : "В этом году расчёт не показывает видимых солнечных затмений для этого города.";
  byId("sky-year-local-events").replaceChildren(...local.events.map(event => {
    const item = skyYearEvent(event, dates);
    const detail = document.createElement("span");
    detail.className = "muted";
    detail.textContent = event.sun_above_horizon
      ? `В максимуме Луна закрывает ${eclipsePercent.format(event.obscuration_percent / 100)} диска Солнца.`
      : "В момент максимума Солнце под горизонтом. Видна только часть затмения.";
    item.append(detail);
    return item;
  }));
}

async function loadSkyYear({focusLocal = false} = {}) {
  const button = byId("sky-year-show");
  const status = byId("sky-year-status");
  const content = byId("sky-year-content");
  if (button.disabled || !skyYearInput.reportValidity()) return;
  button.disabled = skyYearInput.disabled = skyYearCity.disabled = true;
  shownSkyYear = null;
  content.hidden = true;
  skyYearCityOptions.replaceChildren();
  skyYearCityOptions.hidden = true;
  status.textContent = "Рассчитываем события…";
  status.hidden = false;
  try {
    const url = skyYearUrl(skyYearInput.value);
    const city = skyYearCity.value.trim();
    if (city) {
      url.searchParams.set("city", city);
      if (skyYearPlaceId !== null) url.searchParams.set("place_id", String(skyYearPlaceId));
    }
    const response = await fetch(url, {cache: "no-store"});
    const calendar = await response.json();
    if (!response.ok) {
      status.textContent = calendar.message || (typeof calendar.detail === "string" ? calendar.detail
        : "Не удалось рассчитать события. Попробуй ещё раз.");
      for (const place of calendar.places || []) {
        addBirthChoice(skyYearCityOptions, place.label, () => {
          skyYearPlaceId = place.id;
          loadSkyYear({focusLocal: true});
        });
      }
      skyYearCityOptions.hidden = !skyYearCityOptions.childElementCount;
      skyYearCityOptions.querySelector("button")?.focus();
      return;
    }
    showLocalEclipses(calendar.local_solar);
    byId("sky-year-export").textContent = calendar.local_solar ? "Скачать общие события (.ics)" : "Скачать события (.ics)";
    byId("sky-year-title").textContent = `События ${calendar.year} года`;
    byId("sky-year-source").textContent = `Расчёт ${calendar.source}.`;
    byId("sky-year-events").replaceChildren(...calendar.events.map(event => skyYearEvent(event, skyYearDate)));
    shownSkyYear = calendar.year;
    content.hidden = false;
    status.hidden = true;
    if (focusLocal && calendar.local_solar) byId("sky-year-local-title").focus();
  } catch {
    status.textContent = "Не удалось рассчитать события. Попробуй ещё раз.";
  } finally {
    button.disabled = skyYearInput.disabled = skyYearCity.disabled = false;
  }
}

function selectMoonDay(day) {
  moonSelected = day;
  const events = moonSnapshot.events.filter(event => event.at.startsWith(day.day));
  const changes = (moonSnapshot.sign_changes || []).filter(event => event.at.startsWith(day.day));
  byId("moon-day-title").textContent = weekDate(day.day, reviewDateFormat);
  const percent = new Intl.NumberFormat("ru", {maximumFractionDigits: 1});
  byId("moon-day-light").textContent = day.phase
    ? `В полдень · ${day.phase.toLowerCase()} · освещено ${percent.format(day.illuminated_percent)}\u00a0%`
    : "Этой местной даты не было из-за перевода часов.";
  byId("moon-day-sign").textContent = day.sign ? `Знак в полдень · ${day.sign}` : "";
  byId("moon-day-sign").hidden = !day.sign;
  byId("moon-day-event").textContent = events.map(event => `${event.name} · ${event.at.slice(11, 19)}`).join(" · ");
  byId("moon-day-event").hidden = !events.length;
  byId("moon-day-sign-change").textContent = changes.map(event => `Переход в знак ${event.sign} · ${event.at.slice(11, 19)}`).join(" · ");
  byId("moon-day-sign-change").hidden = !changes.length;
  byId("moon-day-sky").disabled = !day.phase;
  for (const button of byId("moon-days").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.day === day.day));
  }
}

function renderMoonMonth(snapshot) {
  const today = localMoonDay();
  const first = new Date(`${snapshot.month}-01T12:00:00Z`);
  byId("moon-month-title").textContent = new Intl.DateTimeFormat("ru", {month: "long", year: "numeric", timeZone: "UTC"}).format(first);
  const events = new Map(snapshot.events.map(event => [event.at.slice(0, 10), event]));
  const changes = snapshot.sign_changes || [];
  const changeDays = new Set(changes.map(event => event.at.slice(0, 10)));
  const signCalendar = byId("moon-sign-calendar");
  signCalendar.open = false;
  signCalendar.hidden = !changes.length;
  byId("moon-sign-list").replaceChildren(...changes.map(event => {
    const item = document.createElement("li");
    const label = document.createElement("strong");
    label.textContent = event.sign;
    const time = document.createElement("time");
    time.dateTime = event.at;
    time.textContent = `${weekDate(event.at.slice(0, 10), reviewDateFormat)} · ${event.at.slice(11, 19)}`;
    item.append(label, time);
    return item;
  }));
  const blanks = Array.from({length: (first.getUTCDay() + 6) % 7}, () => document.createElement("span"));
  const dayButtons = snapshot.days.map(day => {
    const event = events.get(day.day);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "moon-day";
    button.dataset.day = day.day;
    const description = [weekDate(day.day, reviewDateFormat), event?.name || day.phase || "Дата пропущена", day.sign];
    if (changeDays.has(day.day)) {
      button.dataset.signChange = "";
      description.push("Смена знака");
    }
    button.setAttribute("aria-label", description.filter(Boolean).join(" · "));
    if (day.day === today) button.setAttribute("aria-current", "date");
    if (event) button.dataset.major = "";
    const number = document.createElement("span");
    number.textContent = String(Number(day.day.slice(8)));
    const icon = document.createElement("span");
    icon.textContent = event?.icon || day.icon || "—";
    icon.setAttribute("aria-hidden", "true");
    button.append(number, icon);
    button.addEventListener("click", () => selectMoonDay(day));
    return button;
  });
  byId("moon-days").replaceChildren(...blanks, ...dayButtons);
  selectMoonDay(snapshot.days.find(day => day.day === today) || snapshot.days[0]);
  byId("moon-current").hidden = snapshot.month === today.slice(0, 7);
  byId("moon-content").hidden = false;
}

async function loadMoonMonth(month) {
  if (moonLoading) return;
  moonLoading = true;
  const prev = byId("moon-prev");
  const next = byId("moon-next");
  const current = byId("moon-current");
  const hint = byId("moon-status");
  prev.disabled = next.disabled = current.disabled = true;
  byId("moon-content").setAttribute("aria-busy", "true");
  hint.textContent = "Считаем календарь Луны…";
  hint.hidden = false;
  try {
    const response = await fetch(moonMonthUrl(month), {cache: "no-store"});
    if (!response.ok) throw new Error("Календарь недоступен.");
    const snapshot = await response.json();
    moonSnapshot = snapshot;
    renderMoonMonth(snapshot);
    hint.hidden = true;
  } catch {
    hint.textContent = moonSnapshot ? "Не удалось открыть месяц. Попробуй ещё раз."
      : "Не удалось загрузить календарь. Закрой и открой его снова, чтобы повторить.";
  } finally {
    moonLoading = false;
    prev.disabled = !moonSnapshot || moonSnapshot.month === "1900-01";
    next.disabled = !moonSnapshot || moonSnapshot.month === "2100-12";
    current.disabled = false;
    byId("moon-content").removeAttribute("aria-busy");
  }
}

function shiftMoonMonth(offset) {
  if (!moonSnapshot) return;
  const day = new Date(`${moonSnapshot.month}-01T12:00:00Z`);
  day.setUTCMonth(day.getUTCMonth() + offset);
  loadMoonMonth(day.toISOString().slice(0, 7));
}

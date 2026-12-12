"use strict";

const form = document.getElementById("shop-birth-form");
const coverTheme = document.getElementById("shop-cover-theme");
const coverPreview = document.getElementById("shop-cover-preview");
const trialResult = document.getElementById("shop-report-trial-result");
const sampleSelection = document.querySelector("[data-sample-selection]");

function showCoverPreview() {
  const key = coverTheme.value;
  coverPreview.hidden = !key;
  if (key) {
    coverPreview.src = `/report-assets/covers/${key}.webp`;
    coverPreview.alt = coverTheme.selectedOptions[0].textContent;
  }
}

coverTheme.addEventListener("change", showCoverPreview);
showCoverPreview();

function clearBirthChoice(name, groupId) {
  for (const field of form.querySelectorAll(`[name="${name}"]`)) {
    field.disabled = true;
  }
  const group = document.getElementById(groupId);
  if (group) group.hidden = true;
}

form.addEventListener("input", event => {
  const name = event.target.name;
  if ((name === "finance_focus" || name === "child_focus") && sampleSelection) sampleSelection.hidden = true;
  if (trialResult && /^(?:partner_|birth_|solar_|geonames_id$|finance_focus$|child_focus$)/.test(name)) {
    trialResult.hidden = true;
  }
  if (["birth_date", "birth_time", "birth_city", "geonames_id", "birth_utc_offset_seconds",
    "solar_year", "solar_city", "solar_geonames_id"].includes(name)) {
    const result = document.getElementById("shop-solar-preview-result");
    if (result) result.hidden = true;
  }
  const prefix = name.startsWith("partner_") ? "partner_" : "";
  const field = name.slice(prefix.length);
  const scope = prefix ? "shop-partner" : "shop";
  if (["birth_date", "birth_time", "birth_city", "geonames_id"].includes(field)) {
    clearBirthChoice(prefix + "birth_utc_offset_seconds", scope + "-time-choices");
  }
  if (field === "birth_city") {
    clearBirthChoice(prefix + "geonames_id", scope + "-place-choices");
  }
  if (name === "solar_city") {
    clearBirthChoice("solar_geonames_id", "shop-solar-place-choices");
  }
});

for (const button of document.querySelectorAll("[data-sample-cta]")) {
  button.addEventListener("click", event => {
    const name = button.name.slice("sample_".length);
    const focus = form.elements.namedItem(name);
    const option = [...focus.options].find(item => item.value === button.value);
    if (!option) return;
    event.preventDefault();
    if (focus.value !== option.value) {
      focus.value = option.value;
      focus.dispatchEvent(new Event("input", {bubbles: true}));
    }
    sampleSelection.hidden = false;
    const caption = name === "child_focus" ? "Ситуация" : "Задача";
    sampleSelection.textContent = `${caption} из примера · ${option.textContent}`;
    document.getElementById("shop-birth-form-title").focus();
  });
}

"use strict";

const linkedSection = {
  "#finance-dates": "finance-dates-details",
  "#finance-worksheet": "finance-worksheet",
  "#child-support-review": "child-support-review",
  "#relationship-practice": "relationship-practice",
  "#vip-goal": "vip-goal",
}[location.hash];
if (linkedSection) {
  const details = document.getElementById(linkedSection);
  if (details) details.open = true;
}

for (const group of document.querySelectorAll("[data-entry-comparison]")) {
  const controls = group.querySelector("[data-compare-controls]");
  if (!controls) continue;
  const [first, second] = controls.querySelectorAll("select");
  const comparison = group.querySelector("[data-compare-cards]");
  const cards = new Map([...comparison.children].map(card => [card.dataset.compareNumber, card]));
  const drawComparison = () => {
    for (const option of first.options) option.disabled = option.value === second.value;
    for (const option of second.options) option.disabled = option.value === first.value;
    for (const [period, card] of cards) card.hidden = period !== first.value && period !== second.value;
    comparison.append(cards.get(first.value), cards.get(second.value));
  };
  controls.addEventListener("change", drawComparison);
  drawComparison();
  controls.hidden = false;
}

for (const link of document.querySelectorAll("[data-month-review-shortcut]")) {
  link.addEventListener("click", event => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const review = document.getElementById("report-month-review");
    if (!review) return;
    const params = new URL(link.href).searchParams;
    const controls = review.querySelector("[data-compare-controls]");
    if (controls) {
      controls.elements.compare_first.value = params.get("compare_first");
      controls.elements.compare_second.value = params.get("compare_second");
      controls.dispatchEvent(new Event("change"));
    }
    event.preventDefault();
    review.open = true;
    review.querySelector("summary").focus({preventScroll: true});
    review.scrollIntoView({block: "start"});
  });
}

for (const link of document.querySelectorAll("[data-open-practice-result]")) {
  link.addEventListener("click", () => {
    const editor = document.getElementById(link.hash.slice(1));
    if (editor) editor.open = true;
  });
}

for (const insertNote of document.querySelectorAll("[data-practice-template]")) {
  const {week, solarNotePeriod, practiceTemplate: template, practiceMarker: marker} = insertNote.dataset;
  const editor = document.getElementById(solarNotePeriod ? `solar-period-${solarNotePeriod}` : `result-${week}`);
  const input = editor?.querySelector("textarea");
  const feedback = editor?.querySelector("[data-practice-template-status]");
  if (!input || !feedback) continue;
  insertNote.hidden = false;
  const fallback = insertNote.parentElement.querySelector("[data-practice-template-fallback]");
  if (fallback) fallback.hidden = true;
  insertNote.addEventListener("click", () => {
    editor.open = true;
    const prefix = input.value ? `${input.value}\n\n` : "";
    const text = prefix + template;
    let caret;
    const lines = input.value.split(/\r?\n/).map(line => line.trim());
    const present = marker ? lines.includes(marker) : template.split("\n\n").every(label => lines.some(line => line.startsWith(label)));
    if (present) {
      feedback.textContent = "Шаблон уже есть в заметке.";
    } else if (text.length > input.maxLength) {
      feedback.textContent = "Освободи место в заметке и попробуй снова.";
    } else {
      input.value = text;
      caret = prefix.length + template.indexOf("\n") + 1;
      feedback.textContent = "Шаблон добавлен. Допиши ответы и сохрани запись.";
    }
    feedback.hidden = false;
    input.focus();
    if (caret !== undefined) input.setSelectionRange(caret, caret);
  });
}

"use strict";

function enablePairCardCopy(card) {
  const field = card.querySelector("textarea");
  const button = card.querySelector("[data-copy-pair-card]");
  const status = card.querySelector('[role="status"]');
  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = "Карточка скопирована. Вставь её в чат с партнёром.";
    } catch {
      field.focus();
      field.select();
      status.textContent = "Скопируй выделенный текст через меню.";
    }
  });
}

document.querySelectorAll("[data-pair-card]").forEach(enablePairCardCopy);

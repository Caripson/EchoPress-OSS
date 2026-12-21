"use strict";

// Keep the cover, player and episode buttons in sync if a resized image fails.
for (const cover of document.querySelectorAll("img[data-fallback]")) {
  const updateCover = (src) => {
    cover.src = src;
    if (cover.closest(".cover-hero")) {
      const player = document.querySelector(".player-cover");
      const full = document.querySelector("#fp-cover");
      if (player) player.src = src;
      if (full?.hasAttribute("src")) full.src = src;
      for (const row of document.querySelectorAll(".row-play")) row.dataset.image = src;
    }
  };
  const fallback = () => {
    cover.removeAttribute("srcset");
    if (cover.dataset.original) {
      cover.addEventListener("error", () => updateCover(cover.dataset.fallback), { once: true });
      updateCover(cover.dataset.original);
    } else {
      updateCover(cover.dataset.fallback);
    }
  };
  if (cover.complete && !cover.naturalWidth) fallback();
  else cover.addEventListener("error", fallback, { once: true });
}

const copy = document.querySelector("[data-copy]");
if (copy && navigator.clipboard) {
  const label = copy.querySelector("span");
  const idle = label.textContent;
  const sv = document.documentElement.lang === "sv";
  let reset;
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    const code = document.querySelector("#commands");
    try {
      await navigator.clipboard.writeText(code.textContent);
      label.textContent = sv ? "Kopierat" : "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      label.textContent = sv ? "Kopiera manuellt" : "Copy manually";
    }
    clearTimeout(reset);
    reset = setTimeout(() => { label.textContent = idle; }, 2500);
  });
}

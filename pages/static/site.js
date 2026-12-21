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

// Screenshot links still open the original images without dialog support.
const viewer = document.querySelector(".viewer");
if (viewer?.showModal) {
  const full = new Image();
  viewer.querySelector(".viewer-image").append(full);
  const links = Array.from(document.querySelectorAll("a[data-device], a[data-preview]"));
  let current = 0;
  const show = (index) => {
    current = (index + links.length) % links.length;
    const link = links[current];
    full.src = link.href;
    full.alt = link.querySelector("img")?.alt || link.dataset.preview;
    viewer.querySelector("#view-title").textContent = link.dataset.preview || "Podrin · " + link.dataset.device;
    viewer.querySelector(".original").href = link.href;
  };
  links.forEach((link, index) => {
    link.setAttribute("aria-haspopup", "dialog");
    link.addEventListener("click", (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      show(index);
      viewer.showModal();
    });
  });
  viewer.querySelector("button").addEventListener("click", () => viewer.close());
  viewer.addEventListener("click", (event) => {
    if (event.target === viewer) viewer.close();
  });
  viewer.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight") show(current + 1);
    if (event.key === "ArrowLeft") show(current - 1);
  });
}

const example = document.querySelector("#example");
if (example) {
  example.hidden = false;
  for (const link of document.querySelectorAll("[data-command]")) {
    link.addEventListener("click", () => {
      example.value = link.dataset.command;
      example.dispatchEvent(new Event("change"));
    });
  }
  example.addEventListener("change", () => {
    const option = example.selectedOptions[0];
    document.querySelector("#example-command").textContent = option.value;
    document.querySelector("#preview-location").textContent = option.dataset.location;
  });
}

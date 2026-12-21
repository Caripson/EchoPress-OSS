"use strict";

for (const cover of document.querySelectorAll("img[data-fallback]")) {
  const fallback = () => {
    if (cover.dataset.original) {
      cover.addEventListener("error", () => { cover.src = cover.dataset.fallback; }, { once: true });
      cover.src = cover.dataset.original;
    } else {
      cover.src = cover.dataset.fallback;
    }
  };
  if (cover.complete && !cover.naturalWidth) fallback();
  else cover.addEventListener("error", fallback, { once: true });
}

const filters = document.querySelector(".filters");
if (filters) {
  const input = filters.querySelector("input");
  const genre = filters.querySelector("select");
  const output = filters.querySelector("output");
  const empty = document.querySelector(".empty");
  const cards = [...document.querySelectorAll("[data-show]")];
  const normalize = value => value.toLocaleLowerCase("sv").normalize("NFD").replace(/\p{M}/gu, "");
  const filter = () => {
    const query = normalize(input.value.trim());
    let visible = 0;
    for (const card of cards) {
      const match = (!genre.value || card.dataset.genre === genre.value) &&
        normalize(card.textContent).includes(query);
      card.hidden = !match;
      if (match) visible++;
    }
    output.textContent = visible === 1 ? "1 podd" : visible + " poddar";
    empty.hidden = visible !== 0;
  };
  input.addEventListener("input", filter);
  genre.addEventListener("change", filter);
  window.addEventListener("pageshow", filter);
  empty.querySelector("button").addEventListener("click", () => {
    input.value = "";
    genre.value = "";
    filter();
    input.focus();
  });
  filters.hidden = false;
  filter();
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

const players = document.querySelectorAll("audio");
for (const player of players) {
  player.addEventListener("play", () => {
    for (const other of players) if (other !== player) other.pause();
  });
  player.addEventListener("error", () => {
    player.nextElementSibling.hidden = false;
  });
}

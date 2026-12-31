/* Search with Ctrl K, "Copy page", and the budget slider on the first page. */

const mac = /Mac|iPhone|iPad/.test(navigator.platform);

document.addEventListener("keydown", (event) => {
  if (event.key.toLowerCase() !== "k" || !(mac ? event.metaKey : event.ctrlKey)) return;
  event.preventDefault();
  const search = document.querySelector("#__search");
  if (!search.checked) search.click(); // The theme only notices a click.
  document.querySelector(".md-search__input").focus();
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest(".copy-page");
  if (!button) return;
  const label = button.querySelector("span");
  try {
    const page = await fetch(button.dataset.page);
    if (!page.ok) throw new Error(`Status ${page.status}`);
    await navigator.clipboard.writeText(await page.text());
    label.textContent = "Copied";
    button.classList.add("copied");
  } catch {
    label.textContent = "Could not copy";
  }
  setTimeout(() => {
    label.textContent = "Copy page";
    button.classList.remove("copied");
  }, 1600);
});

/** A run is [budget, tokens, five sizes, five numbers of kept items]: see docs_figures.py. */
function startBudget(figure) {
  const runs = JSON.parse(figure.dataset.runs);
  const total = Number(figure.dataset.total);
  const slider = figure.querySelector("input");
  const parts = [...figure.querySelectorAll(".strip--sent i")];
  const legend = [...figure.querySelectorAll(".budget__parts li")];
  const number = (value) => value.toLocaleString("en-US");

  const show = () => {
    const [budget, after, ...rest] = runs[slider.value];
    slider.style.setProperty("--at", slider.value / (runs.length - 1));
    slider.setAttribute("aria-valuetext", `${number(budget)} tokens`);
    figure.querySelector(".budget__slider b").textContent = number(budget);
    figure.querySelector("output").textContent = number(after);
    figure.querySelector(".budget__less b").textContent = `${Math.round((1 - after / total) * 100)}%`;
    parts.forEach((part, i) => (part.style.width = `${(rest[i] / total) * 100}%`));
    for (const item of legend) {
      const place = parts.findIndex((part) => part.className === item.className);
      item.querySelector("b").textContent = number(rest[place]);
      item.querySelector("em").textContent = rest[place + 5];
    }
  };
  slider.addEventListener("input", show);
  show();
}

// The theme changes pages without loading them anew, and tells us here after each change.
document$.subscribe(() => {
  if (mac) document.querySelector(".site-search kbd").textContent = "⌘ K";
  const figure = document.querySelector(".budget");
  if (figure && !figure.dataset.ready) {
    figure.dataset.ready = "yes";
    startBudget(figure);
  }
});

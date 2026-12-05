(() => {
  const input = document.querySelector("#docs-search-input");
  const results = document.querySelector("[data-search-results]");
  const noResults = document.querySelector("[data-no-results]");
  const searchError = document.querySelector("[data-search-error]");
  if (!input || !results || !noResults || !searchError) return;

  const hint = document.querySelector("[data-search-hint]");
  if (hint) {
    if (/mac|iphone|ipad/i.test(navigator.userAgentData?.platform || navigator.platform || "")) {
      hint.textContent = "\u2318 K";
    }
    const syncHint = () => {
      hint.hidden = input.value !== "" || document.activeElement === input;
    };
    input.addEventListener("input", syncHint);
    input.addEventListener("focus", syncHint);
    input.addEventListener("blur", syncHint);
  }

  const normalize = (text) =>
    text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase();

  function showResults(index) {
    const terms = normalize(input.value).trim().split(/\s+/).filter(Boolean);
    results.replaceChildren();
    noResults.hidden = true;

    if (!terms.length) {
      results.hidden = true;
      return;
    }

    const matches = index.filter((entry) => {
      const text = normalize(`${entry.title} ${entry.text}`);
      return terms.every((term) => text.includes(term));
    });

    for (const match of matches) {
      const result = document.createElement("article");
      const link = document.createElement("a");
      const excerpt = document.createElement("p");
      result.className = "docs-search-result";
      link.href = match.href;
      link.textContent = match.title;
      excerpt.textContent = match.text.slice(0, 180);
      result.append(link, excerpt);
      results.append(result);
    }

    results.hidden = matches.length === 0;
    noResults.hidden = matches.length > 0;
  }

  fetch("search-index.json")
    .then((response) => {
      if (!response.ok) {
        throw new Error(`Documentation search index returned ${response.status}.`);
      }
      return response.json();
    })
    .then((index) => {
      if (!Array.isArray(index)) {
        throw new Error("Documentation search index has an invalid format.");
      }
      input.addEventListener("input", () => showResults(index));
      document.addEventListener("keydown", (event) => {
        if (
          event.key.toLowerCase() !== "k" ||
          !(event.ctrlKey || event.metaKey) ||
          event.altKey ||
          event.shiftKey
        ) {
          return;
        }

        event.preventDefault();
        input.focus();
        input.select();
      });
      showResults(index);
    })
    .catch((error) => {
      console.error("Could not load documentation search.", error);
      searchError.hidden = false;
      input.disabled = true;
    });
})();

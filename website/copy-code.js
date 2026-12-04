(() => {
  const { copyLabel, copiedLabel, copyFailedLabel } = document.body.dataset;

  for (const pre of document.querySelectorAll("[data-copy-code], .docs-content pre")) {
    const button = document.createElement("button");
    button.className = "copy-code-button";
    button.type = "button";
    button.textContent = copyLabel;
    button.setAttribute("aria-live", "polite");

    button.addEventListener("click", async () => {
      try {
        if (!navigator.clipboard?.writeText) {
          throw new Error("Clipboard access is unavailable in this browser context.");
        }
        await navigator.clipboard.writeText(pre.querySelector("code")?.textContent ?? pre.textContent);
        button.textContent = copiedLabel;
      } catch (error) {
        console.error("Could not copy the command.", error);
        button.textContent = copyFailedLabel;
      }

      window.setTimeout(() => {
        button.textContent = copyLabel;
      }, 1800);
    });

    pre.append(button);
  }
})();

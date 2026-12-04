(() => {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (!("IntersectionObserver" in window) || reducedMotion.matches) return;

  const elements = [
    ...document.querySelectorAll(
      ".section-heading, .feature-item, .usage-step, .download-section"
    ),
  ];
  if (!elements.length) return;

  document.documentElement.classList.add("scroll-animations");

  const observer = new IntersectionObserver(
    (entries, currentObserver) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add("is-visible");
        currentObserver.unobserve(entry.target);
      }
    },
    { rootMargin: "0px 0px -48px 0px", threshold: 0.08 }
  );

  elements.forEach((element, index) => {
    element.style.setProperty("--reveal-delay", `${(index % 4) * 70}ms`);
    observer.observe(element);
  });
})();

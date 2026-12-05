(() => {
  const content = document.querySelector("#docs-content");
  const layout = document.querySelector(".docs-layout");
  if (!content || !layout) return;

  const headings = [...content.querySelectorAll("h2[id], h3[id]")].filter(
    (heading) => heading.textContent.trim() && !heading.closest(".docs-topic-links")
  );

  // Permalink beside every heading, revealed on hover or keyboard focus.
  for (const heading of content.querySelectorAll("h2[id], h3[id], h4[id]")) {
    const anchor = document.createElement("a");
    anchor.className = "heading-anchor";
    anchor.href = `#${heading.id}`;
    anchor.textContent = "#";
    anchor.setAttribute("aria-label", heading.textContent.trim());
    heading.append(anchor);
  }

  if (headings.length < 2) return;

  const aside = document.createElement("aside");
  const title = document.createElement("h2");
  const list = document.createElement("ul");
  aside.className = "docs-outline";
  aside.setAttribute("aria-label", document.body.dataset.outlineLabel || "On this page");
  title.textContent = document.body.dataset.outlineLabel || "On this page";

  const links = new Map();
  for (const heading of headings) {
    const label = [...heading.childNodes]
      .filter((node) => !(node instanceof Element && node.classList.contains("heading-anchor")))
      .map((node) => node.textContent)
      .join("")
      .trim();
    const item = document.createElement("li");
    const link = document.createElement("a");
    item.className = `level-${heading.tagName.slice(1)}`;
    link.href = `#${heading.id}`;
    link.textContent = label;
    item.append(link);
    list.append(item);
    links.set(heading, link);
  }

  aside.append(title, list);
  layout.append(aside);
  layout.classList.add("has-outline");

  if (!("IntersectionObserver" in window)) return;

  const visible = new Set();
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) visible.add(entry.target);
        else visible.delete(entry.target);
      }
      const active = headings.find((heading) => visible.has(heading));
      for (const [heading, link] of links) {
        if (heading === active) link.setAttribute("aria-current", "true");
        else link.removeAttribute("aria-current");
      }
    },
    { rootMargin: "-80px 0px -65% 0px" }
  );
  headings.forEach((heading) => observer.observe(heading));
})();

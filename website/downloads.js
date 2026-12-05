(() => {
  const releaseUrl = "https://github.com/oop7/YTSage/releases/latest";
  const releaseApiUrl = "https://api.github.com/repos/oop7/YTSage/releases/latest";
  const buttons = [...document.querySelectorAll("[data-os-download]")];
  const downloads = document.querySelector("[data-platform-downloads]");
  const releaseTag = document.querySelector("[data-release-tag]");
  const releaseGroups = [
    { id: "windows", label: "Windows" },
    { id: "macos", label: "macOS" },
    { id: "linux", label: "Linux" },
  ];

  function detectPlatform() {
    const platform = (
      navigator.userAgentData?.platform ||
      navigator.platform ||
      navigator.userAgent
    ).toLowerCase();

    if (platform.includes("win")) return "windows";
    if (platform.includes("mac")) return "macos";
    if (platform.includes("linux") || platform.includes("x11")) return "linux";
    return null;
  }

  function getAssetPlatform(name) {
    if (/\.(dmg|app\.zip)$/i.test(name)) return "macos";
    if (/\.(exe)$/i.test(name) || /portable\.zip$/i.test(name)) return "windows";
    if (/\.(appimage|deb|rpm|flatpak)$/i.test(name)) return "linux";
    return null;
  }

  function assetPriority(name, platform) {
    if (platform === "windows") {
      if (/-Setup\.exe$/i.test(name) && !/ffmpeg/i.test(name)) return 0;
      if (/-ffmpeg-Setup\.exe$/i.test(name)) return 1;
      if (/-portable\.zip$/i.test(name) && !/ffmpeg/i.test(name)) return 2;
      if (/-ffmpeg-portable\.zip$/i.test(name)) return 3;
    }

    if (platform === "macos") {
      if (/\.dmg$/i.test(name)) return 0;
      if (/\.app\.zip$/i.test(name)) return 1;
    }

    if (platform === "linux") {
      return [".deb", ".appimage", ".rpm", ".flatpak"].indexOf(
        name.slice(name.lastIndexOf(".")).toLowerCase()
      );
    }

    return 99;
  }

  function getAssetFormat(name) {
    if (/-ffmpeg-Setup\.exe$/i.test(name)) return "Installer · FFmpeg · EXE";
    if (/-Setup\.exe$/i.test(name)) return "Installer · EXE";
    if (/-ffmpeg-portable\.zip$/i.test(name)) return "Portable · FFmpeg · ZIP";
    if (/-portable\.zip$/i.test(name)) return "Portable · ZIP";
    if (/\.dmg$/i.test(name)) return "DMG installer · ARM64";
    if (/\.app\.zip$/i.test(name)) return "App archive · ARM64";
    if (/\.appimage$/i.test(name)) return "AppImage";
    if (/\.deb$/i.test(name)) return "DEB package · Kubuntu / Ubuntu / Debian";
    if (/\.rpm$/i.test(name)) return "RPM package";
    if (/\.flatpak$/i.test(name)) return "Flatpak";
    return name;
  }

  function renderDownloadOptions(assets) {
    downloads.replaceChildren();

    for (const group of releaseGroups) {
      const groupAssets = assets
        .filter((asset) => getAssetPlatform(asset.name) === group.id)
        .sort((left, right) =>
          assetPriority(left.name, group.id) - assetPriority(right.name, group.id)
        );
      if (!groupAssets.length) continue;

      const section = document.createElement("section");
      const title = document.createElement("div");
      const icon = document.createElement("span");
      const heading = document.createElement("h3");
      const list = document.createElement("ul");
      section.className = "platform-download";
      section.id = `download-options-${group.id}`;
      section.tabIndex = -1;
      title.className = "platform-download-title";
      icon.className = `os-icon os-${group.id} platform-download-icon`;
      icon.setAttribute("aria-hidden", "true");
      heading.textContent = group.label;
      title.append(icon, heading);

      for (const asset of groupAssets) {
        const item = document.createElement("li");
        const link = document.createElement("a");
        const format = document.createElement("span");
        const filename = document.createElement("span");
        link.className = "download-option";
        link.href = asset.browser_download_url;
        format.className = "download-option-format";
        format.textContent = getAssetFormat(asset.name);
        filename.className = "download-option-filename";
        filename.textContent = asset.name;
        link.append(format, filename);
        item.append(link);
        list.append(item);
      }

      section.append(title, list);
      downloads.append(section);
    }

    if (!downloads.childElementCount) {
      throw new Error("The latest release has no supported platform downloads.");
    }
  }

  function renderReleaseFallback() {
    downloads.replaceChildren();
    const link = document.createElement("a");
    link.href = releaseUrl;
    link.textContent = downloads.dataset.releaseLabel;
    downloads.append(link);
  }

  async function loadDownloads() {
    try {
      const response = await fetch(releaseApiUrl, {
        headers: { Accept: "application/vnd.github+json" },
      });
      if (!response.ok) {
        throw new Error(`GitHub release lookup failed with status ${response.status}.`);
      }

      const release = await response.json();
      if (releaseTag && release.tag_name) {
        releaseTag.textContent = release.tag_name;
        releaseTag.hidden = false;
      }
      const assets = release.assets.filter((asset) => getAssetPlatform(asset.name));
      renderDownloadOptions(assets);

      const platform = detectPlatform();
      const target = document.getElementById(`download-options-${platform}`);
      if (!target) return;

      for (const button of buttons) {
        button.href = `#${target.id}`;
        button.querySelector("[data-download-label]").textContent =
          `${button.dataset.downloadLabel} · ${releaseGroups.find((group) => group.id === platform).label}`;
      }
    } catch (error) {
      console.error("Unable to load YTSage release downloads.", error);
      renderReleaseFallback();
    }
  }

  for (const button of buttons) {
    button.dataset.downloadLabel = button.querySelector("[data-download-label]").textContent;
  }
  downloads.dataset.releaseLabel = downloads.querySelector("a").textContent;
  loadDownloads();
})();

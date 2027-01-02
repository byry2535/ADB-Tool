const THEME_KEY = "adb_tool_site_theme";
const root = document.documentElement;
const themeToggle = document.getElementById("theme-toggle");
const systemLight = window.matchMedia("(prefers-color-scheme: light)");

function savedTheme() {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

function applyTheme(theme) {
  root.dataset.theme = theme;
  const label = `Switch to ${theme === "dark" ? "light" : "dark"} mode`;
  themeToggle.setAttribute("aria-label", label);
  themeToggle.title = label;
  document.querySelectorAll("img[data-dark]").forEach(setThemedImage);
}

function setThemedImage(img) {
  const src = img.dataset[root.dataset.theme];
  if (img.getAttribute("src") !== src) img.src = src;
}

function copyImage(tab, img) {
  img.dataset.dark = tab.dataset.dark;
  img.dataset.light = tab.dataset.light;
  img.alt = tab.dataset.alt;
  setThemedImage(img);
}

applyTheme(savedTheme() || (systemLight.matches ? "light" : "dark"));

themeToggle.addEventListener("click", () => {
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  try { localStorage.setItem(THEME_KEY, next); } catch {}
});

const onSystemChange = (e) => {
  if (!savedTheme()) applyTheme(e.matches ? "light" : "dark");
};
if (systemLight.addEventListener) systemLight.addEventListener("change", onSystemChange);
else systemLight.addListener(onSystemChange);

const tabs = Array.from(document.querySelectorAll(".tab"));
const previewImg = document.getElementById("preview-image");
let current = 0;
let timer;

function preload(tab) {
  new Image().src = tab.dataset[root.dataset.theme];
}

tabs.forEach((tab) => {
  tab.addEventListener("pointerenter", () => preload(tab));
  tab.addEventListener("focus", () => preload(tab));
});

function showPreview(index) {
  if (index === current) return;
  previewImg.style.setProperty("--dir", index > current ? 1 : -1);
  current = index;
  tabs.forEach((t, i) => {
    t.classList.toggle("active", i === index);
    t.setAttribute("aria-selected", String(i === index));
  });

  clearTimeout(timer);
  previewImg.classList.add("out");
  timer = setTimeout(() => {
    copyImage(tabs[index], previewImg);
    const reveal = () => {
      if (index !== current) return;
      previewImg.classList.remove("out");
      previewImg.classList.add("in");
      void previewImg.offsetWidth;
      previewImg.classList.remove("in");
    };
    if (previewImg.decode) previewImg.decode().then(reveal, reveal);
    else reveal();
  }, 180);
}

tabs.forEach((tab, i) => tab.addEventListener("click", () => showPreview(i)));

const zoom = document.getElementById("zoom");
let startX = null;
let swiped = false;
zoom.addEventListener("touchstart", (e) => { startX = e.touches[0].clientX; swiped = false; }, { passive: true });
zoom.addEventListener("touchend", (e) => {
  const moved = e.changedTouches[0].clientX - startX;
  if (Math.abs(moved) < 50) return;
  swiped = true;
  showPreview((current + (moved < 0 ? 1 : -1) + tabs.length) % tabs.length);
});

tabs.forEach((tab, i) => {
  tab.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const next = tabs[(i + step + tabs.length) % tabs.length];
    next.focus();
    next.click();
  });
});

const lightbox = document.getElementById("lightbox");
zoom.addEventListener("click", () => {
  if (swiped || !lightbox.showModal) return;
  const big = lightbox.querySelector("img");
  copyImage(tabs[current], big);
  lightbox.showModal();
});

function plainText(text) {
  return text.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/\*\*|__|`/g, "");
}

function addElement(parent, tag, text, className) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (className) el.className = className;
  parent.appendChild(el);
  return el;
}

function renderNotes(parent, body) {
  let list = null;
  body.replace(/<!--[\s\S]*?-->/g, "").split(/\r?\n/).forEach((line) => {
    if (!line.trim()) return;
    const bullet = line.match(/^\s*[-*+]\s+(.*)/);
    if (bullet) {
      list = list || addElement(parent, "ul");
      addElement(list, "li", plainText(bullet[1]));
      return;
    }
    list = null;
    const heading = line.match(/^\s*#{1,6}\s+(.*)/);
    addElement(parent, heading ? "h4" : "p", plainText(heading ? heading[1] : line));
  });
}

function showNews(releases) {
  const newsList = document.getElementById("news-list");
  newsList.textContent = "";
  releases.forEach((release) => {
    const item = addElement(newsList, "article", "", "release");
    addElement(item, "h3", release.name || release.tag_name);
    const date = new Date(release.published_at).toLocaleDateString("en-US", { dateStyle: "long" });
    addElement(item, "p", `${release.tag_name} · ${date}`, "release-date");
    renderNotes(item, release.body || "No patch notes for this release.");
  });
}

function setDownload(release, downloads) {
  const asset = release?.assets?.find((a) => /\.(zip|exe|msi)$/i.test(a.name));
  if (!asset) return;
  document.querySelectorAll(".download").forEach((link) => {
    link.href = asset.browser_download_url;
    link.removeAttribute("target");
  });
  const info = document.getElementById("release-info");
  const size = (asset.size / 1048576).toFixed(1);
  const date = new Date(release.published_at).toLocaleDateString("en-US", { dateStyle: "long" });
  const parts = [`Version ${release.tag_name.replace(/^v/i, "")}`, `Released ${date}`, `${size} MB`];
  if (downloads) parts.push(`${downloads.toLocaleString("en-US")} ${downloads === 1 ? "download" : "downloads"}`);
  info.textContent = parts.join(" · ");
  info.hidden = false;
}

fetch("https://api.github.com/repos/byry2535/ADB-Tool/releases?per_page=100")
  .then((res) => (res.ok ? res.json() : null))
  .then((data) => {
    const releases = (data || []).filter((r) => !r.draft);
    if (!releases.length) return;
    showNews(releases);
    const downloads = releases
      .flatMap((r) => r.assets)
      .filter((a) => /\.(zip|exe|msi)$/i.test(a.name))
      .reduce((total, a) => total + a.download_count, 0);
    setDownload(releases.find((r) => !r.prerelease), downloads);
  })
  .catch(() => {});

const navLinks = Array.from(document.querySelectorAll(".nav-links a"));

function markCurrentLink() {
  const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
  let active = navLinks[0];
  navLinks.forEach((link) => {
    if (document.querySelector(link.hash).getBoundingClientRect().top <= 120) active = link;
  });
  if (atBottom) active = navLinks[navLinks.length - 1];
  navLinks.forEach((link) => link.classList.toggle("current", link === active));
}

window.addEventListener("scroll", markCurrentLink, { passive: true });
markCurrentLink();

const menu = document.getElementById("menu");
const menuToggle = document.getElementById("menu-toggle");

function setMenu(open) {
  menu.classList.toggle("open", open);
  menuToggle.setAttribute("aria-expanded", String(open));
}

menuToggle.addEventListener("click", () => setMenu(!menu.classList.contains("open")));

document.addEventListener("click", (e) => {
  if (menuToggle.contains(e.target)) return;
  if (!menu.contains(e.target) || e.target.closest("a")) setMenu(false);
});

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !menu.classList.contains("open")) return;
  setMenu(false);
  menuToggle.focus();
});

window.matchMedia("(min-width: 821px)").addEventListener?.("change", () => setMenu(false));

if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("shown");
      observer.unobserve(entry.target);
    });
  });
  document.querySelectorAll(".about, .previews, .news").forEach((el) => {
    el.classList.add("reveal");
    observer.observe(el);
  });
}
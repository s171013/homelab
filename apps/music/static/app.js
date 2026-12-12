"use strict";

const STATS_INTERVAL_MS = 30_000;
const PLAYER_INTERVAL_MS = 3_000;
const STATS_DELAY_AFTER_TRACK_CHANGE_MS = 2_000;

const TIME_RANGES = [
  ["short_term", "4 weken"],
  ["medium_term", "6 maanden"],
  ["long_term", "Altijd"],
];
const LIST_KINDS = [
  ["artists", "Artiesten"],
  ["tracks", "Nummers"],
];

const state = {
  stats: null,
  range: "short_term",
  kind: "artists",
  track: null,
  trackFetchedAt: 0,
  coverUrl: undefined,
  visibleBackdrop: "bg-a",
};

// ---------------------------------------------------------------- helpers

const byId = (id) => document.getElementById(id);

const HTML_ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => HTML_ESCAPES[char]);
}

function formatDuration(ms) {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function formatTime(isoTimestamp) {
  return new Date(isoTimestamp).toLocaleTimeString("nl-BE", { hour: "2-digit", minute: "2-digit" });
}

function imageTag(url, className = "") {
  if (!url) {
    return `<span class="${className} ph" aria-hidden="true">♪</span>`;
  }
  return `<img class="${className}" src="${escapeHtml(url)}" alt="" loading="lazy">`;
}

function trackLabel(track) {
  return `<span class="t"><b>${escapeHtml(track.name)}</b><span>${escapeHtml(track.artists)}</span></span>`;
}

function listOrEmpty(items, render, emptyText) {
  return items.length ? items.map(render).join("") : `<li class="empty">${emptyText}</li>`;
}

// --------------------------------------------------------------- backdrop

// Two stacked layers so a new cover can fade in over the previous one.
function showBackdrop(url) {
  const hidden = state.visibleBackdrop === "bg-a" ? "bg-b" : "bg-a";
  byId(hidden).style.backgroundImage = url ? `url("${url.replace(/"/g, "%22")}")` : "none";
  byId(hidden).classList.toggle("show", Boolean(url));
  byId(state.visibleBackdrop).classList.remove("show");
  state.visibleBackdrop = hidden;
}

// ----------------------------------------------------------------- player

function elapsedMs(track) {
  const sinceFetch = track.is_playing ? Date.now() - state.trackFetchedAt : 0;
  return Math.min(track.progress_ms + sinceFetch, track.duration_ms);
}

function renderNothingPlaying() {
  if (state.coverUrl !== null) {
    state.coverUrl = null;
    showBackdrop(null);
  }
  byId("cover").innerHTML = '<div class="cover ph" aria-hidden="true">♪</div>';
  byId("meta").innerHTML = `
    <span class="state">Er speelt niets</span>
    <h1>Stil</h1>
    <p class="by">Start iets in Spotify, dan verschijnt het hier vanzelf.</p>`;
  document.title = "Je muziek";
}

function renderPlayer() {
  const track = state.track;
  byId("player").classList.toggle("playing", Boolean(track?.is_playing));
  if (!track) {
    renderNothingPlaying();
    return;
  }

  if (state.coverUrl !== track.image) {
    state.coverUrl = track.image;
    showBackdrop(track.image);
    byId("cover").innerHTML = track.image
      ? `<img class="cover" src="${escapeHtml(track.image)}" alt="Hoes van ${escapeHtml(track.album)}">`
      : '<div class="cover ph" aria-hidden="true">♪</div>';
  }
  document.title = `${track.name} – ${track.artists}`;

  const elapsed = elapsedMs(track);
  const status = track.is_playing
    ? '<span class="eq" aria-hidden="true"><span></span><span></span><span></span></span>Nu aan het spelen'
    : "Gepauzeerd";
  const pills = [track.album, track.device && `Op ${track.device}`, track.shuffle && "Shuffle aan"]
    .filter(Boolean)
    .map((text) => `<span>${escapeHtml(text)}</span>`)
    .join("");
  const next = track.next?.[0];
  const upNext = next
    ? `<div class="upnext">${imageTag(next.image)}
         <div><small>Hierna</small><b>${escapeHtml(next.name)} van ${escapeHtml(next.artists)}</b></div>
       </div>`
    : "";

  byId("meta").innerHTML = `
    <span class="state">${status}</span>
    <h1>${escapeHtml(track.name)}</h1>
    <p class="by">${escapeHtml(track.artists)}</p>
    <div class="progress">
      <div class="line"><div style="width:${(elapsed / track.duration_ms) * 100}%"></div></div>
      <div class="times"><span>${formatDuration(elapsed)}</span><span>${formatDuration(track.duration_ms)}</span></div>
    </div>
    ${pills ? `<div class="pills">${pills}</div>` : ""}
    ${upNext}`;
}

// Moves the progress bar every second without re-rendering the player.
function advanceProgress() {
  const track = state.track;
  if (!track?.is_playing) return;
  const elapsed = elapsedMs(track);
  const bar = document.querySelector(".progress .line div");
  const time = document.querySelector(".progress .times span");
  if (bar) bar.style.width = `${(elapsed / track.duration_ms) * 100}%`;
  if (time) time.textContent = formatDuration(elapsed);
}

// --------------------------------------------------------------- top list

function renderToggle(elementId, options, selected, onSelect) {
  const element = byId(elementId);
  element.innerHTML = options
    .map(
      ([key, label]) =>
        `<button type="button" data-key="${key}" aria-pressed="${key === selected}">${label}</button>`,
    )
    .join("");
  element.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => onSelect(button.dataset.key));
  });
}

function renderTopList() {
  if (!state.stats) return;
  renderToggle("seg-kind", LIST_KINDS, state.kind, (kind) => {
    state.kind = kind;
    renderTopList();
  });
  renderToggle("seg-range", TIME_RANGES, state.range, (range) => {
    state.range = range;
    renderTopList();
  });

  const items = state.stats.tops[state.range][state.kind];
  const imageClass = state.kind === "artists" ? "round" : "";
  byId("top").innerHTML = listOrEmpty(
    items,
    (item, index) => `
      <li>
        <span class="n">${index + 1}</span>
        ${imageTag(item.image, imageClass)}
        <span class="t"><b>${escapeHtml(item.name)}</b>${item.artists ? `<span>${escapeHtml(item.artists)}</span>` : ""}</span>
      </li>`,
    "Nog geen gegevens voor deze periode.",
  );
}

// ------------------------------------------------------------------ stats

function renderHours(hours) {
  const max = Math.max(...hours);
  const peak = hours.indexOf(max);
  byId("peak").innerHTML = max ? `Je luistert het meest tussen <b>${peak}u en ${(peak + 1) % 24}u</b>.` : "";
  byId("hours").innerHTML = hours
    .map((count, hour) => {
      const className = count && hour === peak ? "top" : "";
      const height = (count / Math.max(max, 1)) * 100;
      return `<div class="${className}" style="height:${height}%" title="${hour}u: ${count} nummers"></div>`;
    })
    .join("");
  byId("hlabels").innerHTML = hours
    .map((_, hour) => `<span>${hour % 6 === 0 ? `${hour}u` : ""}</span>`)
    .join("");
}

function renderStats() {
  const stats = state.stats;
  byId("hello").textContent = `Hallo ${stats.user.split(" ")[0]}`;
  byId("n-minutes").textContent = stats.totals.minutes;
  byId("n-tracks").textContent = stats.totals.tracks;
  byId("n-artists").textContent = stats.totals.artists;
  byId("n-avg").textContent = formatDuration(stats.totals.avg * 1000);

  renderHours(stats.hours);
  renderTopList();

  byId("recent").innerHTML = listOrEmpty(
    stats.recent.slice(0, 10),
    (track) => `
      <li>
        ${imageTag(track.image)}
        ${trackLabel(track)}
        <time datetime="${escapeHtml(track.played_at)}">${formatTime(track.played_at)}</time>
      </li>`,
    "Nog niets beluisterd.",
  );

  byId("facts").innerHTML = listOrEmpty(
    stats.insights,
    (line) => `<li>${escapeHtml(line)}</li>`,
    "Luister wat muziek, dan verschijnt hier wat opvalt.",
  );

  byId("forgotten").innerHTML = listOrEmpty(
    stats.forgotten.slice(0, 4),
    (track) => `<li>${imageTag(track.image)}${trackLabel(track)}<span></span></li>`,
    "Je luistert al je favorieten nog.",
  );

  byId("discoveries").innerHTML = stats.discoveries.length
    ? stats.discoveries
        .map((artist) => `<span>${escapeHtml(artist.name)}<small>${artist.count}×</small></span>`)
        .join("")
    : '<p class="empty">Geen nieuwe artiesten de laatste tijd.</p>';

  byId("updated").textContent = `Bijgewerkt om ${stats.updated}`;
}

// --------------------------------------------------------------- loading

class LoginRequired extends Error {}

function showError(message) {
  byId("error").hidden = !message;
  byId("error").textContent = message || "";
  byId("live").classList.toggle("off", Boolean(message));
}

function showLogin() {
  byId("app").hidden = true;
  byId("login").hidden = false;
}

function showApp() {
  byId("login").hidden = true;
  byId("app").hidden = false;
}

async function fetchJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  const data = await response.json();
  if (response.status === 401) throw new LoginRequired();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

async function loadStats() {
  try {
    state.stats = await fetchJson("/api/stats");
    showApp();
    renderStats();
    showError("");
  } catch (error) {
    if (error instanceof LoginRequired) {
      showLogin();
      return;
    }
    showApp();
    showError(
      `De gegevens konden niet bijgewerkt worden (${error.message}). Nieuwe poging binnen 30 seconden.`,
    );
  }
}

async function loadPlayer() {
  try {
    const previousId = state.track?.id;
    state.track = (await fetchJson("/api/now")).track;
    state.trackFetchedAt = Date.now();
    renderPlayer();
    if (previousId && state.track?.id !== previousId) {
      setTimeout(loadStats, STATS_DELAY_AFTER_TRACK_CHANGE_MS);
    }
  } catch (error) {
    if (error instanceof LoginRequired) showLogin();
    // Other errors: the next poll retries.
  }
}

loadStats();
loadPlayer();
setInterval(loadStats, STATS_INTERVAL_MS);
setInterval(loadPlayer, PLAYER_INTERVAL_MS);
setInterval(advanceProgress, 1000);

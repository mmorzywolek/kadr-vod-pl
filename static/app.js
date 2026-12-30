/* KADR · Editorial Polish VOD Discovery & Recommender Client */

const STATUS_LABELS = {
  loved: 'Oglądałem · Świetny',
  watched_ok: 'Oglądałem · OK',
  disliked: 'Oglądałem · Słaby',
  hidden: 'Ukryty',
  watchlist: 'Na później',
};

const PRESET_KICKERS = {
  for_you: 'Wybór na wieczór · Dla Ciebie',
  hidden_gems: 'Ukryta perełka z katalogu',
  top_unwatched: 'Najwyżej oceniany nieobejrzany',
  short_tonight: 'Zwarty seans poniżej 105 minut',
  new_arrivals: 'Nowość w polskim katalogu',
};

/* Crisp 1.65px hairline SVG icon library — zero emojis */
const ICONS = {
  heart: '<svg class="icon" viewBox="0 0 24 24"><path d="M19.5 12.6 12 20l-7.5-7.4a5 5 0 0 1 7.5-6.6 5 5 0 0 1 7.5 6.6Z"/></svg>',
  check: '<svg class="icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>',
  thumbDown: '<svg class="icon" viewBox="0 0 24 24"><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>',
  eyeOff: '<svg class="icon" viewBox="0 0 24 24"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" y1="2" x2="22" y2="22"/></svg>',
  bookmark: '<svg class="icon" viewBox="0 0 24 24"><path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/></svg>',
  undo: '<svg class="icon" viewBox="0 0 24 24"><path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/></svg>',
  skip: '<svg class="icon" viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg>',
  info: '<svg class="icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9.5"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
};

const appState = {
  view: 'discover',
  preset: 'for_you',
  selectedProviders: new Set(),
  monetization: 'all',
  genre: '',
  minRating: '',
  maxRuntime: '',
  query: '',
  historyFilter: 'all',
  meta: null,
  triageQueue: [],
  triageIndex: 0,
  triageSessionCount: 0,
  lastUndo: null,
  toastTimer: null,
  syncPollTimer: null,
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtRating(val) {
  const n = Number(val);
  return Number.isFinite(n) && n > 0 ? n.toFixed(1) : '—';
}

function cleanText(str) {
  return String(str ?? '').replace(/\s+/g, ' ').trim();
}

function posterMarkup(movie) {
  if (movie.poster_path) {
    return `<img class="poster-img" src="https://image.tmdb.org/t/p/w500${esc(movie.poster_path)}" alt="${esc(movie.title_pl)}" loading="lazy" />`;
  }
  const genreLabel = (movie.genres && movie.genres[0]) || 'Kino';
  return `
    <div class="poster-art">
      <div class="poster-art-meta">${esc(genreLabel)} · ${esc(movie.release_year || '')}</div>
      <div class="poster-art-title">${esc(movie.title_pl)}</div>
      <div class="poster-art-dir">${esc(movie.director || movie.original_title || '')}</div>
    </div>
  `;
}

function collapseOfferBadges(links) {
  const bySlug = new Map();
  const rank = { flatrate: 0, free: 1, rent: 2, buy: 3 };
  for (const l of links || []) {
    const prev = bySlug.get(l.slug);
    if (!prev || (rank[l.monetization] ?? 9) < (rank[prev.monetization] ?? 9)) {
      bySlug.set(l.slug, l);
    }
  }
  return Array.from(bySlug.values());
}

function offerChipsHtml(links, maxCount = 3) {
  const collapsed = collapseOfferBadges(links);
  const visible = collapsed.slice(0, maxCount);
  const rest = collapsed.length - visible.length;
  const chips = visible
    .map((o) => {
      const monClass = o.monetization === 'free' ? 'free' : o.monetization !== 'flatrate' ? 'rent' : '';
      const suffix = o.monetization !== 'flatrate' ? ` · ${o.monetization_label}` : '';
      return `<a class="offer-chip ${monClass}" href="${esc(o.url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${esc(o.short_label)}${esc(suffix)}</a>`;
    })
    .join('');
  return chips + (rest > 0 ? `<span class="offer-chip rent">+${rest}</span>` : '');
}

async function apiJson(url, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (opts.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(url, { ...opts, headers });
  if (!res.ok) {
    let msg = `Błąd HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err.detail) msg = err.detail;
    } catch (_) {}
    throw new Error(msg);
  }
  return res.json();
}

function showToast(message, undoPayload = null) {
  const toast = $('#toast');
  const undoBtn = $('#toast-undo');
  $('#toast-msg').textContent = message;
  appState.lastUndo = undoPayload;
  undoBtn.classList.toggle('hidden', !undoPayload);
  toast.classList.remove('hidden');
  clearTimeout(appState.toastTimer);
  appState.toastTimer = setTimeout(() => toast.classList.add('hidden'), 4500);
}

function hydrateStaticIcons() {
  $$('[data-svg]').forEach((el) => {
    const key = el.dataset.svg;
    if (ICONS[key]) el.innerHTML = ICONS[key];
  });
}

async function loadMeta() {
  const meta = await apiJson('/api/meta');
  appState.meta = meta;

  const ratedTotal =
    meta.interactions.loved +
    meta.interactions.watched_ok +
    meta.interactions.disliked +
    meta.interactions.hidden;

  $('#count-watchlist').textContent = meta.interactions.watchlist;
  $('#count-history').textContent = ratedTotal;

  const isLive = meta.catalog_mode === 'live_tmdb';
  $('#sync-label').textContent = isLive
    ? `${Number(meta.total_active).toLocaleString('pl-PL')} filmów`
    : `Baza startowa`;

  $('#btn-calibrate-inline').classList.toggle('hidden', ratedTotal >= 5);

  renderProviderPopover(meta.providers);
  renderGenreOptions(meta.genres);
  renderSyncModalOptions(meta);
}

function updateProviderTriggerLabel() {
  const providers = appState.meta?.providers || [];
  const sel = appState.selectedProviders;
  const trigger = $('#btn-provider-menu');
  const label = $('#provider-trigger-label');
  const count = $('#provider-trigger-count');

  if (sel.size === 0) {
    label.textContent = 'Wszystkie platformy';
    count.textContent = String(providers.length);
    trigger.classList.remove('has-filter');
  } else {
    const names = providers
      .filter((p) => sel.has(p.slug))
      .map((p) => p.short_label);
    label.textContent =
      names.length <= 2 ? names.join(', ') : `${names.slice(0, 2).join(', ')} +${names.length - 2}`;
    count.textContent = String(sel.size);
    trigger.classList.add('has-filter');
  }
}

function renderProviderPopover(providers) {
  const grid = $('#provider-popover-grid');
  grid.innerHTML = providers
    .map((p) => {
      const checked = appState.selectedProviders.has(p.slug) ? 'checked' : '';
      return `
        <label class="prov-opt">
          <span class="prov-opt-left">
            <input type="checkbox" value="${esc(p.slug)}" ${checked} />
            <span>${esc(p.short_label)}</span>
          </span>
          <span class="prov-opt-cnt">${Number(p.count).toLocaleString('pl-PL')}</span>
        </label>
      `;
    })
    .join('');

  grid.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
    cb.addEventListener('change', () => {
      if (cb.checked) appState.selectedProviders.add(cb.value);
      else appState.selectedProviders.delete(cb.value);
      updateProviderTriggerLabel();
      updateResetButton();
      loadDiscover();
    });
  });

  updateProviderTriggerLabel();
}

function renderGenreOptions(genres) {
  const sel = $('#filter-genre');
  const current = appState.genre;
  sel.innerHTML =
    `<option value="">Gatunek</option>` +
    genres.map((g) => `<option value="${esc(g)}">${esc(g)}</option>`).join('');
  sel.value = current;
}

function renderSyncModalOptions(meta) {
  $('#env-token-hint').textContent = meta.has_env_token
    ? '(wykryto zmienną TMDB_TOKEN)'
    : '';
  const provChecks = $('#sync-provider-checks');
  if (!provChecks.children.length) {
    provChecks.innerHTML = meta.providers
      .map(
        (p) => `
      <label class="check-item">
        <input type="checkbox" value="${esc(p.slug)}" checked />
        <span>${esc(p.short_label)}</span>
      </label>
    `
      )
      .join('');
  }
}

function updateResetButton() {
  const hasAny =
    appState.selectedProviders.size > 0 ||
    appState.monetization !== 'all' ||
    Boolean(appState.genre) ||
    Boolean(appState.minRating) ||
    Boolean(appState.maxRuntime) ||
    Boolean(appState.query);
  $('#btn-reset-filters').classList.toggle('hidden', !hasAny);
}

/* FEATURED CINEMA HERO */
function renderHero(movie, preset) {
  const hero = $('#cinema-hero');
  if (!movie || appState.query) {
    hero.classList.add('hidden');
    hero.innerHTML = '';
    return;
  }

  const backdropUrl = movie.backdrop_path
    ? `https://image.tmdb.org/t/p/w1280${movie.backdrop_path}`
    : movie.poster_path
    ? `https://image.tmdb.org/t/p/w780${movie.poster_path}`
    : '';

  const kicker = PRESET_KICKERS[preset] || 'Wybór z katalogu';
  const metaParts = [
    movie.release_year,
    movie.runtime ? `${movie.runtime} min` : null,
    movie.director || null,
    (movie.genres || []).slice(0, 2).join(' / ') || null,
  ].filter(Boolean);

  const reason = movie.reasons && movie.reasons[0] ? movie.reasons[0] : '';

  hero.classList.remove('hidden');
  hero.innerHTML = `
    ${backdropUrl ? `<div class="hero-backdrop" style="background-image:url('${esc(backdropUrl)}')"></div>` : ''}
    <div class="hero-scrim"></div>
    <div class="hero-inner">
      <div>
        <div class="hero-kicker">${esc(kicker)}</div>
        <h1 class="hero-title">${esc(movie.title_pl)}</h1>
        <div class="hero-meta">
          <span class="hero-rating">${esc(movie.rating_source)} ${fmtRating(movie.primary_rating)}</span>
          ${metaParts.map((p) => `<span>&middot;</span><span>${esc(p)}</span>`).join('')}
        </div>
        ${reason ? `<p class="hero-reason">${esc(reason)}</p>` : ''}
        ${movie.overview_pl ? `<p class="hero-overview">${esc(cleanText(movie.overview_pl))}</p>` : ''}
        <div class="hero-offers">${offerChipsHtml(movie.provider_links, 5)}</div>
        <div class="hero-actions">
          <button class="btn-primary" id="hero-open-detail" type="button">${ICONS.info}<span>Szczegóły</span></button>
          <button class="btn-subtle" data-hact="watchlist" type="button">${ICONS.bookmark}<span>Na później</span></button>
          <button class="btn-icon-only" data-hact="loved" type="button" title="Oglądałem — świetny">${ICONS.heart}</button>
          <button class="btn-icon-only" data-hact="watched_ok" type="button" title="Oglądałem — OK">${ICONS.check}</button>
          <button class="btn-icon-only" data-hact="disliked" type="button" title="Oglądałem — słaby">${ICONS.thumbDown}</button>
          <button class="btn-icon-only" data-hact="hidden" type="button" title="Ukryj z katalogu">${ICONS.eyeOff}</button>
        </div>
      </div>
    </div>
  `;

  $('#hero-open-detail').addEventListener('click', () => openDetail(movie.tmdb_id));
  hero.querySelectorAll('[data-hact]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await setInteraction(movie.tmdb_id, btn.dataset.hact, movie.title_pl, movie.interaction || null);
      await loadDiscover();
    });
  });
}

/* POSTER-FIRST FILM ITEM */
function buildFilmItem(movie, mode = 'discover') {
  const curStatus = movie.interaction || '';
  const subParts = [movie.release_year, movie.runtime ? `${movie.runtime} min` : null].filter(Boolean);
  const reason = (movie.reasons && movie.reasons[0]) || '';

  const dockHtml =
    mode === 'history'
      ? `
      <div class="poster-dock">
        <button class="dock-btn ${curStatus === 'loved' ? 'active-status' : ''}" data-act="loved" type="button" title="Świetny">${ICONS.heart}</button>
        <button class="dock-btn ${curStatus === 'watched_ok' ? 'active-status' : ''}" data-act="watched_ok" type="button" title="OK">${ICONS.check}</button>
        <button class="dock-btn ${curStatus === 'disliked' ? 'active-status' : ''}" data-act="disliked" type="button" title="Słaby">${ICONS.thumbDown}</button>
        <button class="dock-btn" data-act="clear" type="button" title="Przywróć do katalogu">${ICONS.undo}</button>
      </div>`
      : `
      <div class="poster-dock">
        <button class="dock-btn ${curStatus === 'loved' ? 'active-status' : ''}" data-act="loved" type="button" title="Oglądałem — świetny">${ICONS.heart}</button>
        <button class="dock-btn ${curStatus === 'watched_ok' ? 'active-status' : ''}" data-act="watched_ok" type="button" title="Oglądałem — OK">${ICONS.check}</button>
        <button class="dock-btn ${curStatus === 'disliked' ? 'active-status' : ''}" data-act="disliked" type="button" title="Oglądałem — słaby">${ICONS.thumbDown}</button>
        <button class="dock-btn ${curStatus === 'hidden' ? 'active-status' : ''}" data-act="hidden" type="button" title="Ukryj z katalogu">${ICONS.eyeOff}</button>
        <button class="dock-btn ${curStatus === 'watchlist' ? 'active-status' : ''}" data-act="watchlist" type="button" title="Na później">${ICONS.bookmark}</button>
      </div>`;

  const el = document.createElement('article');
  el.className = 'film-item';
  el.dataset.id = movie.tmdb_id;
  el.innerHTML = `
    <div class="poster-frame">
      ${posterMarkup(movie)}
      <div class="poster-score">
        <span>${esc(movie.rating_source)}</span>
        <span class="score-val">${fmtRating(movie.primary_rating)}</span>
      </div>
      ${dockHtml}
    </div>
    <div class="film-caption">
      <h2 class="film-title">${esc(movie.title_pl)}</h2>
      <div class="film-sub">${esc(subParts.join(' · '))}</div>
      <div class="film-offers">${offerChipsHtml(movie.provider_links, 3)}</div>
      ${reason ? `<div class="film-reason">${esc(reason)}</div>` : ''}
      ${mode === 'history' && curStatus ? `<div class="film-status-label">${esc(STATUS_LABELS[curStatus] || curStatus)}</div>` : ''}
    </div>
  `;

  el.querySelector('.poster-frame').addEventListener('click', () => openDetail(movie.tmdb_id));
  el.querySelector('.film-title').addEventListener('click', () => openDetail(movie.tmdb_id));

  el.querySelectorAll('.dock-btn').forEach((btn) => {
    btn.addEventListener('click', async (ev) => {
      ev.stopPropagation();
      const act = btn.dataset.act;
      const prev = movie.interaction || null;
      if (act === 'clear' || (act === 'watchlist' && prev === 'watchlist')) {
        await clearInteraction(movie.tmdb_id, movie.title_pl, prev);
        el.classList.add('removing');
        setTimeout(() => refreshActiveView(), 170);
        return;
      }
      await setInteraction(movie.tmdb_id, act, movie.title_pl, prev);
      if (mode === 'discover' && act !== 'watchlist') {
        el.classList.add('removing');
        setTimeout(() => refreshActiveView(), 170);
      } else {
        await refreshActiveView();
      }
    });
  });

  return el;
}

async function setInteraction(tmdbId, status, title, prevStatus = null) {
  await apiJson(`/api/interactions/${tmdbId}`, {
    method: 'POST',
    body: JSON.stringify({ status }),
  });
  await loadMeta();
  showToast(`„${title}” — ${STATUS_LABELS[status]}`, { tmdbId, prevStatus });
}

async function clearInteraction(tmdbId, title, prevStatus = null) {
  await apiJson(`/api/interactions/${tmdbId}`, { method: 'DELETE' });
  await loadMeta();
  showToast(`Przywrócono „${title}”`, prevStatus ? { tmdbId, prevStatus } : null);
}

async function loadDiscover() {
  const params = new URLSearchParams();
  params.set('preset', appState.preset);
  if (appState.selectedProviders.size > 0) {
    params.set('providers', Array.from(appState.selectedProviders).join(','));
  }
  if (appState.monetization !== 'all') {
    params.set('monetizations', appState.monetization);
  }
  if (appState.genre) params.set('genre', appState.genre);
  if (appState.minRating) params.set('min_rating', appState.minRating);
  if (appState.maxRuntime) params.set('max_runtime', appState.maxRuntime);
  if (appState.query) params.set('query', appState.query);
  params.set('limit', '61');

  const data = await apiJson(`/api/discover?${params.toString()}`);
  const grid = $('#movie-grid');
  grid.innerHTML = '';

  const totalFmt = Number(data.total || 0).toLocaleString('pl-PL');
  $('#results-count').textContent = appState.query
    ? `${totalFmt} wyników dla „${appState.query}”`
    : `${totalFmt} nieobejrzanych`;

  if (!data.items.length) {
    renderHero(null, appState.preset);
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Brak filmów dla tych filtrów</h3>
        <p>Poluzuj kryteria albo przełącz dostępność na „Wszystkie”.</p>
      </div>
    `;
    return;
  }

  let wallItems = data.items;
  if (!appState.query && data.items.length > 1) {
    renderHero(data.items[0], appState.preset);
    wallItems = data.items.slice(1);
  } else {
    renderHero(null, appState.preset);
  }

  const frag = document.createDocumentFragment();
  wallItems.forEach((m) => frag.appendChild(buildFilmItem(m, 'discover')));
  grid.appendChild(frag);
}

/* QUICK TRIAGE SCREENING ROOM */
async function loadTriage() {
  const params = new URLSearchParams();
  if (appState.selectedProviders.size > 0) {
    params.set('providers', Array.from(appState.selectedProviders).join(','));
  }
  params.set('limit', '40');
  const data = await apiJson(`/api/triage?${params.toString()}`);
  appState.triageQueue = data.items;
  appState.triageIndex = 0;
  renderTriageCard();
}

function renderTriageCard() {
  const stage = $('#triage-stage');
  const controls = $('#triage-controls');
  $('#triage-progress-label').textContent = `${appState.triageSessionCount} w tej sesji`;

  const movie = appState.triageQueue[appState.triageIndex];
  if (!movie) {
    controls.classList.add('hidden');
    stage.innerHTML = `
      <div class="empty-state" style="border:none;">
        <h3>Kolejka kalibracji zakończona</h3>
        <p>Przejdź do sekcji <strong>Dla Ciebie</strong> — rekomendacje są już dopasowane do Twoich wyborów.</p>
        <button class="btn-gold" id="btn-go-for-you" type="button" style="margin-top:14px;">Otwórz „Dla Ciebie”</button>
      </div>
    `;
    $('#btn-go-for-you')?.addEventListener('click', () => switchView('discover', 'for_you'));
    return;
  }

  controls.classList.remove('hidden');
  const bgUrl = movie.backdrop_path
    ? `https://image.tmdb.org/t/p/w780${movie.backdrop_path}`
    : '';
  const metaParts = [
    movie.release_year,
    movie.runtime ? `${movie.runtime} min` : null,
    (movie.genres || []).slice(0, 3).join(' / ') || null,
  ].filter(Boolean);

  stage.innerHTML = `
    ${bgUrl ? `<div class="triage-bg" style="background-image:url('${esc(bgUrl)}')"></div>` : ''}
    <div class="triage-card">
      <div class="triage-poster">${posterMarkup(movie)}</div>
      <div>
        <div class="hero-meta" style="margin-bottom:4px;">
          <span class="hero-rating">${esc(movie.rating_source)} ${esc(movie.primary_rating)}</span>
          ${metaParts.map((p) => `<span>&middot;</span><span>${esc(p)}</span>`).join('')}
        </div>
        <h2 class="triage-title">${esc(movie.title_pl)}</h2>
        ${movie.original_title && movie.original_title !== movie.title_pl ? `<div class="triage-orig">${esc(movie.original_title)}</div>` : ''}
        ${movie.director ? `<div class="muted" style="font-size:13px;">Reżyseria: ${esc(movie.director)}${movie.cast?.length ? ' · ' + esc(movie.cast.slice(0, 3).join(', ')) : ''}</div>` : ''}
        <p class="triage-overview">${esc(movie.overview_pl || 'Brak opisu po polsku.')}</p>
        <div class="film-offers">${offerChipsHtml(movie.provider_links, 5)}</div>
      </div>
    </div>
  `;
}

async function handleTriageAction(action) {
  const movie = appState.triageQueue[appState.triageIndex];
  if (!movie) return;
  if (action !== 'skip') {
    await setInteraction(movie.tmdb_id, action, movie.title_pl, null);
    appState.triageSessionCount += 1;
  }
  appState.triageIndex += 1;
  renderTriageCard();
}

/* WATCHLIST & HISTORY */
async function loadWatchlist() {
  const data = await apiJson('/api/library?status=watchlist');
  const grid = $('#watchlist-grid');
  grid.innerHTML = '';
  if (!data.items.length) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Brak zapisanych filmów</h3>
        <p>Najedź na dowolny plakat i kliknij ikonę zakładki albo naciśnij <code>5</code> podczas kalibracji.</p>
      </div>
    `;
    return;
  }
  const frag = document.createDocumentFragment();
  data.items.forEach((m) => frag.appendChild(buildFilmItem(m, 'watchlist')));
  grid.appendChild(frag);
}

async function loadHistory() {
  const st =
    appState.historyFilter === 'all'
      ? 'loved,watched_ok,disliked,hidden'
      : appState.historyFilter;
  const data = await apiJson(`/api/library?status=${encodeURIComponent(st)}`);
  const grid = $('#history-grid');
  grid.innerHTML = '';
  if (!data.items.length) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Brak tytułów w tej kategorii</h3>
        <p>Oznacz obejrzane filmy w Katalogu albo uruchom Szybką kalibrację.</p>
      </div>
    `;
    return;
  }
  const frag = document.createDocumentFragment();
  data.items.forEach((m) => frag.appendChild(buildFilmItem(m, 'history')));
  grid.appendChild(frag);
}

/* DETAIL MODAL */
async function openDetail(tmdbId) {
  const data = await apiJson(`/api/movies/${tmdbId}`);
  const m = data.movie;
  const cur = m.interaction || '';

  const bannerUrl = m.backdrop_path
    ? `https://image.tmdb.org/t/p/w1280${m.backdrop_path}`
    : '';

  const linksHtml = (m.provider_links || [])
    .map(
      (l) => `
      <a class="watch-link" href="${esc(l.url)}" target="_blank" rel="noopener">
        ${esc(l.label)} <small>${esc(l.monetization_label)}</small>
      </a>
    `
    )
    .join('');

  const extLinks = [
    m.imdb_url ? `<a class="watch-link" href="${esc(m.imdb_url)}" target="_blank" rel="noopener">IMDb ${m.imdb_rating || ''}</a>` : '',
    `<a class="watch-link" href="${esc(m.tmdb_url)}" target="_blank" rel="noopener">TMDB</a>`,
  ].join('');

  const similarHtml = (data.similar || [])
    .map(
      (s) => `
      <div class="similar-item" data-sim-id="${s.tmdb_id}">
        <div class="similar-poster">${posterMarkup(s)}</div>
        <div class="similar-title">${esc(s.title_pl)}</div>
        <div class="film-sub">${esc(s.release_year || '')} · ${esc(s.primary_rating)}</div>
      </div>
    `
    )
    .join('');

  $('#detail-content').innerHTML = `
    <div class="detail-banner" ${bannerUrl ? `style="background-image:url('${esc(bannerUrl)}')"` : ''}></div>
    <div class="detail-body">
      <div class="detail-top">
        <div class="detail-poster">${posterMarkup(m)}</div>
        <div>
          <div class="hero-meta" style="margin-bottom:4px;">
            <span class="hero-rating">${esc(m.rating_source)} ${esc(m.primary_rating)} (${Number(m.primary_votes || 0).toLocaleString('pl-PL')})</span>
            ${m.release_year ? `<span>&middot;</span><span>${m.release_year}</span>` : ''}
            ${m.runtime ? `<span>&middot;</span><span>${m.runtime} min</span>` : ''}
          </div>
          <h2 class="detail-title" id="detail-title">${esc(m.title_pl)}</h2>
          ${m.original_title && m.original_title !== m.title_pl ? `<div class="triage-orig">${esc(m.original_title)}</div>` : ''}
          <p class="triage-overview">${esc(m.overview_pl || 'Brak opisu po polsku.')}</p>
          <div class="muted" style="font-size:13px;line-height:1.6;">
            ${m.director ? `<div><strong>Reżyseria:</strong> ${esc(m.director)}</div>` : ''}
            ${m.cast?.length ? `<div><strong>Obsada:</strong> ${esc(m.cast.join(', '))}</div>` : ''}
            ${m.genres?.length ? `<div><strong>Gatunki:</strong> ${esc(m.genres.join(', '))}</div>` : ''}
          </div>
          <div class="detail-links">${linksHtml}${extLinks}</div>
          <div class="detail-actions">
            <button class="detail-act-btn ${cur === 'loved' ? 'active' : ''}" data-dact="loved" type="button">${ICONS.heart}<span>Świetny</span></button>
            <button class="detail-act-btn ${cur === 'watched_ok' ? 'active' : ''}" data-dact="watched_ok" type="button">${ICONS.check}<span>Oglądałem OK</span></button>
            <button class="detail-act-btn ${cur === 'disliked' ? 'active' : ''}" data-dact="disliked" type="button">${ICONS.thumbDown}<span>Słaby</span></button>
            <button class="detail-act-btn ${cur === 'hidden' ? 'active' : ''}" data-dact="hidden" type="button">${ICONS.eyeOff}<span>Ukryj</span></button>
            <button class="detail-act-btn ${cur === 'watchlist' ? 'active' : ''}" data-dact="watchlist" type="button">${ICONS.bookmark}<span>Na później</span></button>
            ${cur ? `<button class="detail-act-btn" data-dact="clear" type="button">${ICONS.undo}<span>Przywróć</span></button>` : ''}
          </div>
        </div>
      </div>
      ${
        similarHtml
          ? `<div class="similar-section">
               <h3>Podobne nieobejrzane w katalogu</h3>
               <div class="similar-grid">${similarHtml}</div>
             </div>`
          : ''
      }
    </div>
  `;

  $('#detail-content').querySelectorAll('[data-dact]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const act = btn.dataset.dact;
      if (act === 'clear') await clearInteraction(m.tmdb_id, m.title_pl, cur || null);
      else await setInteraction(m.tmdb_id, act, m.title_pl, cur || null);
      closeModal('#detail-modal');
      await refreshActiveView();
    });
  });

  $('#detail-content').querySelectorAll('[data-sim-id]').forEach((card) => {
    card.addEventListener('click', () => openDetail(Number(card.dataset.simId)));
  });

  $('#detail-modal').classList.remove('hidden');
}

function closeModal(sel) {
  $(sel).classList.add('hidden');
}

/* SYNC POLLING */
async function pollSyncStatus() {
  const status = await apiJson('/api/sync/status');
  const box = $('#sync-progress-box');
  const errBox = $('#sync-error');
  const btn = $('#btn-run-sync');

  box.classList.remove('hidden');
  $('#sync-progress-text').textContent = status.stage || 'Synchronizacja...';
  const pct = Math.min(100, Math.round((status.done / Math.max(status.total, 1)) * 100));
  $('#sync-progress-fill').style.width = `${pct}%`;

  if (status.error) {
    errBox.textContent = status.error;
    errBox.classList.remove('hidden');
    btn.disabled = false;
    clearInterval(appState.syncPollTimer);
    return;
  }

  if (!status.running) {
    clearInterval(appState.syncPollTimer);
    btn.disabled = false;
    await loadMeta();
    await refreshActiveView();
    if (status.last_result) {
      showToast(
        `Zsynchronizowano ${Number(status.last_result.total_unique_movies).toLocaleString('pl-PL')} filmów`
      );
    }
  }
}

async function refreshActiveView() {
  if (appState.view === 'discover') await loadDiscover();
  else if (appState.view === 'triage') await loadTriage();
  else if (appState.view === 'watchlist') await loadWatchlist();
  else if (appState.view === 'history') await loadHistory();
}

async function switchView(viewName, presetOverride = null) {
  appState.view = viewName;
  if (presetOverride) {
    appState.preset = presetOverride;
    $$('.preset-tab').forEach((t) =>
      t.classList.toggle('active', t.dataset.preset === presetOverride)
    );
  }
  $$('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.view === viewName));
  $$('.view').forEach((v) => v.classList.toggle('active', v.id === `view-${viewName}`));
  await loadMeta();
  await refreshActiveView();
}

function bindEvents() {
  $('#brand-home').addEventListener('click', () => switchView('discover', 'for_you'));
  $$('.nav-btn').forEach((btn) => btn.addEventListener('click', () => switchView(btn.dataset.view)));
  $('#btn-calibrate-inline').addEventListener('click', () => switchView('triage'));

  $$('.preset-tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      appState.preset = tab.dataset.preset;
      $$('.preset-tab').forEach((t) => t.classList.toggle('active', t === tab));
      loadDiscover();
    });
  });

  /* Provider popover */
  const provBtn = $('#btn-provider-menu');
  const provPop = $('#provider-popover');
  provBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const isOpen = !provPop.classList.contains('hidden');
    provPop.classList.toggle('hidden', isOpen);
    provBtn.setAttribute('aria-expanded', String(!isOpen));
  });
  provPop.addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', () => {
    if (!provPop.classList.contains('hidden')) {
      provPop.classList.add('hidden');
      provBtn.setAttribute('aria-expanded', 'false');
    }
  });

  $('#btn-prov-all').addEventListener('click', () => {
    appState.selectedProviders.clear();
    renderProviderPopover(appState.meta.providers);
    updateResetButton();
    loadDiscover();
  });

  $('#btn-prov-clear').addEventListener('click', () => {
    appState.selectedProviders.clear();
    renderProviderPopover(appState.meta.providers);
    updateResetButton();
    loadDiscover();
  });

  /* Search & mood prompts */
  let searchDebounce = null;
  $('#vibe-input').addEventListener('input', (e) => {
    appState.query = e.target.value.trim();
    $('#btn-clear-search').classList.toggle('hidden', !appState.query);
    updateResetButton();
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(loadDiscover, 200);
  });

  $('#btn-clear-search').addEventListener('click', () => {
    $('#vibe-input').value = '';
    appState.query = '';
    $('#btn-clear-search').classList.add('hidden');
    updateResetButton();
    loadDiscover();
  });

  $$('.vibe-link').forEach((btn) => {
    btn.addEventListener('click', () => {
      const q = btn.dataset.q;
      $('#vibe-input').value = q;
      appState.query = q;
      $('#btn-clear-search').classList.remove('hidden');
      updateResetButton();
      loadDiscover();
    });
  });

  /* Monetization & selects */
  $('#monetization-group').querySelectorAll('.mon-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.monetization = btn.dataset.mon;
      $('#monetization-group')
        .querySelectorAll('.mon-btn')
        .forEach((b) => b.classList.toggle('active', b === btn));
      updateResetButton();
      loadDiscover();
    });
  });

  $('#filter-genre').addEventListener('change', (e) => {
    appState.genre = e.target.value;
    updateResetButton();
    loadDiscover();
  });

  $('#filter-rating').addEventListener('change', (e) => {
    appState.minRating = e.target.value;
    updateResetButton();
    loadDiscover();
  });

  $('#filter-runtime').addEventListener('change', (e) => {
    appState.maxRuntime = e.target.value;
    updateResetButton();
    loadDiscover();
  });

  $('#btn-reset-filters').addEventListener('click', () => {
    appState.selectedProviders.clear();
    appState.monetization = 'all';
    appState.genre = '';
    appState.minRating = '';
    appState.maxRuntime = '';
    appState.query = '';
    $('#vibe-input').value = '';
    $('#btn-clear-search').classList.add('hidden');
    $('#filter-genre').value = '';
    $('#filter-rating').value = '';
    $('#filter-runtime').value = '';
    $('#monetization-group')
      .querySelectorAll('.mon-btn')
      .forEach((b) => b.classList.toggle('active', b.dataset.mon === 'all'));
    renderProviderPopover(appState.meta.providers);
    updateResetButton();
    loadDiscover();
  });

  /* Triage controls + keyboard */
  $$('.triage-btn').forEach((btn) => {
    btn.addEventListener('click', () => handleTriageAction(btn.dataset.action));
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeModal('#detail-modal');
      closeModal('#sync-modal');
      provPop.classList.add('hidden');
      return;
    }
    if (appState.view !== 'triage') return;
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
    if (!$('#detail-modal').classList.contains('hidden')) return;
    if (!$('#sync-modal').classList.contains('hidden')) return;

    const map = {
      '1': 'loved',
      '2': 'watched_ok',
      '3': 'disliked',
      '4': 'hidden',
      '5': 'watchlist',
      ' ': 'skip',
      ArrowRight: 'skip',
    };
    const act = map[e.key];
    if (act) {
      e.preventDefault();
      handleTriageAction(act);
    }
  });

  /* History filter */
  $('#history-filter-group').querySelectorAll('.mon-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.historyFilter = btn.dataset.hstatus;
      $('#history-filter-group')
        .querySelectorAll('.mon-btn')
        .forEach((b) => b.classList.toggle('active', b === btn));
      loadHistory();
    });
  });

  /* Undo toast */
  $('#toast-undo').addEventListener('click', async () => {
    const undo = appState.lastUndo;
    if (!undo) return;
    appState.lastUndo = null;
    $('#toast').classList.add('hidden');
    if (undo.prevStatus) {
      await apiJson(`/api/interactions/${undo.tmdbId}`, {
        method: 'POST',
        body: JSON.stringify({ status: undo.prevStatus }),
      });
    } else {
      await apiJson(`/api/interactions/${undo.tmdbId}`, { method: 'DELETE' });
    }
    await loadMeta();
    await refreshActiveView();
  });

  /* Modals */
  $('#btn-close-detail').addEventListener('click', () => closeModal('#detail-modal'));
  $('#detail-modal').addEventListener('click', (e) => {
    if (e.target.id === 'detail-modal') closeModal('#detail-modal');
  });

  $('#btn-open-sync').addEventListener('click', () => {
    $('#sync-error').classList.add('hidden');
    $('#sync-modal').classList.remove('hidden');
  });
  $('#btn-close-sync').addEventListener('click', () => closeModal('#sync-modal'));
  $('#sync-modal').addEventListener('click', (e) => {
    if (e.target.id === 'sync-modal') closeModal('#sync-modal');
  });

  $('#sync-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errBox = $('#sync-error');
    errBox.classList.add('hidden');

    const providers = Array.from(
      $('#sync-provider-checks').querySelectorAll('input:checked')
    ).map((i) => i.value);
    const monetizations = Array.from(
      $('#sync-mon-checks').querySelectorAll('input:checked')
    ).map((i) => i.value);

    if (!providers.length || !monetizations.length) {
      errBox.textContent = 'Wybierz przynajmniej jedną platformę i jeden typ dostępności.';
      errBox.classList.remove('hidden');
      return;
    }

    const maxPagesVal = $('#sync-max-pages').value.trim();
    const payload = {
      tmdb_token: $('#tmdb-token-input').value.trim(),
      providers,
      monetizations,
      max_pages: maxPagesVal ? Number(maxPagesVal) : null,
      include_imdb: $('#sync-include-imdb').checked,
    };

    $('#btn-run-sync').disabled = true;
    try {
      await apiJson('/api/sync/start', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      clearInterval(appState.syncPollTimer);
      appState.syncPollTimer = setInterval(pollSyncStatus, 1000);
      await pollSyncStatus();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove('hidden');
      $('#btn-run-sync').disabled = false;
    }
  });
}

async function init() {
  hydrateStaticIcons();
  bindEvents();
  await loadMeta();
  await loadDiscover();
}

init();

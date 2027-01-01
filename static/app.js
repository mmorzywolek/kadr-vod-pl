const STATUS_LABELS = {
  loved: 'Świetny',
  watched_ok: 'Średni',
  disliked: 'Słaby',
  hidden: 'Nie interesuje',
  watchlist: 'Na później',
};

const VALID_VIEWS = new Set(['discover', 'search', 'triage', 'watchlist', 'history']);
const MICRO_KBD_KEYS = [
  'a', 'b', 'c', 'd', 'e', 'f',
  'g', 'h', 'i', 'j', 'k', 'l',
  'm', 'n', 'o', 'p', 'q', 'r',
  's', 't', 'u', 'v', 'w', 'x',
  'y', 'z', '1', '2', '3', '4',
  '5', '6', '7', '8', '9', '0',
];
const VALID_PRESETS = new Set(['for_you', 'hidden_gems', 'top_unwatched', 'short_tonight', 'new_arrivals']);
const VALID_MEDIA = new Set(['all', 'movie', 'tv']);
const VALID_MON = new Set(['all', 'flatrate', 'free', 'rent', 'buy']);
const VALID_HSTATUS = new Set(['all', 'loved', 'watched_ok', 'disliked', 'hidden']);

const ICONS = {
  heart: '<svg class="icon" viewBox="0 0 24 24"><path d="M19.5 12.6 12 20l-7.5-7.4a5 5 0 0 1 7.5-6.6 5 5 0 0 1 7.5 6.6Z"/></svg>',
  check: '<svg class="icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>',
  thumbDown: '<svg class="icon" viewBox="0 0 24 24"><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>',
  eyeOff: '<svg class="icon" viewBox="0 0 24 24"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" y1="2" x2="22" y2="22"/></svg>',
  bookmark: '<svg class="icon" viewBox="0 0 24 24"><path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/></svg>',
  undo: '<svg class="icon" viewBox="0 0 24 24"><path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/></svg>',
  skip: '<svg class="icon" viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg>',
  play: '<svg class="icon" viewBox="0 0 24 24"><polygon points="6 4 20 12 6 20 6 4"/></svg>',
};

const appState = {
  view: 'discover',
  preset: 'for_you',
  mediaType: 'all',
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
  triageMilestonePaused: false,
  lastUndo: null,
  toastTimer: null,
  syncPollTimer: null,
  user: null,
  authMode: 'login',
  googleEnabled: false,
  signupAllowed: true,
  tvMode: false,
  tvFiltersOpen: false,
  tvSearchOpen: false,
  tvToolbarHidden: false,
  tvCodePollTimer: null,
  lastFocusBeforeModal: null,
  lastFocusedDiscoverId: null,
  discoverItemsById: new Map(),
  moviePoolById: new Map(),
  detailCache: new Map(),
  loadedBackdrops: new Set(),
  spotlightId: null,
  spotlightImgTimer: null,
  spotlightDesiredUrl: '',
  spotlightActiveLayer: 'a',
  spotlightAnimToggle: false,
  gridAnimToggle: false,
  activeDetailId: null,
  discoverOffset: 0,
  discoverHasMore: false,
  discoverLoadingMore: false,
  discoverAbortCtrl: null,
  searchAbortCtrl: null,
  providerDebounceTimer: null,
  scrollAnimRaf: new WeakMap(),
  searchDebounceTimer: null,
  searchRequestSeq: 0,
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
  return Number.isFinite(n) && n > 0 ? n.toFixed(1) : '';
}

function fmtDuration(movie, detailed = false) {
  if (movie.media_type === 'tv') {
    const parts = [];
    if (movie.seasons_count) {
      const s = Number(movie.seasons_count);
      parts.push(s === 1 ? '1 sezon' : `${s} sez.`);
    }
    if (detailed && movie.runtime) {
      parts.push(`${movie.runtime} min/odc.`);
    }
    return parts.join(' ');
  }
  return movie.runtime ? `${movie.runtime} min` : '';
}

function readStateFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const view = params.get('view');
  if (VALID_VIEWS.has(view)) appState.view = view;

  const preset = params.get('preset');
  if (VALID_PRESETS.has(preset)) appState.preset = preset;

  const mt = params.get('type');
  if (VALID_MEDIA.has(mt)) appState.mediaType = mt;

  const provs = params.get('providers');
  appState.selectedProviders = new Set(
    provs ? provs.split(',').map((s) => s.trim()).filter(Boolean) : []
  );

  const mon = params.get('mon');
  if (VALID_MON.has(mon)) appState.monetization = mon;

  appState.genre = params.get('genre') || '';
  appState.minRating = params.get('rating') || '';
  appState.maxRuntime = params.get('runtime') || '';
  appState.query = params.get('q') || '';

  const hstatus = params.get('hstatus');
  if (VALID_HSTATUS.has(hstatus)) appState.historyFilter = hstatus;
}

function syncUrlState() {
  const params = new URLSearchParams();
  if (appState.view !== 'discover') params.set('view', appState.view);
  if (appState.preset !== 'for_you') params.set('preset', appState.preset);
  if (appState.mediaType !== 'all') params.set('type', appState.mediaType);
  if (appState.selectedProviders.size > 0) {
    params.set('providers', Array.from(appState.selectedProviders).join(','));
  }
  if (appState.monetization !== 'all') params.set('mon', appState.monetization);
  if (appState.genre) params.set('genre', appState.genre);
  if (appState.minRating) params.set('rating', appState.minRating);
  if (appState.maxRuntime) params.set('runtime', appState.maxRuntime);
  if (appState.query) params.set('q', appState.query);
  if (appState.historyFilter !== 'all') params.set('hstatus', appState.historyFilter);

  const qs = params.toString();
  const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
  window.history.replaceState(null, '', nextUrl);
}

function applyControlsFromState() {
  $$('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.view === appState.view));
  $$('.view').forEach((v) => v.classList.toggle('active', v.id === `view-${appState.view}`));
  $$('.preset-tab').forEach((t) => t.classList.toggle('active', t.dataset.preset === appState.preset));

  $('#media-type-group')
    .querySelectorAll('.seg-btn')
    .forEach((b) => b.classList.toggle('active', b.dataset.media === appState.mediaType));

  $('#vibe-input').value = appState.query;
  const tvInput = $('#tv-search-input');
  if (tvInput && document.activeElement !== tvInput && tvInput.value.trim() !== appState.query) {
    tvInput.value = appState.query;
  }
  $('#btn-clear-search').classList.toggle('hidden', !appState.query);
  if (appState.query) {
    appState.tvSearchOpen = true;
  }
  $('#search-inline-box').classList.toggle('tv-open', appState.tvSearchOpen);
  $('#toolbar-filters').classList.toggle('tv-open', appState.tvFiltersOpen);
  $('#view-discover .toolbar')?.classList.toggle('tv-filters-active', appState.tvFiltersOpen);
  $('#btn-toggle-filters')?.classList.toggle('active', appState.tvFiltersOpen);

  $('#monetization-group')
    .querySelectorAll('.seg-btn')
    .forEach((b) => b.classList.toggle('active', b.dataset.mon === appState.monetization));

  $('#history-filter-group')
    .querySelectorAll('.seg-btn')
    .forEach((b) => b.classList.toggle('active', b.dataset.hstatus === appState.historyFilter));

  $('#filter-rating').value = appState.minRating;
  $('#filter-rating').classList.toggle('has-filter', Boolean(appState.minRating));
  $('#filter-runtime').value = appState.maxRuntime;
  $('#filter-runtime').classList.toggle('has-filter', Boolean(appState.maxRuntime));
  $('#filter-genre').classList.toggle('has-filter', Boolean(appState.genre));

  updateResetButton();
}

function posterMarkup(movie, size = 'w342', eager = false) {
  const typeTag = movie.media_type === 'tv' ? '<span class="poster-type-tag">Serial</span>' : '';
  if (movie.poster_path) {
    const loadAttrs = eager
      ? 'fetchpriority="high" decoding="async"'
      : 'loading="lazy" decoding="async"';
    return `${typeTag}<img class="poster-img" src="https://image.tmdb.org/t/p/${size}${esc(movie.poster_path)}" alt="${esc(movie.title_pl)}" ${loadAttrs} />`;
  }
  const genreLabel = (movie.genres && movie.genres[0]) || (movie.media_type === 'tv' ? 'Serial' : '');
  const yearLabel = movie.release_year || '';
  return `
    ${typeTag}
    <div class="poster-art">
      <div class="poster-art-meta">
        <span>${esc(genreLabel)}</span>
        <span>${esc(yearLabel)}</span>
      </div>
      <div class="poster-art-title">${esc(movie.title_pl)}</div>
      <div class="poster-art-dir">${esc(movie.director || movie.original_title || '')}</div>
    </div>
  `;
}

function renderGridSkeleton(container, count = 12) {
  if (container.children.length > 0) return;
  const html = Array.from({ length: count })
    .map(
      () => `
      <div class="film-skeleton" aria-hidden="true">
        <div class="skel-poster"></div>
        <div class="skel-line"></div>
        <div class="skel-line short"></div>
      </div>
    `
    )
    .join('');
  container.innerHTML = html;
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
      const monClass = o.monetization === 'free' ? 'free' : '';
      const monSpan =
        o.monetization !== 'flatrate'
          ? `<span class="offer-mon">${esc(o.monetization_label)}</span>`
          : '';
      return `<a class="offer-chip ${monClass}" href="${esc(o.url)}" target="_blank" rel="noopener" data-offer-link="1"><span>${esc(o.short_label)}</span>${monSpan}</a>`;
    })
    .join('');
  return chips + (rest > 0 ? `<span class="offer-chip">+${rest}</span>` : '');
}

async function apiJson(url, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (opts.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(url, { ...opts, headers });
  if (res.status === 401 && !url.startsWith('/api/auth/')) {
    showAuthScreen();
    throw new Error('Wymagane logowanie.');
  }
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
  appState.user = meta.user || null;
  $('#btn-open-pair-tv').classList.remove('hidden');
  $('#btn-logout').classList.remove('hidden');
  if (appState.user?.email) {
    $('#btn-logout').title = `Wyloguj (${appState.user.email})`;
  }
  $('#btn-open-sync').classList.toggle('hidden', !appState.user?.is_admin);

  const wlCount = Number(meta.interactions.watchlist || 0);
  const wlEl = $('#count-watchlist');
  wlEl.textContent = wlCount > 0 ? String(wlCount) : '';
  wlEl.classList.toggle('hidden', wlCount === 0);

  renderProviderPopover(meta.providers);
  renderGenreOptions(meta.genres);
  renderSyncModalOptions(meta);
  updateTriageProgress();
}

function updateProviderTriggerLabel() {
  const providers = appState.meta?.providers || [];
  const sel = appState.selectedProviders;
  const trigger = $('#btn-provider-menu');
  const label = $('#provider-trigger-label');
  const clearBtn = $('#btn-prov-clear');

  if (sel.size === 0) {
    label.textContent = 'Platformy';
    trigger.classList.remove('has-filter');
    clearBtn.classList.add('hidden');
  } else {
    const names = providers
      .filter((p) => sel.has(p.slug))
      .map((p) => p.short_label);
    label.textContent =
      names.length <= 2 ? names.join(', ') : `${names.slice(0, 2).join(', ')} +${names.length - 2}`;
    trigger.classList.add('has-filter');
    clearBtn.classList.remove('hidden');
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
      syncUrlState();
      clearTimeout(appState.providerDebounceTimer);
      appState.providerDebounceTimer = setTimeout(() => loadDiscover(), 110);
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
  if (current && genres.includes(current)) {
    sel.value = current;
  } else {
    sel.value = '';
    appState.genre = '';
  }
  sel.classList.toggle('has-filter', Boolean(appState.genre));
}

function renderSyncModalOptions(meta) {
  const tokenInput = $('#tmdb-token-input');
  tokenInput.placeholder = meta.has_env_token
    ? 'Użyto klucza z konfiguracji serwera'
    : 'eyJhbGciOiJIUzI1NiJ9...';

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
  const hasFilters =
    appState.selectedProviders.size > 0 ||
    appState.monetization !== 'all' ||
    Boolean(appState.genre) ||
    Boolean(appState.minRating) ||
    Boolean(appState.maxRuntime);
  const hasAny = hasFilters || Boolean(appState.query) || appState.mediaType !== 'all';
  $('#btn-reset-filters').classList.toggle('hidden', !hasAny);
  $('#filters-active-dot')?.classList.toggle('hidden', !hasFilters);
}

function metaSpansHtml(movie, includeVotes = false) {
  const parts = [];
  const ratingStr = fmtRating(movie.primary_rating);
  if (ratingStr) {
    const votesSuffix =
      includeVotes && movie.primary_votes
        ? ` (${Number(movie.primary_votes).toLocaleString('pl-PL')})`
        : '';
    parts.push(`<span class="meta-rating">${esc(movie.rating_source)} ${esc(ratingStr)}${esc(votesSuffix)}</span>`);
  }
  if (movie.release_year) {
    parts.push(`<span>${esc(movie.release_year)}</span>`);
  }
  const dur = fmtDuration(movie, includeVotes);
  if (dur) {
    parts.push(`<span>${esc(dur)}</span>`);
  }
  return parts.join('');
}

/* PRIME VIDEO-STYLE TV SPOTLIGHT HERO (DUAL-LAYER CROSS-DISSOLVE + ZERO-REFLOW MOTION) */
function smoothScrollTo(container, targetTop, durationMs = 165) {
  if (!container) return;
  const prevRaf = appState.scrollAnimRaf.get(container);
  if (prevRaf) {
    cancelAnimationFrame(prevRaf);
    appState.scrollAnimRaf.delete(container);
  }
  const startTop = container.scrollTop;
  const diff = targetTop - startTop;
  if (Math.abs(diff) < 3) {
    container.scrollTop = targetTop;
    return;
  }
  const startTime = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - startTime) / durationMs);
    const eased = 1 - Math.pow(1 - t, 3);
    container.scrollTop = startTop + diff * eased;
    if (t < 1) {
      appState.scrollAnimRaf.set(container, requestAnimationFrame(step));
    } else {
      appState.scrollAnimRaf.delete(container);
    }
  };
  appState.scrollAnimRaf.set(container, requestAnimationFrame(step));
}

function setTvToolbarHidden(hidden) {
  const discoverView = $('#view-discover');
  if (!discoverView) return;
  const spotlightVisible = !$('#tv-spotlight')?.classList.contains('hidden');
  discoverView.classList.toggle('tv-no-spotlight', !spotlightVisible);
  const shouldHide =
    Boolean(hidden) &&
    appState.tvMode &&
    appState.view === 'discover' &&
    !appState.tvFiltersOpen &&
    !appState.tvSearchOpen &&
    spotlightVisible;
  if (appState.tvToolbarHidden === shouldHide) return;
  appState.tvToolbarHidden = shouldHide;
  discoverView.classList.toggle('tv-toolbar-hidden', shouldHide);
}

function setSpotlightImage(url) {
  const imgA = $('#tv-spotlight-img-a');
  const imgB = $('#tv-spotlight-img-b');
  if (!imgA || !imgB) return;
  appState.spotlightDesiredUrl = url || '';
  clearTimeout(appState.spotlightImgTimer);

  const curLayer = appState.spotlightActiveLayer === 'a' ? imgA : imgB;
  const nextLayer = appState.spotlightActiveLayer === 'a' ? imgB : imgA;

  if (!url) {
    imgA.classList.remove('is-active');
    imgB.classList.remove('is-active');
    imgA.dataset.src = '';
    imgB.dataset.src = '';
    return;
  }
  if (curLayer.dataset.src === url && curLayer.classList.contains('is-active')) return;

  const swapTo = (targetUrl) => {
    if (appState.spotlightDesiredUrl !== targetUrl) return;
    nextLayer.dataset.src = targetUrl;
    if (nextLayer.src !== targetUrl) nextLayer.src = targetUrl;
    nextLayer.classList.add('is-active');
    curLayer.classList.remove('is-active');
    appState.spotlightActiveLayer = appState.spotlightActiveLayer === 'a' ? 'b' : 'a';
  };

  // Jeśli tło było już wcześniej załadowane, przejdź natychmiast (0ms) — zero opóźnienia przy cofaniu!
  if (appState.loadedBackdrops.has(url)) {
    swapTo(url);
    return;
  }

  // Pierwszy obrazek od razu, kolejne z krótkim debounce (100ms) aby szybkie przewijanie nie zacinało TV
  const delay = curLayer.dataset.src ? 100 : 0;
  appState.spotlightImgTimer = setTimeout(() => {
    const targetUrl = appState.spotlightDesiredUrl;
    if (!targetUrl) return;
    const loader = new Image();
    loader.decoding = 'async';
    loader.onload = () => {
      appState.loadedBackdrops.add(targetUrl);
      if (appState.loadedBackdrops.size > 40) {
        const first = appState.loadedBackdrops.values().next().value;
        appState.loadedBackdrops.delete(first);
      }
      swapTo(targetUrl);
    };
    loader.onerror = () => {
      if (appState.spotlightDesiredUrl !== targetUrl) return;
      curLayer.classList.remove('is-active');
    };
    loader.src = targetUrl;
  }, delay);
}

function updateTvSpotlight(movie) {
  const box = $('#tv-spotlight');
  const discoverView = $('#view-discover');
  if (!box) return;
  if (!appState.tvMode || appState.view !== 'discover' || !movie) {
    clearTimeout(appState.spotlightImgTimer);
    appState.spotlightDesiredUrl = '';
    box.classList.add('hidden');
    discoverView?.classList.add('tv-no-spotlight');
    appState.spotlightId = null;
    setTvToolbarHidden(false);
    return;
  }
  if (appState.spotlightId === movie.tmdb_id && !box.classList.contains('hidden')) {
    return;
  }
  const wasVisible = !box.classList.contains('hidden');
  appState.spotlightId = movie.tmdb_id;
  box.classList.remove('hidden');
  discoverView?.classList.remove('tv-no-spotlight');

  const imgPath = movie.backdrop_path || movie.poster_path || '';
  const imgSize = movie.backdrop_path ? 'w780' : 'w500';
  const imgUrl = imgPath ? `https://image.tmdb.org/t/p/${imgSize}${imgPath}` : '';

  const collapsed = collapseOfferBadges(movie.provider_links);
  const provNames = collapsed.slice(0, 4).map((o) => o.short_label);
  const extraCount = collapsed.length > 4 ? ` +${collapsed.length - 4}` : '';
  const provText = provNames.length ? `Dostępne: ${provNames.join(', ')}${extraCount}` : '';
  const reason = (movie.reasons && movie.reasons[0]) || '';
  const genresText = (movie.genres || []).slice(0, 3).join(', ');

  $('#tv-spotlight-title').textContent = movie.title_pl || '';
  $('#tv-spotlight-type').classList.toggle('hidden', movie.media_type !== 'tv');
  $('#tv-spotlight-meta').innerHTML =
    metaSpansHtml(movie, false) + (genresText ? `<span>${esc(genresText)}</span>` : '');
  $('#tv-spotlight-overview').textContent =
    movie.overview_pl || 'Naciśnij OK, aby zobaczyć opis, obsadę i dostępne platformy.';

  const provEl = $('#tv-spotlight-providers');
  provEl.textContent = provText;
  provEl.classList.toggle('hidden', !provText);

  const reasonEl = $('#tv-spotlight-reason');
  reasonEl.textContent = reason;
  reasonEl.classList.toggle('hidden', !reason);

  // Delikatny zero-reflow mikro-ruch tekstu przy zmianie podświetlonego tytułu
  const contentEl = $('#tv-spotlight-content');
  if (contentEl && wasVisible) {
    appState.spotlightAnimToggle = !appState.spotlightAnimToggle;
    contentEl.classList.toggle('spot-a', appState.spotlightAnimToggle);
    contentEl.classList.toggle('spot-b', !appState.spotlightAnimToggle);
  }

  setSpotlightImage(imgUrl);
}

function getGridColumnCount(grid) {
  const children = grid?.children;
  if (!children || !children.length) return 1;
  const firstTop = children[0].offsetTop;
  let cols = 1;
  for (let i = 1; i < children.length; i++) {
    if (Math.abs(children[i].offsetTop - firstTop) <= 6) cols += 1;
    else break;
  }
  return cols;
}

function syncTvDiscoverFocusPosition(cardEl) {
  if (!appState.tvMode || appState.view !== 'discover') return;
  const grid = $('#movie-grid');
  const wrap = $('#view-discover .catalog-wrap');
  if (!grid || !wrap || !grid.contains(cardEl)) return;
  const firstCard = grid.firstElementChild;
  if (!firstCard) return;

  const relTop = cardEl.offsetTop - firstCard.offsetTop;
  const isBelowFirstRow = relTop > 10;
  setTvToolbarHidden(isBelowFirstRow);

  const desiredTop = isBelowFirstRow ? Math.max(0, relTop) : 0;
  if (Math.abs(wrap.scrollTop - desiredTop) > 4) {
    smoothScrollTo(wrap, desiredTop, 165);
  }

  // Automatyczne doładowanie kolejnej strony przed końcem siatki
  if (appState.discoverHasMore && !appState.discoverLoadingMore) {
    const items = grid.children;
    const cols = getGridColumnCount(grid);
    const idx = Array.prototype.indexOf.call(items, cardEl);
    if (idx >= 0 && idx >= items.length - cols * 2) {
      loadDiscover(true);
    }
  }
}

function buildFilmItem(movie, mode = 'discover', eager = false) {
  const curStatus = movie.interaction || '';
  const reason = (movie.reasons && movie.reasons[0]) || '';
  const lightTvCard = appState.tvMode;

  const dockHtml = lightTvCard
    ? ''
    : mode === 'history'
      ? `
      <div class="poster-dock">
        <button class="dock-btn ${curStatus === 'loved' ? 'active-status' : ''}" data-act="loved" type="button" title="Świetny">${ICONS.heart}</button>
        <button class="dock-btn ${curStatus === 'watched_ok' ? 'active-status' : ''}" data-act="watched_ok" type="button" title="Średni">${ICONS.check}</button>
        <button class="dock-btn ${curStatus === 'disliked' ? 'active-status' : ''}" data-act="disliked" type="button" title="Słaby">${ICONS.thumbDown}</button>
        <button class="dock-btn" data-act="clear" type="button" title="Przywróć do katalogu">${ICONS.undo}</button>
      </div>`
      : `
      <div class="poster-dock">
        <button class="dock-btn ${curStatus === 'loved' ? 'active-status' : ''}" data-act="loved" type="button" title="Świetny">${ICONS.heart}</button>
        <button class="dock-btn ${curStatus === 'watched_ok' ? 'active-status' : ''}" data-act="watched_ok" type="button" title="Średni">${ICONS.check}</button>
        <button class="dock-btn ${curStatus === 'disliked' ? 'active-status' : ''}" data-act="disliked" type="button" title="Słaby">${ICONS.thumbDown}</button>
        <button class="dock-btn ${curStatus === 'hidden' ? 'active-status' : ''}" data-act="hidden" type="button" title="Nie interesuje">${ICONS.eyeOff}</button>
        <button class="dock-btn ${curStatus === 'watchlist' ? 'active-status' : ''}" data-act="watchlist" type="button" title="Na później">${ICONS.bookmark}</button>
      </div>`;

  const el = document.createElement('article');
  el.className = 'film-item';
  el.tabIndex = 0;
  el.dataset.id = movie.tmdb_id;
  el.innerHTML = `
    <div class="poster-frame">
      ${posterMarkup(movie, 'w342', eager)}
      ${dockHtml}
    </div>
    <div class="film-caption">
      <h2 class="film-title">${esc(movie.title_pl)}</h2>
      <div class="meta-row">${metaSpansHtml(movie)}</div>
      ${lightTvCard ? '' : `<div class="film-offers">${offerChipsHtml(movie.provider_links, 3)}</div>`}
      ${!lightTvCard && reason ? `<div class="film-reason">${esc(reason)}</div>` : ''}
      ${mode === 'history' && curStatus ? `<div class="film-status-label">${esc(STATUS_LABELS[curStatus] || curStatus)}</div>` : ''}
    </div>
  `;

  if (mode === 'discover') {
    el.addEventListener('focus', () => {
      appState.lastFocusedDiscoverId = movie.tmdb_id;
      updateTvSpotlight(movie);
      if (appState.tvMode) {
        syncTvDiscoverFocusPosition(el);
      }
    });
    el.addEventListener('mouseenter', () => {
      if (appState.tvMode) updateTvSpotlight(movie);
    });
  }

  el.addEventListener('click', (ev) => {
    if (ev.target.closest('[data-offer-link]') || ev.target.closest('.dock-btn')) return;
    openDetail(movie.tmdb_id);
  });

  el.addEventListener('keydown', (ev) => {
    if (ev.target !== el) return;
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      openDetail(movie.tmdb_id);
    }
  });

  if (!lightTvCard) {
    el.querySelectorAll('.dock-btn').forEach((btn) => {
      btn.addEventListener('click', async (ev) => {
        ev.stopPropagation();
        const act = btn.dataset.act;
        const prev = movie.interaction || null;
        if (act === 'clear' || (act === 'watchlist' && prev === 'watchlist')) {
          await clearInteraction(movie.tmdb_id, movie.title_pl, prev);
          el.classList.add('removing');
          setTimeout(() => refreshActiveView(), 160);
          return;
        }
        await setInteraction(movie.tmdb_id, act, movie.title_pl, prev);
        if (mode === 'discover' && act !== 'watchlist') {
          el.classList.add('removing');
          setTimeout(() => refreshActiveView(), 160);
        } else {
          await refreshActiveView();
        }
      });
    });
  }

  return el;
}

async function setInteraction(tmdbId, status, title, prevStatus = null) {
  await apiJson(`/api/interactions/${tmdbId}`, {
    method: 'POST',
    body: JSON.stringify({ status }),
  });
  appState.detailCache.delete(Number(tmdbId));
  await loadMeta();
  showToast(`${title} — ${STATUS_LABELS[status]}`, { tmdbId, prevStatus });
}

async function clearInteraction(tmdbId, title, prevStatus = null) {
  await apiJson(`/api/interactions/${tmdbId}`, { method: 'DELETE' });
  appState.detailCache.delete(Number(tmdbId));
  await loadMeta();
  showToast(`Przywrócono: ${title}`, prevStatus ? { tmdbId, prevStatus } : null);
}

const PAGE_SIZE = 42;

function rememberMovieInPool(movie) {
  if (!movie || !movie.tmdb_id) return;
  appState.moviePoolById.set(Number(movie.tmdb_id), movie);
  if (appState.moviePoolById.size > 250) {
    const oldest = appState.moviePoolById.keys().next().value;
    appState.moviePoolById.delete(oldest);
  }
}

async function loadDiscover(append = false) {
  if (append && appState.discoverLoadingMore) return;
  const grid = $('#movie-grid');
  const loadMoreWrap = $('#load-more-wrap');
  const loadMoreBtn = $('#btn-load-more');

  if (!append) {
    if (appState.discoverAbortCtrl) {
      appState.discoverAbortCtrl.abort();
    }
    appState.discoverAbortCtrl = new AbortController();
    appState.discoverOffset = 0;
    appState.discoverItemsById.clear();
    appState.lastFocusedDiscoverId = null;
    setTvToolbarHidden(false);
    const wrap = $('#view-discover .catalog-wrap');
    if (wrap) wrap.scrollTop = 0;
    loadMoreWrap.classList.add('hidden');
    renderGridSkeleton(grid, 14);
  } else {
    appState.discoverLoadingMore = true;
    loadMoreBtn.disabled = true;
  }

  const params = new URLSearchParams();
  params.set('preset', appState.preset);
  if (appState.mediaType !== 'all') {
    params.set('media_type', appState.mediaType);
  }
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
  params.set('limit', String(PAGE_SIZE));
  params.set('offset', String(appState.discoverOffset));

  const signal = !append ? appState.discoverAbortCtrl.signal : undefined;
  let data;
  try {
    data = await apiJson(`/api/discover?${params.toString()}`, signal ? { signal } : {});
  } catch (err) {
    if (err?.name === 'AbortError') return;
    throw err;
  } finally {
    if (append) appState.discoverLoadingMore = false;
    loadMoreBtn.disabled = false;
  }

  if (!append) {
    grid.innerHTML = '';
  }

  if (data.needs_calibration) {
    updateTvSpotlight(null);
    loadMoreWrap.classList.add('hidden');
    const remaining = data.min_loved - data.loved_count;
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Zaznacz ${remaining === 1 ? 'jeszcze 1 tytuł' : `jeszcze ${remaining} tytuły`} jako świetne</h3>
        <p>Polecenia powstają na podstawie tytułów, które lubisz. Masz ${data.loved_count} z ${data.min_loved}.</p>
        <button class="btn-primary" id="btn-start-calibration" type="button">Rozpocznij kalibrację</button>
      </div>
    `;
    $('#btn-start-calibration')?.addEventListener('click', () => switchView('triage'));
    return;
  }

  if (!append && !data.items.length) {
    updateTvSpotlight(null);
    loadMoreWrap.classList.add('hidden');
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Brak pasujących tytułów</h3>
        <p>Zmień wybrane filtry, aby zobaczyć dostępne filmy i seriale.</p>
        <button class="btn-primary" id="btn-empty-reset" type="button">Wyczyść filtry</button>
      </div>
    `;
    $('#btn-empty-reset')?.addEventListener('click', resetAllFilters);
    return;
  }

  const frag = document.createDocumentFragment();
  data.items.forEach((m, i) => {
    appState.discoverItemsById.set(m.tmdb_id, m);
    rememberMovieInPool(m);
    frag.appendChild(buildFilmItem(m, 'discover', !append && i < 12));
  });
  grid.appendChild(frag);

  if (!append) {
    appState.gridAnimToggle = !appState.gridAnimToggle;
    grid.classList.toggle('anim-a', appState.gridAnimToggle);
    grid.classList.toggle('anim-b', !appState.gridAnimToggle);
  }

  if (!append && data.items.length > 0) {
    updateTvSpotlight(data.items[0]);
  }

  appState.discoverOffset += data.items.length;
  appState.discoverHasMore = Boolean(data.has_more);
  loadMoreWrap.classList.toggle('hidden', !appState.discoverHasMore);
}

/* KALIBRACJA (JASNY POSTEP + ZATRZYMANIE PO 3/3) */
function updateTriageProgress() {
  const loved = appState.meta?.interactions.loved ?? 0;
  const minLoved = appState.meta?.min_loved ?? 3;
  const pct = Math.min(100, Math.round((loved / Math.max(minLoved, 1)) * 100));
  const label = $('#triage-progress-label');
  const fill = $('#triage-progress-fill');
  const finishBtn = $('#btn-finish-triage');
  if (!label || !fill) return;

  if (loved < minLoved) {
    label.textContent = `Oznacz ${minLoved} świetne tytuły: ${loved} / ${minLoved}`;
    finishBtn?.classList.add('hidden');
  } else {
    label.textContent = `Profil gotowy (${loved} ulubionych) — możesz zakończyć w dowolnym momencie`;
    finishBtn?.classList.remove('hidden');
  }
  fill.style.width = `${pct}%`;
}

async function loadTriage() {
  appState.triageMilestonePaused = false;
  updateTriageProgress();
  const params = new URLSearchParams();
  if (appState.selectedProviders.size > 0) {
    params.set('providers', Array.from(appState.selectedProviders).join(','));
  }
  if (appState.mediaType !== 'all') {
    params.set('media_type', appState.mediaType);
  }
  params.set('limit', '40');
  const data = await apiJson(`/api/triage?${params.toString()}`);
  appState.triageQueue = data.items;
  appState.triageIndex = 0;
  renderTriageCard();
}

function renderTriageMilestone() {
  const stage = $('#triage-stage');
  const controls = $('#triage-controls');
  const loved = appState.meta?.interactions.loved ?? 3;
  controls.classList.add('hidden');
  stage.innerHTML = `
    <div class="triage-milestone">
      <h2>Profil gustu jest gotowy</h2>
      <p>Masz już ${loved} świetne tytuły. Zakładka Dla Ciebie została odblokowana i dopasowana do Twojego gustu.</p>
      <div class="triage-milestone-actions">
        <button class="btn-primary" id="btn-milestone-go" type="button">Zobacz polecenia Dla Ciebie</button>
        <button class="btn-ghost" id="btn-milestone-more" type="button">Oceń jeszcze kilka tytułów</button>
      </div>
    </div>
  `;
  const goBtn = $('#btn-milestone-go');
  goBtn?.addEventListener('click', () => switchView('discover', 'for_you'));
  $('#btn-milestone-more')?.addEventListener('click', () => {
    appState.triageMilestonePaused = false;
    renderTriageCard();
  });
  goBtn?.focus();
}

function renderTriageCard() {
  const stage = $('#triage-stage');
  const controls = $('#triage-controls');
  updateTriageProgress();

  if (appState.triageMilestonePaused) {
    renderTriageMilestone();
    return;
  }

  const movie = appState.triageQueue[appState.triageIndex];
  if (!movie) {
    controls.classList.add('hidden');
    stage.innerHTML = `
      <div class="triage-milestone">
        <h2>Kalibracja zakończona</h2>
        <p>Twoje oceny zostały uwzględnione w rekomendacjach.</p>
        <div class="triage-milestone-actions">
          <button class="btn-primary" id="btn-go-for-you" type="button">Przejdź do katalogu</button>
        </div>
      </div>
    `;
    const btn = $('#btn-go-for-you');
    btn?.addEventListener('click', () => switchView('discover', 'for_you'));
    btn?.focus();
    return;
  }

  controls.classList.remove('hidden');
  const creditLabel = movie.media_type === 'tv' ? 'Twórcy' : 'Reżyseria';
  stage.innerHTML = `
    <div class="triage-card">
      <div class="triage-poster">${posterMarkup(movie, 'w500', true)}</div>
      <div>
        <div class="meta-row">
          ${metaSpansHtml(movie, true)}
          ${(movie.genres || []).slice(0, 3).map((g) => `<span>${esc(g)}</span>`).join('')}
        </div>
        <h2 class="triage-title">${esc(movie.title_pl)}</h2>
        ${movie.original_title && movie.original_title !== movie.title_pl ? `<div class="triage-orig">${esc(movie.original_title)}</div>` : ''}
        <div class="triage-credits">
          ${movie.director ? `<div>${creditLabel}: ${esc(movie.director)}</div>` : ''}
          ${movie.cast?.length ? `<div>Obsada: ${esc(movie.cast.slice(0, 3).join(', '))}</div>` : ''}
        </div>
        <p class="triage-overview">${esc(movie.overview_pl || 'Brak opisu po polsku.')}</p>
      </div>
    </div>
  `;
}

async function handleTriageAction(action) {
  if (appState.triageMilestonePaused) return;
  const movie = appState.triageQueue[appState.triageIndex];
  if (!movie) return;

  const lovedBefore = appState.meta?.interactions.loved ?? 0;
  const minLoved = appState.meta?.min_loved ?? 3;

  if (action !== 'skip') {
    await setInteraction(movie.tmdb_id, action, movie.title_pl, null);
  }
  appState.triageIndex += 1;

  const lovedAfter = appState.meta?.interactions.loved ?? 0;
  if (action === 'loved' && lovedBefore < minLoved && lovedAfter >= minLoved) {
    appState.triageMilestonePaused = true;
    renderTriageMilestone();
    return;
  }

  renderTriageCard();
}

/* DEDYKOWANY EKRAN SZUKAJ (PRIME VIDEO: MIKRO KLAWIATURA + PIGUŁKI + WYNIKI) */
function renderMicroKeyboard() {
  const grid = $('#micro-kbd');
  if (!grid || grid.children.length) return;
  grid.innerHTML = MICRO_KBD_KEYS.map(
    (ch) => `<button class="kbd-key" data-key="${ch}" type="button">${ch}</button>`
  ).join('');
}

function setSearchValue(rawVal, immediate = false) {
  const cleanRaw = String(rawVal || '').slice(0, 64);
  const trimmed = cleanRaw.trim();
  const tvInput = $('#tv-search-input');
  if (tvInput && tvInput.value !== cleanRaw) {
    tvInput.value = cleanRaw;
  }
  $('#vibe-input').value = trimmed;
  $('#btn-clear-search').classList.toggle('hidden', !trimmed);
  appState.query = trimmed;
  updateResetButton();
  syncUrlState();

  clearTimeout(appState.searchDebounceTimer);
  if (appState.view !== 'search') return;
  if (immediate) {
    loadSearchView();
  } else {
    appState.searchDebounceTimer = setTimeout(loadSearchView, 140);
  }
}

function handleMicroKey(key) {
  const tvInput = $('#tv-search-input');
  const cur = tvInput ? tvInput.value : appState.query;
  let next = cur;
  if (key === 'BACKSPACE') {
    next = cur.slice(0, -1);
  } else if (key === 'CLEAR') {
    next = '';
  } else if (key === ' ') {
    if (cur && !cur.endsWith(' ')) {
      next = `${cur} `;
    }
  } else {
    next = `${cur}${key}`;
  }
  if (next === cur) return;
  setSearchValue(next, key === 'CLEAR');
}

function renderSearchSuggestions(suggestions) {
  const box = $('#search-suggestions');
  if (!box) return;
  const currentNorm = appState.query.toLowerCase();
  box.innerHTML = (suggestions || [])
    .map((label) => {
      const isActive = label.toLowerCase() === currentNorm;
      return `<button class="suggest-pill ${isActive ? 'active' : ''}" data-suggest="${esc(label)}" type="button">${esc(label)}</button>`;
    })
    .join('');

  box.querySelectorAll('.suggest-pill').forEach((pill) => {
    pill.addEventListener('click', () => {
      const val = pill.dataset.suggest || '';
      setSearchValue(val, true);
    });
  });
}

async function loadSearchView() {
  renderMicroKeyboard();
  const grid = $('#search-results-grid');
  const heading = $('#search-results-heading');
  if (!grid || !heading) return;

  const seq = ++appState.searchRequestSeq;
  const q = appState.query;

  const tvInput = $('#tv-search-input');
  if (tvInput && document.activeElement !== tvInput && tvInput.value.trim() !== q) {
    tvInput.value = q;
  }

  heading.textContent = q ? `Wyniki dla „${q}”` : 'Popularne tytuły';
  renderGridSkeleton(grid, 10);

  const suggestParams = new URLSearchParams();
  suggestParams.set('query', q);
  suggestParams.set('limit', '8');

  const discoverParams = new URLSearchParams();
  discoverParams.set('preset', 'top_unwatched');
  if (q) {
    discoverParams.set('query', q);
    discoverParams.set('include_interacted', 'true');
  }
  discoverParams.set('limit', '24');

  const [suggestData, resultsData] = await Promise.all([
    apiJson(`/api/search/suggest?${suggestParams.toString()}`),
    apiJson(`/api/discover?${discoverParams.toString()}`),
  ]);

  if (seq !== appState.searchRequestSeq) return;

  renderSearchSuggestions(suggestData.suggestions || []);

  grid.innerHTML = '';
  const items = resultsData.items || [];
  if (!items.length) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Brak wyników dla „${esc(q)}”</h3>
        <p>Spróbuj wpisać fragment tytułu, nazwisko reżysera lub wybierz jedną z podpowiedzi powyżej.</p>
        <button class="btn-primary" id="btn-search-clear-empty" type="button">Wyczyść wyszukiwanie</button>
      </div>
    `;
    $('#btn-search-clear-empty')?.addEventListener('click', () => {
      setSearchValue('', true);
      focusActiveViewMain();
    });
    return;
  }

  const frag = document.createDocumentFragment();
  items.forEach((m, i) => {
    rememberMovieInPool(m);
    frag.appendChild(buildFilmItem(m, 'search', i < 10));
  });
  grid.appendChild(frag);
}

/* WATCHLIST & HISTORY */
async function loadWatchlist() {
  const grid = $('#watchlist-grid');
  renderGridSkeleton(grid, 6);
  const data = await apiJson('/api/library?status=watchlist');
  grid.innerHTML = '';
  if (!data.items.length) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Lista jest pusta</h3>
        <p>Zapisuj interesujące filmy i seriale z katalogu, aby mieć je pod ręką na wieczorny seans.</p>
        <button class="btn-primary" id="btn-wl-discover" type="button">Przeglądaj katalog</button>
      </div>
    `;
    $('#btn-wl-discover')?.addEventListener('click', () => switchView('discover'));
    return;
  }
  const frag = document.createDocumentFragment();
  data.items.forEach((m) => {
    rememberMovieInPool(m);
    frag.appendChild(buildFilmItem(m, 'watchlist'));
  });
  grid.appendChild(frag);
}

async function loadHistory() {
  const grid = $('#history-grid');
  renderGridSkeleton(grid, 6);
  const st =
    appState.historyFilter === 'all'
      ? 'loved,watched_ok,disliked,hidden'
      : appState.historyFilter;
  const data = await apiJson(`/api/library?status=${encodeURIComponent(st)}`);
  grid.innerHTML = '';
  if (!data.items.length) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>Brak ocenionych tytułów</h3>
        <p>Oceń znane filmy i seriale, aby ukryć obejrzane i dopasować rekomendacje do swojego gustu.</p>
        <button class="btn-primary" id="btn-hist-calibrate" type="button">Rozpocznij kalibrację</button>
      </div>
    `;
    $('#btn-hist-calibrate')?.addEventListener('click', () => switchView('triage'));
    return;
  }
  const frag = document.createDocumentFragment();
  data.items.forEach((m) => {
    rememberMovieInPool(m);
    frag.appendChild(buildFilmItem(m, 'history'));
  });
  grid.appendChild(frag);
}

/* DETAIL MODAL — NATYCHMIASTOWE OTWARCIE Z CACHE + HYDRACJA LINKÓW I PODOBNYCH W TLE */
function buildWatchLinksMarkup(m) {
  const providerLinks = m.provider_links || [];
  const titleAttr = esc(m.title_pl || m.original_title || '');
  const linksHtml = providerLinks
    .map(
      (l) => `
      <a class="watch-link" href="${esc(l.url)}" data-tv-url="${esc(l.tv_url || l.url)}" data-web-url="${esc(l.url)}" data-provider="${esc(l.slug)}" data-mon="${esc(l.monetization || '')}" data-title="${titleAttr}" target="_blank" rel="noopener">
        ${ICONS.play}
        <span>${esc(l.label)}</span>
        <small>${esc(l.monetization_label)}</small>
      </a>
    `
    )
    .join('');

  const extLinks = [
    m.imdb_rating
      ? `<span class="watch-badge" aria-label="Ocena IMDb ${esc(fmtRating(m.imdb_rating))}"><span>IMDb</span><small>${esc(fmtRating(m.imdb_rating))}</small></span>`
      : '',
    `<a class="watch-link secondary-link" href="${esc(m.tmdb_url)}" data-tv-url="${esc(m.tmdb_url)}" data-web-url="${esc(m.tmdb_url)}" data-provider="tmdb" target="_blank" rel="noopener"><span>TMDB</span></a>`,
  ].join('');
  return linksHtml + extLinks;
}

function buildSimilarCardsMarkup(similarList) {
  return (similarList || [])
    .map(
      (s) => `
      <div class="similar-item" tabindex="0" role="button" data-sim-id="${s.tmdb_id}">
        <div class="similar-poster">${posterMarkup(s, 'w185', false)}</div>
        <div class="similar-title">${esc(s.title_pl)}</div>
        <div class="meta-row">
          ${s.release_year ? `<span>${esc(s.release_year)}</span>` : ''}
          ${fmtRating(s.primary_rating) ? `<span class="meta-rating">${esc(fmtRating(s.primary_rating))}</span>` : ''}
        </div>
      </div>
    `
    )
    .join('');
}

function bindSimilarCardEvents(container, detailSheet) {
  container.querySelectorAll('[data-sim-id]').forEach((card) => {
    card.addEventListener('focus', () => {
      if (appState.tvMode && detailSheet) {
        smoothScrollTo(detailSheet, detailSheet.scrollHeight, 170);
      }
    });
    card.addEventListener('click', () => openDetail(Number(card.dataset.simId)));
    card.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' || ev.key === ' ') {
        ev.preventDefault();
        openDetail(Number(card.dataset.simId));
      }
    });
  });
}

function renderDetailModalContent(m, similarList, isHydrating = false) {
  const cur = m.interaction || '';
  const isTv = m.media_type === 'tv';
  const bannerSize = appState.tvMode ? 'w780' : 'w1280';
  const bannerUrl = m.backdrop_path
    ? `https://image.tmdb.org/t/p/${bannerSize}${m.backdrop_path}`
    : '';
  const providerLinks = m.provider_links || [];
  const creditLabel = isTv ? 'Twórcy' : 'Reżyseria';

  let similarBlock = '';
  if (isHydrating) {
    const skels = Array.from({ length: 6 })
      .map(() => '<div class="similar-skel" aria-hidden="true"></div>')
      .join('');
    similarBlock = `
      <div class="similar-section" id="detail-similar-section">
        <h3>Podobne w katalogu</h3>
        <div class="similar-grid">${skels}</div>
      </div>`;
  } else if (similarList && similarList.length) {
    similarBlock = `
      <div class="similar-section" id="detail-similar-section">
        <h3>Podobne w katalogu</h3>
        <div class="similar-grid">${buildSimilarCardsMarkup(similarList)}</div>
      </div>`;
  }

  $('#detail-content').innerHTML = `
    <div class="detail-hero">
      ${bannerUrl ? `<div class="detail-hero-bg" style="background-image:url('${esc(bannerUrl)}')"></div>` : ''}
      <div class="detail-body">
        <div class="detail-top">
          <div class="detail-poster">${posterMarkup(m, 'w500', true)}</div>
          <div>
            <div class="meta-row">
              ${metaSpansHtml(m, true)}
              ${m.genres?.length ? `<span>${esc(m.genres.slice(0, 3).join(', '))}</span>` : ''}
            </div>
            <div class="detail-title-row">
              <h2 class="detail-title" id="detail-title">${esc(m.title_pl)}</h2>
              ${isTv ? '<span class="type-tag">Serial</span>' : ''}
            </div>
            ${m.original_title && m.original_title !== m.title_pl ? `<div class="triage-orig">${esc(m.original_title)}</div>` : ''}

            <div class="detail-watch-block">
              <span class="detail-section-label">${providerLinks.length ? 'Oglądaj na' : 'Więcej informacji'}</span>
              <div class="detail-links" id="detail-links">${buildWatchLinksMarkup(m)}</div>
            </div>

            <div class="detail-actions">
              <button class="detail-act-btn ${cur === 'loved' ? 'active' : ''}" data-dact="loved" type="button" title="Podobał mi się — buduje polecenia">${ICONS.heart}<span>Świetny</span></button>
              <button class="detail-act-btn ${cur === 'watched_ok' ? 'active' : ''}" data-dact="watched_ok" type="button" title="Obejrzany, bez szału">${ICONS.check}<span>Średni</span></button>
              <button class="detail-act-btn ${cur === 'disliked' ? 'active' : ''}" data-dact="disliked" type="button" title="Nie podobał mi się — odsuwa podobne">${ICONS.thumbDown}<span>Słaby</span></button>
              <button class="detail-act-btn ${cur === 'watchlist' ? 'active' : ''}" data-dact="watchlist" type="button" title="Zapisz na później">${ICONS.bookmark}<span>Na później</span></button>
              <button class="detail-act-btn ${cur === 'hidden' ? 'active' : ''}" data-dact="hidden" type="button" title="Nie oglądałem i nie chcę oglądać">${ICONS.eyeOff}<span>Nie interesuje</span></button>
              ${cur ? `<button class="detail-act-btn" data-dact="clear" type="button">${ICONS.undo}<span>Przywróć</span></button>` : ''}
            </div>

            <p class="detail-overview" id="detail-overview">${esc(m.overview_pl || 'Brak opisu po polsku.')}</p>
            <div class="detail-credits" id="detail-credits">
              ${m.director ? `<div><strong>${creditLabel}:</strong> ${esc(m.director)}</div>` : ''}
              ${m.cast?.length ? `<div><strong>Obsada:</strong> ${esc(m.cast.slice(0, 6).join(', '))}</div>` : ''}
            </div>
          </div>
        </div>
        ${similarBlock}
      </div>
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

  $('#detail-content').querySelectorAll('a.watch-link').forEach((a) => {
    a.addEventListener('click', (ev) => {
      if (window.KadrTV) {
        ev.preventDefault();
        const tvUrl = a.dataset.tvUrl || a.href;
        const webUrl = a.dataset.webUrl || a.href;
        const provider = a.dataset.provider || '';
        const title = a.dataset.title || '';
        if (typeof window.KadrTV.openExternalWithTitle === 'function') {
          window.KadrTV.openExternalWithTitle(tvUrl, webUrl, provider, title);
        } else if (typeof window.KadrTV.openExternal === 'function') {
          window.KadrTV.openExternal(tvUrl, webUrl, provider);
        }
      }
    });
  });

  const detailSheet = $('#detail-modal .detail-sheet');
  if (detailSheet) detailSheet.scrollTop = 0;

  if (!isHydrating && similarList?.length) {
    bindSimilarCardEvents($('#detail-content'), detailSheet);
  }

  if (appState.tvMode && detailSheet) {
    $('#detail-content')
      .querySelectorAll('a.watch-link, .detail-act-btn')
      .forEach((btn) => {
        btn.addEventListener('focus', () => {
          if (detailSheet.scrollTop > 0) smoothScrollTo(detailSheet, 0, 160);
        });
      });
  }
}

async function openDetail(tmdbId) {
  const id = Number(tmdbId);
  appState.activeDetailId = id;

  // 1. Sprawdź 5-minutowy cache szczegółów (0ms otwarcia!)
  const cachedDetail = appState.detailCache.get(id);
  if (cachedDetail && Date.now() - cachedDetail.ts < 5 * 60 * 1000) {
    renderDetailModalContent(cachedDetail.data.movie, cachedDetail.data.similar || [], false);
    openModal('#detail-modal', '#detail-content a.watch-link, #detail-content .detail-act-btn, #btn-close-detail');
    return;
  }

  // 2. Jeśli znamy film z katalogu, pokaż modal NATYCHMIAST (<16ms) i dociągnij deep-linki + podobne w tle!
  const preview = appState.discoverItemsById.get(id) || appState.moviePoolById.get(id);
  if (preview) {
    renderDetailModalContent(preview, [], true);
    openModal('#detail-modal', '#detail-content a.watch-link, #detail-content .detail-act-btn, #btn-close-detail');
  }

  const data = await apiJson(`/api/movies/${id}`);
  appState.detailCache.set(id, { data, ts: Date.now() });
  if (appState.detailCache.size > 30) {
    const oldest = appState.detailCache.keys().next().value;
    appState.detailCache.delete(oldest);
  }
  (data.similar || []).forEach(rememberMovieInPool);

  // Jeśli w międzyczasie użytkownik zamknął modal lub otworzył inny film — nie nadpisuj!
  if (appState.activeDetailId !== id) return;
  if (preview && $('#detail-modal').classList.contains('hidden')) return;

  if (!preview) {
    renderDetailModalContent(data.movie, data.similar || [], false);
    openModal('#detail-modal', '#detail-content a.watch-link, #detail-content .detail-act-btn, #btn-close-detail');
    return;
  }

  // Bezszwowa hydracja linków bezpośrednich (bez utraty fokusu!) i sekcji Podobne
  const updatedLinks = data.movie.provider_links || [];
  $('#detail-links')?.querySelectorAll('a.watch-link').forEach((a) => {
    const slug = a.dataset.provider;
    const mon = a.dataset.mon;
    const match = updatedLinks.find((l) => l.slug === slug && (!mon || l.monetization === mon));
    if (match) {
      a.href = match.url;
      a.dataset.tvUrl = match.tv_url || match.url;
      a.dataset.webUrl = match.url;
    }
  });

  const creditsEl = $('#detail-credits');
  if (creditsEl && !creditsEl.textContent.trim()) {
    const m = data.movie;
    const creditLabel = m.media_type === 'tv' ? 'Twórcy' : 'Reżyseria';
    creditsEl.innerHTML =
      (m.director ? `<div><strong>${creditLabel}:</strong> ${esc(m.director)}</div>` : '') +
      (m.cast?.length ? `<div><strong>Obsada:</strong> ${esc(m.cast.slice(0, 6).join(', '))}</div>` : '');
  }

  const simSection = $('#detail-similar-section');
  const detailSheet = $('#detail-modal .detail-sheet');
  if (simSection) {
    const similar = data.similar || [];
    if (!similar.length) {
      simSection.remove();
    } else {
      simSection.innerHTML = `
        <h3>Podobne w katalogu</h3>
        <div class="similar-grid">${buildSimilarCardsMarkup(similar)}</div>
      `;
      bindSimilarCardEvents(simSection, detailSheet);
    }
  }
}

function openModal(sel, focusSelector = null) {
  const modal = $(sel);
  if (modal._closeTimer) {
    clearTimeout(modal._closeTimer);
    modal._closeTimer = null;
  }
  modal.classList.remove('closing');
  if (modal.classList.contains('hidden')) {
    appState.lastFocusBeforeModal = document.activeElement;
  }
  modal.classList.remove('hidden');
  if (focusSelector) {
    const target = modal.querySelector(focusSelector);
    if (target) target.focus({ preventScroll: true });
  }
}

function closeModal(sel) {
  const modal = $(sel);
  if (modal.classList.contains('hidden') || modal.classList.contains('closing')) return;
  if (sel === '#detail-modal') {
    appState.activeDetailId = null;
  }
  const prev = appState.lastFocusBeforeModal;
  appState.lastFocusBeforeModal = null;

  modal.classList.add('closing');
  modal._closeTimer = setTimeout(() => {
    modal._closeTimer = null;
    modal.classList.remove('closing');
    modal.classList.add('hidden');
    if (prev && document.contains(prev) && typeof prev.focus === 'function') {
      prev.focus({ preventScroll: true });
    }
  }, 130);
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
        `Zsynchronizowano ${Number(status.last_result.total_unique_movies).toLocaleString('pl-PL')} tytułów`
      );
    }
  }
}

async function refreshActiveView() {
  if (appState.view === 'discover') await loadDiscover();
  else if (appState.view === 'search') await loadSearchView();
  else if (appState.view === 'triage') await loadTriage();
  else if (appState.view === 'watchlist') await loadWatchlist();
  else if (appState.view === 'history') await loadHistory();
}

function focusActiveViewMain() {
  if (appState.view === 'discover') {
    const target =
      $('#movie-grid .film-item') ||
      $('#btn-start-calibration') ||
      $('#btn-empty-reset') ||
      $('.preset-tab.active');
    target?.focus();
    return;
  }
  if (appState.view === 'search') {
    const target = appState.tvMode
      ? $('#micro-kbd .kbd-key') || $('#search-suggestions .suggest-pill')
      : $('#tv-search-input') || $('#micro-kbd .kbd-key');
    target?.focus();
    return;
  }
  if (appState.view === 'triage') {
    const target =
      $('#btn-milestone-go') ||
      $('#btn-go-for-you') ||
      $('#triage-controls .triage-btn');
    target?.focus();
    return;
  }
  if (appState.view === 'watchlist') {
    const target = $('#watchlist-grid .film-item') || $('#btn-wl-discover');
    target?.focus();
    return;
  }
  if (appState.view === 'history') {
    const target =
      $('#history-grid .film-item') ||
      $('#btn-hist-calibrate') ||
      $('#history-filter-group .seg-btn.active');
    target?.focus();
  }
}

async function switchView(viewName, presetOverride = null) {
  const fromRail = Boolean(document.activeElement?.closest('.side-rail'));
  if (fromRail && typeof document.activeElement.blur === 'function') {
    document.activeElement.blur();
  }

  // Wyjście z ekranu Szukaj czyści zapytanie, żeby nie filtrowało pozostałych widoków
  if (appState.view === 'search' && viewName !== 'search' && appState.query) {
    clearTimeout(appState.searchDebounceTimer);
    appState.query = '';
    appState.tvSearchOpen = false;
    const tvIn = $('#tv-search-input');
    if (tvIn) tvIn.value = '';
  }

  appState.view = viewName;
  if (presetOverride) {
    appState.preset = presetOverride;
  }
  applyControlsFromState();
  syncUrlState();
  if (!appState.meta) {
    await Promise.all([loadMeta(), refreshActiveView()]);
  } else {
    await refreshActiveView();
  }

  if (fromRail || appState.tvMode) {
    focusActiveViewMain();
  }
}

function resetAllFilters() {
  appState.selectedProviders.clear();
  appState.monetization = 'all';
  appState.mediaType = 'all';
  appState.genre = '';
  appState.minRating = '';
  appState.maxRuntime = '';
  appState.query = '';
  $('#filter-genre').value = '';
  applyControlsFromState();
  if (appState.meta) renderProviderPopover(appState.meta.providers);
  syncUrlState();
  loadDiscover();
}

function bindEvents() {
  $('#brand-home').addEventListener('click', () => switchView('discover', 'for_you'));
  $('#mobile-brand-home')?.addEventListener('click', () => switchView('discover', 'for_you'));
  $$('.nav-btn').forEach((btn) => btn.addEventListener('click', () => switchView(btn.dataset.view)));

  $('.search-left')?.addEventListener('click', (e) => {
    const keyBtn = e.target.closest('.kbd-key[data-key]');
    if (!keyBtn) return;
    handleMicroKey(keyBtn.dataset.key);
  });

  $('#tv-search-input')?.addEventListener('input', (e) => {
    setSearchValue(e.target.value, false);
  });

  $('#btn-toggle-filters')?.addEventListener('click', async () => {
    const railBtn = $('#btn-toggle-filters');
    if (document.activeElement?.closest('.side-rail')) {
      document.activeElement.blur();
    }
    if (appState.view !== 'discover') {
      await switchView('discover');
    }
    appState.tvFiltersOpen = !appState.tvFiltersOpen;
    $('#toolbar-filters').classList.toggle('tv-open', appState.tvFiltersOpen);
    $('#view-discover .toolbar')?.classList.toggle('tv-filters-active', appState.tvFiltersOpen);
    railBtn?.classList.toggle('active', appState.tvFiltersOpen);
    if (appState.tvFiltersOpen) {
      setTvToolbarHidden(false);
      focusElementClean($('#btn-provider-menu'), true);
    } else if (appState.tvMode) {
      focusActiveViewMain();
      if (document.activeElement?.closest('.side-rail')) {
        document.activeElement.blur();
      }
    }
  });

  $('#btn-finish-triage')?.addEventListener('click', () => switchView('discover', 'for_you'));

  $$('.preset-tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      appState.preset = tab.dataset.preset;
      $$('.preset-tab').forEach((t) => t.classList.toggle('active', t === tab));
      syncUrlState();
      loadDiscover();
    });
  });

  $('#media-type-group').querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.mediaType = btn.dataset.media;
      applyControlsFromState();
      syncUrlState();
      loadDiscover();
    });
  });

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

  $('#btn-prov-clear').addEventListener('click', () => {
    appState.selectedProviders.clear();
    renderProviderPopover(appState.meta.providers);
    updateResetButton();
    syncUrlState();
    loadDiscover();
  });

  let searchDebounce = null;
  $('#vibe-input').addEventListener('input', (e) => {
    appState.query = e.target.value.trim();
    $('#btn-clear-search').classList.toggle('hidden', !appState.query);
    updateResetButton();
    syncUrlState();
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(loadDiscover, 200);
  });

  $('#btn-clear-search').addEventListener('click', () => {
    $('#vibe-input').value = '';
    appState.query = '';
    $('#btn-clear-search').classList.add('hidden');
    updateResetButton();
    syncUrlState();
    loadDiscover();
  });

  $('#monetization-group').querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.monetization = btn.dataset.mon;
      $('#monetization-group')
        .querySelectorAll('.seg-btn')
        .forEach((b) => b.classList.toggle('active', b === btn));
      updateResetButton();
      syncUrlState();
      loadDiscover();
    });
  });

  $('#filter-genre').addEventListener('change', (e) => {
    appState.genre = e.target.value;
    e.target.classList.toggle('has-filter', Boolean(appState.genre));
    updateResetButton();
    syncUrlState();
    loadDiscover();
  });

  $('#filter-rating').addEventListener('change', (e) => {
    appState.minRating = e.target.value;
    e.target.classList.toggle('has-filter', Boolean(appState.minRating));
    updateResetButton();
    syncUrlState();
    loadDiscover();
  });

  $('#filter-runtime').addEventListener('change', (e) => {
    appState.maxRuntime = e.target.value;
    e.target.classList.toggle('has-filter', Boolean(appState.maxRuntime));
    updateResetButton();
    syncUrlState();
    loadDiscover();
  });

  $('#btn-reset-filters').addEventListener('click', resetAllFilters);
  $('#btn-load-more').addEventListener('click', () => loadDiscover(true));

  $$('.triage-btn').forEach((btn) => {
    btn.addEventListener('click', () => handleTriageAction(btn.dataset.action));
  });

  document.addEventListener('keydown', (e) => {
    const isInput = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName);
    const isBackKey =
      e.key === 'Escape' ||
      e.key === 'GoBack' ||
      e.key === 'BrowserBack' ||
      (e.key === 'Backspace' && !isInput);

    if (isBackKey) {
      if (window.kadrHandleBack()) {
        e.preventDefault();
      }
      return;
    }

    if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
      if (isInput && document.activeElement?.tagName === 'SELECT') return;
      if (isInput && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) return;
      if (moveSpatialFocus(e.key)) {
        e.preventDefault();
      }
      return;
    }

    if (!$('#auth-screen').classList.contains('hidden')) return;
    if (appState.view !== 'triage' || appState.triageMilestonePaused) return;
    if (isInput) return;
    if (!$('#detail-modal').classList.contains('hidden')) return;
    if (!$('#sync-modal').classList.contains('hidden')) return;
    if (!$('#pair-tv-modal').classList.contains('hidden')) return;

    const map = {
      '1': 'loved',
      '2': 'watched_ok',
      '3': 'disliked',
      '4': 'watchlist',
    };
    const act = map[e.key] || (e.key === ' ' && !document.activeElement?.classList.contains('triage-btn') ? 'skip' : null);
    if (act) {
      e.preventDefault();
      handleTriageAction(act);
    }
  });

  $('#history-filter-group').querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.historyFilter = btn.dataset.hstatus;
      $('#history-filter-group')
        .querySelectorAll('.seg-btn')
        .forEach((b) => b.classList.toggle('active', b === btn));
      syncUrlState();
      loadHistory();
    });
  });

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

  $('#btn-close-detail').addEventListener('click', () => closeModal('#detail-modal'));
  $('#detail-modal').addEventListener('click', (e) => {
    if (e.target.id === 'detail-modal') closeModal('#detail-modal');
  });

  $('#btn-open-sync').addEventListener('click', () => {
    $('#sync-error').classList.add('hidden');
    openModal('#sync-modal', '#tmdb-token-input');
  });
  $('#btn-close-sync').addEventListener('click', () => closeModal('#sync-modal'));
  $('#sync-modal').addEventListener('click', (e) => {
    if (e.target.id === 'sync-modal') closeModal('#sync-modal');
  });

  $('#btn-toggle-tv').addEventListener('click', () => setTvMode(!appState.tvMode, true));

  $('#btn-open-pair-tv').addEventListener('click', () => {
    $('#pair-tv-error').classList.add('hidden');
    $('#pair-tv-input').value = '';
    openModal('#pair-tv-modal', '#pair-tv-input');
  });
  $('#btn-close-pair-tv').addEventListener('click', () => closeModal('#pair-tv-modal'));
  $('#pair-tv-modal').addEventListener('click', (e) => {
    if (e.target.id === 'pair-tv-modal') closeModal('#pair-tv-modal');
  });

  $('#pair-tv-input').addEventListener('input', (e) => {
    const input = e.target;
    const caret = input.selectionStart ?? input.value.length;
    const alnumBefore = input.value.slice(0, caret).replace(/[^a-zA-Z0-9]/g, '').length;
    const clean = input.value.replace(/[^a-zA-Z0-9]/g, '').toUpperCase().slice(0, 6);
    const formatted = clean.length > 3 ? `${clean.slice(0, 3)}-${clean.slice(3)}` : clean;
    if (input.value !== formatted) {
      input.value = formatted;
      const nextPos = Math.min(formatted.length, alnumBefore > 3 ? alnumBefore + 1 : alnumBefore);
      try {
        input.setSelectionRange(nextPos, nextPos);
      } catch (_) {}
    }
  });

  $('#pair-tv-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errBox = $('#pair-tv-error');
    errBox.classList.add('hidden');
    const code = $('#pair-tv-input').value.trim();
    if (!code) return;
    $('#btn-approve-tv').disabled = true;
    try {
      await apiJson('/api/auth/tv-code/approve', {
        method: 'POST',
        body: JSON.stringify({ code }),
      });
      closeModal('#pair-tv-modal');
      showToast('Telewizor został zalogowany');
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove('hidden');
    } finally {
      $('#btn-approve-tv').disabled = false;
    }
  });

  $('#btn-logout').addEventListener('click', async () => {
    await apiJson('/api/auth/logout', { method: 'POST' });
    showAuthScreen();
  });

  $('#auth-mode-tabs').querySelectorAll('[data-auth-mode]').forEach((btn) => {
    btn.addEventListener('click', () => setAuthMode(btn.dataset.authMode));
  });

  $('#login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errBox = $('#login-error');
    errBox.classList.add('hidden');
    const email = $('#login-email').value.trim();
    const password = $('#login-password').value;
    $('#btn-login-submit').disabled = true;
    const endpoint = appState.authMode === 'register' ? '/api/auth/register' : '/api/auth/login';
    try {
      await apiJson(endpoint, {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      $('#login-password').value = '';
      await enterApp();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove('hidden');
    } finally {
      $('#btn-login-submit').disabled = false;
    }
  });

  $('#btn-show-tv-code').addEventListener('click', startTvCodeLogin);
  $('#btn-refresh-tv-code').addEventListener('click', startTvCodeLogin);
  $('#btn-back-to-password').addEventListener('click', () => {
    stopTvCodePolling();
    $('#tv-code-box').classList.add('hidden');
    $('#auth-credentials-pane').classList.remove('hidden');
    $('#login-email').focus();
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

    const payload = {
      tmdb_token: $('#tmdb-token-input').value.trim(),
      providers,
      monetizations,
      include_tv: $('#sync-include-tv')?.checked !== false,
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

  window.addEventListener('popstate', async () => {
    readStateFromUrl();
    applyControlsFromState();
    if (appState.meta) renderProviderPopover(appState.meta.providers);
    await refreshActiveView();
  });
}

/* ANDROID TV MODE & SPATIAL D-PAD NAVIGATION */
window.kadrHandleBack = function kadrHandleBack() {
  if (!$('#detail-modal').classList.contains('hidden')) {
    closeModal('#detail-modal');
    return true;
  }
  if (!$('#sync-modal').classList.contains('hidden')) {
    closeModal('#sync-modal');
    return true;
  }
  if (!$('#pair-tv-modal').classList.contains('hidden')) {
    closeModal('#pair-tv-modal');
    return true;
  }
  const provPop = $('#provider-popover');
  if (provPop && !provPop.classList.contains('hidden')) {
    provPop.classList.add('hidden');
    $('#btn-provider-menu')?.setAttribute('aria-expanded', 'false');
    $('#btn-provider-menu')?.focus();
    return true;
  }
  if (appState.tvMode && appState.tvFiltersOpen) {
    appState.tvFiltersOpen = false;
    $('#toolbar-filters').classList.remove('tv-open');
    $('#view-discover .toolbar')?.classList.remove('tv-filters-active');
    $('#btn-toggle-filters')?.classList.remove('active');
    return true;
  }
  if (appState.tvMode && appState.tvSearchOpen && !appState.query) {
    appState.tvSearchOpen = false;
    $('#search-inline-box').classList.remove('tv-open');
    return true;
  }
  if (appState.view === 'search' && document.activeElement?.closest('.search-right')) {
    const kbdFirst = $('#micro-kbd .kbd-key');
    if (kbdFirst) {
      kbdFirst.focus();
      return true;
    }
  }
  if (appState.tvMode && appState.view === 'discover' && appState.tvToolbarHidden) {
    setTvToolbarHidden(false);
    const wrap = $('#view-discover .catalog-wrap');
    if (wrap) smoothScrollTo(wrap, 0, 170);
    const activeTab = $('.preset-tab.active') || $('.preset-tab');
    if (activeTab) activeTab.focus({ preventScroll: true });
    return true;
  }
  if (appState.view !== 'discover') {
    switchView('discover');
    return true;
  }
  return false;
};

function detectTvDevice() {
  if (window.KadrTV) return true;
  const qsTv = new URLSearchParams(window.location.search).get('tv');
  if (qsTv === '1' || qsTv === 'true') return true;
  if (qsTv === '0' || qsTv === 'false') return false;
  const saved = window.localStorage?.getItem('kadr_tv_mode');
  if (saved === '1') return true;
  if (saved === '0') return false;
  const ua = navigator.userAgent || '';
  return /Android.*TV|BRAVIA|AFT[A-Z]|SHIELD|GoogleTV|SMART-TV|Tizen|Web0S|CrKey/i.test(ua);
}

function setTvMode(enabled, persist = false) {
  const prev = appState.tvMode;
  appState.tvMode = Boolean(enabled);
  document.body.classList.toggle('tv-mode', appState.tvMode);
  document.body.classList.toggle('native-tv-apk', Boolean(window.KadrTV));
  $('#btn-toggle-tv')?.classList.toggle('active', appState.tvMode);
  const tvInput = $('#tv-search-input');
  if (tvInput) {
    tvInput.readOnly = appState.tvMode;
  }
  if (persist) {
    try {
      window.localStorage?.setItem('kadr_tv_mode', appState.tvMode ? '1' : '0');
    } catch (_) {}
  }
  setTvToolbarHidden(false);
  if (persist && prev !== appState.tvMode && appState.meta) {
    refreshActiveView();
    return;
  }
  if (appState.tvMode && appState.view === 'discover') {
    const first = appState.discoverItemsById.values().next().value;
    if (first) updateTvSpotlight(first);
  } else {
    updateTvSpotlight(null);
  }
}

function getActiveFocusRoot() {
  if (!$('#auth-screen').classList.contains('hidden')) return $('#auth-screen');
  if (!$('#detail-modal').classList.contains('hidden')) return $('#detail-modal .detail-sheet');
  if (!$('#sync-modal').classList.contains('hidden')) return $('#sync-modal .sync-sheet');
  if (!$('#pair-tv-modal').classList.contains('hidden')) return $('#pair-tv-modal .pair-sheet');
  if (!$('#provider-popover').classList.contains('hidden')) return $('#provider-popover');
  return document.body;
}

function getFocusableWithRects(root = getActiveFocusRoot()) {
  const selector = appState.tvMode
    ? 'button, a[href], input, select, .film-item, .similar-item'
    : 'button, a[href], input, select, [tabindex="0"]';
  const nodes = root.querySelectorAll(selector);
  const result = [];
  for (let i = 0; i < nodes.length; i++) {
    const el = nodes[i];
    if (el.disabled) continue;
    if (el.closest('.hidden')) continue;
    if (el.closest('.view') && !el.closest('.view.active')) continue;
    if (el.closest('.poster-dock')) continue;
    if (appState.tvMode && el.closest('.film-offers')) continue;
    if (appState.tvMode && el.id === 'tv-search-input') continue;
    if (appState.tvMode && appState.tvToolbarHidden && el.closest('.toolbar')) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) {
      result.push({ el, rect });
    }
  }
  return result;
}

function focusElementClean(el, skipScroll = false) {
  if (!el) return false;
  if (appState.tvMode) {
    el.focus({ preventScroll: true });
    if (!skipScroll && !el.closest('#view-discover #movie-grid')) {
      el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'auto' });
    }
  } else {
    el.focus();
    if (!skipScroll) {
      el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
    }
  }
  return true;
}

function focusSideRail() {
  const railTarget =
    $('.side-rail .rail-btn.active:not(.hidden)') ||
    $('.side-rail .rail-btn:not(.hidden)');
  if (!railTarget) return false;
  railTarget.focus({ preventScroll: true });
  return true;
}

function tryFastGridMove(active, key) {
  const parent = active?.parentElement;
  if (!parent) return null;

  const isMovieGrid = parent.classList.contains('movie-grid');
  const isSimilarGrid = parent.classList.contains('similar-grid');
  const isMicroKbd = parent.id === 'micro-kbd';
  if (!isMovieGrid && !isSimilarGrid && !isMicroKbd) return null;

  const items = parent.children;
  const count = items.length;
  if (!count) return null;

  const idx = Array.prototype.indexOf.call(items, active);
  if (idx < 0) return null;

  const cols = getGridColumnCount(parent);
  const col = idx % cols;
  const row = Math.floor(idx / cols);
  const lastRow = Math.floor((count - 1) / cols);

  if (key === 'ArrowRight') {
    if (col < cols - 1 && idx + 1 < count) {
      return focusElementClean(items[idx + 1], isMovieGrid && parent.id === 'movie-grid');
    }
    if (isMicroKbd) return null; // pozwól przejść w prawo na wyniki wyszukiwania
    return true;
  }

  if (key === 'ArrowLeft') {
    if (col > 0) {
      return focusElementClean(items[idx - 1], isMovieGrid && parent.id === 'movie-grid');
    }
    if (isSimilarGrid) return true;
    if (parent.id === 'search-results-grid') return null; // przejdź w lewo do mikro klawiatury
    return focusSideRail();
  }

  if (key === 'ArrowDown') {
    if (idx + cols < count) {
      return focusElementClean(items[idx + cols], isMovieGrid && parent.id === 'movie-grid');
    }
    if (row < lastRow) {
      return focusElementClean(items[count - 1], isMovieGrid && parent.id === 'movie-grid');
    }
    if (parent.id === 'movie-grid' && !$('#load-more-wrap').classList.contains('hidden')) {
      return focusElementClean($('#btn-load-more'));
    }
    if (isSimilarGrid) return true;
    return null;
  }

  if (key === 'ArrowUp') {
    if (idx - cols >= 0) {
      return focusElementClean(items[idx - cols], isMovieGrid && parent.id === 'movie-grid');
    }
    if (parent.id === 'movie-grid' && appState.view === 'discover') {
      setTvToolbarHidden(false);
      const wrap = $('#view-discover .catalog-wrap');
      if (wrap) wrap.scrollTop = 0;
      const target = appState.tvFiltersOpen
        ? $('#toolbar-filters button:not(.hidden), #toolbar-filters select:not(.hidden)')
        : $('.preset-tab.active') || $('.preset-tab');
      if (target) return focusElementClean(target, true);
    }
    return null;
  }

  return null;
}

function moveSpatialFocus(key) {
  const root = getActiveFocusRoot();
  const active = document.activeElement;
  const activeInRoot = Boolean(active && root.contains(active) && active !== document.body);

  // Szybka nawigacja O(1) dla siatek filmów, rekomendacji w szczegółach i mikro-klawiatury (bez reflow 100+ elementów!)
  if (activeInRoot) {
    const gridHandled = tryFastGridMove(active, key);
    if (gridHandled !== null) return gridHandled;

    // Z paska zakładek / dolnego rzędu filtrów w dół -> prosto na siatkę filmów (omijając baner Hero)
    if (
      key === 'ArrowDown' &&
      root === document.body &&
      appState.view === 'discover' &&
      active.closest('#view-discover .toolbar')
    ) {
      const inTopBar = Boolean(active.closest('.toolbar-top'));
      const activeRect = active.getBoundingClientRect();
      let hasLowerToolbarControl = false;
      if (appState.tvFiltersOpen) {
        const filterControls = $('#toolbar-filters')?.querySelectorAll('button, select') || [];
        for (let i = 0; i < filterControls.length; i++) {
          const fc = filterControls[i];
          if (fc === active || fc.disabled || fc.closest('.hidden')) continue;
          const fr = fc.getBoundingClientRect();
          if (fr.width > 0 && fr.height > 0 && fr.top > activeRect.bottom - 4) {
            hasLowerToolbarControl = true;
            break;
          }
        }
      }
      if (!hasLowerToolbarControl && !(inTopBar && appState.tvFiltersOpen)) {
        const target =
          $('#movie-grid .film-item') ||
          $('#btn-start-calibration') ||
          $('#btn-empty-reset');
        if (target) return focusElementClean(target, true);
      }
    }

    // Z przycisku "Pokaż więcej" w górę -> ostatni film w siatce
    if (key === 'ArrowUp' && active.id === 'btn-load-more') {
      const lastCard = $('#movie-grid')?.lastElementChild;
      if (lastCard?.classList.contains('film-item')) {
        return focusElementClean(lastCard, true);
      }
    }

    // Z lewego paska w prawo -> powrót na ostatnio oglądany film lub główną sekcję
    if (key === 'ArrowRight' && active.closest('.side-rail')) {
      let mainTarget = null;
      if (appState.view === 'discover') {
        mainTarget =
          (appState.lastFocusedDiscoverId &&
            $(`#movie-grid .film-item[data-id="${appState.lastFocusedDiscoverId}"]`)) ||
          $('#movie-grid .film-item') ||
          $('.preset-tab.active');
      } else if (appState.view === 'search') {
        mainTarget = $('#micro-kbd .kbd-key') || $('#search-suggestions .suggest-pill');
      } else if (appState.view === 'triage') {
        mainTarget = $('#btn-milestone-go') || $('#btn-go-for-you') || $('#triage-controls .triage-btn');
      } else if (appState.view === 'watchlist') {
        mainTarget = $('#watchlist-grid .film-item') || $('#btn-wl-discover');
      } else if (appState.view === 'history') {
        mainTarget = $('#history-grid .film-item') || $('#history-filter-group .seg-btn.active');
      }
      if (mainTarget) return focusElementClean(mainTarget, mainTarget.closest('#movie-grid') !== null);
    }
  }

  const candidates = getFocusableWithRects(root);
  if (!candidates.length) return false;

  const activeEntry = candidates.find((c) => c.el === active);
  if (!activeEntry) {
    const preferred =
      candidates.find((c) => c.el.classList.contains('film-item')) || candidates[0];
    return focusElementClean(preferred.el);
  }

  const inRail = Boolean(active.closest('.side-rail'));
  const from = activeEntry.rect;
  const fx = from.left + from.width / 2;
  const fy = from.top + from.height / 2;

  let best = null;
  let bestScore = Infinity;

  for (let i = 0; i < candidates.length; i++) {
    const { el, rect: r } = candidates[i];
    if (el === active) continue;
    if (inRail && (key === 'ArrowUp' || key === 'ArrowDown') && !el.closest('.side-rail')) {
      continue;
    }
    // Z głównej treści nigdy nie wskakuj do menu bocznego przy ruchu góra/dół/prawo (tylko strzałką w lewo!)
    if (!inRail && key !== 'ArrowLeft' && el.closest('.side-rail')) {
      continue;
    }

    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const dx = cx - fx;
    const dy = cy - fy;

    let primary = 0;
    let secondary = 0;
    if (key === 'ArrowRight') {
      if (dx <= 4) continue;
      primary = dx;
      secondary = Math.abs(dy);
    } else if (key === 'ArrowLeft') {
      if (dx >= -4) continue;
      primary = -dx;
      secondary = Math.abs(dy);
    } else if (key === 'ArrowDown') {
      if (dy <= 4) continue;
      primary = dy;
      secondary = Math.abs(dx);
    } else if (key === 'ArrowUp') {
      if (dy >= -4) continue;
      primary = -dy;
      secondary = Math.abs(dx);
    }

    const score = primary + secondary * 2.6;
    if (score < bestScore) {
      bestScore = score;
      best = el;
    }
  }

  if (!best && !inRail && root === document.body && key === 'ArrowLeft') {
    return focusSideRail();
  }

  if (!best) return false;
  return focusElementClean(best, best.closest('#view-discover #movie-grid') !== null);
}

/* AUTH & TV CODE PAIRING */
function stopTvCodePolling() {
  clearInterval(appState.tvCodePollTimer);
  appState.tvCodePollTimer = null;
}

function setAuthMode(mode) {
  appState.authMode = mode === 'register' && appState.signupAllowed ? 'register' : 'login';
  $('#auth-mode-tabs').querySelectorAll('[data-auth-mode]').forEach((b) => {
    b.classList.toggle('active', b.dataset.authMode === appState.authMode);
  });
  const isReg = appState.authMode === 'register';
  $('#btn-login-submit').textContent = isReg ? 'Załóż konto' : 'Zaloguj';
  $('#login-password').autocomplete = isReg ? 'new-password' : 'current-password';
  $('#login-password').minLength = isReg ? 8 : 1;
  $('#login-error').classList.add('hidden');
}

function showAuthScreen(errorMsg = '') {
  stopTvCodePolling();
  closeModal('#detail-modal');
  closeModal('#sync-modal');
  closeModal('#pair-tv-modal');
  $('#app-shell').classList.add('hidden');
  $('#auth-screen').classList.remove('hidden');
  $('#auth-mode-tabs').classList.toggle('hidden', !appState.signupAllowed);
  $('#btn-google-login').classList.toggle('hidden', !appState.googleEnabled);
  setAuthMode(appState.authMode);

  if (errorMsg) {
    $('#login-error').textContent = errorMsg;
    $('#login-error').classList.remove('hidden');
  }

  if (appState.tvMode && !errorMsg) {
    startTvCodeLogin();
  } else {
    $('#tv-code-box').classList.add('hidden');
    $('#auth-credentials-pane').classList.remove('hidden');
    $('#login-email').focus();
  }
}

async function startTvCodeLogin() {
  stopTvCodePolling();
  $('#auth-credentials-pane').classList.add('hidden');
  $('#tv-code-box').classList.remove('hidden');
  $('#tv-code-value').textContent = '...';
  $('#tv-code-hint').textContent = 'Wpisz ten kod na komputerze lub telefonie w oknie Połącz TV.';

  try {
    const data = await apiJson('/api/auth/tv-code', { method: 'POST' });
    const code = data.code;
    $('#tv-code-value').textContent = data.display || code;
    $('#btn-refresh-tv-code').focus();

    appState.tvCodePollTimer = setInterval(async () => {
      try {
        const res = await apiJson(`/api/auth/tv-code/${encodeURIComponent(code)}`);
        if (res.status === 'approved') {
          stopTvCodePolling();
          await enterApp();
        } else if (res.status === 'expired') {
          stopTvCodePolling();
          $('#tv-code-hint').textContent = 'Kod wygasł. Wygeneruj nowy.';
        }
      } catch (_) {}
    }, 2500);
  } catch (err) {
    $('#tv-code-hint').textContent = err.message;
  }
}

async function enterApp() {
  stopTvCodePolling();
  $('#auth-screen').classList.add('hidden');
  $('#app-shell').classList.remove('hidden');
  applyControlsFromState();
  await Promise.all([loadMeta(), refreshActiveView()]);
  applyControlsFromState();
  if (appState.tvMode) {
    focusActiveViewMain();
  }
}

async function init() {
  const qs = new URLSearchParams(window.location.search);
  const authError = qs.get('auth_error') || '';
  if (authError) {
    qs.delete('auth_error');
    const rest = qs.toString();
    window.history.replaceState(null, '', rest ? `${window.location.pathname}?${rest}` : window.location.pathname);
  }

  readStateFromUrl();
  hydrateStaticIcons();
  renderMicroKeyboard();
  setTvMode(detectTvDevice(), false);
  bindEvents();

  const auth = await apiJson('/api/auth/status');
  appState.googleEnabled = Boolean(auth.google_enabled);
  appState.signupAllowed = auth.signup_allowed !== false;
  if (!auth.has_users && appState.signupAllowed) {
    appState.authMode = 'register';
  }
  if (!auth.authenticated) {
    showAuthScreen(authError);
    return;
  }
  await enterApp();
}

init();

/* Proxy explorer: one result set drives table, selection, copy and exports. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const t = (key, vars) => I18N.t(key, vars);
  const { esc, fmt } = PSPM;
  const keys = ['protocol', 'country', 'kind', 'speed', 'anonymity'];
  const emptyFilters = () => Object.fromEntries(keys.map(k => [k, '']));
  const state = { all: [], meta: {}, countries: [], filters: emptyFilters(), query: '', rows: [], selected: new Set(), page: 0, pageSize: 20, sort: 'speed_ms', dir: 1, status: 'loading', expandedCountries: false };
  const rowKey = p => p.protocol + '://' + p.address;
  const countryName = (code, fallback) => {
    if (!code || code === 'ZZ') return t('type.unknown');
    try { return new Intl.DisplayNames([I18N.lang === 'zh' ? 'zh-CN' : 'en'], { type: 'region' }).of(code); }
    catch { return fallback || code; }
  };
  const speedLabel = key => t('work.speed.' + key);
  const protocolLabel = value => value === 'https' ? t('work.httpsVerified') : value.toUpperCase();
  const valueLabel = (key, value) => key === 'country' ? countryName(value) : key === 'protocol' ? protocolLabel(value) : key === 'kind' ? t('type.' + value) : key === 'speed' ? speedLabel(value) : t('work.anon.' + value);
  const notify = (key, vars) => PSPM.toast(t(key, vars));

  function readURL() {
    const params = new URLSearchParams(location.search);
    state.filters = emptyFilters();
    keys.forEach(k => { state.filters[k] = params.get(k) || ''; });
    state.query = params.get('q') || '';
    $('search').value = state.query;
  }
  function writeURL() {
    const url = new URL(location.href);
    keys.forEach(k => state.filters[k] ? url.searchParams.set(k, state.filters[k]) : url.searchParams.delete(k));
    state.query.trim() ? url.searchParams.set('q', state.query.trim()) : url.searchParams.delete('q');
    history.replaceState(null, '', url);
  }
  function matches(p, ignore) {
    const f = state.filters;
    if (ignore !== 'protocol' && f.protocol && !(f.protocol === 'https' ? p.https_capable === true : p.protocol === f.protocol)) return false;
    if (ignore !== 'country' && f.country && (p.country_code || 'ZZ') !== f.country) return false;
    if (ignore !== 'kind' && f.kind && (p.kind || 'unknown') !== f.kind) return false;
    if (ignore !== 'speed' && f.speed && (p.speed_tier || 'unknown') !== f.speed) return false;
    if (ignore !== 'anonymity' && f.anonymity && (p.anonymity || 'unknown') !== f.anonymity) return false;
    return !state.query.trim() || p._search.includes(state.query.trim().toLowerCase());
  }
  function sorted(rows) {
    return rows.sort((a, b) => {
      const av = a[state.sort], bv = b[state.sort];
      if (state.sort === 'speed_ms') {
        // Unmeasured proxies always follow measured proxies in both directions.
        if (!(av > 0)) return bv > 0 ? 1 : 0;
        if (!(bv > 0)) return -1;
        return state.dir * (av - bv);
      }
      return state.dir * String(av || '').localeCompare(String(bv || ''), undefined, { numeric: true });
    });
  }
  function deriveCountries() {
    const counts = new Map();
    state.all.forEach(p => {
      const code = p.country_code || 'ZZ';
      if (!counts.has(code)) counts.set(code, { code, name: p.country || code, total: 0 });
      counts.get(code).total++;
    });
    state.countries = [...counts.values()].sort((a, b) => b.total - a.total);
  }
  function renderStats() {
    $('stat-total').textContent = fmt(state.all.length);
    $('stat-total-sub').textContent = t('work.uniqueCount', { n: fmt(new Set(state.all.map(p => p.ip)).size) });
    const homes = state.all.filter(p => p.kind === 'residential').length;
    $('stat-residential').textContent = fmt(homes);
    $('stat-residential-sub').textContent = t('work.poolShare', { n: state.all.length ? Math.round(homes / state.all.length * 100) : 0 });
    $('stat-fast').textContent = fmt(state.all.filter(p => p.speed_tier === 'fast').length);
    $('stat-countries').textContent = fmt(state.countries.filter(c => c.code !== 'ZZ').length);
    const when = state.meta.generated_at || window.PSPM_CONFIG.generatedAt;
    $('updated-at').textContent = PSPM.formatDate(when, I18N.lang);
    const sources = state.meta.sources || {};
    $('source-summary').textContent = t('work.sources', { ok: fmt(sources.ok), total: fmt(sources.total) });
  }
  function selectOptions(key, values, allLabel) {
    const select = $('build-' + key);
    const candidates = state.all.filter(p => matches(p, key));
    const get = p => key === 'country' ? p.country_code || 'ZZ' : key === 'speed' ? p.speed_tier || 'unknown' : p[key] || 'unknown';
    const counts = new Map();
    candidates.forEach(p => counts.set(get(p), (counts.get(get(p)) || 0) + 1));
    if (state.filters[key] && !values.includes(state.filters[key])) values = [...values, state.filters[key]];
    select.innerHTML = '<option value="">' + esc(t(allLabel)) + '</option>' + values.map(v => '<option value="' + esc(v) + '">' + esc(valueLabel(key, v)) + ' (' + fmt(counts.get(v) || 0) + ')</option>').join('');
    select.value = state.filters[key];
  }
  function renderFilters() {
    const candidates = state.all.filter(p => matches(p, 'protocol'));
    $('protocol-tabs').innerHTML = ['', 'http', 'https', 'socks4', 'socks5'].map(proto => {
      const count = proto ? candidates.filter(p => proto === 'https' ? p.https_capable === true : p.protocol === proto).length : candidates.length;
      const active = state.filters.protocol === proto;
      return '<button class="protocol-tab' + (active ? ' active' : '') + '" data-protocol="' + proto + '" aria-pressed="' + active + '"' + (state.status !== 'ready' ? ' disabled' : '') + '>' + esc(proto ? protocolLabel(proto) : t('work.allProtocols')) + '<span>' + fmt(count) + '</span></button>';
    }).join('');
    $('https-help').hidden = state.filters.protocol !== 'https';
    selectOptions('country', state.countries.map(c => c.code), 'country.all');
    selectOptions('kind', ['residential', 'datacenter', 'mobile', 'unknown'], 'type.all');
    selectOptions('speed', ['fast', 'medium', 'slow', 'unknown'], 'speed.all');
    selectOptions('anonymity', ['elite', 'anonymous', 'transparent', 'unknown'], 'anonymity.all');
    const active = keys.filter(k => state.filters[k]).map(k => [k, valueLabel(k, state.filters[k])]);
    if (state.query.trim()) active.push(['q', t('work.searchChip', { q: state.query.trim() })]);
    $('filter-summary').hidden = !active.length;
    $('active-filters').innerHTML = active.map(([key, label]) => '<button class="filter-chip" data-remove="' + key + '" aria-label="' + esc(t('work.removeFilter', { label })) + '">' + esc(label) + '<span aria-hidden="true">×</span></button>').join('');
    if (state.filters.anonymity) setAdvanced(true);
  }
  function setAdvanced(open) {
    $('advanced-filters').hidden = !open;
    $('advanced-toggle').setAttribute('aria-expanded', String(open));
  }
  function directPath() {
    const f = state.filters;
    if (state.query.trim() || f.speed || f.anonymity || state.selected.size || !state.rows.length || state.status !== 'ready') return '';
    if (f.protocol && !['http', 'https', 'socks4', 'socks5'].includes(f.protocol)) return '';
    if (f.country) return 'api/v1/country/' + f.country + (f.protocol ? '/' + f.protocol : '') + (f.kind ? '/' + f.kind : '') + '.txt';
    if (f.kind) return 'api/v1/type/' + f.kind + (f.protocol ? '/' + f.protocol : '') + '.txt';
    return 'api/v1/' + (f.protocol || 'all') + '.txt';
  }
  const exportRows = () => state.selected.size ? state.rows.filter(p => state.selected.has(rowKey(p))) : state.rows;
  const textRows = rows => rows.map(p => $('export-format').value === 'address' ? p.address : rowKey(p)).join('\n') + '\n';
  function renderActions() {
    const count = exportRows().length;
    $('builder-count').textContent = fmt(state.rows.length);
    $('result-heading').textContent = t(state.selected.size ? 'work.selectedCount' : 'work.resultCount', { n: fmt(count) });
    $('result-hint').textContent = state.selected.size ? t('work.selectedHint') : t(state.sort === 'speed_ms' && state.dir === 1 ? 'work.fastestFirst' : 'work.customSort');
    $('clear-selection').hidden = !state.selected.size;
    const copyLabel = t(state.selected.size ? 'work.copySelected' : 'work.copyResults');
    $('builder-copy').innerHTML = PSPM.icon('copy') + '<span>' + esc(copyLabel) + '</span>';
    for (const id of ['builder-copy', 'download-txt', 'download-json']) $(id).disabled = !count || state.status !== 'ready';
    const path = directPath();
    $('api-strip').hidden = !path;
    $('builder-link').textContent = path;
    $('builder-open-txt').href = path || '#';
    $('select-page').disabled = !state.rows.length || state.status !== 'ready';
    const pageRows = visibleRows();
    const checked = pageRows.filter(p => state.selected.has(rowKey(p))).length;
    $('select-page').checked = pageRows.length > 0 && checked === pageRows.length;
    $('select-page').indeterminate = checked > 0 && checked < pageRows.length;
  }
  const visibleRows = () => state.rows.slice(state.page * state.pageSize, (state.page + 1) * state.pageSize);
  function rowHTML(p) {
    const key = rowKey(p), selected = state.selected.has(key);
    const copyTitle = t('work.copyAddress', { address: key });
    const speed = p.speed_ms > 0 ? fmt(Math.round(p.speed_ms)) + ' ms' : t('work.unmeasured');
    return '<tr' + (selected ? ' class="selected"' : '') + '><td class="check-col"><input type="checkbox" data-select="' + esc(key) + '" aria-label="' + esc(t('work.selectAddress', { address: key })) + '"' + (selected ? ' checked' : '') + ' /></td>' +
      '<td><button class="addr" data-copy="' + esc(key) + '" title="' + esc(copyTitle) + '">' + esc(p.address) + '</button><span class="cell-sub" title="' + esc(p.isp || p.asn || '') + '">' + esc(p.isp || p.asn || '—') + '</span></td>' +
      '<td><span class="proto proto-' + esc(p.protocol) + '">' + esc(p.protocol) + '</span>' + (p.https_capable && p.protocol !== 'https' ? '<span class="cell-sub">HTTPS CONNECT</span>' : '') + '</td>' +
      '<td>' + PSPM.ccBadge(p.country_code) + esc(countryName(p.country_code, p.country)) + '</td>' +
      '<td><span class="kind kind-' + esc(p.kind || 'unknown') + '">' + esc(t('type.' + (p.kind || 'unknown'))) + '</span></td>' +
      '<td>' + esc(t('work.anon.' + (p.anonymity || 'unknown'))) + '</td>' +
      '<td><span class="latency ' + esc(p.speed_tier || 'unknown') + '">' + speed + '</span></td>' +
      '<td><button class="row-copy" data-copy="' + esc(key) + '" aria-label="' + esc(copyTitle) + '" title="' + esc(copyTitle) + '">' + PSPM.icon('copy') + '</button></td></tr>';
  }
  function renderTable() {
    const pages = Math.max(1, Math.ceil(state.rows.length / state.pageSize));
    state.page = Math.max(0, Math.min(state.page, pages - 1));
    const rows = visibleRows();
    $('proxy-rows').innerHTML = rows.length ? rows.map(rowHTML).join('') : '<tr><td colspan="8"><div class="empty-state">' + PSPM.icon('search') + '<b>' + esc(t(state.all.length ? 'work.noMatches' : 'work.noData')) + '</b><p>' + esc(t(state.all.length ? 'work.noMatchesHint' : 'work.noDataHint')) + '</p><button class="btn" data-action="' + (state.all.length ? 'reset' : 'retry') + '">' + esc(t(state.all.length ? 'work.clearAll' : 'work.refresh')) + '</button></div></td></tr>';
    const start = state.rows.length ? state.page * state.pageSize + 1 : 0;
    $('result-count').textContent = t('work.range', { start: fmt(start), end: fmt(Math.min((state.page + 1) * state.pageSize, state.rows.length)), total: fmt(state.rows.length) });
    $('page-label').textContent = (state.page + 1) + ' / ' + pages;
    $('prev-page').disabled = state.page === 0;
    $('next-page').disabled = state.page >= pages - 1;
    document.querySelectorAll('th[data-sort]').forEach(th => th.setAttribute('aria-sort', th.dataset.sort === state.sort ? state.dir === 1 ? 'ascending' : 'descending' : 'none'));
    renderActions();
  }
  function renderCountries() {
    const countries = state.countries.filter(c => c.code !== 'ZZ');
    const list = state.expandedCountries ? countries : countries.slice(0, 8);
    const max = Math.max(1, ...list.map(c => c.total));
    $('country-grid').innerHTML = list.map(c => '<button class="country-card' + (state.filters.country === c.code ? ' active' : '') + '" data-country="' + esc(c.code) + '" title="' + esc(t('work.filterCountry', { country: countryName(c.code, c.name) })) + '">' + PSPM.ccBadge(c.code) + '<span class="cname">' + esc(countryName(c.code, c.name)) + '</span><b>' + fmt(c.total) + '</b><span class="cbar"><span style="width:' + Math.max(3, Math.round(c.total / max * 100)) + '%"></span></span></button>').join('') || '<p>' + esc(t('work.noCountries')) + '</p>';
    $('all-countries').hidden = countries.length <= 8;
    $('all-countries').textContent = t(state.expandedCountries ? 'work.showLess' : 'work.viewAll');
    $('all-countries').setAttribute('aria-expanded', String(state.expandedCountries));
  }
  function refreshView(resetPage = true, syncURL = true) {
    if (state.status !== 'ready') return;
    if (resetPage) { state.page = 0; state.selected.clear(); $('explorer').scrollTop = 0; }
    state.rows = sorted(state.all.filter(p => matches(p)));
    renderFilters(); renderTable(); renderCountries();
    if (syncURL) writeURL();
  }
  function reset() {
    state.filters = emptyFilters(); state.query = ''; state.sort = 'speed_ms'; state.dir = 1;
    $('search').value = ''; setAdvanced(false); refreshView();
  }
  async function copy(value, successKey, vars) {
    notify(await PSPM.copyText(value) ? successKey : 'work.copyFailed', vars);
  }
  function download(format) {
    const rows = exportRows();
    if (!rows.length || state.status !== 'ready') return;
    const data = format === 'json' ? JSON.stringify(rows.map(({ _search, ...p }) => p), null, 2) : textRows(rows);
    const url = URL.createObjectURL(new Blob([data], { type: format === 'json' ? 'application/json' : 'text/plain;charset=utf-8' }));
    const anchor = document.createElement('a'); anchor.href = url;
    anchor.download = 'proxies-' + (state.filters.protocol || 'all') + '-' + rows.length + '.' + format;
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notify('work.downloaded', { n: fmt(rows.length), format: format.toUpperCase() });
  }
  function renderStatus() {
    const loading = state.status === 'loading';
    $('data-status').textContent = t(loading ? 'common.loading' : state.status === 'error' ? 'work.loadFailed' : 'work.snapshot');
    $('builder').setAttribute('aria-busy', String(loading));
    $('filter-controls').disabled = state.status !== 'ready';
    $('refresh-data').disabled = loading;
    $('share-filters').disabled = state.status !== 'ready';
    $('page-size').disabled = state.status !== 'ready';
    document.querySelectorAll('[data-preset], [data-protocol], [data-country], th[data-sort] button').forEach(b => { b.disabled = state.status !== 'ready'; });
    if (state.status === 'ready') return;
    $('builder-count').textContent = '—';
    $('result-heading').textContent = t(loading ? 'common.loading' : 'work.loadFailed');
    $('result-hint').textContent = '';
    $('clear-selection').hidden = true;
    $('api-strip').hidden = true;
    $('result-count').textContent = '—';
    $('page-label').textContent = '—';
    $('select-page').checked = false; $('select-page').indeterminate = false;
    ['builder-copy', 'download-txt', 'download-json', 'prev-page', 'next-page', 'select-page'].forEach(id => { $(id).disabled = true; });
    $('proxy-rows').innerHTML = '<tr><td colspan="8"><div class="empty-state">' + (loading ? '<span class="loading-spinner"></span>' : PSPM.icon('refresh')) + '<b>' + esc(t(loading ? 'work.loading' : 'work.loadFailed')) + '</b>' + (loading ? '' : '<p>' + esc(t('work.loadFailedHint')) + '</p><button class="btn primary" data-action="retry">' + esc(t('work.retry')) + '</button>') + '</div></td></tr>';
  }
  async function load() {
    if (state.loading) return;
    state.loading = true; state.status = 'loading'; state.selected.clear(); renderStatus();
    try {
      const fetchJSON = async path => {
        const response = await fetch(path, { cache: 'no-store', signal: AbortSignal.timeout(20000) });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
      };
      const [all, meta] = await Promise.all([fetchJSON('api/v1/all.json'), fetchJSON('api/v1/meta.json')]);
      const proxies = Array.isArray(all) ? all : all.proxies;
      if (!Array.isArray(proxies) || !meta || typeof meta !== 'object') throw new Error('Invalid snapshot');
      state.all = proxies.map(p => ({ ...p, _search: [p.address, p.country, p.country_code, countryName(p.country_code, p.country), p.isp, p.org, p.asn, p.asname, p.city, ...(p.sources || [])].join(' ').toLowerCase() }));
      state.meta = meta; state.status = 'ready'; deriveCountries(); renderStats(); refreshView();
    } catch (error) {
      state.status = 'error';
      console.error('Unable to load proxy snapshot:', error);
    } finally { state.loading = false; renderStatus(); }
  }
  function bind() {
    $('search').addEventListener('input', e => { state.query = e.target.value; refreshView(); });
    keys.filter(k => k !== 'protocol').forEach(key => $('build-' + key).addEventListener('change', e => { state.filters[key] = e.target.value; refreshView(); }));
    $('protocol-tabs').addEventListener('click', e => { const b = e.target.closest('[data-protocol]'); if (b) { state.filters.protocol = b.dataset.protocol; refreshView(); const next = [...$('protocol-tabs').querySelectorAll('button')].find(el => el.dataset.protocol === state.filters.protocol); next?.focus({ preventScroll: true }); } });
    $('advanced-toggle').addEventListener('click', () => setAdvanced($('advanced-filters').hidden));
    $('active-filters').addEventListener('click', e => { const b = e.target.closest('[data-remove]'); if (!b) return; if (b.dataset.remove === 'q') { state.query = ''; $('search').value = ''; } else state.filters[b.dataset.remove] = ''; refreshView(); $('filter-summary').hidden ? $('search').focus() : $('reset-filters').focus(); });
    $('reset-filters').addEventListener('click', reset);
    $('proxy-rows').addEventListener('click', e => { const action = e.target.closest('[data-action]'); if (action) action.dataset.action === 'retry' ? load() : reset(); });
    $('proxy-rows').addEventListener('change', e => { const input = e.target.closest('[data-select]'); if (!input) return; input.checked ? state.selected.add(input.dataset.select) : state.selected.delete(input.dataset.select); input.closest('tr').classList.toggle('selected', input.checked); renderActions(); });
    $('select-page').addEventListener('change', e => { visibleRows().forEach(p => e.target.checked ? state.selected.add(rowKey(p)) : state.selected.delete(rowKey(p))); renderTable(); });
    $('clear-selection').addEventListener('click', () => { state.selected.clear(); renderTable(); });
    document.querySelectorAll('th[data-sort] button').forEach(button => button.addEventListener('click', () => { const key = button.closest('th').dataset.sort; state.dir = state.sort === key ? -state.dir : 1; state.sort = key; state.page = 0; refreshView(false); }));
    $('prev-page').addEventListener('click', () => { state.page--; renderTable(); $('explorer').scrollTop = 0; });
    $('next-page').addEventListener('click', () => { state.page++; renderTable(); $('explorer').scrollTop = 0; });
    $('page-size').addEventListener('change', e => { state.pageSize = Number(e.target.value); state.page = 0; renderTable(); $('explorer').scrollTop = 0; });
    $('builder-copy').addEventListener('click', () => { const rows = exportRows(); if (rows.length) copy(textRows(rows), 'work.copiedCount', { n: fmt(rows.length) }); });
    $('download-txt').addEventListener('click', () => download('txt'));
    $('download-json').addEventListener('click', () => download('json'));
    $('copy-api-link').addEventListener('click', () => { const path = directPath(); if (path) copy(new URL(path, location.href).href, 'work.apiCopied'); });
    $('share-filters').addEventListener('click', () => { writeURL(); const url = new URL(location.href); url.hash = 'builder'; copy(url.href, 'work.filtersCopied'); });
    $('refresh-data').addEventListener('click', load);
    $('all-countries').addEventListener('click', () => { state.expandedCountries = !state.expandedCountries; renderCountries(); });
    $('country-grid').addEventListener('click', e => { const b = e.target.closest('[data-country]'); if (b) { state.filters.country = b.dataset.country; refreshView(); $('builder').scrollIntoView({ block: 'start' }); $('build-country').focus({ preventScroll: true }); } });
    document.querySelectorAll('[data-preset]').forEach(b => b.addEventListener('click', () => { reset(); if (b.dataset.preset === 'residential') state.filters.kind = 'residential'; if (b.dataset.preset === 'fast') state.filters.speed = 'fast'; refreshView(); $('builder').scrollIntoView({ block: 'start' }); $('search').focus({ preventScroll: true }); }));
    document.addEventListener('keydown', e => { if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest('input, textarea, select, [contenteditable="true"]')) { e.preventDefault(); $('search').focus(); } });
    window.addEventListener('popstate', () => { readURL(); refreshView(true, false); });
    window.addEventListener('pspm:lang', () => { if (state.status === 'ready') { state.all.forEach(p => { p._search = [p.address, p.country, p.country_code, countryName(p.country_code, p.country), p.isp, p.org, p.asn, p.asname, p.city, ...(p.sources || [])].join(' ').toLowerCase(); }); renderStats(); refreshView(false); } renderStatus(); });
  }
  I18N.apply(); readURL(); bind(); load();
})();

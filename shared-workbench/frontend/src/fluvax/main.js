import '../style.css';
import './style.css';
import { mountChart } from '../charts.js';
import { html } from '../format.js';
import { applyReview, canSign, emptyReview, filterRecords, radarChart, reviewMarkdown, sameSnapshot, signReview } from './model.js';
import { drawer, headerModeLabel, lineChart, page, renderRecordRows, statusShell } from './view.js';

const root = document.querySelector('#app');
const apiBase = (import.meta.env.VITE_FLUVAX_API || '/fluvax-api').replace(/\/$/, '');
const themeStorage = 'workbench-theme';

const state = {
  doc: null,
  view: 'snapshot',
  tier: 'all',
  source: 'all',
  text: '',
  question: 0,
  evalChart: 0,
  review: null,
  mode: '正在读取离线演示',
  error: false,
  theme: localStorage.getItem(themeStorage) === 'dark' ? 'dark' : 'light',
};

let dispose;
let drawerTrigger = null;

function applyTheme() {
  const dark = state.theme === 'dark';
  document.documentElement.dataset.theme = state.theme;
  localStorage.setItem(themeStorage, state.theme);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', dark ? '#0d1014' : '#f6f7f9');
}

function activeChartSpec() {
  const doc = state.doc;
  if (!doc) return null;
  if (state.view === 'timeline') return lineChart(doc.timeline);
  if (state.view === 'compare') return radarChart(doc.dossiers);
  if (state.view === 'review') {
    const evalCharts = (doc.charts || []).slice(0, 2);
    return evalCharts[state.evalChart] ?? evalCharts[0] ?? null;
  }
  return null;
}

function mountActiveChart() {
  dispose?.();
  dispose = undefined;
  const host = document.querySelector('#flu-chart');
  if (!host) return;
  const spec = activeChartSpec();
  if (spec) dispose = mountChart(host, spec, state.theme === 'dark');
}

function updateModeStatus() {
  const modeEl = document.querySelector('#flu-mode');
  if (modeEl) {
    modeEl.textContent = headerModeLabel(state.mode);
    modeEl.setAttribute('aria-label', state.mode);
    modeEl.classList.toggle('is-live', state.mode.includes('在线'));
  }
  const metaEl = document.querySelector('.flu-banner-meta');
  if (metaEl && state.doc) {
    metaEl.innerHTML = `<strong>数据版本 ${html(state.doc.dataset_version)}</strong> · 快照 ${html(state.doc.snapshot_id.slice(0, 12))} · ${html(state.mode)}`;
  }
}

function updateRecordsTable() {
  if (!state.doc || state.view !== 'snapshot') return;
  const visible = filterRecords(state.doc.records, state);
  const tbody = document.querySelector('#flu-records-body');
  if (tbody) tbody.innerHTML = renderRecordRows(visible);
  const count = document.querySelector('#flu-records-count');
  if (count) count.textContent = `共 ${visible.length} / ${state.doc.records.length} 条`;
}

function paint(restoreSelector = null) {
  dispose?.();
  dispose = undefined;
  const doc = state.doc;
  if (!doc) {
    root.innerHTML = statusShell(state.mode, state.theme, state.error);
    if (restoreSelector) root.querySelector(restoreSelector)?.focus({ preventScroll: true });
    return;
  }
  root.innerHTML = page(doc, { ...state, visible: filterRecords(doc.records, state) });
  const dialog = document.querySelector('#flu-drawer');
  dialog?.addEventListener('close', () => {
    drawerTrigger?.focus();
  });
  mountActiveChart();
  if (restoreSelector) root.querySelector(restoreSelector)?.focus({ preventScroll: true });
}

function openRecord(token, trigger) {
  if (!state.doc) return;
  const [evidenceId, version] = token.split('|');
  const record = state.doc.records.find((row) => row.evidence_id === evidenceId && row.dataset_version === version)
    ?? state.doc.records.find((row) => row.evidence_id === evidenceId);
  const dialog = document.querySelector('#flu-drawer');
  if (!dialog || !record) return;
  drawerTrigger = trigger ?? null;
  dialog.innerHTML = drawer(record);
  dialog.showModal();
  dialog.querySelector('#flu-close')?.focus();
}

function download(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function toggleTheme() {
  state.theme = state.theme === 'dark' ? 'light' : 'dark';
  applyTheme();
  const dark = state.theme === 'dark';
  const themeBtn = document.querySelector('#theme');
  if (themeBtn) {
    themeBtn.textContent = dark ? '切换浅色' : '切换深色';
    themeBtn.setAttribute('aria-pressed', String(dark));
  }
  mountActiveChart();
}

root.addEventListener('click', (event) => {
  const dialog = event.target instanceof HTMLDialogElement ? event.target : null;
  if (dialog && dialog.open) {
    const rect = dialog.getBoundingClientRect();
    const outside = event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom;
    if (outside) {
      dialog.close();
      return;
    }
  }
  const button = event.target.closest('button');
  if (!button) return;
  if (button.id === 'theme') {
    toggleTheme();
    return;
  }
  if (!state.doc) return;
  if (button.dataset.view) {
    state.view = button.dataset.view;
    paint(`[data-view="${CSS.escape(state.view)}"]`);
  } else if (button.dataset.question != null) {
    state.question = Number(button.dataset.question);
    state.review = emptyReview(state.doc.questions[state.question].statements);
    paint(`[data-question="${CSS.escape(String(state.question))}"]`);
  } else if (button.dataset.evalChart != null) {
    state.evalChart = Number(button.dataset.evalChart);
    paint(`[data-eval-chart="${CSS.escape(String(state.evalChart))}"]`);
  } else if (button.dataset.record) {
    openRecord(button.dataset.record, button);
  } else if (button.dataset.disposition) {
    try {
      state.review = applyReview(state.review, button.dataset.statement, button.dataset.disposition);
      paint(`[data-statement="${CSS.escape(button.dataset.statement)}"][data-disposition="${CSS.escape(button.dataset.disposition)}"]`);
    } catch (error) {
      const note = document.querySelector('#flu-sign-note');
      if (note) note.textContent = error.message;
    }
  } else if (button.id === 'flu-sign') {
    const note = document.querySelector('#flu-sign-note');
    if (!canSign(state.review)) {
      if (note) note.textContent = '签批前需要逐条处置。';
      return;
    }
    state.review = signReview(state.review);
    paint('#flu-export');
  } else if (button.id === 'flu-export') {
    download('fluvax-review.md', reviewMarkdown(state.review, state.doc.boundary, state.doc.dataset_version));
  } else if (button.id === 'flu-reset') {
    state.review = emptyReview(state.doc.questions[state.question].statements);
    paint('#flu-reset');
  } else if (button.id === 'flu-close') {
    document.querySelector('#flu-drawer')?.close();
  }
});

root.addEventListener('change', (event) => {
  const target = event.target;
  if (target.id === 'flu-tier') {
    state.tier = target.value;
    updateRecordsTable();
  } else if (target.id === 'flu-source') {
    state.source = target.value;
    updateRecordsTable();
  }
});

root.addEventListener('input', (event) => {
  const target = event.target;
  if (target.id !== 'flu-query') return;
  state.text = target.value;
  updateRecordsTable();
});

async function boot() {
  applyTheme();
  paint();
  try {
    const response = await fetch(new URL('./fluvax/workbench.json', location.href));
    if (!response.ok) throw new Error('无法读取离线演示数据');
    state.doc = await response.json();
    state.review = emptyReview(state.doc.questions[0].statements);
    state.mode = '离线演示数据';
    state.error = false;
    paint();
  } catch (error) {
    state.mode = error.message;
    state.error = true;
    paint();
    return;
  }
  try {
    const response = await fetch(`${apiBase}/api/v1/health`, { signal: AbortSignal.timeout(1500) });
    const health = response.ok ? await response.json() : null;
    state.mode = !response.ok ? '离线演示数据（本地接口未连接）'
      : sameSnapshot(health, state.doc) ? '本地接口在线，快照一致'
        : '离线演示数据（接口快照与当前版本不一致）';
  } catch {
    state.mode = '离线演示数据（本地接口未连接）';
  }
  updateModeStatus();
}

void boot();

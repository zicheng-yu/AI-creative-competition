import './style.css';
import { mountChart } from './charts.js';
import { benchmarkPanel, evidenceDetails, evidencePanel, findingsPanel, reportPanel } from './components.js';
import { html } from './format.js';
import { readCharts } from './import.js';

const root = document.querySelector('#app');

const TRACKS = [
  {
    id: 'electrical',
    href: './electrical.html',
    title: '图枢电析',
    domain: '工业制造 · 电气图纸解析与 BOM 审图',
    summary: '内置四张配电原理样图，支持图纸定位、回路拓扑联动、在线 BOM 编辑与离线评测。',
    action: '进入审图工作台',
  },
  {
    id: 'sucompute',
    href: './sucompute.html',
    title: '苏算绿枢',
    domain: '算力调度 · 长三角算网协同沙盘',
    summary: '内置 16 节点 168 小时仿真回放，支持多场景策略对比、故障溯源与碳减排凭证审计。',
    action: '进入算网沙盘',
  },
  {
    id: 'fluvax',
    href: './fluvax.html',
    title: '流盾智研',
    domain: '循证科研 · 流感免疫原证据工作台',
    summary: '内置已审核证据快照，支持多维证据对比、循证问答溯源与专家人机签批导出。',
    action: '进入证据工作台',
  },
];

const BRAND_MARK = `<svg class="app-logo" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">
  <rect x="3" y="3" width="11" height="11" rx="1.5"/>
  <path d="M9 14v5.5a1.5 1.5 0 0 0 1.5 1.5h9a1.5 1.5 0 0 0 1.5-1.5v-9A1.5 1.5 0 0 0 19.5 9H14"/>
</svg>`;

const state = {
  theme: localStorage.getItem('workbench-theme') === 'dark' ? 'dark' : 'light',
  mode: 'mock',
  id: null,
  list: [],
  workspace: null,
  selectedChart: null,
  filter: 'all',
  exportFormat: 'md',
  loading: false,
  offline: false,
  error: '',
  importNote: '',
  imports: null,
};

let requested = 0;
let importRequested = 0;
let disposeChart;

async function request(path, options = {}, timeoutMs = 5000) {
  const merged = { ...options };
  if (!merged.signal && typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function') {
    merged.signal = AbortSignal.timeout(timeoutMs);
  }
  let response;
  try {
    response = await fetch(path, merged);
  } catch {
    const err = new Error('本地共用工作台接口（127.0.0.1:8061）未连接');
    err.offline = true;
    throw err;
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    if (typeof data?.detail === 'string') {
      const err = new Error(data.detail);
      err.offline = false;
      throw err;
    }
    if (Array.isArray(data?.detail) && data.detail.length) {
      const msg = data.detail.map((item) => item?.msg).filter(Boolean).join('；') || '请求参数校验失败';
      const err = new Error(msg);
      err.offline = false;
      throw err;
    }
    const err = new Error('本地共用工作台接口（127.0.0.1:8061）未连接');
    err.offline = true;
    throw err;
  }
  return response;
}

function remember() {
  document.documentElement.dataset.theme = state.theme;
  localStorage.setItem('workbench-theme', state.theme);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute('content', state.theme === 'dark' ? '#0d1014' : '#f6f7f9');
  }
}

function focused() {
  const element = document.activeElement;
  if (!element || !root.contains(element)) return null;
  if (element.id) return `#${CSS.escape(element.id)}`;
  const key = ['theme', 'mode', 'chart', 'workspace', 'export', 'import', 'retry'].find((name) => element.hasAttribute(`data-${name}`));
  if (!key) return null;
  const value = element.getAttribute(`data-${key}`);
  return value ? `[data-${key}="${CSS.escape(value)}"]` : `[data-${key}]`;
}

function modeText() {
  if (state.workspace) {
    return state.mode === 'mock' ? '样例接口已连' : '真实数据接口';
  }
  if (state.loading) return '检测接口中';
  return '独立离线运行';
}

function renderWorkspaceBody(data, charts, current) {
  if (state.loading && !data) {
    return '<div class="state-note" role="status"><p>正在加载本地共用工作台接口…</p></div>';
  }

  const parts = [];

  if (!data && state.offline) {
    parts.push(`<div class="hub-offline-panel" role="status">
      <div class="hub-offline-copy">
        <h3>本地共用接口未启动</h3>
        <p>三个赛道工作台均已内置离线数据，可直接打开体验。启动本地共用接口（127.0.0.1:8061）可解锁在线联调与多格式报告导出，也可立即导入本地 CSV 或 JSON 预览图表。</p>
      </div>
      <button class="btn-ghost quiet" type="button" data-retry>重新检测接口</button>
    </div>`);
  } else if (!data && state.error) {
    parts.push(`<div class="state-note error" role="alert"><p>${html(state.error)}</p><button class="btn-ghost quiet" type="button" data-retry>重新加载</button></div>`);
  }

  if (state.importNote) {
    parts.push(`<div class="import-note" role="status"><p>${html(state.importNote)}</p>${state.imports ? `<button class="text-button" type="button" data-restore>${data ? '恢复工作区数据' : '清除本地预览'}</button>` : ''}</div>`);
  }

  if (data) {
    parts.push(`<p class="hub-workspace-summary">${html(data.summary)}</p>`);
    parts.push(`<div class="work-area">
      <div class="evaluation">${benchmarkPanel(charts, current, { context: '离线评测', headingTag: 'h3' })}${evidencePanel(data.sources, 'h3')}</div>
      <div class="review">${findingsPanel(data.findings, state.filter, 'h3')}${reportPanel(state.exportFormat, 'h3')}</div>
    </div>`);
  } else if (state.imports && charts.length) {
    parts.push(benchmarkPanel(charts, current, { context: '本地导入预览', headingTag: 'h3' }));
  }

  return parts.join('');
}

function render() {
  const focusTarget = focused();
  disposeChart?.();
  disposeChart = undefined;

  const data = state.workspace;
  const charts = state.imports || data?.charts || [];
  const current = charts.find((chart) => chart.id === state.selectedChart) ?? charts[0];
  const workspaceMeta = data
    ? `${state.mode === 'mock' ? '样例数据' : '真实数据'} · ${data.version}`
    : '本地共用接口 127.0.0.1:8061 · 支持离线图表导入';

  root.innerHTML = `<header class="app-header">
      <div class="app-header-inner">
        <a class="app-brand" href="./index.html">${BRAND_MARK}<strong class="app-wordmark">赛道演示工作台</strong></a>
        <nav class="app-nav" aria-label="赛道切换">
          <a href="./index.html" aria-current="page">总览</a>
          <a href="./electrical.html">图枢电析</a>
          <a href="./sucompute.html">苏算绿枢</a>
          <a href="./fluvax.html">流盾智研</a>
        </nav>
        <div class="app-actions">
          <span id="hub-mode" class="app-mode${data ? ' is-live' : ''}">${html(modeText())}</span>
          <button id="theme" class="btn-ghost" type="button" data-theme aria-pressed="${state.theme === 'dark'}">${state.theme === 'dark' ? '切换浅色' : '切换深色'}</button>
        </div>
      </div>
    </header>
    <main id="main" class="hub-main" tabindex="-1">
      <section class="hub-directory" aria-labelledby="hub-title">
        <div class="hub-directory-head">
          <h1 id="hub-title">竞赛赛道工作台</h1>
          <p>内置三赛道离线样例工作台，支持独立进入操作与共用评测报告联调。</p>
        </div>
        <div class="track-grid">
          ${TRACKS.map((track) => `<a class="track-card track-card--${track.id}" href="${track.href}">
            <div class="track-card-head">
              <h2>${html(track.title)}</h2>
              <p class="track-card-domain">${html(track.domain)}</p>
            </div>
            <p class="track-card-summary">${html(track.summary)}</p>
            <span class="track-card-action">${html(track.action)} <span aria-hidden="true">↗</span></span>
          </a>`).join('')}
        </div>
      </section>
      <section class="hub-workspace" aria-labelledby="workspace-title">
        <div class="hub-workspace-bar">
          <div>
            <h2 id="workspace-title">${data ? html(data.title) : '共用评测与追溯联调'}</h2>
            <p class="hub-workspace-meta">${html(workspaceMeta)}</p>
          </div>
          <div class="hub-toolbar">
            ${state.list.length ? `<div class="segmented" role="group" aria-label="切换共用工作区">
              ${state.list.map((item) => `<button type="button" data-workspace="${html(item.id)}" aria-pressed="${item.id === state.id}" aria-current="${item.id === state.id ? 'page' : 'false'}">${html(item.title)}</button>`).join('')}
            </div>` : ''}
            <div class="segmented mode" role="group" aria-label="数据模式">
              <button type="button" data-mode="mock" aria-pressed="${state.mode === 'mock'}">样例</button>
              <button type="button" data-mode="real" aria-pressed="${state.mode === 'real'}">真实数据</button>
            </div>
            <button id="import" class="btn-ghost quiet" type="button" data-import>导入评测数据</button>
            <input type="file" id="import-file" aria-label="导入评测数据" accept=".json,.csv,application/json,text/csv" hidden>
          </div>
        </div>
        ${renderWorkspaceBody(data, charts, current)}
      </section>
    </main>
    <dialog id="drawer" class="drawer" aria-labelledby="source-title"></dialog>`;

  if (current) {
    const chartHost = document.querySelector('#chart');
    if (chartHost) {
      disposeChart = mountChart(chartHost, current, state.theme === 'dark');
    }
  }
  if (focusTarget) {
    root.querySelector(focusTarget)?.focus({ preventScroll: true });
  }
}

async function load(mode, id) {
  const call = ++requested;
  Object.assign(state, {
    mode,
    id,
    workspace: null,
    imports: null,
    filter: 'all',
    importNote: '',
    offline: false,
    error: '',
    loading: true,
  });
  render();
  try {
    const query = new URLSearchParams({ mode });
    const index = await (await request(`/api/v1/workspaces?${query}`)).json();
    if (call !== requested) return;
    state.list = Array.isArray(index.workspaces) ? index.workspaces : [];
    state.id = state.list.find((item) => item.id === id)?.id ?? state.list[0]?.id ?? null;
    if (!state.id) throw new Error('真实数据目录没有可用工作区。');
    const data = await (await request(`/api/v1/workspaces/${encodeURIComponent(state.id)}?${query}`)).json();
    if (call !== requested) return;
    Object.assign(state, { workspace: data, selectedChart: data.charts?.[0]?.id ?? null, offline: false, error: '' });
  } catch (error) {
    if (call !== requested) return;
    Object.assign(state, {
      offline: Boolean(error?.offline),
      error: error?.message || '工作区加载失败',
      list: [],
    });
  }
  if (call === requested) {
    state.loading = false;
    render();
  }
}

function openSource(id, trigger) {
  const item = state.workspace?.sources?.find((source) => source.source_id === id);
  if (!item) return;
  const drawer = document.querySelector('#drawer');
  if (!drawer) return;
  drawer.innerHTML = evidenceDetails(item);
  drawer.showModal();
  drawer.addEventListener('close', () => trigger?.focus({ preventScroll: true }), { once: true });
}

async function exportReport(format, button) {
  const workspace = state.workspace;
  if (!workspace) return;
  const payload = { ...workspace, charts: state.imports || workspace.charts };
  const notice = document.querySelector('#export-status');
  const select = document.querySelector('#export-format');
  if (button) button.disabled = true;
  if (select) select.disabled = true;
  if (notice) notice.textContent = '正在生成报告…';
  try {
    const blob = await (await request(`/api/v1/reports/${encodeURIComponent(format)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }, 30000)).blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${workspace.id}-report.${format}`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    if (notice) notice.textContent = '报告已生成。';
  } catch (error) {
    if (notice) notice.textContent = `导出失败。 ${error.message}`;
  } finally {
    if (button) button.disabled = false;
    if (select) select.disabled = false;
  }
}

root.addEventListener('click', (event) => {
  if (event.target instanceof HTMLDialogElement && event.target.id === 'drawer') {
    const rect = event.target.getBoundingClientRect();
    const inside = event.clientX >= rect.left && event.clientX <= rect.right
      && event.clientY >= rect.top && event.clientY <= rect.bottom;
    if (!inside || (event.clientX === 0 && event.clientY === 0)) {
      event.target.close();
    }
    return;
  }

  const button = event.target.closest('button');
  if (!button) return;
  const action = button.dataset;

  if ('theme' in action) {
    state.theme = state.theme === 'dark' ? 'light' : 'dark';
    remember();
    render();
  } else if (action.workspace && action.workspace !== state.id) {
    void load(state.mode, action.workspace);
  } else if (action.mode && action.mode !== state.mode) {
    state.list = [];
    void load(action.mode, state.id);
  } else if ('retry' in action) {
    void load(state.mode, state.id);
  } else if (action.chart) {
    state.selectedChart = action.chart;
    render();
  } else if (action.source) {
    openSource(action.source, button);
  } else if ('close' in action) {
    document.querySelector('#drawer')?.close();
  } else if ('highlight' in action) {
    const mark = document.querySelector('#highlight');
    mark?.scrollIntoView({ block: 'center' });
    mark?.focus({ preventScroll: true });
  } else if ('import' in action) {
    document.querySelector('#import-file')?.click();
  } else if ('restore' in action) {
    Object.assign(state, {
      imports: null,
      importNote: '',
      selectedChart: state.workspace?.charts?.[0]?.id ?? null,
    });
    render();
    document.querySelector('#import')?.focus();
  } else if (action.export) {
    void exportReport(action.export, button);
  }
});

root.addEventListener('change', async (event) => {
  const target = event.target;
  if (target.id === 'severity') {
    state.filter = target.value;
    render();
  } else if (target.id === 'export-format') {
    state.exportFormat = target.value;
    const submit = document.querySelector('#export-submit');
    if (submit) submit.dataset.export = target.value;
  } else if (target.id === 'import-file' && target.files?.[0]) {
    const selection = ++importRequested;
    const file = target.files[0];
    const workspace = state.workspace;
    try {
      if (file.size > 2_000_000) throw new Error('请选择小于 2 MB 的文件。');
      const charts = await readCharts(file);
      if (state.workspace !== workspace || selection !== importRequested) return;
      Object.assign(state, {
        imports: charts,
        selectedChart: charts[0]?.id ?? null,
        importNote: `已载入 ${file.name}`,
      });
    } catch (error) {
      if (state.workspace !== workspace || selection !== importRequested) return;
      state.importNote = error?.message || '文件解析失败。';
    }
    render();
    document.querySelector('#import')?.focus();
  }
});

remember();
void load('mock', null);

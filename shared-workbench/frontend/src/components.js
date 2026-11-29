import { html, labels, percent } from './format.js';

const HEADING_TAGS = new Set(['h2', 'h3', 'h4']);
const NEXT_HEADING = { h2: 'h3', h3: 'h4', h4: 'h5' };

function safeHeading(tag, fallback = 'h2') {
  return HEADING_TAGS.has(tag) ? tag : fallback;
}

export function benchmarkPanel(charts, selected, contextOrOptions = '离线评测', maybeOptions = {}) {
  const opts = typeof contextOrOptions === 'object' && contextOrOptions !== null
    ? contextOrOptions
    : { context: contextOrOptions, ...maybeOptions };
  const context = opts.context ?? '离线评测';
  const headingTag = safeHeading(opts.headingTag, 'h2');
  const headingId = opts.headingId ?? 'benchmark';
  const hideHeading = Boolean(opts.hideHeading);

  if (!charts?.length) {
    return `<div class="panel empty">${hideHeading ? '' : `<${headingTag} id="${html(headingId)}">评测数据</${headingTag}>`}<p>导入 JSON 或 CSV 后查看策略对比。</p></div>`;
  }

  const current = typeof selected === 'number'
    ? (charts[selected] ?? charts[0])
    : (selected ?? charts[0]);
  const meta = [context, current.unit ? `单位 ${current.unit}` : ''].filter(Boolean).join(' · ');

  return `<section class="panel benchmark" ${hideHeading ? `aria-label="${html(current.title)}"` : `aria-labelledby="${html(headingId)}"`}>
    <div class="panel-head">
      <div>${hideHeading ? '' : `<${headingTag} id="${html(headingId)}">${html(current.title)}</${headingTag}>`}${meta ? `<p class="panel-meta">${html(meta)}</p>` : ''}</div>
      <div class="segmented" role="group" aria-label="选择图表">
        ${charts.map((chart) => {
          const tabLabel = chart.shortTitle || chart.title;
          return `<button type="button" data-chart="${html(chart.id)}" aria-pressed="${chart.id === current.id}" title="${html(chart.title)}">${html(tabLabel)}</button>`;
        }).join('')}
      </div>
    </div>
    <div id="chart" class="chart" role="img" aria-label="${html(current.title)}。可在下方查看数值表。"></div>
    <details class="chart-table"><summary>查看数值表</summary>
      <div class="table-scroll"><table><thead><tr><th scope="col">策略</th>${current.axes.map((axis) => `<th scope="col">${html(axis.label)}</th>`).join('')}</tr></thead>
      <tbody>${current.series.map((series) => `<tr><th scope="row">${html(series.name)}</th>${series.values.map((value) => `<td>${value == null ? '--' : html(value)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    </details>
  </section>`;
}

export function findingsPanel(findings, filter = 'all', headingTag = 'h3') {
  const tag = safeHeading(headingTag, 'h3');
  const itemTag = NEXT_HEADING[tag] || 'h4';
  const list = Array.isArray(findings) ? findings : [];
  const subset = filter === 'all' ? list : list.filter((item) => item.severity === filter);
  const filters = [['all', '全部'], ...Object.entries(labels)];
  return `<section class="panel findings" aria-labelledby="findings">
    <div class="panel-head">
      <div><${tag} id="findings">规则与约束</${tag}><p>按等级定位待复核项</p></div>
      <label class="filter"><span class="sr-only">风险等级</span><select id="severity" class="field">${filters.map(([key, title]) =>
        `<option value="${key}" ${key === filter ? 'selected' : ''}>${title}</option>`).join('')}</select></label>
    </div>
    <div class="finding-list">${subset.length ? subset.map((item) => {
      const severity = labels[item.severity] ? item.severity : 'pass';
      return `<article class="finding finding--${html(severity)}">
        <div class="finding-title"><span class="finding-severity finding-severity--${html(severity)}">${html(labels[severity])}</span><${itemTag} class="finding-heading">${html(item.title)}</${itemTag}></div>
        <p>${html(item.detail)}</p>
        ${item.recommendation ? `<p class="recommendation">${html(item.recommendation)}</p>` : ''}
        ${item.source_id ? `<button type="button" class="text-button" data-source="${html(item.source_id)}">定位来源 <span aria-hidden="true">↗</span></button>` : ''}
      </article>`;
    }).join('') : '<p class="empty">该等级暂无记录。</p>'}</div>
  </section>`;
}

export function evidencePanel(sources, headingTag = 'h3') {
  const tag = safeHeading(headingTag, 'h3');
  const list = Array.isArray(sources) ? sources : [];
  return `<section class="panel evidence" aria-labelledby="evidence">
    <div class="panel-head"><div><${tag} id="evidence">来源记录</${tag}><p>查看识别片段与原文</p></div></div>
    <div class="source-list">${list.length ? list.map((source) => `<button type="button" class="source" data-source="${html(source.source_id)}">
      <span class="source-copy"><strong>${html(source.title)}</strong><span>${html(source.raw_snippet)}</span></span>
      <span class="source-confidence">${percent(source.confidence)}</span>
    </button>`).join('') : '<p class="empty">暂无来源记录。</p>'}</div>
  </section>`;
}

export function evidenceDetails(source, options = {}) {
  const headingId = options?.headingId || 'source-title';
  const closeLabel = options?.closeLabel || '关闭来源详情';
  const text = String(source?.source_text ?? '');
  const snippet = String(source?.raw_snippet ?? '');
  const start = snippet ? text.indexOf(snippet) : -1;

  let link = '';
  if (source?.source_url) {
    try {
      const url = new URL(source.source_url);
      if (['http:', 'https:'].includes(url.protocol)) {
        link = `<a class="text-button" href="${html(url.href)}" target="_blank" rel="noopener noreferrer">打开原文件 ↗</a>`;
      }
    } catch {
      link = '';
    }
  }

  let documentHtml = '';
  if (start >= 0) {
    const end = start + snippet.length;
    documentHtml = `${html(text.slice(0, start))}<mark id="highlight" tabindex="-1">${html(snippet)}</mark>${html(text.slice(end))}`;
  } else if (snippet) {
    documentHtml = `${html(text)}${text ? '\n\n' : ''}<mark id="highlight" tabindex="-1">${html(snippet)}</mark>`;
  } else {
    documentHtml = `<mark id="highlight" tabindex="-1">${html(text)}</mark>`;
  }

  return `<header class="drawer-header"><h2 id="${html(headingId)}">${html(source?.title)}</h2><button type="button" class="btn-ghost quiet icon-button" data-close aria-label="${html(closeLabel)}">×</button></header>
    <dl class="source-meta"><div><dt>来源编号</dt><dd>${html(source?.source_id)}</dd></div><div><dt>版本</dt><dd>${html(source?.version)}</dd></div><div><dt>置信度</dt><dd>${percent(source?.confidence)}</dd></div></dl>
    <div class="drawer-actions"><button type="button" class="btn-ghost quiet" data-highlight>跳到原文片段</button>${link}</div>
    <p class="source-document" aria-label="来源原文">${documentHtml}</p>`;
}

const formats = [
  ['md', 'Markdown (.md)'],
  ['pdf', 'PDF (.pdf)'],
  ['csv', 'CSV (.csv)'],
  ['xlsx', 'Excel (.xlsx)'],
];

export function reportPanel(selectedFormat = 'md', headingTag = 'h3') {
  const tag = safeHeading(headingTag, 'h3');
  const activeFormat = formats.some(([code]) => code === selectedFormat) ? selectedFormat : 'md';
  return `<section class="panel report" aria-labelledby="report">
    <div class="panel-head"><div><${tag} id="report">报告导出</${tag}><p>下载当前工作区的评测与记录</p></div></div>
    <div class="export-control">
      <label class="sr-only" for="export-format">选择报告格式</label>
      <select id="export-format" class="field" name="export-format">${formats.map(([code, label]) =>
        `<option value="${code}" ${code === activeFormat ? 'selected' : ''}>${label}</option>`).join('')}</select>
      <button id="export-submit" class="btn-primary" type="button" data-export="${html(activeFormat)}">导出报告</button>
    </div>
    <p id="export-status" class="export-status" role="status"></p>
  </section>`;
}

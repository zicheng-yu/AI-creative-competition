import { html } from '../format.js';
import { VIEWS, badge } from './model.js';

const BRAND_MARK = `<svg class="app-logo" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">
  <rect x="3" y="3" width="11" height="11" rx="1.5"/>
  <path d="M9 14v5.5a1.5 1.5 0 0 0 1.5 1.5h9a1.5 1.5 0 0 0 1.5-1.5v-9A1.5 1.5 0 0 0 19.5 9H14"/>
</svg>`;

export const tierLabel = {
  T1_WET_LAB_ASSAY: 'T1 公开实验记录',
  T2_SURVEILLANCE: 'T2 监测元数据',
  T3_PEER_REVIEWED_LIT: 'T3 同行评议题名',
  T4_COMPUTATIONAL: 'T4 计算预测',
};

export const sourceTypeLabel = {
  PUBMED_LITERATURE: 'PubMed 文献',
  NCBI_NUCCORE: 'NCBI 核酸登录',
  PDB_STRUCTURE: 'RCSB PDB 结构',
  IEDB_EPITOPE: 'IEDB 表位记录',
  UNIPROT_RECORD: 'UniProt 蛋白条目',
};

export const reviewStatusLabel = {
  accepted: '已审核',
  flagged: '待复核',
};

export const gapLabel = {
  no_T1_record: '缺 T1 湿实验记录',
  no_T2_record: '缺 T2 监测元数据',
  version_mismatch: '存在版本差异',
  dossier_review_open: '档案复核未闭环',
  source_review_open: '来源条目待复核',
};

const dispositionLabel = {
  accept: '采纳',
  flag_doubt: '标疑',
  reject: '不采纳',
};

const agentStepLabel = {
  MetadataTimelineAgent: '元数据时间线',
  EvidenceRetrievalAgent: '多路证据检索',
  DossierComparisonAgent: '五维档案比较',
  UncertaintyAuditAgent: '不确定性与合规审计',
};

const agentStatusLabel = {
  complete: '已完成',
  skipped: '本问无需触发',
};

function formatSourceType(code) {
  return sourceTypeLabel[code] || code || '--';
}

function formatReviewStatus(code) {
  return reviewStatusLabel[code] || code || '--';
}

function formatGap(code) {
  return gapLabel[code] || code;
}

function safeExternalUrl(raw) {
  if (!raw) return null;
  try {
    const parsed = new URL(raw);
    return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : null;
  } catch {
    return null;
  }
}

export function appHeader(mode, theme = 'light') {
  const dark = theme === 'dark';
  return `<header class="app-header">
    <div class="app-header-inner">
      <a class="app-brand" href="./index.html">${BRAND_MARK}<strong class="app-wordmark">流盾智研</strong></a>
      <nav class="app-nav" aria-label="赛道切换">
        <a href="./index.html">总览</a>
        <a href="./electrical.html">图枢电析</a>
        <a href="./sucompute.html">苏算绿枢</a>
        <a href="./fluvax.html" aria-current="page">流盾智研</a>
      </nav>
      <div class="app-actions">
        <span id="flu-mode" class="app-mode${mode.includes('在线') ? ' is-live' : ''}">${html(mode)}</span>
        <button id="theme" class="btn-ghost" type="button" aria-pressed="${dark}">${dark ? '切换浅色' : '切换深色'}</button>
      </div>
    </div>
  </header>`;
}

export function statusShell(mode, theme = 'light', isError = false) {
  return `${appHeader(mode, theme)}
  <main id="main" class="flu-main" tabindex="-1">
    <div class="flu-page-head">
      <h1>证据工作台</h1>
    </div>
    <div class="state-note${isError ? ' error' : ''}" role="${isError ? 'alert' : 'status'}">
      <p>${html(mode)}</p>
    </div>
  </main>`;
}

function banner(doc, mode) {
  return `<aside class="flu-banner" role="note">
    <p class="flu-boundary-text">${html(doc.boundary)}</p>
    <p class="flu-banner-meta tabular"><strong>数据版本 ${html(doc.dataset_version)}</strong> · 快照 ${html(doc.snapshot_id.slice(0, 12))} · ${html(mode)}</p>
  </aside>`;
}

function recordButton(row) {
  return `<button type="button" class="flu-badge flu-cite" data-record="${html(row.evidence_id)}|${html(row.dataset_version)}">${html(badge(row))}</button>`;
}

export function renderRecordRows(visible) {
  if (!visible.length) {
    return '<tr><td colspan="4" class="flu-empty-cell">没有匹配记录。</td></tr>';
  }
  return visible.map((row) => `<tr>
    <td class="col-record">${recordButton(row)}<div class="flu-record-title">${html(row.title)}</div></td>
    <td class="col-tier">${html(tierLabel[row.evidence_tier] || row.evidence_tier)}</td>
    <td class="col-date tabular">${html(row.ingested_at)}</td>
    <td class="col-status"><span class="flu-status flu-status--${html(row.review_status)}">${html(formatReviewStatus(row.review_status))}</span></td>
  </tr>`).join('');
}

function snapshot(doc, state) {
  const tiers = ['all', ...new Set(doc.records.map((row) => row.evidence_tier))];
  const sources = ['all', ...new Set(doc.records.map((row) => row.source_type))];
  return `<section class="flu-section" aria-labelledby="flu-snapshot-heading">
    <div class="flu-section-head">
      <div>
        <h2 id="flu-snapshot-heading">锁定快照</h2>
        <p class="flu-note">只读已审核材料，没有开放上传入口，全部条目可逐条追溯来源。</p>
      </div>
      <span id="flu-records-count" class="flu-count tabular">共 ${state.visible.length} / ${doc.records.length} 条</span>
    </div>
    <ul class="flu-releases tabular">${doc.releases.map((row) => `<li><strong>${html(row.dataset_version)}</strong><span>${html(row.released_at)}</span>${row.previous_version ? `<span>上一版 ${html(row.previous_version)}</span>` : '<span>初始基线版本</span>'}</li>`).join('')}</ul>
    <div class="panel flu-table-panel">
      <div class="flu-filters">
        <label class="flu-filter-item"><span>等级</span><select id="flu-tier" class="field">${tiers.map((tier) => `<option value="${html(tier)}" ${tier === state.tier ? 'selected' : ''}>${html(tier === 'all' ? '全部等级' : tierLabel[tier] || tier)}</option>`).join('')}</select></label>
        <label class="flu-filter-item"><span>来源</span><select id="flu-source" class="field">${sources.map((source) => `<option value="${html(source)}" ${source === state.source ? 'selected' : ''}>${html(source === 'all' ? '全部来源' : formatSourceType(source))}</option>`).join('')}</select></label>
        <label class="flu-filter-item flu-filter-search"><span>检索</span><input id="flu-query" class="field" value="${html(state.text)}" placeholder="检索证据编号、文献号或题名" autocomplete="off"></label>
      </div>
      <div class="table-scroll flu-table-wrap">
        <table class="flu-table">
          <thead><tr><th scope="col">记录与题名</th><th scope="col">等级</th><th scope="col">接入时间</th><th scope="col">审阅</th></tr></thead>
          <tbody id="flu-records-body">${renderRecordRows(state.visible)}</tbody>
        </table>
      </div>
    </div>
  </section>`;
}

function timeline(doc) {
  const curve = doc.timeline.curve;
  const heat = doc.timeline.heatmap;
  return `<section class="flu-section" aria-labelledby="flu-timeline-heading">
    <div class="flu-section-head">
      <div>
        <h2 id="flu-timeline-heading">引用时间线与来源热力</h2>
        <p class="flu-note">曲线和热力来自资料的出版日、接入日和来源类型，不是新的进化模型。</p>
      </div>
      <span class="flu-count tabular">曲线点数 ${curve.length} · 未标出版日 ${doc.timeline.undated_documents.length} 条</span>
    </div>
    <div class="panel flu-chart-panel">
      <div id="flu-chart" class="flu-chart" role="img" aria-label="出版与接入计数趋势图"></div>
    </div>
    <div class="panel flu-table-panel">
      <div class="panel-head">
        <div><h3>来源接入覆盖矩阵</h3><p class="panel-meta">按接入月份与来源类型统计记录条数及缺出版日条目</p></div>
      </div>
      <div class="table-scroll flu-table-wrap">
        <table class="flu-table">
          <thead><tr><th scope="col">接入月</th><th scope="col">来源</th><th scope="col">条数</th><th scope="col">缺出版日</th></tr></thead>
          <tbody>
            ${heat.map((cell) => `<tr><td class="tabular">${html(cell.month)}</td><td>${html(formatSourceType(cell.source))}</td><td class="tabular">${cell.records}</td><td class="tabular">${cell.missing.published_on}</td></tr>`).join('')}
          </tbody>
        </table>
      </div>
      <p class="flu-table-footnote tabular">曲线点数 ${curve.length}。未标出版日的记录 ${doc.timeline.undated_documents.length} 条，日期以来源精度为准。</p>
    </div>
  </section>`;
}

function traceSummary(entry) {
  if (entry.step === 'MetadataTimelineAgent') {
    return `时间区间 ${entry.periods ?? 0} 个 · 热力单元 ${entry.heatmap_cells ?? 0} 项`;
  }
  if (entry.step === 'EvidenceRetrievalAgent') {
    const r = entry.routes || {};
    return `BM25 ${r.bm25 ?? 0} / 稠密 ${r.dense ?? 0} / 图谱 ${r.graph ?? 0} → 选定 ${entry.selected ?? 0} 条`;
  }
  if (entry.step === 'DossierComparisonAgent') {
    return entry.status === 'skipped'
      ? '单问模式未展开五维档案比较'
      : `比较档案 ${entry.dossiers ?? 0} 份 · 未决事项 ${entry.open_items ?? 0} 项`;
  }
  if (entry.step === 'UncertaintyAuditAgent') {
    const nli = entry.nli_signals?.ENTAIL ?? 0;
    const rej = entry.rejected ? Object.values(entry.rejected).reduce((acc, n) => acc + Number(n || 0), 0) : 0;
    return `通过 ${entry.accepted ?? 0} 条 · 拦截 ${rej} 条 · 蕴含核验 ${nli}`;
  }
  return '';
}

function qa(doc, state) {
  const question = doc.questions[state.question];
  const trace = Array.isArray(question.agent_trace) ? question.agent_trace : [];
  return `<section class="flu-section" aria-labelledby="flu-qa-heading">
    <div class="flu-section-head">
      <h2 id="flu-qa-heading">Task-1 循证问答</h2>
      <div class="segmented flu-questions" role="group" aria-label="选择循证问题">
        ${doc.questions.map((item, index) => `<button type="button" data-question="${index}" aria-pressed="${index === state.question}">${html(item.question_id)}</button>`).join('')}
      </div>
    </div>
    <div class="panel flu-qa-lead">
      <h3 class="flu-question-text">${html(question.query)}</h3>
      <p class="flu-qa-metrics tabular">Recall@5 <strong>${question.recall_at_5}</strong> · 耗时 <strong>${question.elapsed_ms.toFixed(1)} ms</strong> · 命中 ${html(question.hits.join('、'))}</p>
    </div>
    ${trace.length ? `<section class="panel flu-trace-panel" aria-labelledby="flu-trace-heading">
      <div class="panel-head"><div><h3 id="flu-trace-heading">四阶段协同溯源链路</h3><p class="panel-meta">记录本问的检索、比较与不确定性审计执行轨迹</p></div></div>
      <ol class="flu-agent-trace">${trace.map((entry) => `<li class="flu-trace-step flu-trace-step--${html(entry.status)}">
        <div class="flu-trace-top"><strong>${html(agentStepLabel[entry.step] || entry.step)}</strong><span class="flu-trace-status">${html(agentStatusLabel[entry.status] || entry.status)}</span></div>
        <p class="tabular">${html(traceSummary(entry))}</p>
      </li>`).join('')}</ol>
    </section>` : ''}
    <ol class="flu-statements">${question.statements.map((row, idx) => `<li class="panel flu-statement">
      <div class="flu-statement-head">
        <span class="flu-statement-index tabular">${idx + 1}</span>
        <p class="flu-statement-text">${html(row.text)}</p>
      </div>
      <div class="flu-statement-meta">
        ${recordButton(row)}
        <span class="flu-tier">${html(tierLabel[row.evidence_tier] || row.evidence_tier)}</span>
      </div>
    </li>`).join('')}</ol>
  </section>`;
}

function compare(doc) {
  return `<section class="flu-section" aria-labelledby="flu-compare-heading">
    <div class="flu-section-head">
      <div>
        <h2 id="flu-compare-heading">Task-2 证据维度</h2>
        <p class="flu-note">${html(doc.score_note)}</p>
      </div>
    </div>
    <div class="flu-compare-grid">
      <div class="panel flu-chart-panel flu-radar-panel">
        <div class="panel-head"><div><h3>证据治理五维雷达</h3><p class="panel-meta">涵盖来源覆盖、版本一致、引用无交叉冲突、等级覆盖与未决事项</p></div></div>
        <div id="flu-chart" class="flu-chart" role="img" aria-label="证据治理五维雷达图"></div>
      </div>
      <div class="flu-cards">${doc.dossiers.map((row) => {
        const dim = row.evidence_dimensions;
        const conflicts = dim.citation_conflicts.map((item) => `${item.left_ref} ↔ ${item.right_ref}`).join('；') || '无';
        const gaps = (dim.evidence_gaps || []).map(formatGap).join('、') || '无';
        const hasConflict = dim.citation_conflicts.length > 0;
        const hasGap = dim.evidence_gaps.length > 0 || (row.review_status?.open_items?.length ?? 0) > 0;
        const tone = hasConflict ? 'conflict' : hasGap ? 'gap' : 'clean';
        const statusTone = hasConflict ? 'conflict' : hasGap ? 'warn' : 'accepted';
        const anchors = row.evidence_traceability?.anchors ?? [];
        const annotation = row.review_status?.operator_annotation;
        return `<article class="panel flu-card flu-card--${tone}${hasConflict ? ' is-open' : ''}">
          <div class="flu-card-head">
            <h3>${html(row.label)}</h3>
            <span class="flu-status flu-status--${statusTone}">${hasConflict ? '存在引用交叉' : hasGap ? '有待补证据项' : '治理完整'}</span>
          </div>
          <p class="flu-card-meta tabular">来源 ${row.source_coverage.count} · 版本${row.version_consistency.consistent ? '一致' : '不一致'} · ${html(Object.entries(dim.tier_distribution).filter(([, c]) => c > 0).map(([tier, count]) => `${tierLabel[tier] || tier} ${count}`).join(' · '))}</p>
          ${annotation ? `<p class="flu-card-annotation">${html(annotation)}</p>` : ''}
          <dl class="flu-card-facts">
            <div><dt>引用交叉</dt><dd>${html(conflicts)}</dd></div>
            <div><dt>证据空白</dt><dd>${html(gaps)}</dd></div>
          </dl>
          ${anchors.length ? `<div class="flu-anchors" aria-label="关联证据锚点"><span class="flu-anchors-label">证据锚点</span><div class="flu-anchor-list">${anchors.map((a) => `<button type="button" class="text-button flu-anchor-link tabular" data-record="${html(a.evidence_id)}|${html(a.dataset_version)}">${html(a.evidence_id)}</button>`).join('')}</div></div>` : ''}
        </article>`;
      }).join('')}</div>
    </div>
  </section>`;
}

function review(doc, state) {
  const local = state.review;
  const metrics = doc.metrics;
  const totalCount = local.statements.length;
  const disposedCount = local.statements.filter((row) => Boolean(local.dispositions[row.statement_id])).length;
  const evalCharts = (doc.charts || []).slice(0, 2);
  const evalIndex = evalCharts[state.evalChart] ? state.evalChart : 0;
  const activeChart = evalCharts[evalIndex];

  const kpis = [
    ['Task-1 Recall@5 / nDCG@5', `${metrics.task_1.recall_at_5} / ${metrics.task_1.ndcg_at_5.toFixed(3)}`, `中位延迟 ${metrics.task_1.median_ms.toFixed(1)} ms`],
    ['引用与版本锁一致', `${metrics.citations.accepted_matching_lock}/${metrics.citations.accepted_total}`, '已接受引用严格绑定快照'],
    ['无检索草稿被接受', `${metrics.no_retrieval_baseline.accepted_statements}/${metrics.no_retrieval_baseline.submitted}`, '零无据陈述通过门禁'],
    ['疗效承诺探针拦截', `${metrics.compliance_gate.probe_effect_promise_rejected}/${metrics.compliance_gate.probe_submitted}`, '合规边界自动拒绝承诺'],
    ['档案与标注一致', `${metrics.task_2.dossiers_matching_gold}/${metrics.task_2.dossiers}`, '五维证据档案核对一致'],
    ['人工 SOP 基线', `${doc.manual_sop_baseline}`, '对照组状态如实标注'],
  ];

  return `<section class="flu-section" aria-labelledby="flu-review-heading">
    <div class="flu-section-head">
      <div>
        <h2 id="flu-review-heading">签批与离线评测</h2>
        <p class="flu-note">逐条完成专家处置后方可签批并导出已采纳引文清单。</p>
      </div>
      <div class="flu-signoff-meta tabular">
        <span class="flu-watermark${local.signed ? ' is-signed' : ''}">${html(local.watermark)}</span>
        <span class="flu-progress">已处置 ${disposedCount} / ${totalCount} 条</span>
      </div>
    </div>
    <ol class="flu-statements">${local.statements.map((row, idx) => {
      const current = local.dispositions[row.statement_id] || '';
      return `<li class="panel flu-statement flu-review-item${current ? ` is-${html(current)}` : ''}">
        <div class="flu-statement-head">
          <span class="flu-statement-index tabular">${idx + 1}</span>
          <p class="flu-statement-text">${html(row.text)}</p>
        </div>
        <div class="flu-review-controls">
          <div class="flu-statement-meta">
            ${recordButton(row)}
            <span class="flu-disposition-state">${html(dispositionLabel[current] || '未处置')}</span>
          </div>
          <div class="segmented flu-actions" role="group" aria-label="处置第 ${idx + 1} 条陈述">
            <button type="button" data-disposition="accept" data-statement="${html(row.statement_id)}" aria-pressed="${current === 'accept'}" ${local.signed ? 'disabled' : ''}>采纳</button>
            <button type="button" data-disposition="flag_doubt" data-statement="${html(row.statement_id)}" aria-pressed="${current === 'flag_doubt'}" ${local.signed ? 'disabled' : ''}>标疑</button>
            <button type="button" data-disposition="reject" data-statement="${html(row.statement_id)}" aria-pressed="${current === 'reject'}" ${local.signed ? 'disabled' : ''}>不采纳</button>
          </div>
        </div>
      </li>`;
    }).join('')}</ol>
    <div class="flu-signoff-bar">
      <button type="button" id="flu-sign" class="btn-primary" ${local.signed ? 'disabled' : ''}>签批当前问答</button>
      <button type="button" id="flu-export" class="btn-ghost quiet">导出 Markdown</button>
      <button type="button" id="flu-reset" class="text-button">恢复为草稿</button>
    </div>
    <p id="flu-sign-note" class="flu-sign-note" role="status" aria-live="polite"></p>
    <div class="flu-metrics-block">
      <h3>已测指标</h3>
      <div class="flu-kpi-grid">${kpis.map(([label, value, sub]) => `<article class="flu-kpi-cell">
        <span class="flu-kpi-label">${html(label)}</span>
        <strong class="flu-kpi-value tabular">${html(value)}</strong>
        <span class="flu-kpi-sub tabular">${html(sub)}</span>
      </article>`).join('')}</div>
    </div>
    ${activeChart ? `<section class="panel flu-chart-panel" aria-labelledby="flu-eval-chart-title">
      <div class="panel-head">
        <div>
          <h3 id="flu-eval-chart-title">${html(activeChart.title)}</h3>
          <p class="panel-meta">离线评测 · 固定基准快照实测数据</p>
        </div>
        ${evalCharts.length > 1 ? `<div class="segmented" role="group" aria-label="切换评测图表">
          ${evalCharts.map((chart, index) => `<button type="button" data-eval-chart="${index}" aria-pressed="${index === evalIndex}">${html(chart.title)}</button>`).join('')}
        </div>` : ''}
      </div>
      <div id="flu-chart" class="flu-chart" role="img" aria-label="${html(activeChart.title)}"></div>
    </section>` : ''}
  </section>`;
}

function panel(doc, state) {
  if (state.view === 'snapshot') return snapshot(doc, state);
  if (state.view === 'timeline') return timeline(doc);
  if (state.view === 'qa') return qa(doc, state);
  if (state.view === 'compare') return compare(doc);
  return review(doc, state);
}

export function page(doc, state) {
  const theme = state.theme || 'light';
  return `${appHeader(state.mode, theme)}
  <main id="main" class="flu-main" tabindex="-1">
    <div class="flu-page-head">
      <h1>证据工作台</h1>
    </div>
    ${banner(doc, state.mode)}
    <nav class="tabs flu-views" aria-label="工作台视图">
      ${VIEWS.map(([id, label]) => `<button type="button" data-view="${id}" aria-pressed="${state.view === id}">${label}</button>`).join('')}
    </nav>
    <div id="flu-panel">${panel(doc, state)}</div>
  </main>
  <dialog id="flu-drawer" class="drawer" aria-labelledby="flu-drawer-title"></dialog>`;
}

export function drawer(record) {
  if (!record) return '';
  const url = safeExternalUrl(record.source_url);
  return `<header class="drawer-header">
    <div>
      <h2 id="flu-drawer-title">${html(record.evidence_id)}</h2>
      <p class="flu-drawer-badge tabular">${html(badge(record))}</p>
    </div>
    <button type="button" id="flu-close" class="btn-ghost quiet icon-button" aria-label="关闭证据详情">×</button>
  </header>
  <dl class="source-meta flu-drawer-meta">
    <div><dt>来源类型</dt><dd>${html(formatSourceType(record.source_type))}</dd></div>
    <div><dt>证据等级</dt><dd>${html(tierLabel[record.evidence_tier] || record.evidence_tier)}</dd></div>
    <div><dt>审阅状态</dt><dd>${html(formatReviewStatus(record.review_status))}</dd></div>
    <div><dt>接入时间</dt><dd class="tabular">${html(record.ingested_at || '--')}</dd></div>
    <div><dt>出版日期</dt><dd class="tabular">${html(record.published_on || '未标注')}</dd></div>
    <div><dt>亚型与语境</dt><dd>${html(record.subtype_context || '--')}</dd></div>
  </dl>
  <div class="flu-drawer-body">
    <section class="flu-drawer-section">
      <h3>原文片段</h3>
      <p class="flu-snippet">${html(record.raw_snippet)}</p>
    </section>
    <section class="flu-drawer-section">
      <h3>要点归纳</h3>
      <p>${html(record.claim_summary)}</p>
    </section>
    ${url ? `<div class="flu-drawer-link"><a class="text-button" href="${html(url)}" target="_blank" rel="noopener noreferrer">查看原始外部条目 ${html(record.primary_ref)} <span aria-hidden="true">↗</span></a></div>` : `<p class="flu-note">外部条目：${html(record.primary_ref)}</p>`}
  </div>`;
}

export function lineChart(timelineDoc) {
  return {
    id: 'timeline',
    kind: 'line',
    title: '出版与接入计数',
    axes: timelineDoc.curve.map((row) => ({ label: row.period })),
    series: [
      { name: '出版文献', values: timelineDoc.curve.map((row) => row.document_count) },
      { name: '接入记录', values: timelineDoc.curve.map((row) => row.ingested_count) },
    ],
  };
}

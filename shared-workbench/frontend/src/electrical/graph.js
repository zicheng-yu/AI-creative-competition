import { html } from '../format.js';

export function graphModel(annotation) {
  const instances = new Map(annotation.instances.map((item) => [item.id, item]));
  const nodes = (annotation.netlist?.nodes ?? []).map((node) => instances.get(node.id) ?? node);
  const known = nodes.filter((node) => node.bbox_px);
  const extentX = known.map(({ bbox_px: [x, , w] }) => x + w / 2);
  const extentY = known.map(({ bbox_px: [, y, , h] }) => y + h / 2);
  const left = extentX.length ? Math.min(...extentX) : 0;
  const top = extentY.length ? Math.min(...extentY) : 0;
  const width = Math.max(1, Math.max(...extentX) - left);
  const height = Math.max(1, Math.max(...extentY) - top);
  const coords = nodes.map((node, i) => {
    if (!node.bbox_px) return { id: node.id, x: 13 + 14 * (i % 6), y: 90 };
    const [x, y, w, h] = node.bbox_px;
    return {
      id: node.id,
      x: 12 + 73 * (x + w / 2 - left) / width,
      y: 9 + 74 * (y + h / 2 - top) / height,
    };
  });

  // Gentle deterministic relaxation so legible 13px node chips never stack on top of one another.
  const minDx = 11.5;
  const minDy = 6.8;
  for (let pass = 0; pass < 10; pass += 1) {
    for (let i = 0; i < coords.length; i += 1) {
      for (let j = i + 1; j < coords.length; j += 1) {
        const a = coords[i];
        const b = coords[j];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const overlapX = minDx - Math.abs(dx);
        const overlapY = minDy - Math.abs(dy);
        if (overlapX > 0 && overlapY > 0) {
          if (overlapY <= overlapX) {
            const push = (overlapY / 2) * (dy >= 0 ? 1 : -1);
            a.y = Math.max(7, Math.min(93, a.y - push));
            b.y = Math.max(7, Math.min(93, b.y + push));
          } else {
            const push = (overlapX / 2) * (dx >= 0 ? 1 : -1);
            a.x = Math.max(10, Math.min(86, a.x - push));
            b.x = Math.max(10, Math.min(86, b.x + push));
          }
        }
      }
    }
  }

  const positions = new Map(coords.map((item) => [item.id, [item.x, item.y]]));
  const edges = (annotation.netlist?.edges ?? []).filter(({ source, target }) => positions.has(source) && positions.has(target));
  return { nodes, positions, edges };
}

function readEdgePalette(element) {
  const style = getComputedStyle(element);
  const dark = document.documentElement.dataset.theme === 'dark';
  const read = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
  return {
    focused: read('--elec-edge-focus', dark ? '#f28b82' : '#b83227'),
    control: read('--elec-edge-control', dark ? '#77b1f2' : '#35699e'),
    power: read('--elec-edge-power', dark ? '#6c7c8f' : '#8596a8'),
    branch: read('--elec-edge-branch', dark ? '#a89ceb' : '#6c6499'),
    pe: read('--elec-edge-pe', dark ? '#6dd3a8' : '#3b8268'),
  };
}

export function renderGraph(parent, annotation, selected, connections, retried = false) {
  const { nodes, positions, edges } = graphModel(annotation);
  const related = new Set([...connections.upstream, ...connections.downstream]);
  const incoming = new Set([selected, ...connections.upstream]);
  const outgoing = new Set([selected, ...connections.downstream]);
  parent.innerHTML = `<canvas aria-hidden="true"></canvas>${nodes.map((node) => {
    const [x, y] = positions.get(node.id);
    const state = node.id === selected ? 'picked' : related.has(node.id) ? 'related' : '';
    return `<button class="graph-node ${state}" type="button" style="left:${x}%;top:${y}%" data-graph="${html(node.id)}" aria-label="定位 ${html(node.tag || node.class_code)} 拓扑节点" title="${html(node.specs?.spec || node.class_code)}"><span>${html(node.tag || node.class_code)}</span></button>`;
  }).join('')}`;

  const canvas = parent.querySelector('canvas');
  const rect = parent.getBoundingClientRect();
  if (!rect.width || !rect.height) {
    if (!retried && parent.isConnected && !parent.closest('[hidden]')) {
      requestAnimationFrame(() => renderGraph(parent, annotation, selected, connections, true));
    }
    return;
  }
  const ratio = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.round(rect.width * ratio);
  canvas.height = Math.round(rect.height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio, ratio);

  const palette = readEdgePalette(parent);
  const point = (id) => {
    const [x, y] = positions.get(id);
    return [rect.width * x / 100, rect.height * y / 100];
  };

  // Draw unfocused edges first, then focused path edges on top for crisp visual hierarchy.
  const ordered = [
    ...edges.filter((edge) => !(selected && [incoming, outgoing].some((set) => set.has(edge.source) && set.has(edge.target)))),
    ...edges.filter((edge) => selected && [incoming, outgoing].some((set) => set.has(edge.source) && set.has(edge.target))),
  ];

  for (const edge of ordered) {
    const [sx, sy] = point(edge.source);
    const [tx, ty] = point(edge.target);
    const focused = Boolean(selected && [incoming, outgoing].some((set) => set.has(edge.source) && set.has(edge.target)));
    const color = focused ? palette.focused : (palette[edge.kind] ?? palette.power);
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = focused ? 2 : 1;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.lineTo(tx, ty);
    ctx.stroke();
    if (focused) {
      const angle = Math.atan2(ty - sy, tx - sx);
      const x = sx + 0.64 * (tx - sx);
      const y = sy + 0.64 * (ty - sy);
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x - 7 * Math.cos(angle - 0.45), y - 7 * Math.sin(angle - 0.45));
      ctx.lineTo(x - 7 * Math.cos(angle + 0.45), y - 7 * Math.sin(angle + 0.45));
      ctx.closePath();
      ctx.fill();
    }
  }
}

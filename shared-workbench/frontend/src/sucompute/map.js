import geometry from './delta-geometry.json';

const START = [119.4, 32.35];
const LON_SCALE = Math.cos(32.35 * Math.PI / 180);
const LABELS = [
  ['江苏', 119.55, 33.85], ['安徽', 116.65, 31.68], ['浙江', 119.8, 29.40],
  ['山东', 117.73, 35.30], ['黄海', 122.10, 33.50],
];
const LABEL_OFFSETS = {
  南京: [-13, -19], 镇江: [9, 13], 扬州: [-14, -21], 泰州: [10, -18],
  常州: [-21, 17], 无锡: [-16, 22], 苏州: [13, 11], 南通: [12, -14],
  上海: [13, -9], 安徽芜湖: [-15, 13], 浙江: [12, 7], 连云港: [12, -10],
  盐城: [12, 3], 徐州: [-14, -16], 宿迁: [-13, 12], 淮安: [9, 11],
};

const PALETTES = {
  light: {
    seaTop: '#eef3f7',
    seaBottom: '#e4ecf2',
    grid: 'rgba(20, 107, 92, 0.08)',
    regionFill: '#f7f9fb',
    regionStroke: '#cbd5e1',
    coreFill: '#ffffff',
    coreStroke: '#146b5c',
    regionLabel: '#647082',
    flightLocal: '20, 107, 92',
    flightCross: '180, 83, 42',
    capitalStroke: '#146b5c',
    capitalText: '#334155',
    nodeStroke: '#ffffff',
    cityHalo: 'rgba(255, 255, 255, 0.92)',
    cityText: '#11161d',
    cityFault: '#a62b2b',
    loadLow: '#2b6cb0',
    loadMid: '#146b5c',
    loadHigh: '#b7791f',
    loadFault: '#b83227',
  },
  dark: {
    seaTop: '#0f151d',
    seaBottom: '#121b25',
    grid: 'rgba(91, 212, 188, 0.08)',
    regionFill: '#17202b',
    regionStroke: '#2a3747',
    coreFill: '#1d2b38',
    coreStroke: '#488d80',
    regionLabel: '#7d8da0',
    flightLocal: '91, 212, 188',
    flightCross: '233, 153, 110',
    capitalStroke: '#7fd6c3',
    capitalText: '#c4e6df',
    nodeStroke: '#0d1014',
    cityHalo: 'rgba(13, 16, 20, 0.90)',
    cityText: '#eef2f6',
    cityFault: '#f6aba3',
    loadLow: '#6daae0',
    loadMid: '#5bd4bc',
    loadHigh: '#eab76d',
    loadFault: '#f28b82',
  },
};

function currentTheme() {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
}

function polygons(item) {
  if (item.type === 'Polygon') return [item.coordinates];
  if (item.type === 'MultiPolygon') return item.coordinates;
  return item.geometries?.flatMap(polygons) ?? [];
}

export function loadColor(load, fault, theme = currentTheme()) {
  const palette = PALETTES[theme] || PALETTES.light;
  if (fault) return palette.loadFault;
  if (load >= 0.68) return palette.loadHigh;
  if (load >= 0.36) return palette.loadMid;
  return palette.loadLow;
}

function curveBetween(from, to, cross) {
  const [x, y] = from;
  const [xx, yy] = to;
  const lift = Math.min(Math.hypot(xx - x, yy - y) * 0.22, cross ? 42 : 27);
  return [x, y, (x + xx) / 2, (y + yy) / 2 - lift, xx, yy];
}

export function createDeltaMap(canvas, layer, topology, onSelect) {
  const context = canvas.getContext('2d');
  const nodes = new Map(topology.nodes.map((node) => [node.id, node]));
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const controls = new Map();
  let width = 1;
  let height = 1;
  let frame = 0;
  let current;
  let renderedTheme = null;

  for (const node of topology.nodes) {
    const button = document.createElement('button');
    button.className = 'node-hit';
    button.type = 'button';
    button.setAttribute('aria-label', `查看${node.city}节点`);
    button.addEventListener('click', () => onSelect(node.id));
    layer.append(button);
    controls.set(node.id, button);
  }

  function project(lon, lat) {
    const scale = Math.min(width / 6.8, height / 5.72);
    return [width * 0.5 + (lon - START[0]) * scale * LON_SCALE, height * 0.48 - (lat - START[1]) * scale];
  }

  const background = document.createElement('canvas');
  function renderBase() {
    if (width <= 1 || !height || !canvas.width || !canvas.height) return;
    const theme = currentTheme();
    const palette = PALETTES[theme];
    renderedTheme = theme;

    background.width = canvas.width;
    background.height = canvas.height;
    const ctx = background.getContext('2d');
    ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);

    const gradient = ctx.createLinearGradient(0, 0, width, height);
    gradient.addColorStop(0, palette.seaTop);
    gradient.addColorStop(1, palette.seaBottom);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);

    ctx.lineWidth = 1;
    ctx.strokeStyle = palette.grid;
    for (let lon = 115; lon <= 124; lon++) {
      const x = project(lon, 0)[0];
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, height);
      ctx.stroke();
    }
    for (let lat = 27; lat <= 37; lat++) {
      const y = project(0, lat)[1];
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }

    for (const region of geometry.features) {
      ctx.fillStyle = region.properties.core ? palette.coreFill : palette.regionFill;
      ctx.strokeStyle = region.properties.core ? palette.coreStroke : palette.regionStroke;
      ctx.lineWidth = region.properties.core ? 1.2 : 0.85;
      for (const polygon of polygons(region.geometry)) {
        ctx.beginPath();
        for (const ring of polygon) {
          ring.forEach(([lon, lat], i) => {
            const [x, y] = project(lon, lat);
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          });
          ctx.closePath();
        }
        ctx.fill('evenodd');
        ctx.stroke();
      }
    }

    ctx.textAlign = 'center';
    ctx.font = '500 12px "Inter", "Noto Sans CJK SC", "PingFang SC", sans-serif';
    ctx.fillStyle = palette.regionLabel;
    for (const [text, lon, lat] of LABELS) {
      if (width < 430 && text !== '黄海') continue;
      ctx.fillText(text, ...project(lon, lat));
    }
  }

  function size() {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    width = rect.width;
    height = rect.height;
    const ratio = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    for (const node of nodes.values()) {
      const [x, y] = project(node.lon, node.lat);
      const button = controls.get(node.id);
      button.style.left = `${x}px`;
      button.style.top = `${y}px`;
    }
    renderBase();
    animate(performance.now());
  }

  function animate(now) {
    cancelAnimationFrame(frame);
    if (width <= 1 || !height) return;
    const theme = currentTheme();
    if (theme !== renderedTheme) renderBase();
    const palette = PALETTES[theme];

    context.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
    context.clearRect(0, 0, width, height);
    context.drawImage(background, 0, 0, width, height);
    if (!current) return;

    const { nodes: values, selected, flights, alarm, playing } = current;
    const motion = playing && !reduce.matches;
    const position = (id) => {
      const node = nodes.get(id);
      return node ? project(node.lon, node.lat) : null;
    };

    for (const [index, flight] of flights.slice(0, 12).entries()) {
      const [, origin, target, count] = flight;
      const from = position(origin);
      const to = position(target);
      if (!from || !to || origin === target) continue;
      const cross = nodes.get(origin).external || nodes.get(target).external;
      const selectedFlight = origin === selected || target === selected;
      const [x, y, m, n, xx, yy] = curveBetween(from, to, cross);
      const tint = cross ? palette.flightCross : palette.flightLocal;
      context.beginPath();
      context.lineWidth = Math.min(2.4, 1 + Math.sqrt(count) * 0.22);
      context.strokeStyle = `rgba(${tint}, ${selectedFlight ? 0.82 : 0.36})`;
      context.moveTo(x, y);
      context.quadraticCurveTo(m, n, xx, yy);
      context.stroke();
      const t = motion ? (now / 1420 + index * 0.109) % 1 : 0.72;
      const a = 1 - t;
      context.beginPath();
      context.fillStyle = `rgba(${tint}, ${selectedFlight ? 0.96 : 0.72})`;
      context.arc(
        a * a * x + 2 * a * t * m + t * t * xx,
        a * a * y + 2 * a * t * n + t * t * yy,
        selectedFlight ? 2.6 : 1.75,
        0,
        Math.PI * 2,
      );
      context.fill();
    }

    const capital = topology.nodes.find((node) => node.city === '南京');
    if (capital && width >= 450) {
      const [x, y] = position(capital.id);
      const dx = x - 52;
      const dy = y - 36;
      context.lineWidth = 1;
      context.strokeStyle = palette.capitalStroke;
      context.setLineDash([3, 3]);
      context.beginPath();
      context.moveTo(dx, dy);
      context.lineTo(x, y);
      context.stroke();
      context.setLineDash([]);
      context.strokeRect(dx - 3.5, dy - 3.5, 7, 7);
      context.textAlign = 'right';
      context.font = '500 12px "Inter", "Noto Sans CJK SC", "PingFang SC", sans-serif';
      context.fillStyle = palette.capitalText;
      context.fillText('省级调度核心', dx - 8, dy + 4);
    }

    for (const node of nodes.values()) {
      const [x, y] = position(node.id);
      const load = values.utilization?.[node.id] ?? 0;
      const fault = values.health?.[node.id] < 0.999 || alarm === node.id;
      const fill = loadColor(load, fault, theme);
      const radius = node.id === selected ? 5.6 : 4.3;
      if (fault || node.id === selected) {
        context.beginPath();
        context.lineWidth = 1.4;
        context.strokeStyle = fill;
        context.globalAlpha = 0.58;
        context.arc(x, y, fault && motion ? radius + 5 + (now % 1100) / 270 : radius + 5, 0, Math.PI * 2);
        context.stroke();
        context.globalAlpha = 1;
      }
      context.beginPath();
      context.lineWidth = 1.5;
      context.fillStyle = fill;
      context.strokeStyle = palette.nodeStroke;
      if (node.external) {
        context.rect(x - radius, y - radius, radius * 2, radius * 2);
      } else {
        context.arc(x, y, radius, 0, Math.PI * 2);
      }
      context.fill();
      context.stroke();

      const drawn = width > 455 || [0, 1, 8, 10, 11, 13, 14, 15].includes(node.id) || node.id === selected;
      if (!drawn) continue;
      const [dx, dy] = LABEL_OFFSETS[node.city] ?? [8, -8];
      context.textAlign = dx < 0 ? 'right' : 'left';
      context.font = `${node.id === selected ? 700 : 500} ${width < 430 ? 11 : 12}px "Inter", "Noto Sans CJK SC", "PingFang SC", sans-serif`;
      context.lineWidth = 3.2;
      context.lineJoin = 'round';
      context.strokeStyle = palette.cityHalo;
      context.strokeText(node.city, x + dx, y + dy);
      context.fillStyle = fault ? palette.cityFault : palette.cityText;
      context.fillText(node.city, x + dx, y + dy);
    }
    if (motion) frame = requestAnimationFrame(animate);
  }

  const observer = new ResizeObserver(size);
  observer.observe(canvas);
  return {
    update(input) {
      current = input;
      for (const [id, control] of controls) control.setAttribute('aria-pressed', String(id === input.selected));
      animate(performance.now());
    },
    repaintTheme() {
      renderBase();
      animate(performance.now());
    },
    stop() {
      cancelAnimationFrame(frame);
      observer.disconnect();
    },
  };
}

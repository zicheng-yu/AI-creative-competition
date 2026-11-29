export const PRODUCT = {
  electrical: 'ElectronicBOM',
  sucompute: 'SuCompute',
  fluvax: 'FluVax-Evidence',
};

const LEGACY_PRODUCT_TITLES = {
  图枢电析: PRODUCT.electrical,
  ElectroGraph: PRODUCT.electrical,
  ElectroicBOM: PRODUCT.electrical,
  苏算绿枢: PRODUCT.sucompute,
  'SuCompute-Opt': PRODUCT.sucompute,
  流盾智研: PRODUCT.fluvax,
};

export const BRAND_MARK = `<svg class="app-logo" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">
  <rect x="3" y="3" width="11" height="11" rx="1.5"/>
  <path d="M9 14v5.5a1.5 1.5 0 0 0 1.5 1.5h9a1.5 1.5 0 0 0 1.5-1.5v-9A1.5 1.5 0 0 0 19.5 9H14"/>
</svg>`;

const NAV = [
  ['./index.html', '总览'],
  ['./electrical.html', PRODUCT.electrical],
  ['./sucompute.html', PRODUCT.sucompute],
  ['./fluvax.html', PRODUCT.fluvax],
];

export function trackLinks(currentPage) {
  return NAV.map(([href, label]) => {
    const current = href.endsWith(currentPage) ? ' aria-current="page"' : '';
    return `<a href="${href}"${current}>${label}</a>`;
  }).join('');
}

export function displayWorkspaceTitle(item) {
  if (!item) return '';
  if (PRODUCT[item.id]) return PRODUCT[item.id];
  if (item.title && LEGACY_PRODUCT_TITLES[item.title]) return LEGACY_PRODUCT_TITLES[item.title];
  return item.title || '';
}

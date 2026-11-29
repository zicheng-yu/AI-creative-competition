# SuCompute 答辩 PPT — NOTES
Workflow: edit, one shot (storyboard → build changed slides → finish). Last phase: finish.
Destination: Microsoft PowerPoint, local .pptx on the box. No Drive / Google Slides upload.
Family / style (unchanged): press_newsletter_presentation restyled — off-white FAF8F5, ink 111111, crimson B3121B, dark panels 1C1C1C, hairline chrome.
Build method: extended a copy of build-src/deck.js (PptxGenJS). Did not edit /workspace/slides/sucompute-cScuya/ in place. Rebuild: `node build-src/deck.js` → preview.pptx → `office validate --repair` → `office pptx clean unpacked` → pack to final name with `--original start.pptx`.
Fonts: Microsoft YaHei (CJK/body), Arial (numerals), Georgia italic (cover subtitle), Courier New (hash). None on box; renders use Noto Sans / Arimo / Gelasio / Cousine. Windows PowerPoint has all four.

## Layout catalog
- cover-agenda: slide1.xml — cream left title + dark right contents panel
- big-stat-row: slide2.xml — 3 large stat cards + 3 secondary
- diagram-plus-cards: slide3.xml — 1+13 map diagram with callout cards
- layered-architecture: slide4.xml — four layer rows + dark right pipeline
- param-table-plus-bars: slide5.xml — comparison table + stacked capacity bar + grouped bars
- interface-screenshot: slide6.xml (new) — workbench photo + right-rail facts, same chrome
- timeline-plus-mae: slide7.xml — forecast timeline, facts, table, MAE cards
- objective-plus-bars: slide8.xml — 5-term objective, rules, share bars
- stat-cards-plus-flow: slide9.xml — 4 stat cards, flow, feature chips
- command-table-plus-voucher: slide10.xml — instruction table + voucher card
- grouped-bars-plus-table: slide11.xml — scenario bars + table
- full-strategy-table-plus-charts: slide12.xml — 6×9 table + 3 bar charts
- delta-cards-plus-bars: slide13.xml — 6 delta cards + floor bars
- two-big-plus-verify: slide14.xml — two big cards, timing bars, hash table
- sidecar-diagram: slide15.xml — platform / sidecar / stages
- positioning-plus-factors: slide16.xml — table + factors + innovations
- savings-bars (预估): slide17.xml — energy bars, 万元 bars, tariff; sole 预估 flag
- timeline-plus-close: slide18.xml — shadow week, acceptance table, 赛程 + close

## Storyboard (18 slides)
1  cover-agenda (slide1.xml) — agenda page ranges updated to P4–10 / P11–14 / P15–16 / P17–18
2  big-stat-row (slide2.xml) — unchanged
3  diagram-plus-cards (slide3.xml) — unchanged
4  layered-architecture (slide4.xml) — unchanged
5  param-table-plus-bars (slide5.xml) — kept (table, 335.8 EF bar, 完成比). Footer 05 / 18
6  interface-screenshot (slide6.xml) — NEW. Light 算网调度沙盘 workbench (real screenshot, cropped). Short factual caption. No dark panel, no hub inset
7  timeline-plus-mae (slide7.xml) — was 6; footer only
8  objective-plus-bars (slide8.xml) — was 7; footer only
9  stat-cards-plus-flow (slide9.xml) — was 8; “见第 11 页消融”
10 command-table-plus-voucher (slide10.xml) — was 9; footer only
11 grouped-bars-plus-table (slide11.xml) — was 10; footer only
12 full-strategy-table-plus-charts (slide12.xml) — was 11; footer only
13 delta-cards-plus-bars (slide13.xml) — was 12; footer only
14 two-big-plus-verify (slide14.xml) — was 13; footer only
15 sidecar-diagram (slide15.xml) — was 14; footer only
16 positioning-plus-factors (slide16.xml) — was 15; footer only
17 savings-bars (slide17.xml) — was 16; sole 预估 flag kept; footer only
18 timeline-plus-close (slide18.xml) — was 17; footer only

## Design decisions
- Keep cream / crimson B3121B editorial style, type scale, and chrome.
- Screenshot is the real light 1440×900 frontend file; no invented UI; no browser chrome in the source. Cropped only the already-incomplete bottom metrics strip (clean gutter at y=800) so moment-in-time KPIs are not the visual.
- Dark screenshot and hub entry omitted to avoid crowding / unreadably small insets.
- Caption states the UI moment (常规工作日 · 周一 14:00 · 南京) and that any on-screen readings are replay-time values, not the official six-dimension results.
- English product name only: SuCompute. Team name 盼盼法式小面包 unchanged.

## Sources
Unchanged-slide numbers: 02 计划书 / 02 佐证材料, 02-challenge_info.md, prior NOTES.
Screenshot: /workspace/ppt-screenshots/sucompute-light-desktop-1440.png; cropped copy in assets/sucompute-sandbox-light-crop.png.

## Defects left
- Fonts not on box (render substitutes listed above).
- Pre-existing check-overlap findings on slides 1, 5, 11, 13, 15, 16 (bar-label boxes, agenda number/label pairs). Present in the start deck; not introduced by this edit; left untouched because this was a focused edit, not a redesign.
- New slide 6: no overlap findings after the wrap fix.

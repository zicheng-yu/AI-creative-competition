# ElectronicBOM 答辩 deck — NOTES

- workflow: edit (one shot: storyboard → build → finish)
- last phase: finish
- start: `/workspace/slides/electronicbom-FFhyCQ/人工智能+工业制造赛道-ElectronicBOM-盼盼法式小面包.pptx`
- working folder: `/workspace/slides/electronicbom-foVHd2`
- destination: Microsoft PowerPoint, local `.pptx` on the box (not Drive / Google Slides)
- build: copied and extended PptxGenJS sources in `build-src/` (lib.js, s1.js, s2.js, s3.js). Did not edit the old folder in place.

## Design

press_newsletter_presentation chrome restyled as before:
- bg FAF8F5, ink 111111, crimson B3121B, grey 666666, mid 9A9A9A, rule D6D0C8, pale EFEAE4
- headings/body Noto Sans CJK SC (bold), numerals Archivo Black, cover English subtitle Lora italic
- kicker top-left `ELECTRONICBOM · NN 章节` + thin rule; page tag `AI-MFG-Q21 NN / 17` top-right; source footnote bottom-left 9pt; team `盼盼法式小面包` bottom-right
- English product name only: ElectronicBOM

## Layout catalog (from start deck)

PptxGenJS custom layouts, not Office masters. Recurring skeletons:
- cover: cream left + crimson netlist motif (slide1.xml)
- agenda + ink delivery panel (slide2.xml)
- score cards + threshold bars (slide3.xml)
- three-column problem + cabinet grid (slide4.xml)
- architecture layers + weight bars (slide5.xml)
- grouped channel bars + timing (slide6.xml)
- three-step pipeline + primary/secondary schematic (slide7.xml)
- big-number crimson panel + paired bars (slide8.xml, now position 9)
- data table + ink comparison panel (slide9.xml, now 10)
- interaction diagram + revision cards (slide10.xml, now 11)
- BOM fields + export flow + rate cards (slide11.xml, now 12)
- frozen-set table + stat cards + composition bar (slide12.xml, now 13)
- baseline table + delta ink panel (slide13.xml, now 14)
- full-set cards + attribution bars (slide14.xml, now 15)
- comparison table + deployment diagram (slide15.xml, now 16)
- three-step timeline + acceptance table (slide16.xml, now 17)
- NEW workbench: screenshot left (16:10) + callout rail + ink device card (new slide 8)

## Storyboard (17)

Marks: * changed this edit, + added this edit.

1  cover — unchanged (slide1.xml)
2* 目录+四样输出 — page ranges only: 03=P05–10, 04=P11–12, 05=P13–15, 06=P16–17; total 16→17
3  主集成绩卡+门槛条+耗时拆分 — chrome 03/17 only
4  痛点三列+OCR对比条+柜型四宫格+赛题口径 — chrome only
5  四层架构图+权重条+输入约束 — chrome only
6  三通道分组条形+耗时 — chrome only
7  三步流水线+一次/二次网表示意+GGD 24/23 — chrome only
8+ 审图工作台（新）— light 1440×900 审图工作台 screenshot (CAD + topology + Copilot) + 同屏三栏 callouts + QF1 规格卡. Inserted after pipeline/netlist. Source image: `/workspace/ppt-screenshots/electrical-light-desktop-1440.png` (no OS/browser chrome to crop). Dark shot and hub inset omitted to avoid crowding.
9  追线消融 +31.69 — was 8; chrome 09/17
10 四类红灯表+关闭合规对照 — was 9
11 共编号示意+指令+修订1→0 — was 10
12 明细字段+导出流程+完整率卡 — was 11
13 冻结集14图表+统计卡+构成条 — was 12
14 基线消融表+领先条 — was 13
15 全集/退化卡+归因计数 — was 14
16 分工表+部署图+效益(预估) — was 15
17 三步试点+验收表+赛程 — was 16

## Sources

- All numbers already in the deck: 01计划书 (摘要, §1–§10, 表1) and 01佐证 (表1–7, §3, 附录). Per-slide sources remain in footers.
- Slide 8 screenshot and on-screen facts (24 个器件, 23 条连线, QF1 / EB-ACB-630/630 / In=630A 3P Icu=50kA / 上游 1 · 下游 22, Copilot 示例指令) taken from the supplied workbench PNG. No invented UI or extra claims.
- Dark screenshot and hub-light inset not used.

## Omitted on purpose

纯多模态(待实测) row; 扬中企业数量; 语音; 旧分工; dark-mode second panel; hub entry inset.

## Defects left

- Theme fonts Calibri / Calibri Light are named in the theme with 0 visible text runs; LibreOffice substitutes Carlito / Noto Sans. Pre-existing, same as the start deck.
- `office pptx check-overlap` reports box-overlap findings on slides 2–7, 9–11, 14–15, 17. These are pre-existing PptxGenJS label/bar box overlaps from the start deck (not introduced by this edit). Slide 8 (new) has no overlap findings. Not changed, because this was a focused screenshot edit.
- No new overflow, contrast, leftover template, or forbidden-name defects found.

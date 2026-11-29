"""Tier 4: Real-World Judge & Domain-User Application Scenarios (6 comprehensive journeys).

Implements `T4_S1` through `T4_S6`:
- `T4_S1`: Competition judge offline multi-track tour (8 navigations, Light -> Dark persistence).
- `T4_S2`: Electrical engineer full defect triage, Copilot, inline BOM edit, exports, undo, and eval.
- `T4_S3`: Grid operator multi-scenario replay, strategy compare, fault failover, SHA-256 audit, PUE fix.
- `T4_S4`: Biomedical reviewer lineage, IME search, drawer, timeline, QA trace, compare, HITL signoff.
- `T4_S5`: 28 deterministic desktop/mobile Light & Dark PNG captures validated with Pillow.
- `T4_S6`: Keyboard Tab focus rings, Enter/Space theme toggle, Escape modal close + focus restore, reduced motion.
"""

from __future__ import annotations

import io
import json
import re
import tempfile
import zipfile
from contextlib import nullcontext
from pathlib import Path

from e2e.helpers import (
    DESKTOP_VIEWPORT,
    EM_DASH_RE,
    JS_CANVAS_STATE,
    JS_CHECK_CONTRAST,
    JS_CHECK_REDUCED_MOTION,
    MOBILE_VIEWPORT,
    BaseE2ETest,
    find_theme_toggle,
    get_config,
    get_theme,
    goto_electrical,
    goto_fluvax,
    goto_hub,
    goto_page_by_key,
    goto_sucompute,
    read_download_bytes,
    toggle_theme,
    validate_screenshot_png,
)


def _wait_ready(page, key: str) -> None:
    if key == "index":
        page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)
        page.wait_for_function(
            """() => ![...document.querySelectorAll('.state-note, [role="status"]')].some(n => (n.textContent || '').includes('正在加载'))""",
            timeout=8000,
        )
    elif key == "electrical":
        page.wait_for_function(
            """() => {
                const img = document.getElementById('plate');
                return Boolean(img && img.complete && img.naturalWidth > 0 && document.querySelectorAll('#bom tbody tr').length >= 20);
            }""",
            timeout=12_000,
        )
    elif key == "sucompute":
        page.wait_for_function(
            """() => {
                const d = document.getElementById('dashboard');
                return Boolean(d && !d.hidden && document.querySelectorAll('.node-hit').length === 16 && document.querySelectorAll('#kpis .kpi').length === 6);
            }""",
            timeout=12_000,
        )
    elif key == "fluvax":
        page.wait_for_function(
            """() => {
                const t = document.getElementById('app')?.textContent || '';
                return t.includes('fluevidence-v1.1') && (
                    t.includes('本地接口未连接') || t.includes('本地接口在线') || t.includes('快照与当前版本不一致')
                );
            }""",
            timeout=12_000,
        )


class TestTier4Scenarios(BaseE2ETest):
    """Tier 4 end-to-end judge and domain-user application scenarios (S1-S6)."""

    def test_T4_S1_judge_offline_multi_track_tour(self) -> None:
        """T4-S1: Competition judge completes 8-navigation offline tour across all 4 pages in Light then Dark mode."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)

        # Forward tour in Light mode: index -> electrical -> sucompute -> fluvax
        goto_hub(page)
        self.assertEqual(get_theme(page), "light")

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('a[href*="electrical.html"]').first.click()
        _wait_ready(page, "electrical")
        self.assertGreater(page.evaluate("() => document.getElementById('plate').naturalWidth"), 0)
        self.assertGreaterEqual(page.locator("#bom tbody tr").count(), 20)

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="sucompute.html"], header a[href*="sucompute.html"]').first.click()
        _wait_ready(page, "sucompute")
        self.assertTrue(page.locator("#dashboard").is_visible())
        self.assertEqual(page.locator(".node-hit").count(), 16)
        self.assertEqual(page.locator("#kpis .kpi").count(), 6)

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="fluvax.html"], header a[href*="fluvax.html"]').first.click()
        _wait_ready(page, "fluvax")
        self.assertIn("fluevidence-v1.1", page.locator("#app").inner_text())
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 24)

        # Toggle Dark on Track 3 and tour back: fluvax -> sucompute -> electrical -> index
        toggle_theme(page, "dark", settle_ms=280)
        self.assertEqual(get_theme(page), "dark")

        for href_part, key in (
            ("sucompute.html", "sucompute"),
            ("electrical.html", "electrical"),
            ("index.html", "index"),
        ):
            with page.expect_navigation(wait_until="domcontentloaded"):
                page.locator(f'.app-header a[href*="{href_part}"], header a[href*="{href_part}"]').first.click()
            _wait_ready(page, key)
            self.assertEqual(get_theme(page), "dark", f"Dark theme lost returning to {key}")
            contrast = page.evaluate(JS_CHECK_CONTRAST)
            self.assertLessEqual(contrast["bodyLum"], 0.15, f"{key} bodyLum not dark: {contrast}")

        errors.assert_clean(self)

    def test_T4_S2_electrical_engineer_defect_audit_copilot_bom_export_undo_eval(self) -> None:
        """T4-S2: Electrical engineer triages SEL defect, checks clause & fix preview, runs Copilot, edits BOM, exports 3 formats, undoes twice, and inspects eval."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        # Switch to EBJS-D-SEL-001
        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-finding="133"]').wait_for(state="visible", timeout=8000)
        checks_txt = page.locator("#checks").inner_text()
        self.assertIn("严重", checks_txt)
        self.assertIn("上下级额定电流倒挂", checks_txt)

        # Locate finding
        page.locator('[data-finding="133"]').click()
        self.assertGreaterEqual(page.locator(".symbol-box.located, .symbol-box.picked").count(), 1)

        # Clause drawer -> highlight -> close
        page.locator('[data-clause="GB 50054-2011 6.1.2"]').first.click()
        self.assertTrue(page.locator("#evidence-dialog").evaluate("el => el.open"))
        self.assertGreaterEqual(page.locator("#evidence-dialog mark#highlight").count(), 1)
        page.locator("#evidence-dialog [data-highlight]").click()
        page.locator("#evidence-dialog [data-close]").click()
        self.assertFalse(page.locator("#evidence-dialog").evaluate("el => el.open"))

        # Fix preview -> inspect -> close
        page.locator('[data-fix="133"]').first.click()
        self.assertTrue(page.locator("#fix-dialog").evaluate("el => el.open"))
        self.assertIn("EB-MCCB-315/315", page.locator("#fix-content").inner_text())
        page.locator('[data-close="fix"]').click()
        self.assertFalse(page.locator("#fix-dialog").evaluate("el => el.open"))

        # Copilot batch replace + inline BOM spec edit
        page.locator("#command").fill("把 EB-MCCB-250/100 替换为 EB-MCCB-315/315")
        page.locator('#command-form button[type="submit"]').click()
        self.assertIn("已更新", page.locator("#command-result").inner_text())
        self.assertIn("工作副本已更改", page.locator("#check-meta").inner_text())

        first_spec = page.locator('#bom [data-bom-key="spec"]').first
        first_spec.fill("In=315A 3P Icu=50kA")
        first_spec.blur()
        log_txt = page.locator("#log").inner_text()
        self.assertIn("Copilot", log_txt)
        self.assertIn("编辑 BOM", log_txt)

        # Export CSV, XLSX, JSON
        with page.expect_download() as dl_csv:
            page.locator('[data-export="csv"]').click()
        _, csv_bytes = read_download_bytes(dl_csv.value)
        self.assertTrue(csv_bytes.startswith(b"\xef\xbb\xbf"), "CSV missing UTF-8 BOM")
        csv_txt = csv_bytes.decode("utf-8")
        self.assertIn("EB-MCCB-315/315", csv_txt)
        self.assertNotIn("—", csv_txt)

        with page.expect_download() as dl_xlsx:
            page.locator('[data-export="xlsx"]').click()
        _, xlsx_bytes = read_download_bytes(dl_xlsx.value)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
            self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())

        with page.expect_download() as dl_json:
            page.locator('[data-export="json"]').click()
        _, json_bytes = read_download_bytes(dl_json.value)
        parsed = json.loads(json_bytes.decode("utf-8"))
        self.assertGreater(len(parsed["rows"]), 0)

        # Two undos restore clean state
        page.locator("#undo").click()
        page.locator("#undo").click()
        self.assertTrue(page.locator("#undo").is_disabled())
        self.assertIn("撤销最近更改", page.locator("#log").inner_text())

        # Eval view & chart switch + raw table
        page.locator('[data-view="eval"]').click()
        lat = page.locator('[data-chart="track01-e2e-latency"]')
        lat.wait_for(state="visible", timeout=8000)
        self.assertNotEqual(lat.inner_text().strip(), "消融")
        self.assertNotIn("消融", lat.inner_text())
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])
        lat.click()
        page.wait_for_timeout(200)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])
        details = page.locator("#eval-view details.chart-table").first
        details.locator("summary").click()
        self.assertGreaterEqual(details.locator("tbody tr").count(), 1)
        errors.assert_clean(self)

    def test_T4_S3_grid_operator_replay_strategy_audit_exports_and_pue_fault(self) -> None:
        """T4-S3: Grid operator replays peak_shaving & fault_stress, compares strategies, audits SHA-256 receipt, exports, and verifies PUE max=1."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        # Switch to peak_shaving, day=2 (周三), hour=62
        page.locator('[data-scene="peak_shaving"]').click()
        page.wait_for_function(
            "() => (document.getElementById('compare-scope')?.textContent || '').includes('尖峰保电日')",
            timeout=8000,
        )
        page.locator("#day").select_option("2")
        page.evaluate(
            """() => {
                const el = document.getElementById('hour');
                el.value = '62';
                el.dispatchEvent(new Event('input', { bubbles: true }));
            }"""
        )
        clock = page.locator("#map-clock").inner_text().strip()
        self.assertEqual(clock, "周三 14:00")
        self.assertNotIn("—", clock)

        # Compare SuCompute vs RR-Local KPIs
        su_kpis = page.locator("#kpis").inner_text()
        page.locator("#strategy").select_option("RR-Local")
        self.assertTrue(page.locator("#comparison tbody tr").nth(0).evaluate("el => el.classList.contains('selected-run')"))
        rr_kpis = page.locator("#kpis").inner_text()
        self.assertNotEqual(rr_kpis, su_kpis)
        page.locator("#strategy").select_option("SuCompute")

        # fault_stress + jump preset fault
        page.locator('[data-scene="fault_stress"]').click()
        page.wait_for_function(
            "() => (document.getElementById('compare-scope')?.textContent || '').includes('节点故障压测')",
            timeout=8000,
        )
        page.locator("#jump-fault").click()
        page.locator("#node-fault .fault-event").wait_for(state="visible", timeout=8000)

        # Daily chart metric switches
        for chart_id in ("pue", "kgco2_per_efh"):
            page.locator(f'[data-chart="{chart_id}"]').click()
            page.wait_for_timeout(200)
            self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])

        # Audit drawer inspection + 16-row matrix
        page.locator("#open-audit").click()
        page.locator("code.receipt-hash").wait_for(state="visible", timeout=8000)
        audit_txt = page.locator("#audit-body").inner_text()
        self.assertIn("算力当量", audit_txt)
        self.assertIn("碳减排凭证 SHA-256", audit_txt)
        self.assertRegex(page.locator("code.receipt-hash").inner_text().strip(), r"^[0-9a-f]{64}$")
        details = page.locator("#audit-body details.receipt-section").first
        details.locator("summary").click()
        self.assertEqual(details.locator("tbody tr").count(), 16)
        page.locator('[data-close="audit"]').click()

        # Exports CSV & MD
        with page.expect_download() as dl_csv:
            page.locator("#export-csv").click()
        _, c_bytes = read_download_bytes(dl_csv.value)
        c_txt = c_bytes.decode("utf-8")
        self.assertIn("SuCompute", c_txt)
        self.assertNotIn("—", c_txt)

        with page.expect_download() as dl_md:
            page.locator("#export-md").click()
        _, m_bytes = read_download_bytes(dl_md.value)
        m_txt = m_bytes.decode("utf-8")
        self.assertIn("# SuCompute 策略对比", m_txt)
        self.assertNotIn("—", m_txt)

        # Fault dialog PUE max=1 verification
        page.locator("#open-inject").click()
        page.locator("#fault-kind").select_option("pue")
        self.assertEqual(page.locator("#fault-severity").get_attribute("max"), "1")
        page.locator('[data-close="fault"]').click()
        errors.assert_clean(self)

    def test_T4_S4_biomedical_reviewer_lineage_ime_qa_compare_and_hitl_signoff(self) -> None:
        """T4-S4: Biomedical reviewer audits lineage, runs IME-safe search, inspects drawer/timeline/QA/compare, and completes HITL signoff & export."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        app_txt = page.locator("#app").inner_text()
        self.assertIn("数据版本 fluevidence-v1.1", app_txt)
        self.assertIn("证据工作台", app_txt)
        self.assertIn("不以实验有效性或临床效果作为承诺", app_txt)
        self.assertIn("fluevidence-v1", app_txt)
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 24)
        for bad_enum in ("PUBMED_LITERATURE", "no_T1_record", "version_mismatch", "flag_doubt"):
            self.assertNotIn(bad_enum, app_txt)

        # IME-safe char-by-char search
        page.locator("#flu-query").focus()
        for ch in "Garten":
            page.keyboard.type(ch)
            page.wait_for_timeout(30)
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "flu-query")
        self.assertEqual(page.evaluate("() => document.activeElement?.selectionStart"), 6)
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 1)
        page.locator("#flu-query").fill("")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 24)

        # Drawer inspection
        page.locator('[data-record="EV-REF-GARTEN|fluevidence-v1"]').first.click()
        self.assertTrue(page.locator("#flu-drawer").evaluate("el => el.open"))
        self.assertIn("EV-REF-GARTEN", page.locator("#flu-drawer").inner_text())
        ext = page.locator('#flu-drawer a[href^="http"]').first
        self.assertEqual(ext.get_attribute("target"), "_blank")
        self.assertIn("noopener", ext.get_attribute("rel") or "")
        page.locator("#flu-close").click()

        # Timeline
        page.locator('[data-view="timeline"]').click()
        page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")["ok"])
        self.assertEqual(page.locator("#flu-panel table tbody tr").count(), 5)

        # QA Q2 + 4-Agent trace + 5 statements
        page.locator('[data-view="qa"]').click()
        page.locator('[data-question="1"]').click()
        qa_txt = page.locator("#flu-panel").inner_text()
        self.assertRegex(qa_txt, r"(?:bm25|BM25|dense|稠密|graph|图谱|15)")
        self.assertEqual(page.locator("ol.flu-statements li").count(), 5)

        # Compare radar + 4 dossiers without uniform alarm fatigue
        page.locator('[data-view="compare"]').click()
        page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")["ok"])
        sigs = page.evaluate(
            """() => [...document.querySelectorAll('.flu-card')].map(el => {
                const s = getComputedStyle(el);
                return `${s.backgroundColor}|${s.borderLeftColor}|${el.className}`;
            })"""
        )
        self.assertEqual(len(sigs), 4)
        self.assertGreaterEqual(len(set(sigs)), 2, f"Compare dossier alarm fatigue detected: {sigs}")

        # Review: premature sign blocked -> full disposition -> sign -> export -> 2nd chart -> reset
        page.locator('[data-view="review"]').click()
        page.locator("#flu-sign").click()
        self.assertGreater(len(page.locator("#flu-sign-note").inner_text().strip()), 0)

        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        for sid, disp in zip(stmt_ids, ("accept", "accept", "accept", "flag_doubt", "reject")):
            page.locator(f'[data-statement="{sid}"][data-disposition="{disp}"]').click()
        page.locator("#flu-sign").click()
        self.assertIn("专家已签批", page.locator(".flu-watermark").inner_text())
        self.assertTrue(page.locator("#flu-sign").is_disabled())

        with page.expect_download() as dl_md:
            page.locator("#flu-export").click()
        _, raw = read_download_bytes(dl_md.value)
        md = raw.decode("utf-8")
        self.assertIn("专家已签批", md)
        self.assertIn("fluevidence-v1.1", md)
        self.assertIn("不以实验有效性或临床效果作为承诺", md)
        self.assertNotIn("签批前不导出", md)
        self.assertIsNone(EM_DASH_RE.search(md), "Em-dash leaked in signed fluvax-review.md")

        chart_tabs = page.locator("#flu-panel [data-eval-chart], #flu-panel [data-chart]")
        if chart_tabs.count() >= 2:
            chart_tabs.nth(1).click()
            page.wait_for_timeout(200)
            self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")["ok"])

        page.locator("#flu-reset").click()
        self.assertIn("AI 辅助草稿", page.locator(".flu-watermark").inner_text())
        errors.assert_clean(self)

    def test_T4_S5_desktop_and_mobile_light_dark_visual_capture_and_pillow_audit(self) -> None:
        """T4-S5: Captures all 28 deterministic PNGs across desktop/mobile Light/Dark + 4 interactive views and validates via Pillow."""
        cfg_dir = get_config().screenshots_dir
        ctx_mgr = (
            nullcontext(cfg_dir)
            if cfg_dir is not None
            else tempfile.TemporaryDirectory(prefix="e2e_s5_screens_")
        )
        with ctx_mgr as raw_dir:
            out_dir = Path(raw_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            captured: dict[str, dict] = {}

            def _snap(page, filename: str, expected_size: tuple[int, int]) -> dict:
                target = out_dir / filename
                page.screenshot(path=str(target), full_page=False)
                meta = validate_screenshot_png(target, expected_size)
                captured[filename] = meta
                return meta

            def _scroll_below_fold(page) -> None:
                page.evaluate(
                    """() => {
                        const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
                        const y = Math.min(maxScroll, Math.round(window.innerHeight * 0.9));
                        window.scrollTo(0, y);
                    }"""
                )
                page.wait_for_timeout(180)

            page_keys = ("index", "electrical", "sucompute", "fluvax")

            # Desktop 1440x900: Light (top + scrolled) and Dark (top + scrolled) = 16 PNGs
            for key in page_keys:
                page, errors = self.new_page(DESKTOP_VIEWPORT)
                goto_page_by_key(page, key)
                page.wait_for_timeout(180)
                l_top = _snap(page, f"{key}_desktop_light_top.png", DESKTOP_VIEWPORT)
                _scroll_below_fold(page)
                _snap(page, f"{key}_desktop_light_scrolled.png", DESKTOP_VIEWPORT)

                page.evaluate("() => window.scrollTo(0, 0)")
                toggle_theme(page, "dark", settle_ms=300)
                d_top = _snap(page, f"{key}_desktop_dark_top.png", DESKTOP_VIEWPORT)
                _scroll_below_fold(page)
                _snap(page, f"{key}_desktop_dark_scrolled.png", DESKTOP_VIEWPORT)

                self.assertGreaterEqual(l_top["mean_brightness"], 135.0, f"{key} desktop Light too dark: {l_top}")
                self.assertLessEqual(d_top["mean_brightness"], 130.0, f"{key} desktop Dark too bright: {d_top}")
                self.assertLess(
                    d_top["mean_brightness"],
                    l_top["mean_brightness"] - 35.0,
                    f"{key} desktop Light/Dark brightness did not invert: L={l_top} D={d_top}",
                )
                errors.assert_clean(self)

            # Mobile 390x844: Light (top) and Dark (top) = 8 PNGs
            for key in page_keys:
                page, errors = self.new_page(MOBILE_VIEWPORT)
                goto_page_by_key(page, key)
                page.wait_for_timeout(180)
                l_mob = _snap(page, f"{key}_mobile_light_top.png", MOBILE_VIEWPORT)
                toggle_theme(page, "dark", settle_ms=300)
                d_mob = _snap(page, f"{key}_mobile_dark_top.png", MOBILE_VIEWPORT)

                self.assertGreaterEqual(l_mob["mean_brightness"], 135.0, f"{key} mobile Light too dark: {l_mob}")
                self.assertLessEqual(d_mob["mean_brightness"], 130.0, f"{key} mobile Dark too bright: {d_mob}")
                self.assertLess(
                    d_mob["mean_brightness"],
                    l_mob["mean_brightness"] - 35.0,
                    f"{key} mobile Light/Dark brightness did not invert: L={l_mob} D={d_mob}",
                )
                errors.assert_clean(self)

            # 4 key interactive desktop Light views = 4 PNGs
            p_elec, err_elec = self.new_page(DESKTOP_VIEWPORT)
            goto_electrical(p_elec)
            p_elec.locator('[data-view="eval"]').click()
            p_elec.wait_for_function("() => { const c = document.querySelector('#chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
            p_elec.wait_for_timeout(200)
            _snap(p_elec, "electrical_desktop_light_eval.png", DESKTOP_VIEWPORT)
            err_elec.assert_clean(self)

            p_sc, err_sc = self.new_page(DESKTOP_VIEWPORT)
            goto_sucompute(p_sc)
            p_sc.locator("#open-audit").click()
            p_sc.wait_for_timeout(200)
            _snap(p_sc, "sucompute_desktop_light_audit.png", DESKTOP_VIEWPORT)
            err_sc.assert_clean(self)

            p_fv, err_fv = self.new_page(DESKTOP_VIEWPORT)
            goto_fluvax(p_fv)
            p_fv.locator('[data-view="compare"]').click()
            p_fv.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
            p_fv.wait_for_timeout(200)
            _snap(p_fv, "fluvax_desktop_light_compare.png", DESKTOP_VIEWPORT)

            p_fv.locator('[data-view="review"]').click()
            p_fv.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
            p_fv.wait_for_timeout(200)
            _snap(p_fv, "fluvax_desktop_light_review.png", DESKTOP_VIEWPORT)
            err_fv.assert_clean(self)

            self.assertEqual(len(captured), 28, f"Expected 28 captured PNGs, got {len(captured)}")

    def test_T4_S6_keyboard_accessibility_focus_rings_dialogs_and_reduced_motion(self) -> None:
        """T4-S6: Keyboard Tab focus rings, Enter theme toggle, Escape modal close+focus restore, and reduced motion on all 4 pages."""
        # 1. Tab focus ring & keyboard theme toggle across all 4 pages
        for key in ("index", "electrical", "sucompute", "fluvax"):
            page, errors = self.new_page(DESKTOP_VIEWPORT)
            goto_page_by_key(page, key)

            visited_ids: set[str] = set()
            visible_ring_hits = 0
            for _ in range(8):
                page.keyboard.press("Tab")
                info = page.evaluate(
                    """() => {
                        const el = document.activeElement;
                        if (!el || el === document.body) return null;
                        const s = getComputedStyle(el);
                        const hasOutline = s.outlineStyle !== 'none' && (parseFloat(s.outlineWidth) || 0) >= 1;
                        const hasShadow = s.boxShadow && s.boxShadow !== 'none';
                        return {
                            sig: `${el.tagName}#${el.id}.${String(el.className || '').slice(0, 20)}:${(el.textContent || '').trim().slice(0, 12)}`,
                            ring: hasOutline || hasShadow,
                        };
                    }"""
                )
                if info:
                    visited_ids.add(info["sig"])
                    if info["ring"]:
                        visible_ring_hits += 1

            self.assertGreaterEqual(len(visited_ids), 3, f"Tab moved across fewer than 3 controls on {key}: {visited_ids}")
            self.assertGreaterEqual(visible_ring_hits, 2, f"Missing visible focus rings on {key} during Tab navigation.")

            # Keyboard Enter theme toggle
            before_theme = get_theme(page)
            btn = find_theme_toggle(page)
            btn.focus()
            page.keyboard.press("Enter")
            expected_after = "dark" if before_theme != "dark" else "light"
            page.wait_for_function(
                "(exp) => (document.documentElement.dataset.theme || 'light') === exp",
                arg=expected_after,
                timeout=4000,
            )
            self.assertEqual(
                find_theme_toggle(page).get_attribute("aria-pressed"),
                "true" if expected_after == "dark" else "false",
            )
            errors.assert_clean(self)

        # 2. Escape modal close + focus restoration
        p_e, err_e = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(p_e)
        p_e.locator("#fixture").select_option("EBJS-D-SEL-001")
        clause_btn = p_e.locator('[data-clause="GB 50054-2011 6.1.2"]').first
        clause_btn.wait_for(state="visible", timeout=8000)
        clause_btn.focus()
        clause_btn.click()
        self.assertTrue(p_e.locator("#evidence-dialog").evaluate("el => el.open"))
        p_e.keyboard.press("Escape")
        self.assertFalse(p_e.locator("#evidence-dialog").evaluate("el => el.open"))
        self.assertEqual(p_e.evaluate("() => document.activeElement?.getAttribute('data-clause')"), "GB 50054-2011 6.1.2")

        fix_btn = p_e.locator('[data-fix="133"]').first
        fix_btn.focus()
        fix_btn.click()
        self.assertTrue(p_e.locator("#fix-dialog").evaluate("el => el.open"))
        p_e.keyboard.press("Escape")
        self.assertFalse(p_e.locator("#fix-dialog").evaluate("el => el.open"))
        self.assertEqual(p_e.evaluate("() => document.activeElement?.getAttribute('data-fix')"), "133")
        err_e.assert_clean(self)

        p_s, err_s = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(p_s)
        p_s.locator("#open-audit").focus()
        p_s.locator("#open-audit").click()
        self.assertTrue(p_s.locator("#audit-dialog").evaluate("el => el.open"))
        p_s.keyboard.press("Escape")
        self.assertFalse(p_s.locator("#audit-dialog").evaluate("el => el.open"))
        self.assertEqual(p_s.evaluate("() => document.activeElement?.id"), "open-audit")

        p_s.locator("#open-inject").focus()
        p_s.locator("#open-inject").click()
        self.assertTrue(p_s.locator("#fault-dialog").evaluate("el => el.open"))
        p_s.keyboard.press("Escape")
        self.assertFalse(p_s.locator("#fault-dialog").evaluate("el => el.open"))
        err_s.assert_clean(self)

        p_f, err_f = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(p_f)
        rec_btn = p_f.locator('[data-record="EV-REF-GARTEN|fluevidence-v1"]').first
        rec_btn.focus()
        rec_btn.click()
        self.assertTrue(p_f.locator("#flu-drawer").evaluate("el => el.open"))
        p_f.keyboard.press("Escape")
        self.assertFalse(p_f.locator("#flu-drawer").evaluate("el => el.open"))
        self.assertEqual(p_f.evaluate("() => document.activeElement?.getAttribute('data-record')"), "EV-REF-GARTEN|fluevidence-v1")
        err_f.assert_clean(self)

        # 3. Reduced motion across all 4 pages
        for key in ("index", "electrical", "sucompute", "fluvax"):
            p_rm, err_rm = self.new_page(DESKTOP_VIEWPORT, reduced_motion="reduce")
            goto_page_by_key(p_rm, key)
            rm = p_rm.evaluate(JS_CHECK_REDUCED_MOTION)
            self.assertTrue(rm["mediaMatches"], f"reduced-motion not matched on {key}")
            self.assertTrue(rm["hasReducedRule"], f"reduced-motion CSS rule missing on {key}")
            self.assertEqual(rm["violations"], [], f"reduced-motion violations on {key}: {rm['violations']}")
            err_rm.assert_clean(self)

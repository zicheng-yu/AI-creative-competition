"""Tier 1: Feature Coverage E2E Tests (51 tests across Shared Hub & Tracks 1-3).

Covers:
- Shared Hub (`index.html`): HUB_T1_01..07 (7 tests, F4, F5, F6, F7)
- Track 1 (`electrical.html`): ELEC_T1_01..16 (16 tests, F2, F3, F4, F5, F6, F8-F13)
- Track 2 (`sucompute.html`): SC_T1_01..14 (14 tests, F14-F17)
- Track 3 (`fluvax.html`): FV_T1_01..14 (14 tests, F18-F24)
"""

from __future__ import annotations

import io
import json
import re
import urllib.parse
import zipfile

from e2e.helpers import (
    DESKTOP_VIEWPORT,
    JS_CANVAS_STATE,
    JS_CHECK_DASHES,
    JS_CHECK_EYEBROWS,
    JS_CHECK_FAKE_DOTS_AND_PREFIXES,
    JS_CHECK_HEADER_AND_ATF,
    JS_CHECK_OVERFLOW,
    MOBILE_VIEWPORT,
    BaseE2ETest,
    find_theme_toggle,
    get_config,
    get_theme,
    goto_electrical,
    goto_fluvax,
    goto_hub,
    goto_sucompute,
    install_hub_workspace_routes,
    parse_css_color_to_rgb,
    read_download_bytes,
    relative_luminance,
    toggle_theme,
)


# ===========================================================================
# Shared Hub (index.html) — 7 Tests (HUB_T1_01..07)
# ===========================================================================


class TestTier1Hub(BaseE2ETest):
    """Tier 1 feature coverage for Shared Hub (`index.html`, F4, F5, F6, F7)."""

    def test_HUB_T1_01_header_single_line_and_brand_prominence(self) -> None:
        """HUB-T1-01: Unified sticky 56px single-line header, brand prominence, and aria-current on Hub."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)

        hdr = page.evaluate(JS_CHECK_HEADER_AND_ATF)
        self.assertTrue(hdr["ok"], f"Header missing on Hub: {hdr}")
        self.assertEqual(hdr["position"], "sticky", f"Expected sticky header, got {hdr['position']}")
        self.assertGreaterEqual(hdr["height"], 48.0, f"Header too short: {hdr}")
        self.assertLessEqual(hdr["height"], 68.0, f"Header too tall: {hdr}")
        self.assertLessEqual(hdr["navTopDelta"], 4.0, f"Desktop nav links wrapped onto multiple lines: {hdr}")
        self.assertLessEqual(hdr["maxNavLinkHeight"], 44.0, f"Nav link height too tall: {hdr}")
        self.assertTrue(
            hdr["brandMoreProminent"],
            f"Brand wordmark must be larger or bolder than nav links: {hdr}",
        )
        self.assertEqual(len(hdr["currentLinks"]), 1, f"Expected 1 aria-current=page link: {hdr}")
        current_path = hdr["currentLinks"][0]["resolved"]
        self.assertIn(current_path, ("/", "/index.html"), f"Unexpected current path on Hub: {current_path}")
        errors.assert_clean(self)

    def test_HUB_T1_02_offline_direct_track_links_visible(self) -> None:
        """HUB-T1-02: Hub exposes visible direct links to all 3 standalone tracks even when :8061 is offline."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)

        for target in ("electrical.html", "sucompute.html", "fluvax.html"):
            links = page.locator(f'a[href*="{target}"]')
            visible_count = sum(1 for i in range(links.count()) if links.nth(i).is_visible())
            self.assertGreaterEqual(
                visible_count,
                1,
                f"Expected >= 1 visible direct link to {target} on offline Hub.",
            )
        errors.assert_clean(self)

    def test_HUB_T1_03_mpa_cross_track_navigation_roundtrip(self) -> None:
        """HUB-T1-03: Clicking direct links from Hub navigates cleanly to all 3 tracks and returns."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)

        for target, expected_path in (
            ("electrical.html", "/electrical.html"),
            ("sucompute.html", "/sucompute.html"),
            ("fluvax.html", "/fluvax.html"),
        ):
            link = page.locator(f'a[href*="{target}"]').first
            with page.expect_navigation(wait_until="domcontentloaded"):
                link.click()
            # Wait for destination workspace content
            if target == "electrical.html":
                page.wait_for_function(
                    "() => document.querySelectorAll('#bom tbody tr').length > 0", timeout=12_000
                )
            elif target == "sucompute.html":
                page.wait_for_function(
                    "() => { const d = document.getElementById('dashboard'); return Boolean(d && !d.hidden); }",
                    timeout=12_000,
                )
            elif target == "fluvax.html":
                page.wait_for_function(
                    """() => {
                        const t = document.getElementById('app')?.textContent || '';
                        return t.includes('fluevidence-v1.1') && (
                            t.includes('本地接口未连接') || t.includes('本地接口在线') || t.includes('快照与当前版本不一致')
                        );
                    }""",
                    timeout=12_000,
                )
            app_text = (page.locator("#app").inner_text() or "").strip()
            self.assertGreater(len(app_text), 40, f"Destination {target} rendered empty #app")
            cur = page.evaluate(
                """() => {
                    const a = document.querySelector('.app-header a[aria-current="page"], header a[aria-current="page"]');
                    return a ? new URL(a.href).pathname : '';
                }"""
            )
            self.assertEqual(cur, expected_path, f"aria-current mismatch on {target}: got {cur!r}")

            # Return to Hub via header link
            back = page.locator('.app-header a[href*="index.html"], header a[href*="index.html"]').first
            with page.expect_navigation(wait_until="domcontentloaded"):
                back.click()
            page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)

        errors.assert_clean(self)

    def test_HUB_T1_04_theme_toggle_and_cross_page_persistence(self) -> None:
        """HUB-T1-04: Theme toggle switches Light/Dark porcelain-obsidian surfaces and persists across pages."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        page.evaluate("() => localStorage.removeItem('workbench-theme')")
        goto_hub(page)

        self.assertEqual(get_theme(page), "light")
        stored = page.evaluate("() => localStorage.getItem('workbench-theme')")
        self.assertIn(stored, (None, "light"))

        # Toggle to Dark on Hub
        toggle_theme(page, "dark")
        self.assertEqual(get_theme(page), "dark")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "dark")
        self.assertEqual(find_theme_toggle(page).get_attribute("aria-pressed"), "true")
        dark_bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        dark_rgb = parse_css_color_to_rgb(dark_bg)
        self.assertIsNotNone(dark_rgb, f"Could not parse dark body bg: {dark_bg}")
        self.assertLess(max(dark_rgb), 45, f"Expected dark obsidian bg, got {dark_bg}")

        # Reload Hub & verify dark persists
        page.reload(wait_until="domcontentloaded")
        page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)
        self.assertEqual(get_theme(page), "dark")

        # Navigate to electrical.html & verify dark persists
        goto_electrical(page)
        self.assertEqual(get_theme(page), "dark")

        # Revert to light on Track 1 & return to Hub
        toggle_theme(page, "light")
        self.assertEqual(get_theme(page), "light")
        goto_hub(page)
        self.assertEqual(get_theme(page), "light")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "light")
        light_bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        light_rgb = parse_css_color_to_rgb(light_bg)
        self.assertIsNotNone(light_rgb)
        self.assertGreater(min(light_rgb), 220, f"Expected light porcelain bg, got {light_bg}")
        errors.assert_clean(self)

    def test_HUB_T1_05_workspace_immediacy_and_copy_hygiene(self) -> None:
        """HUB-T1-05: Hub opens directly into live workspace above fold with zero eyebrows, fake dots, or em-dashes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)

        h1 = page.locator("main h1, #main h1, #app h1").first
        h1.wait_for(state="visible", timeout=6000)
        h1_box = h1.bounding_box()
        self.assertIsNotNone(h1_box)
        self.assertLess(h1_box["y"], 320.0, f"Hub <h1> pushed too far below fold: {h1_box}")

        eyebrows = page.evaluate(JS_CHECK_EYEBROWS)
        self.assertEqual(eyebrows, [], f"Pre-heading eyebrows detected on Hub: {eyebrows}")

        dots = page.evaluate(JS_CHECK_FAKE_DOTS_AND_PREFIXES)
        self.assertEqual(dots, [], f"Fake telemetry dots or decorative prefixes on Hub: {dots}")

        dashes = page.evaluate(JS_CHECK_DASHES)
        self.assertEqual(dashes, [], f"Em-dashes detected on Hub UI: {dashes}")
        errors.assert_clean(self)

    def test_HUB_T1_06_mobile_390_accessibility_and_skip_link(self) -> None:
        """HUB-T1-06: Mobile 390x844 Hub has zero horizontal overflow, working .skip link, and visible track links."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_hub(page)

        ov = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov["overflow"], f"Mobile Hub horizontal overflow: {ov}")

        skip = page.locator("a.skip")
        self.assertGreaterEqual(skip.count(), 1, "Expected <a class='skip'> link on Hub.")
        skip.first.focus()
        skip_box = skip.first.bounding_box()
        self.assertIsNotNone(skip_box, "Skip link must have a visible bounding box when focused.")
        self.assertGreater(skip_box["width"], 20)
        self.assertGreater(skip_box["height"], 14)

        for target in ("electrical.html", "sucompute.html", "fluvax.html"):
            links = page.locator(f'a[href*="{target}"]')
            visible = sum(1 for i in range(links.count()) if links.nth(i).is_visible())
            self.assertGreaterEqual(visible, 1, f"Track link {target} hidden on mobile Hub.")
        errors.assert_clean(self)

    def test_HUB_T1_07_route_mocked_workspaces_charts_drawer_and_import(self) -> None:
        """HUB-T1-07: Route-mocked Hub switches workspaces, renders ECharts, opens evidence drawer, and imports CSV."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        install_hub_workspace_routes(page)
        goto_hub(page)

        page.wait_for_function(
            "() => (document.getElementById('workspace-title')?.textContent || '').includes('ElectronicBOM')",
            timeout=8000,
        )
        chart_state = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(chart_state["ok"], f"Hub ECharts canvas failed to paint: {chart_state}")
        self.assertGreater(chart_state["w"], 200)
        self.assertGreater(chart_state["h"], 150)

        # Switch workspace to sucompute
        page.locator('[data-workspace="sucompute"]').first.click()
        page.wait_for_function(
            "() => (document.getElementById('workspace-title')?.textContent || '').includes('SuCompute')",
            timeout=8000,
        )
        chart_su = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(chart_su["ok"], f"Hub sucompute chart failed to paint: {chart_su}")

        # Switch chart tab
        tabs = page.locator("[data-chart]")
        self.assertGreaterEqual(tabs.count(), 2, "Expected >= 2 [data-chart] tabs on Hub workspace.")
        second_tab = tabs.nth(1)
        second_tab.click()
        self.assertEqual(second_tab.get_attribute("aria-pressed"), "true")
        details = page.locator("details.chart-table").first
        self.assertGreaterEqual(details.count(), 1)

        # Open evidence drawer, highlight jump, close & restore focus
        src_btn = page.locator("[data-source]").first
        src_btn.focus()
        src_btn.click()
        drawer = page.locator("#drawer")
        self.assertTrue(drawer.evaluate("el => el.open"), "Expected #drawer dialog to open.")
        self.assertGreaterEqual(page.locator("#drawer mark#highlight").count(), 1)
        page.locator("#drawer [data-highlight]").click()
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "highlight")
        page.locator("#drawer [data-close]").click()
        self.assertFalse(drawer.evaluate("el => el.open"), "Expected #drawer to close.")
        restored = page.evaluate("() => document.activeElement?.hasAttribute('data-source')")
        self.assertTrue(restored, "Focus did not restore to triggering [data-source] button.")

        # CSV import & restore
        csv_path = get_config().frontend_dir / "public" / "electrical" / "eval_charts_workbench.csv"
        page.locator("#import-file").set_input_files(str(csv_path))
        page.locator("[data-restore]").wait_for(state="visible", timeout=6000)
        imported_chart = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(imported_chart["ok"], f"Imported CSV chart did not render: {imported_chart}")
        page.locator("[data-restore]").click()
        page.wait_for_function(
            "() => !document.querySelector('[data-restore]')", timeout=6000
        )
        errors.assert_clean(self)


# ===========================================================================
# Track 1: ElectronicBOM (electrical.html) — 16 Tests (ELEC_T1_01..16)
# ===========================================================================


class TestTier1Electrical(BaseE2ETest):
    """Tier 1 feature coverage for Track 1 ElectronicBOM (`electrical.html`, F8-F13)."""

    def test_ELEC_T1_01_architectural_shell_and_immediate_workspace(self) -> None:
        """ELEC-T1-01: Unified sticky 56px header, immediate CAD workspace above fold, and zero legacy eyebrows."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        hdr = page.evaluate(JS_CHECK_HEADER_AND_ATF)
        self.assertTrue(hdr["ok"])
        self.assertEqual(hdr["position"], "sticky")
        self.assertTrue(48.0 <= hdr["height"] <= 68.0, f"Unexpected header height: {hdr}")
        self.assertEqual(len(hdr["currentLinks"]), 1)
        self.assertEqual(hdr["currentLinks"][0]["resolved"], "/electrical.html")
        for path in ("/index.html", "/sucompute.html", "/fluvax.html"):
            self.assertTrue(
                any(h == path or (path == "/index.html" and h == "/") for h in hdr["navHrefs"]),
                f"Missing cross-track link {path} in Track 1 header: {hdr['navHrefs']}",
            )

        self.assertIn("ElectroBench-JS", page.locator("#source-mode").inner_text())
        self.assertEqual(page.locator('[data-view="review"]').get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator('[data-view="eval"]').get_attribute("aria-pressed"), "false")
        self.assertTrue(page.locator("#review-view").is_visible())
        self.assertTrue(page.locator("#eval-view").is_hidden())

        eyebrows = page.evaluate(JS_CHECK_EYEBROWS)
        self.assertEqual(eyebrows, [], f"Legacy eyebrows still present on Track 1: {eyebrows}")

        canvas_box = page.locator(".canvas-grid").bounding_box()
        self.assertIsNotNone(canvas_box)
        self.assertLess(canvas_box["y"], 240.0, f".canvas-grid pushed down: {canvas_box}")
        self.assertGreaterEqual(canvas_box["height"], 400.0, f".canvas-grid squeezed: {canvas_box}")
        errors.assert_clean(self)

    def test_ELEC_T1_02_four_electrobench_samples_load_accurately(self) -> None:
        """ELEC-T1-02: All 4 ElectroBench-JS static samples load accurate images, overlays, BOMs, and edges."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        expected_samples = [
            ("EBJS-P-GGD-001", "低压配电柜 GGD", "24 个器件", 24, "23 项", "23 条连线"),
            ("EBJS-P-KYN-004", "10 kV 开关柜 KYN28", "18 个器件", 18, "17 项", "17 条连线"),
            ("EBJS-S-DOL-001", "电机启停控制", "25 个器件", 25, "14 项", "21 条连线"),
            ("EBJS-D-SEL-001", "级差问题样图", "24 个器件", 24, "23 项", "23 条连线"),
        ]
        for sample_id, title, footer_prefix, sym_cnt, bom_cnt, edge_cnt in expected_samples:
            if page.locator("#fixture").input_value() != sample_id:
                page.locator("#fixture").select_option(sample_id)
            page.wait_for_function(
                """(expTitle) => {
                    const h = document.getElementById('sheet-heading')?.textContent?.trim() || '';
                    const img = document.getElementById('plate');
                    return h === expTitle && Boolean(img && img.complete && img.naturalWidth === 1680);
                }""",
                arg=title,
                timeout=8000,
            )
            dims = page.evaluate(
                "() => { const img = document.getElementById('plate'); return [img.naturalWidth, img.naturalHeight]; }"
            )
            self.assertEqual(dims, [1680, 1188], f"Unexpected CAD image size for {sample_id}: {dims}")
            self.assertIn(footer_prefix, page.locator("#drawing-footer").inner_text())
            self.assertEqual(page.locator(".symbol-box").count(), sym_cnt)
            self.assertIn(bom_cnt, page.locator("#bom-count").inner_text())
            self.assertIn(edge_cnt, page.locator("#graph-count").inner_text())
        errors.assert_clean(self)

    def test_ELEC_T1_03_cad_zoom_controls_and_symbol_selection(self) -> None:
        """ELEC-T1-03: CAD zoom buttons update --zoom/width accurately and clicking overlays selects devices."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "100%")
        zoom_meta = page.evaluate(
            """() => {
                const st = document.getElementById('drawing-stage');
                return {
                    zoom: st.style.getPropertyValue('--zoom').trim(),
                    ratio: parseFloat(st.style.getPropertyValue('--image-ratio')),
                    w: st.getBoundingClientRect().width,
                };
            }"""
        )
        self.assertEqual(zoom_meta["zoom"], "1")
        self.assertAlmostEqual(zoom_meta["ratio"], 1680 / 1188, places=2)

        page.locator('[data-zoom="1"]').click()
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "125%")
        zoom_125 = page.evaluate(
            """() => {
                const st = document.getElementById('drawing-stage');
                return { zoom: st.style.getPropertyValue('--zoom').trim(), w: st.getBoundingClientRect().width };
            }"""
        )
        self.assertEqual(zoom_125["zoom"], "1.25")
        self.assertGreater(zoom_125["w"], zoom_meta["w"], "Zooming to 125% did not enlarge #drawing-stage.")

        page.locator('[data-zoom="-1"]').click()
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "100%")
        self.assertEqual(
            page.evaluate("() => document.getElementById('drawing-stage').style.getPropertyValue('--zoom').trim()"),
            "1",
        )

        # Click QF2 (i011) symbol box
        page.locator('.symbol-box[data-symbol="i011"]').click()
        self.assertTrue(page.locator('.symbol-box[data-symbol="i011"]').evaluate("el => el.classList.contains('picked')"))
        self.assertFalse(page.locator('.symbol-box[data-symbol="i003"]').evaluate("el => el.classList.contains('picked')"))
        detail = page.locator("#device-detail").inner_text()
        self.assertIn("QF2", detail)
        self.assertIn("EB-MCCB-250/250", detail)
        errors.assert_clean(self)

    def test_ELEC_T1_04_topology_canvas_and_four_way_bidirectional_sync(self) -> None:
        """ELEC-T1-04: Topology canvas paints edges and synchronizes selection across CAD, graph, BOM, and detail."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        g_state = page.evaluate(JS_CANVAS_STATE, "#graph canvas")
        self.assertTrue(g_state["ok"], f"#graph canvas not painted: {g_state}")
        self.assertGreater(g_state["w"], 200)
        self.assertGreater(g_state["h"], 250)
        self.assertEqual(page.locator("[data-graph]").count(), 24)
        self.assertTrue(
            page.locator('.graph-node[data-graph="i003"]').evaluate("el => el.classList.contains('picked')")
        )
        detail = page.locator("#device-detail").inner_text()
        self.assertIn("QF1", detail)
        self.assertIn("EB-ACB-630/630", detail)
        self.assertIn("上游 1", detail)
        self.assertIn("下游 22", detail)

        # Click KM1 (i014) in topology graph
        page.locator('.graph-node[data-graph="i014"]').click()
        self.assertTrue(page.locator('.graph-node[data-graph="i014"]').evaluate("el => el.classList.contains('picked')"))
        self.assertTrue(page.locator('.symbol-box[data-symbol="i014"]').evaluate("el => el.classList.contains('picked')"))
        self.assertGreaterEqual(page.locator('#bom tr.picked-row [data-bom-id="i014"]').count(), 1)
        detail_km1 = page.locator("#device-detail").inner_text()
        self.assertIn("KM1", detail_km1)
        self.assertIn("EB-KM-100", detail_km1)

        # Click BOM locate button for QS1 (i002)
        page.locator('#bom button[data-symbol="i002"]').click()
        self.assertTrue(page.locator('.symbol-box[data-symbol="i002"]').evaluate("el => el.classList.contains('picked')"))
        self.assertTrue(page.locator('.graph-node[data-graph="i002"]').evaluate("el => el.classList.contains('picked')"))
        detail_qs1 = page.locator("#device-detail").inner_text()
        self.assertIn("QS1", detail_qs1)
        self.assertIn("EB-QS-630", detail_qs1)
        errors.assert_clean(self)

    def test_ELEC_T1_05_theme_toggle_repaints_topology_canvas(self) -> None:
        """ELEC-T1-05: Toggling #theme switches Light/Dark and repaints #graph canvas using theme tokens."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        light_url = page.evaluate("() => document.querySelector('#graph canvas').toDataURL('image/png')")
        self.assertGreater(len(light_url), 1500)

        toggle_theme(page, "dark")
        self.assertEqual(get_theme(page), "dark")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "dark")
        self.assertEqual(page.locator("#theme").get_attribute("aria-pressed"), "true")

        dark_url = page.evaluate("() => document.querySelector('#graph canvas').toDataURL('image/png')")
        self.assertGreater(len(dark_url), 1500)
        self.assertNotEqual(
            dark_url,
            light_url,
            "#graph canvas did not repaint when toggling theme from light to dark (F10 regression).",
        )

        toggle_theme(page, "light")
        self.assertEqual(get_theme(page), "light")
        reverted_url = page.evaluate("() => document.querySelector('#graph canvas').toDataURL('image/png')")
        self.assertNotEqual(reverted_url, dark_url)
        errors.assert_clean(self)

    def test_ELEC_T1_06_copilot_strip_elevated_between_canvas_and_inspect(self) -> None:
        """ELEC-T1-06: Copilot command strip sits elevated below .canvas-grid and above .inspect-grid."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        for sel in ("#command-form", "#command", "#voice", "#command-result"):
            self.assertGreaterEqual(page.locator(f".command-card {sel}").count(), 1, f"Missing {sel} in .command-card")

        boxes = page.evaluate(
            """() => {
                const c = document.querySelector('.canvas-grid')?.getBoundingClientRect();
                const cmd = document.querySelector('.command-card')?.getBoundingClientRect();
                const ins = document.querySelector('.inspect-grid')?.getBoundingClientRect();
                return { c, cmd, ins };
            }"""
        )
        self.assertIsNotNone(boxes["c"])
        self.assertIsNotNone(boxes["cmd"])
        self.assertIsNotNone(boxes["ins"])
        self.assertLessEqual(
            boxes["c"]["y"] + boxes["c"]["height"],
            boxes["cmd"]["y"] + 8.0,
            f"Copilot strip should sit below .canvas-grid: {boxes}",
        )
        self.assertLessEqual(
            boxes["cmd"]["y"] + boxes["cmd"]["height"],
            boxes["ins"]["y"] + 8.0,
            f"Copilot strip should sit above .inspect-grid (F11 elevation): {boxes}",
        )
        errors.assert_clean(self)

    def test_ELEC_T1_07_bom_live_case_insensitive_filter(self) -> None:
        """ELEC-T1-07: #bom-filter filters rows live and case-insensitively across tag, model, spec, and circuit."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        self.assertEqual(page.locator("#bom tbody tr").count(), 23)
        page.locator("#bom-filter").fill("YJV")
        self.assertEqual(page.locator("#bom tbody tr").count(), 5)

        page.locator("#bom-filter").fill("qf2")
        self.assertEqual(page.locator("#bom tbody tr").count(), 1)
        self.assertEqual(page.locator('[data-bom-id="i011"][data-bom-key="tag"]').input_value(), "QF2")
        self.assertEqual(
            page.locator('[data-bom-id="i011"][data-bom-key="model"]').input_value(),
            "EB-MCCB-250/250",
        )

        page.locator("#bom-filter").fill("")
        self.assertEqual(page.locator("#bom tbody tr").count(), 23)
        errors.assert_clean(self)

    def test_ELEC_T1_08_bom_inline_edit_audit_log_dirty_and_undo_stack(self) -> None:
        """ELEC-T1-08: Inline BOM editing updates detail/dirty/audit log and two-step #undo restores clean state."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        self.assertTrue(page.locator("#undo").is_disabled())
        self.assertIn("本工作副本暂无更改", page.locator("#log").inner_text())

        # Edit 1: QF1 model
        model_in = page.locator('[data-bom-id="i003"][data-bom-key="model"]')
        model_in.fill("EB-ACB-800/800")
        model_in.blur()

        self.assertFalse(page.locator("#undo").is_disabled())
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "工作副本已更改，待重新体检。")
        self.assertEqual(page.locator("#log .log-line").count(), 1)
        log1 = page.locator("#log .log-line").first.inner_text()
        self.assertIn("编辑 BOM", log1)
        self.assertIn("EB-ACB-630/630 → EB-ACB-800/800", log1)
        self.assertIn("EB-ACB-800/800", page.locator("#device-detail").inner_text())

        # Edit 2: QF1 spec
        spec_in = page.locator('[data-bom-id="i003"][data-bom-key="spec"]')
        spec_in.fill("In=800A 3P Icu=65kA")
        spec_in.blur()

        self.assertEqual(page.locator("#log .log-line").count(), 2)
        self.assertIn("In=630A 3P Icu=50kA → In=800A 3P Icu=65kA", page.locator("#log .log-line").first.inner_text())

        # Undo #1
        page.locator("#undo").click()
        self.assertEqual(
            page.locator('[data-bom-id="i003"][data-bom-key="spec"]').input_value(),
            "In=630A 3P Icu=50kA",
        )
        self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "success")
        self.assertIn("已恢复上一版工作副本", page.locator("#notice").inner_text())
        self.assertIn("撤销最近更改", page.locator("#log").inner_text())

        # Undo #2
        page.locator("#undo").click()
        self.assertEqual(
            page.locator('[data-bom-id="i003"][data-bom-key="model"]').input_value(),
            "EB-ACB-630/630",
        )
        self.assertTrue(page.locator("#undo").is_disabled())
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "0 严重 / 8 警告 / 158 通过")
        errors.assert_clean(self)

    def test_ELEC_T1_09_bom_exports_csv_xlsx_json_payloads(self) -> None:
        """ELEC-T1-09: Exporting BOM as CSV, XLSX, and JSON yields valid UTF-8 BOM CSV, OOXML ZIP, and JSON."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        # CSV
        with page.expect_download() as dl_csv:
            page.locator('[data-export="csv"]').click()
        csv_name, csv_bytes = read_download_bytes(dl_csv.value)
        self.assertEqual(csv_name, "低压配电柜 GGD-BOM.csv")
        csv_text = csv_bytes.decode("utf-8")
        self.assertTrue(csv_text.startswith('\ufeff"位号"'), f"CSV missing UTF-8 BOM/header: {csv_text[:40]!r}")
        csv_lines = [line for line in csv_text.splitlines() if line.strip()]
        self.assertEqual(len(csv_lines), 24, f"Expected 1 header + 23 BOM rows, got {len(csv_lines)}")
        self.assertIn('"QF1"', csv_text)
        self.assertIn('"EB-ACB-630/630"', csv_text)

        # XLSX
        with page.expect_download() as dl_xlsx:
            page.locator('[data-export="xlsx"]').click()
        xlsx_name, xlsx_bytes = read_download_bytes(dl_xlsx.value)
        self.assertEqual(xlsx_name, "低压配电柜 GGD-BOM.xlsx")
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(xlsx_bytes)), "Downloaded XLSX is not a valid ZIP archive.")
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
            self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())
            sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn('t="inlineStr"', sheet_xml)
            self.assertIn("QF1", sheet_xml)
            self.assertIn("EB-ACB-630/630", sheet_xml)
            self.assertIn("<v>1</v>", sheet_xml)

        # JSON
        with page.expect_download() as dl_json:
            page.locator('[data-export="json"]').click()
        json_name, json_bytes = read_download_bytes(dl_json.value)
        self.assertEqual(json_name, "低压配电柜 GGD-BOM.json")
        payload = json.loads(json_bytes.decode("utf-8"))
        self.assertEqual(payload["drawing_id"], "EBJS-P-GGD-001")
        self.assertEqual(len(payload["rows"]), 23)
        qf1 = next(r for r in payload["rows"] if r["tag"] == "QF1")
        self.assertEqual(qf1["model"], "EB-ACB-630/630")
        errors.assert_clean(self)

    def test_ELEC_T1_10_compliance_severity_filter_and_error_ordering(self) -> None:
        """ELEC-T1-10: Severity filter on EBJS-D-SEL-001 orders selectivity error first and filters counts cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('级差问题样图')",
            timeout=8000,
        )
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "1 严重 / 9 警告 / 157 通过")

        # all = 10
        self.assertEqual(page.locator("#checks .check-item").count(), 10)
        first_card = page.locator("#checks .check-item").first
        self.assertIn("上下级额定电流倒挂", first_card.inner_text())
        self.assertEqual(first_card.locator('[data-finding="133"]').count(), 1)

        # error = 1
        page.locator("#severity").select_option("error")
        self.assertEqual(page.locator("#checks .check-item").count(), 1)
        err_txt = page.locator("#checks .check-item").first.inner_text()
        self.assertIn("上下级额定电流倒挂", err_txt)
        self.assertIn("QF1", err_txt)
        self.assertIn("QF2", err_txt)

        # warning = 9
        page.locator("#severity").select_option("warning")
        self.assertEqual(page.locator("#checks .check-item").count(), 9)

        # pass = 157
        page.locator("#severity").select_option("pass")
        self.assertEqual(page.locator("#checks .check-item").count(), 157)
        errors.assert_clean(self)

    def test_ELEC_T1_11_locate_finding_highlights_cad_devices(self) -> None:
        """ELEC-T1-11: Clicking [data-finding='133'] highlights QF1 and QF2 on the CAD schematic and check card."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-finding="133"]').wait_for(state="visible", timeout=8000)
        page.locator('[data-finding="133"]').click()

        self.assertTrue(
            page.locator("#drawing-stage").evaluate("el => el.classList.contains('finding-location')")
        )
        i003_cls = page.locator('.symbol-box[data-symbol="i003"]').get_attribute("class") or ""
        i011_cls = page.locator('.symbol-box[data-symbol="i011"]').get_attribute("class") or ""
        self.assertTrue("picked" in i003_cls or "located" in i003_cls, f"i003 not highlighted: {i003_cls}")
        self.assertTrue("picked" in i011_cls or "located" in i011_cls, f"i011 not highlighted: {i011_cls}")
        self.assertEqual(page.locator('#checks .check-item.picked-check [data-finding="133"]').count(), 1)
        detail = page.locator("#device-detail").inner_text()
        self.assertTrue("QF1" in detail or "QF2" in detail, f"Unexpected #device-detail: {detail}")
        errors.assert_clean(self)

    def test_ELEC_T1_12_standard_clause_drawer_highlight_and_focus_restore(self) -> None:
        """ELEC-T1-12: Opening GB 50054-2011 6.1.2 clause drawer shows excerpt, zero em-dash, highlight jump, and focus restore."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        clause_btn = page.locator('[data-clause="GB 50054-2011 6.1.2"]').first
        clause_btn.wait_for(state="visible", timeout=8000)
        clause_btn.focus()
        clause_btn.click()

        dialog = page.locator("#evidence-dialog")
        self.assertTrue(dialog.evaluate("el => el.open"), "Expected #evidence-dialog to open.")
        self.assertEqual(page.locator("#source-title").inner_text().strip(), "保护选择性与上下级配合")

        meta_text = page.locator("#evidence-dialog .source-meta").inner_text()
        self.assertIn("GB 50054-2011 6.1.2", meta_text)
        self.assertIn("GB 50054-2011", meta_text)
        self.assertIn("--", meta_text)
        self.assertNotIn("—", meta_text, "Em-dash leaked in #evidence-dialog .source-meta (F3 regression).")

        self.assertIn("其动作特性应具有选择性，且各级之间应能协调配合。", page.locator("mark#highlight").inner_text())
        ext = page.locator('#evidence-dialog a[href="https://labmc.hxu.edu.cn/info/1318/1449.htm"]')
        self.assertEqual(ext.count(), 1)
        self.assertEqual(ext.get_attribute("target"), "_blank")
        self.assertIn("noopener", ext.get_attribute("rel") or "")

        page.locator("#evidence-dialog [data-highlight]").click()
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "highlight")

        page.locator("#evidence-dialog [data-close]").click()
        self.assertFalse(dialog.evaluate("el => el.open"))
        restored_clause = page.evaluate("() => document.activeElement?.getAttribute('data-clause')")
        self.assertEqual(restored_clause, "GB 50054-2011 6.1.2")
        errors.assert_clean(self)

    def test_ELEC_T1_13_repair_preview_dialog_atomic_ops_and_focus_restore(self) -> None:
        """ELEC-T1-13: Clicking [data-fix='133'] opens #fix-dialog listing atomic repair ops and restores focus on close."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        fix_btn = page.locator('[data-fix="133"]').first
        fix_btn.wait_for(state="visible", timeout=8000)
        fix_btn.focus()
        fix_btn.click()

        dialog = page.locator("#fix-dialog")
        self.assertTrue(dialog.evaluate("el => el.open"))
        self.assertEqual(page.locator("#fix-title").inner_text().strip(), "规则修订预览")
        content = page.locator("#fix-content").inner_text()
        self.assertIn("复核负荷后调整上级保护电器或脱扣整定", content)
        self.assertIn("QF1", content)
        self.assertIn("EB-MCCB-315/315", content)
        self.assertIn("In=315A 3P Icu=50kA", content)
        self.assertTrue(page.locator("#apply-fix").is_visible())
        self.assertTrue(page.locator("#apply-fix").is_enabled())

        page.locator('[data-close="fix"]').click()
        self.assertFalse(dialog.evaluate("el => el.open"))
        self.assertEqual(page.evaluate("() => document.activeElement?.getAttribute('data-fix')"), "133")
        errors.assert_clean(self)

    def test_ELEC_T1_14_copilot_circuit_trace_and_selectivity_jump(self) -> None:
        """ELEC-T1-14: Copilot traces QF2 circuit and locates selectivity inversion alerts cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('级差问题样图')",
            timeout=8000,
        )

        # Trace QF2 circuit
        page.locator("#command").fill("查 QF2 的回路")
        page.locator('#command-form button[type="submit"]').click()
        res1 = page.locator("#command-result").inner_text()
        for token in ("QF2", "上游", "下游", "WL1", "WB1"):
            self.assertIn(token, res1, f"Missing {token!r} in circuit trace output: {res1}")
        self.assertTrue(page.locator('.symbol-box[data-symbol="i011"]').evaluate("el => el.classList.contains('picked')"))
        self.assertTrue(page.locator('.graph-node[data-graph="i011"]').evaluate("el => el.classList.contains('picked')"))

        # Jump to selectivity alert
        page.locator("#command").fill("查级差")
        page.locator('#command-form button[type="submit"]').click()
        res2 = page.locator("#command-result").inner_text()
        self.assertIn("上下级额定电流倒挂", res2)
        self.assertTrue(page.locator("#drawing-stage").evaluate("el => el.classList.contains('finding-location')"))
        self.assertEqual(page.locator('#checks .check-item.picked-check [data-finding="133"]').count(), 1)
        errors.assert_clean(self)

    def test_ELEC_T1_15_copilot_batch_model_replace_and_undo(self) -> None:
        """ELEC-T1-15: Copilot batch-replaces EB-MCB-63/63 across 2 BOM rows, logs diffs, and reverts on #undo."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('级差问题样图')",
            timeout=8000,
        )

        page.locator("#command").fill("把 EB-MCB-63/63 替换为 EB-MCB-63/50")
        page.locator('#command-form button[type="submit"]').click()

        self.assertIn("已更新 2 项物料", page.locator("#command-result").inner_text())
        self.assertEqual(page.locator('[data-bom-id="i013"][data-bom-key="model"]').input_value(), "EB-MCB-63/50")
        self.assertEqual(page.locator('[data-bom-id="i018"][data-bom-key="model"]').input_value(), "EB-MCB-63/50")
        self.assertFalse(page.locator("#undo").is_disabled())
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "工作副本已更改，待重新体检。")
        self.assertIn("Copilot 批量替换 BOM 型号", page.locator("#log").inner_text())

        page.locator("#undo").click()
        self.assertEqual(page.locator('[data-bom-id="i013"][data-bom-key="model"]').input_value(), "EB-MCB-63/63")
        self.assertEqual(page.locator('[data-bom-id="i018"][data-bom-key="model"]').input_value(), "EB-MCB-63/63")
        self.assertTrue(page.locator("#undo").is_disabled())
        errors.assert_clean(self)

    def test_ELEC_T1_16_offline_eval_view_charts_no_mislabel_no_double_h2(self) -> None:
        """ELEC-T1-16: Eval view has <=1 visible <h2>, accurate latency tab label (NOT 消融), ECharts, and data table."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator('[data-view="eval"]').click()
        page.locator("#eval-view").wait_for(state="visible", timeout=8000)
        self.assertTrue(page.locator("#review-view").is_hidden())
        self.assertEqual(page.locator('[data-view="eval"]').get_attribute("aria-pressed"), "true")

        visible_h2 = page.evaluate(
            """() => [...document.querySelectorAll('#eval-view h2')].filter(el => {
                const s = getComputedStyle(el);
                return s.display !== 'none' && s.visibility !== 'hidden' && el.getBoundingClientRect().height > 0;
            }).length"""
        )
        self.assertLessEqual(visible_h2, 1, f"Double <h2> detected in #eval-view: count={visible_h2}")

        radar_tab = page.locator('[data-chart="track01-e2e-radar"]')
        latency_tab = page.locator('[data-chart="track01-e2e-latency"]')
        radar_tab.wait_for(state="visible", timeout=8000)
        latency_tab.wait_for(state="visible", timeout=8000)
        latency_label = latency_tab.inner_text().strip()
        self.assertNotIn("消融", latency_label, f"Latency bar chart mislabeled as '消融': {latency_label!r}")

        page.wait_for_function(
            "() => { const c = document.querySelector('#chart canvas'); return Boolean(c && c.width > 200 && c.height > 180); }",
            timeout=8000,
        )
        c1 = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(c1["ok"], f"Eval radar chart failed to paint: {c1}")

        latency_tab.click()
        self.assertEqual(latency_tab.get_attribute("aria-pressed"), "true")
        page.wait_for_timeout(250)
        c2 = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(c2["ok"], f"Eval latency chart failed to paint: {c2}")
        self.assertNotEqual(c2["hash"], c1["hash"], "Switching eval chart tab did not update canvas pixels.")

        details = page.locator("#eval-view details.chart-table").first
        details.locator("summary").click()
        table_text = details.locator("table").inner_text()
        for tok in ("FULL", "DXF", "PNG", "PDF", "均值", "P50", "P95", "4.6616"):
            self.assertIn(tok, table_text, f"Missing {tok!r} in latency chart raw table.")

        # Return to review view
        page.locator('[data-view="review"]').click()
        self.assertTrue(page.locator("#review-view").is_visible())
        g_state = page.evaluate(JS_CANVAS_STATE, "#graph canvas")
        self.assertTrue(g_state["ok"], f"#graph canvas lost paint after eval round-trip: {g_state}")
        errors.assert_clean(self)


# ===========================================================================
# Track 2: SuCompute (sucompute.html) — 14 Tests (SC_T1_01..14)
# ===========================================================================


class TestTier1SuCompute(BaseE2ETest):
    """Tier 1 feature coverage for Track 2 SuCompute (`sucompute.html`, F14-F17)."""

    def test_SC_T1_01_offline_boot_and_unified_architectural_shell(self) -> None:
        """SC-T1-01: Offline 168h replay boots cleanly inside unified 56px header with zero eyebrows/fake dots."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        self.assertTrue(page.locator("#dashboard").is_visible())
        self.assertTrue(page.locator("#boot").is_hidden())
        self.assertIn("固定仿真回放", page.locator("#source-label").inner_text())
        self.assertTrue(page.evaluate("() => document.body.classList.contains('sucompute')"))

        hdr = page.evaluate(JS_CHECK_HEADER_AND_ATF)
        self.assertTrue(hdr["ok"])
        self.assertLessEqual(hdr["height"], 68.0, f"Track 2 header too tall: {hdr}")
        self.assertLessEqual(hdr["navTopDelta"], 4.0, f"Track 2 nav wrapped: {hdr}")
        self.assertIn("SuCompute", hdr["brandText"])
        self.assertEqual(len(hdr["currentLinks"]), 1)
        self.assertEqual(hdr["currentLinks"][0]["resolved"], "/sucompute.html")
        self.assertTrue(page.locator("#theme").is_visible())

        self.assertEqual(page.evaluate(JS_CHECK_EYEBROWS), [])
        self.assertEqual(page.evaluate(JS_CHECK_FAKE_DOTS_AND_PREFIXES), [])
        errors.assert_clean(self)

    def test_SC_T1_02_four_scenario_tabs_lazy_shards_and_kpis(self) -> None:
        """SC-T1-02: All 4 scenario tabs switch shards, update aria-pressed, compare scope, and KPIs."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        self.assertEqual(page.locator("[data-scene]").count(), 4)
        checks = [
            ("high_renewable", "绿电大发日", "49.38", "3,892.6"),
            ("peak_shaving", "尖峰保电日", "80.06", "30.47"),
            ("fault_stress", "节点故障压测", "80.05", "99.81"),
            ("normal_weekday", "常规工作日", "31.99", "5,213.7"),
        ]
        for scene_id, label, kpi_a, kpi_b in checks:
            btn = page.locator(f'[data-scene="{scene_id}"]')
            btn.click()
            page.wait_for_function(
                "(lbl) => (document.getElementById('compare-scope')?.textContent || '').includes(lbl)",
                arg=label,
                timeout=8000,
            )
            self.assertEqual(btn.get_attribute("aria-pressed"), "true")
            pressed_count = page.locator('[data-scene][aria-pressed="true"]').count()
            self.assertEqual(pressed_count, 1)
            scope = page.locator("#compare-scope").inner_text()
            self.assertIn("种子 313", scope)
            kpis_txt = page.locator("#kpis").inner_text()
            self.assertIn(kpi_a, kpis_txt, f"Expected {kpi_a} in #kpis for {scene_id}: {kpis_txt}")
            self.assertIn(kpi_b, kpis_txt, f"Expected {kpi_b} in #kpis for {scene_id}: {kpis_txt}")
        errors.assert_clean(self)

    def test_SC_T1_03_four_strategy_selector_table_and_kpi_sync(self) -> None:
        """SC-T1-03: Strategy selector moves .selected-run across all 4 rows and updates KPI utilization."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        self.assertEqual(page.locator("#strategy option").count(), 4)
        expected = [
            ("RR-Local", 0, "就近轮询", "62.58"),
            ("Least-Loaded", 1, "最低负载", "60.79"),
            ("Cost-First", 2, "成本优先", "68.83"),
            ("SuCompute", 3, "SuCompute", "80.18"),
        ]
        for strat, row_idx, zh_name, util in expected:
            page.locator("#strategy").select_option(strat)
            row = page.locator("#comparison tbody tr").nth(row_idx)
            self.assertTrue(row.evaluate("el => el.classList.contains('selected-run')"))
            self.assertIn(zh_name, row.inner_text())
            self.assertIn(util, page.locator("#kpis").inner_text())
        errors.assert_clean(self)

    def test_SC_T1_04_delta_map_canvas_and_16_accessible_node_targets(self) -> None:
        """SC-T1-04: GeoJSON map paints non-blank canvas with 16 accessible .node-hit buttons synced to inspector."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        m_state = page.evaluate(JS_CANVAS_STATE, "#network-map")
        self.assertTrue(m_state["ok"], f"#network-map not painted: {m_state}")
        self.assertGreaterEqual(m_state["w"], 300)
        self.assertGreaterEqual(m_state["h"], 260)
        self.assertGreaterEqual(m_state["distinctBuckets"], 4, f"Map appears flat/blank: {m_state}")
        self.assertEqual(page.locator("#node-targets .node-hit").count(), 16)

        # Click Shanghai (external hub)
        sh = page.locator('.node-hit[aria-label="查看上海节点"]')
        sh.click()
        self.assertEqual(sh.get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator("#node-heading").inner_text().strip(), "上海")
        self.assertEqual(page.locator("#node-kind").inner_text().strip(), "省外协同枢纽")
        self.assertEqual(page.locator("#node-select").input_value(), "13")
        self.assertEqual(page.locator("#node-stats dt").count(), 4)
        self.assertEqual(page.locator("#node-stats dd").count(), 4)

        # Click Xuzhou (Jiangsu city)
        xz = page.locator('.node-hit[aria-label="查看徐州节点"]')
        xz.click()
        self.assertEqual(page.locator("#node-heading").inner_text().strip(), "徐州")
        self.assertEqual(page.locator("#node-kind").inner_text().strip(), "江苏地市节点")
        self.assertEqual(page.locator("#node-select").input_value(), "10")
        errors.assert_clean(self)

    def test_SC_T1_05_playback_play_advances_hour_and_pauses_cleanly(self) -> None:
        """SC-T1-05: Clicking #play advances #hour & #map-clock and pausing stops playback cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        play = page.locator("#play")
        self.assertEqual(play.get_attribute("aria-pressed"), "false")
        self.assertEqual(page.locator("#hour").input_value(), "14")
        self.assertEqual(page.locator("#map-clock").inner_text().strip(), "周一 14:00")

        play.click()
        self.assertEqual(play.get_attribute("aria-pressed"), "true")
        self.assertIn("暂停", play.inner_text())
        page.wait_for_function("() => Number(document.getElementById('hour').value) >= 15", timeout=3500)
        advanced_hr = int(page.locator("#hour").input_value())
        self.assertGreaterEqual(advanced_hr, 15)
        self.assertNotEqual(page.locator("#map-clock").inner_text().strip(), "周一 14:00")

        play.click()
        self.assertEqual(play.get_attribute("aria-pressed"), "false")
        paused_hr = int(page.locator("#hour").input_value())
        page.wait_for_timeout(1100)
        self.assertEqual(int(page.locator("#hour").input_value()), paused_hr, "Playback did not stop after pause.")
        errors.assert_clean(self)

    def test_SC_T1_06_hour_slider_and_day_selector_sync_daily_chart(self) -> None:
        """SC-T1-06: Adjusting #hour slider and #day select stays synchronized and re-slices daily chart."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.evaluate(
            """() => {
                const el = document.getElementById('hour');
                el.value = '38';
                el.dispatchEvent(new Event('input', { bubbles: true }));
            }"""
        )
        self.assertEqual(page.locator("#map-clock").inner_text().strip(), "周二 14:00")
        self.assertEqual(page.locator("#day").input_value(), "1")
        self.assertEqual(page.locator("#node-stats dd").count(), 4)

        page.locator("#day").select_option("3")
        self.assertEqual(page.locator("#hour").input_value(), "86")
        self.assertEqual(page.locator("#map-clock").inner_text().strip(), "周四 14:00")
        self.assertIn("周四", page.locator("#delta-chart").inner_text())
        errors.assert_clean(self)

    def test_SC_T1_07_city_inspector_layout_telemetry_routes_and_select(self) -> None:
        """SC-T1-07: Inspector places #node-kind inline/after #node-heading (no eyebrow), shows 4 stats & routes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        rects = page.evaluate(
            """() => ({
                kind: document.getElementById('node-kind').getBoundingClientRect(),
                heading: document.getElementById('node-heading').getBoundingClientRect(),
            })"""
        )
        self.assertGreaterEqual(
            rects["kind"]["top"],
            rects["heading"]["top"] - 6.0,
            f"#node-kind should not perch above #node-heading as an eyebrow: {rects}",
        )

        dts = [page.locator("#node-stats dt").nth(i).inner_text().strip() for i in range(4)]
        self.assertEqual(dts, ["装机负载", "实时 PUE", "绿电消纳", "可用容量"])
        tab_nums = page.evaluate(
            "() => [...document.querySelectorAll('#node-stats dd')].map(el => getComputedStyle(el).fontVariantNumeric)"
        )
        self.assertTrue(all("tabular-nums" in v for v in tab_nums), f"Expected tabular-nums on #node-stats dd: {tab_nums}")

        routes_count = page.locator("#routes .route-line").count()
        self.assertTrue(1 <= routes_count <= 4, f"Expected 1..4 top routes, got {routes_count}")
        self.assertRegex(page.locator("#route-count").inner_text().strip(), r"\d+\s*条汇总链路")
        self.assertGreaterEqual(page.locator("#routes [data-task]").count(), 1)

        page.locator("#node-select").select_option("1")
        self.assertEqual(page.locator("#node-heading").inner_text().strip(), "苏州")
        self.assertEqual(page.locator('.node-hit[aria-label="查看苏州节点"]').get_attribute("aria-pressed"), "true")
        self.assertIn("47 座算力中心", page.locator("#node-fault").inner_text())
        errors.assert_clean(self)

    def test_SC_T1_08_jump_preset_fault_nanjing_outage_failover(self) -> None:
        """SC-T1-08: Clicking #jump-fault switches to fault_stress hr 72 on Nanjing and shows failover details."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#jump-fault").click()
        page.locator("#node-fault .fault-event").wait_for(state="visible", timeout=8000)

        self.assertEqual(page.locator('[data-scene="fault_stress"]').get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator("#node-heading").inner_text().strip(), "南京")
        self.assertEqual(page.locator("#hour").input_value(), "72")
        self.assertEqual(page.locator("#map-clock").inner_text().strip(), "周四 00:00")
        fault_txt = page.locator("#node-fault .fault-event").inner_text()
        for tok in ("南京", "节点宕机", "180 分钟", "任务 #"):
            self.assertIn(tok, fault_txt, f"Missing {tok!r} in fault event: {fault_txt}")
        self.assertEqual(page.locator("#operation").get_attribute("data-kind"), "ok")
        self.assertIn("已定位 南京", page.locator("#operation").inner_text())
        errors.assert_clean(self)

    def test_SC_T1_09_six_kpi_strip_and_four_strategy_table_tabular_nums(self) -> None:
        """SC-T1-09: 6-dim KPI strip & 4-strategy comparison table render distinct strategy dots and tabular-nums."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        self.assertEqual(page.locator("#kpis .kpi").count(), 6)
        kpi_txt = page.locator("#kpis").inner_text()
        for lbl in ("有效在线利用率", "SLA 履约率", "单位能耗", "设施能效", "绿电消纳占比", "单位碳排放"):
            self.assertIn(lbl, kpi_txt)

        rows = page.locator("#comparison table.strategy-table tbody tr")
        self.assertEqual(rows.count(), 4)
        table_txt = page.locator("#comparison").inner_text()
        for strat_zh in ("就近轮询", "最低负载", "成本优先", "SuCompute"):
            self.assertIn(strat_zh, table_txt)

        dot_colors = page.evaluate(
            "() => [...document.querySelectorAll('#comparison .strategy-dot')].map(el => getComputedStyle(el).backgroundColor)"
        )
        self.assertEqual(len(dot_colors), 4)
        self.assertEqual(len(set(dot_colors)), 4, f"Expected 4 distinct strategy dot colors: {dot_colors}")
        for col in dot_colors:
            self.assertNotIn(col, ("rgba(0, 0, 0, 0)", "transparent"))

        td_tab = page.evaluate(
            "() => [...document.querySelectorAll('#comparison tbody td')].map(el => getComputedStyle(el).fontVariantNumeric)"
        )
        self.assertEqual(len(td_tab), 24)
        self.assertTrue(all("tabular-nums" in v for v in td_tab), f"Expected tabular-nums on table tds: {td_tab[:6]}")
        errors.assert_clean(self)

    def test_SC_T1_10_daily_echarts_metric_switcher_and_chart_table(self) -> None:
        """SC-T1-10: Daily ECharts canvas switches across utilization/pue/carbon and exposes 4x24 data table."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        self.assertEqual(page.locator("#delta-chart [data-chart]").count(), 3)
        c1 = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(c1["ok"], f"Initial Track 2 ECharts not painted: {c1}")
        self.assertGreaterEqual(c1["w"], 250)
        self.assertGreaterEqual(c1["h"], 180)

        page.locator('[data-chart="pue"]').click()
        self.assertEqual(page.locator('[data-chart="pue"]').get_attribute("aria-pressed"), "true")
        self.assertIn("PUE", page.locator("#delta-chart").inner_text())
        page.wait_for_timeout(250)
        c2 = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(c2["ok"])
        self.assertNotEqual(c2["hash"], c1["hash"], "Switching chart to PUE did not repaint #chart canvas.")

        page.locator('[data-chart="kgco2_per_efh"]').click()
        self.assertEqual(page.locator('[data-chart="kgco2_per_efh"]').get_attribute("aria-pressed"), "true")
        page.wait_for_timeout(250)
        c3 = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(c3["ok"])
        self.assertNotEqual(c3["hash"], c2["hash"], "Switching chart to carbon did not repaint #chart canvas.")

        details = page.locator("#delta-chart details.chart-table").first
        details.locator("summary").click()
        self.assertEqual(details.locator("tbody tr").count(), 4)
        th_text = details.locator("thead").inner_text()
        self.assertIn("00:00", th_text)
        self.assertIn("23:00", th_text)
        errors.assert_clean(self)

    def test_SC_T1_11_comparison_csv_and_markdown_downloads(self) -> None:
        """SC-T1-11: #export-csv and #export-md produce valid non-empty competition deliverable files offline."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        with page.expect_download() as dl_csv:
            page.locator("#export-csv").click()
        csv_name, csv_bytes = read_download_bytes(dl_csv.value)
        self.assertEqual(csv_name, "sucompute-normal_weekday.csv")
        csv_text = csv_bytes.decode("utf-8").lstrip("\ufeff")
        lines = [ln for ln in csv_text.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 101, f"Expected 1 header + 4*25 rows = 101 lines, got {len(lines)}")
        self.assertTrue(
            lines[0].startswith(
                '"scenario","source","seed","strategy","scope","hour","utilization","sla","kwh_per_efh","pue","green_share","kgco2_per_efh"'
            ),
            f"Unexpected CSV header: {lines[0]}",
        )
        self.assertIn("whole_replay", csv_text)
        self.assertIn("SuCompute", csv_text)

        with page.expect_download() as dl_md:
            page.locator("#export-md").click()
        md_name, md_bytes = read_download_bytes(dl_md.value)
        self.assertEqual(md_name, "sucompute-normal_weekday.md")
        md_text = md_bytes.decode("utf-8")
        for tok in ("# SuCompute 策略对比", "常规工作日", "种子 313", "168 小时", "| --- |", "SuCompute", "RR-Local"):
            self.assertIn(tok, md_text)
        errors.assert_clean(self)

    def test_SC_T1_12_copilot_preset_buttons_contract_and_offline_submit(self) -> None:
        """SC-T1-12: Preserved Copilot preset buttons populate #command and degrade cleanly offline."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        self.assertEqual(page.locator("[data-command]").count(), 4)
        preset1 = page.locator('[data-command="迎峰度夏保电模式：碳排权重调至 0.6"]')
        preset2 = page.locator('[data-command="注入南京节点 30% 算力宕机故障"]')
        self.assertEqual(preset1.count(), 1)
        self.assertEqual(preset2.count(), 1)

        preset1.click()
        self.assertEqual(page.locator("#command").input_value(), "迎峰度夏保电模式：碳排权重调至 0.6")
        page.wait_for_function(
            """() => {
                const res = (document.getElementById('command-result')?.textContent || '').trim();
                const btn = document.querySelector('#command-form button[type="submit"]');
                return res.length > 0 && Boolean(btn && !btn.disabled);
            }""",
            timeout=8000,
        )
        self.assertTrue(page.locator("#simulate").is_enabled())
        errors.assert_clean(self)

    def test_SC_T1_13_audit_drawer_sha256_matrix_csv_and_focus_restore(self) -> None:
        """SC-T1-13: Audit drawer inspects SHA-256 carbon receipts, 16x6 matrix, exports CSV, and restores focus."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        trigger = page.locator("#open-audit")
        trigger.focus()
        trigger.click()

        dialog = page.locator("#audit-dialog")
        self.assertTrue(dialog.evaluate("el => el.open"))
        self.assertEqual(page.locator("#audit-task option").count(), 23)

        body_txt = page.locator("#audit-body").inner_text()
        self.assertRegex(body_txt, r"算力当量")
        self.assertRegex(body_txt, r"碳减排凭证 SHA-256")
        hash1 = page.locator("code.receipt-hash").inner_text().strip()
        self.assertRegex(hash1, r"^[0-9a-f]{64}$")

        # Switch to 2nd task option
        second_val = page.locator("#audit-task option").nth(1).get_attribute("value")
        page.locator("#audit-task").focus()
        page.locator("#audit-task").select_option(second_val)
        hash2 = page.locator("code.receipt-hash").inner_text().strip()
        self.assertRegex(hash2, r"^[0-9a-f]{64}$")
        self.assertNotEqual(hash2, hash1)
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "audit-task")

        # Expand 16x6 candidate matrix
        details = page.locator("#audit-body details.receipt-section").first
        details.locator("summary").click()
        self.assertEqual(details.locator("tbody tr").count(), 16)
        head_txt = details.locator("thead").inner_text()
        for pool in ("CPU", "Ascend", "MLU", "DCU", "NVIDIA", "Supercomputer"):
            self.assertIn(pool, head_txt)

        # Export ledger CSV
        with page.expect_download() as dl_ledger:
            page.locator('[data-ledger="csv"]').click()
        led_name, led_bytes = read_download_bytes(dl_ledger.value)
        self.assertEqual(led_name, "sucompute-ledger-normal_weekday.csv")
        led_txt = led_bytes.decode("utf-8")
        self.assertIn("凭证SHA256", led_txt)
        self.assertIn(hash2, led_txt)

        # Close and verify focus restore
        page.locator('[data-close="audit"]').click()
        self.assertFalse(dialog.evaluate("el => el.open"))
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "open-audit")
        errors.assert_clean(self)

    def test_SC_T1_14_fault_injection_dialog_init_node_sync_and_close(self) -> None:
        """SC-T1-14: Fault dialog pre-selects active node (Suzhou), enforces bounds, and dismisses cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#node-select").select_option("1")
        page.locator("#open-inject").click()

        dialog = page.locator("#fault-dialog")
        self.assertTrue(dialog.evaluate("el => el.open"))
        self.assertEqual(page.locator("#fault-node option").count(), 16)
        self.assertEqual(page.locator("#fault-node").input_value(), "1")

        kinds = [
            page.locator("#fault-kind option").nth(i).get_attribute("value")
            for i in range(page.locator("#fault-kind option").count())
        ]
        self.assertEqual(set(kinds), {"capacity", "outage", "pue"})
        self.assertEqual(page.locator("#fault-severity").get_attribute("min"), "0.01")
        self.assertEqual(page.locator("#fault-severity").get_attribute("max"), "1")
        self.assertEqual(page.locator("#fault-severity").input_value(), "0.3")
        self.assertEqual(page.locator("#fault-duration").get_attribute("min"), "5")
        self.assertEqual(page.locator("#fault-duration").get_attribute("max"), "480")
        self.assertEqual(page.locator("#fault-duration").get_attribute("step"), "5")
        self.assertEqual(page.locator("#fault-duration").input_value(), "60")

        page.locator('[data-close="fault"]').click()
        self.assertFalse(dialog.evaluate("el => el.open"))
        errors.assert_clean(self)


# ===========================================================================
# Track 3: FluVax-Evidence (fluvax.html) — 14 Tests (FV_T1_01..14)
# ===========================================================================


class TestTier1FluVax(BaseE2ETest):
    """Tier 1 feature coverage for Track 3 FluVax-Evidence (`fluvax.html`, F18-F24)."""

    def test_FV_T1_01_unified_shell_theme_sync_boundary_and_version(self) -> None:
        """FV-T1-01: Unified header, synced theme toggle, eyebrow-free H1, dataset version, and verbatim boundary."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        self.assertTrue(page.evaluate("() => document.body.classList.contains('fluvax')"))
        hdr = page.evaluate(JS_CHECK_HEADER_AND_ATF)
        self.assertTrue(hdr["ok"])
        self.assertLessEqual(hdr["height"], 68.0, f"Track 3 header too tall: {hdr}")
        self.assertLessEqual(hdr["navTopDelta"], 4.0)
        self.assertIn("FluVax-Evidence", hdr["brandText"])
        self.assertEqual(len(hdr["currentLinks"]), 1)
        self.assertEqual(hdr["currentLinks"][0]["resolved"], "/fluvax.html")

        # Theme toggle Light -> Dark -> Light
        toggle_theme(page, "dark")
        self.assertEqual(get_theme(page), "dark")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "dark")
        self.assertEqual(find_theme_toggle(page).get_attribute("aria-pressed"), "true")
        toggle_theme(page, "light")
        self.assertEqual(get_theme(page), "light")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "light")

        h1_txt = page.locator("main h1, #app h1").first.inner_text().strip()
        self.assertEqual(h1_txt, "证据工作台")
        self.assertEqual(page.evaluate(JS_CHECK_EYEBROWS), [])

        body_txt = page.locator("#app").inner_text()
        self.assertIn("数据版本 fluevidence-v1.1", body_txt)
        self.assertIn("fbf7ca92a9ee", body_txt)
        self.assertIn("本阶段交付软件原型与离线评测，不以实验有效性或临床效果作为承诺。", body_txt)
        errors.assert_clean(self)

    def test_FV_T1_02_five_view_tabs_aria_pressed_navigation(self) -> None:
        """FV-T1-02: All 5 Track 3 workspace tabs switch #flu-panel cleanly and toggle aria-pressed."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        self.assertEqual(page.locator("[data-view]").count(), 5)
        for view_key in ("timeline", "qa", "compare", "review", "snapshot"):
            tab = page.locator(f'[data-view="{view_key}"]')
            tab.click()
            self.assertEqual(tab.get_attribute("aria-pressed"), "true")
            self.assertEqual(page.locator('[data-view][aria-pressed="true"]').count(), 1)
            h2_text = page.locator("#flu-panel h2").first.inner_text().strip()
            self.assertGreater(len(h2_text), 1, f"Missing <h2> heading on view {view_key}")
        errors.assert_clean(self)

    def test_FV_T1_03_snapshot_release_lineage_notice_and_24_records(self) -> None:
        """FV-T1-03: Snapshot view displays v1->v1.1 release lineage, read-only notice, and all 24 records."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        panel_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("fluevidence-v1", panel_txt)
        self.assertIn("fluevidence-v1.1", panel_txt)
        self.assertIn("只读已审核材料", panel_txt)
        self.assertIn("没有开放上传入口", panel_txt)
        self.assertEqual(page.locator("#flu-panel table tbody tr").count(), 24)
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 24)
        if page.locator("#flu-records-count").count() > 0:
            self.assertIn("24", page.locator("#flu-records-count").inner_text())
        errors.assert_clean(self)

    def test_FV_T1_04_snapshot_tier_source_query_and_combined_filters(self) -> None:
        """FV-T1-04: Snapshot multi-facet filters (tier, source, query, combined) match workbench.json ground truth."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        # Tier filters
        for val, count in (("T1_WET_LAB_ASSAY", 6), ("T2_SURVEILLANCE", 2), ("T3_PEER_REVIEWED_LIT", 16), ("all", 24)):
            page.locator("#flu-tier").select_option(val)
            self.assertEqual(page.locator("#flu-panel [data-record]").count(), count, f"Tier {val} mismatch")

        # Source filters
        for val, count in (("PUBMED_LITERATURE", 15), ("PDB_STRUCTURE", 4), ("IEDB_EPITOPE", 2), ("all", 24)):
            page.locator("#flu-source").select_option(val)
            self.assertEqual(page.locator("#flu-panel [data-record]").count(), count, f"Source {val} mismatch")

        # Query filters
        page.locator("#flu-query").fill("H3N2")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 1)
        self.assertIn("EV-ACC-HK68", page.locator("#flu-panel tbody").inner_text())

        page.locator("#flu-query").fill("3GBN")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 2)
        tbody_txt = page.locator("#flu-panel tbody").inner_text()
        self.assertIn("EV-PDB-3GBN", tbody_txt)
        self.assertIn("EV-IEDB-226309", tbody_txt)

        # Combined filter: T1 + PDB = 4
        page.locator("#flu-query").fill("")
        page.locator("#flu-tier").select_option("T1_WET_LAB_ASSAY")
        page.locator("#flu-source").select_option("PDB_STRUCTURE")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 4)
        errors.assert_clean(self)

    def test_FV_T1_05_zero_raw_english_enum_leakage_across_views(self) -> None:
        """FV-T1-05: Visible UI text across all 5 views and evidence drawer exposes zero raw backend enum strings."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        banned_enums = (
            "PUBMED_LITERATURE",
            "NCBI_NUCCORE",
            "PDB_STRUCTURE",
            "IEDB_EPITOPE",
            "UNIPROT_RECORD",
            "T1_WET_LAB_ASSAY",
            "T2_SURVEILLANCE",
            "T3_PEER_REVIEWED_LIT",
            "T4_COMPUTATIONAL",
            "no_T1_record",
            "no_T2_record",
            "version_mismatch",
            "dossier_review_open",
            "source_review_open",
            "flag_doubt",
        )
        raw_status_re = re.compile(r"\b(accepted|flagged)\b")

        def _assert_clean_text(scope_name: str, text: str) -> None:
            for enum_tok in banned_enums:
                self.assertNotIn(enum_tok, text, f"Raw enum {enum_tok!r} leaked in {scope_name}.")

        # Snapshot table + flagged drawer (EV-CONS-CARTER)
        _assert_clean_text("snapshot", page.locator("body").inner_text())
        status_cells = page.evaluate(
            "() => [...document.querySelectorAll('#flu-panel tbody td')].map(td => td.textContent.trim())"
        )
        self.assertFalse(
            any(raw_status_re.fullmatch(cell) for cell in status_cells),
            f"Raw accepted/flagged status leaked in snapshot table: {status_cells}",
        )
        page.locator('[data-record^="EV-CONS-CARTER|"]').first.click()
        drawer_txt = page.locator("#flu-drawer").inner_text()
        _assert_clean_text("drawer(EV-CONS-CARTER)", drawer_txt)
        self.assertIsNone(raw_status_re.search(drawer_txt), f"Raw status leaked in #flu-drawer: {drawer_txt}")
        page.locator("#flu-close").click()

        # Timeline, Compare
        for v in ("timeline", "compare"):
            page.locator(f'[data-view="{v}"]').click()
            _assert_clean_text(v, page.locator("body").inner_text())

        # Review (after marking 1 statement as flag_doubt)
        page.locator('[data-view="review"]').click()
        page.locator('[data-disposition="flag_doubt"]').first.click()
        _assert_clean_text("review", page.locator("body").inner_text())
        errors.assert_clean(self)

    def test_FV_T1_06_timeline_echarts_line_and_metadata_coverage_matrix(self) -> None:
        """FV-T1-06: Timeline view renders scope disclaimer, painted ECharts line chart, and 5-row coverage matrix."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="timeline"]').click()
        panel_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("不是新的进化模型", panel_txt)
        self.assertIn("13", panel_txt)
        self.assertIn("9", panel_txt)

        page.wait_for_function(
            "() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width >= 250 && c.height >= 180); }",
            timeout=8000,
        )
        c_state = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
        self.assertTrue(c_state["ok"], f"Timeline chart failed to paint: {c_state}")
        self.assertGreaterEqual(c_state["distinctBuckets"], 3)

        rows = page.locator("#flu-panel table tbody tr")
        self.assertEqual(rows.count(), 5)
        table_txt = page.locator("#flu-panel table").inner_text()
        for num in ("15", "4", "2", "1"):
            self.assertIn(num, table_txt)
        errors.assert_clean(self)

    def test_FV_T1_07_qa_seven_benchmark_questions_and_statements(self) -> None:
        """FV-T1-07: Evidence QA switches Q1-Q7 showing telemetry and 5 verbatim statements with clickable citations."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="qa"]').click()
        self.assertEqual(page.locator("[data-question]").count(), 7)
        self.assertEqual(page.locator('[data-question="0"]').get_attribute("aria-pressed"), "true")

        # Q1
        q1_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("PMID:19465683", q1_txt)
        self.assertIn("24.7", q1_txt)
        self.assertEqual(page.locator("ol.flu-statements li").count(), 5)
        self.assertGreaterEqual(page.locator("ol.flu-statements [data-record]").count(), 5)

        # Q3
        page.locator('[data-question="2"]').click()
        self.assertEqual(page.locator('[data-question="2"]').get_attribute("aria-pressed"), "true")
        q3_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("PMID:26912624", q3_txt)
        self.assertIn("PMID:38819164", q3_txt)
        self.assertIn("18.6", q3_txt)
        self.assertEqual(page.locator("ol.flu-statements li").count(), 5)

        # Q7
        page.locator('[data-question="6"]').click()
        q7_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("IEDB:570", q7_txt)
        self.assertIn("IEDB:226309", q7_txt)
        self.assertEqual(page.locator("ol.flu-statements li").count(), 5)
        errors.assert_clean(self)

    def test_FV_T1_08_qa_four_agent_provenance_trace_dynamic_telemetry(self) -> None:
        """FV-T1-08: QA view surfaces 4-Agent Provenance Trace updating retrieval counts dynamically from Q1 to Q3."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="qa"]').click()
        q1_panel = page.locator("#flu-panel").inner_text()
        # Q1 has bm25=15, dense=15, graph=15 and 5 accepted/ENTAIL; must surface all 4 agent stages
        self.assertRegex(q1_panel, r"(MetadataTimelineAgent|时间线)")
        self.assertRegex(q1_panel, r"(EvidenceRetrievalAgent|证据检索|检索)")
        self.assertRegex(q1_panel, r"(DossierComparisonAgent|档案比较|比较)")
        self.assertRegex(q1_panel, r"(UncertaintyAuditAgent|不确定性审计|审计)")
        self.assertRegex(q1_panel, r"15")
        self.assertRegex(q1_panel, r"(BM25|bm25|稠密|dense|图谱|graph|三路|ENTAIL|通过|采纳)")

        # Verify dynamic change when switching to Q3 (dense changes from 15 -> 1!)
        trace_q1 = page.evaluate(
            """() => {
                const el = document.querySelector('[class*="trace"], [class*="agent"], [data-agent-trace]')
                    || document.getElementById('flu-panel');
                return (el?.innerText || '').trim();
            }"""
        )
        page.locator('[data-question="2"]').click()
        trace_q3 = page.evaluate(
            """() => {
                const el = document.querySelector('[class*="trace"], [class*="agent"], [data-agent-trace]')
                    || document.getElementById('flu-panel');
                return (el?.innerText || '').trim();
            }"""
        )
        self.assertNotEqual(trace_q3, trace_q1, "4-Agent trace did not update between Q1 and Q3.")
        # Q3 dense route count is 1 while bm25/graph remain 15
        self.assertRegex(
            trace_q3,
            r"(?:dense|稠密)[^\d\n]{0,8}\b1\b|15\s*/\s*1\s*/\s*15",
            f"Expected Q3 dense retrieval count=1 in trace text:\n{trace_q3}",
        )
        errors.assert_clean(self)

    def test_FV_T1_09_compare_radar_four_dossiers_annotations_and_anchors(self) -> None:
        """FV-T1-09: Compare view renders score_note, 5-axis radar, 4 dossiers, annotations, and clickable anchors."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="compare"]').click()
        panel_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("不是免疫原性能或临床效果", panel_txt)

        page.wait_for_function(
            "() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width >= 200 && c.height >= 180); }",
            timeout=8000,
        )
        c_state = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
        self.assertTrue(c_state["ok"], f"Compare radar chart failed to paint: {c_state}")

        cards = page.locator(".flu-card")
        self.assertEqual(cards.count(), 4)
        for name in ("参考株文献与登录号", "共识序列文献", "头部糖基化文献", "保守茎部文献与结构登录"):
            self.assertIn(name, panel_txt)
        self.assertIn("不保存构建体序列", panel_txt)
        self.assertIn("不保存共识序列", panel_txt)

        anchors = page.locator(".flu-card [data-record]")
        self.assertGreaterEqual(anchors.count(), 4, "Expected clickable [data-record] anchors on dossier cards.")
        anchors.first.click()
        self.assertTrue(page.locator("#flu-drawer").evaluate("el => el.open"))
        page.locator("#flu-close").click()
        errors.assert_clean(self)

    def test_FV_T1_10_compare_conflict_dossier_distinct_no_alarm_fatigue(self) -> None:
        """FV-T1-10: Conflict dossier visually differs from consistent gap-only dossiers (no all-4-amber alarm fatigue)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="compare"]').click()
        cards_info = page.evaluate(
            """() => [...document.querySelectorAll('.flu-card')].map(el => {
                const s = getComputedStyle(el);
                return {
                    title: (el.querySelector('h3, h2, strong')?.textContent || el.textContent || '').trim().slice(0, 24),
                    cls: el.className,
                    bg: s.backgroundColor,
                    blc: s.borderLeftColor,
                    bc: s.borderColor,
                    blw: s.borderLeftWidth,
                };
            })"""
        )
        self.assertEqual(len(cards_info), 4)
        sigs = {f"{c['bg']}|{c['blc']}|{c['bc']}|{c['blw']}|{c['cls']}" for c in cards_info}
        self.assertGreaterEqual(
            len(sigs),
            2,
            f"All 4 dossier cards share identical styling (F22 alarm fatigue regression): {cards_info}",
        )
        conflict_card = next(c for c in cards_info if "共识序列文献" in c["title"])
        ref_card = next(c for c in cards_info if "参考株文献" in c["title"])
        self.assertNotEqual(
            f"{conflict_card['bg']}|{conflict_card['blc']}|{conflict_card['bc']}|{conflict_card['cls']}",
            f"{ref_card['bg']}|{ref_card['blc']}|{ref_card['bc']}|{ref_card['cls']}",
            f"Conflict dossier must be visually distinct from consistent reference dossier: {conflict_card} vs {ref_card}",
        )
        errors.assert_clean(self)

    def test_FV_T1_11_review_dispositions_progress_and_expert_signoff(self) -> None:
        """FV-T1-11: Disposing all 5 statements unlocks #flu-sign, flips watermark to signed, and disables #flu-sign."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="review"]').click()
        self.assertIn("AI 辅助草稿", page.locator(".flu-watermark").inner_text())
        self.assertTrue(page.locator("#flu-sign").is_enabled())

        # Dispose all 5 statements (S1..S5)
        dispositions = ["accept", "flag_doubt", "reject", "accept", "accept"]
        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        self.assertEqual(len(stmt_ids), 5, f"Expected 5 statement IDs in review view, got {stmt_ids}")
        for sid, disp in zip(stmt_ids, dispositions):
            page.locator(f'[data-statement="{sid}"][data-disposition="{disp}"]').click()

        panel_txt = page.locator("#flu-panel").inner_text()
        self.assertRegex(panel_txt, r"5\s*/\s*5")

        page.locator("#flu-sign").click()
        self.assertIn("专家已签批", page.locator(".flu-watermark").inner_text())
        self.assertTrue(page.locator("#flu-sign").is_disabled())
        errors.assert_clean(self)

    def test_FV_T1_12_review_signed_markdown_export_and_draft_reset(self) -> None:
        """FV-T1-12: Signed Markdown export includes only accepted badges, zero em-dashes, and #flu-reset restores draft."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="review"]').click()
        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        self.assertEqual(len(stmt_ids), 5)
        for sid, disp in zip(stmt_ids, ("accept", "flag_doubt", "reject", "accept", "accept")):
            page.locator(f'[data-statement="{sid}"][data-disposition="{disp}"]').click()
        page.locator("#flu-sign").click()

        with page.expect_download() as dl_md:
            page.locator("#flu-export").click()
        md_name, md_bytes = read_download_bytes(dl_md.value)
        self.assertEqual(md_name, "fluvax-review.md")
        md_txt = md_bytes.decode("utf-8")
        self.assertIn("不以实验有效性或临床效果作为承诺", md_txt)
        self.assertIn("数据版本 fluevidence-v1.1", md_txt)
        self.assertIn("专家已签批", md_txt)
        self.assertIn("[EV-REF-GARTEN | PMID:19465683 | fluevidence-v1]", md_txt)
        self.assertNotIn("PMID:29081496", md_txt)
        self.assertNotIn("PMID:26301691", md_txt)
        self.assertNotIn("—", md_txt, "Em-dash leaked in fluvax-review.md (model.js:77 regression).")

        page.locator("#flu-reset").click()
        self.assertIn("AI 辅助草稿", page.locator(".flu-watermark").inner_text())
        self.assertTrue(page.locator("#flu-sign").is_enabled())
        errors.assert_clean(self)

    def test_FV_T1_13_review_offline_kpi_ledger_and_dual_eval_charts(self) -> None:
        """FV-T1-13: Review view surfaces 6-cell offline KPI ledger and switches both Recall@5 and Latency charts."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="review"]').click()
        panel_txt = page.locator("#flu-panel").inner_text()
        for metric in ("59/59", "0/3", "1/1", "4/4", "未测"):
            self.assertIn(metric, panel_txt, f"Missing offline KPI {metric!r} in review ledger.")

        chart_tabs = page.locator("#flu-panel [data-eval-chart], #flu-panel [data-chart]")
        self.assertGreaterEqual(chart_tabs.count(), 2, "Expected dual eval chart tabs (Recall@5 + Latency).")
        tab_labels = [chart_tabs.nth(i).inner_text().strip() for i in range(chart_tabs.count())]
        self.assertTrue(any(re.search(r"Recall", lbl, re.I) for lbl in tab_labels), f"Missing Recall tab: {tab_labels}")
        self.assertTrue(any(re.search(r"延迟|Latency", lbl, re.I) for lbl in tab_labels), f"Missing Latency tab: {tab_labels}")

        page.wait_for_function(
            "() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width >= 200 && c.height >= 160); }",
            timeout=8000,
        )
        c1 = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
        self.assertTrue(c1["ok"], f"Review Recall@5 chart not painted: {c1}")

        latency_idx = next(i for i, lbl in enumerate(tab_labels) if re.search(r"延迟|Latency", lbl, re.I))
        latency_tab = chart_tabs.nth(latency_idx)
        latency_tab.click()
        self.assertEqual(latency_tab.get_attribute("aria-pressed"), "true")
        page.wait_for_timeout(250)
        c2 = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
        self.assertTrue(c2["ok"], f"Review Latency chart not painted: {c2}")
        self.assertNotEqual(c2["hash"], c1["hash"], "Switching to Latency eval chart did not repaint #flu-chart.")
        errors.assert_clean(self)

    def test_FV_T1_14_evidence_drawer_geometry_safe_links_and_dismiss_paths(self) -> None:
        """FV-T1-14: Right-docked #flu-drawer has flush 0px radius, safe external link, and 3 dismiss+focus-restore paths."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        trigger = page.locator('[data-record="EV-REF-GARTEN|fluevidence-v1"]').first
        trigger.focus()
        trigger.click()

        drawer = page.locator("#flu-drawer")
        self.assertTrue(drawer.evaluate("el => el.open"))
        radii = drawer.evaluate(
            """el => {
                const s = getComputedStyle(el);
                return [s.borderTopLeftRadius, s.borderTopRightRadius, s.borderBottomRightRadius, s.borderBottomLeftRadius]
                    .map(v => parseFloat(v) || 0);
            }"""
        )
        self.assertTrue(all(r <= 1.0 for r in radii), f"Flush right-docked drawer should have 0px border-radius: {radii}")

        self.assertIn("EV-REF-GARTEN", page.locator("#flu-drawer-title").inner_text())
        drawer_txt = drawer.inner_text()
        self.assertIn("[EV-REF-GARTEN | PMID:19465683 | fluevidence-v1]", drawer_txt)
        ext = drawer.locator('a[href^="https://"]').first
        self.assertEqual(ext.count(), 1)
        self.assertEqual(ext.get_attribute("target"), "_blank")
        self.assertIn("noopener", ext.get_attribute("rel") or "")

        # Dismiss 1: #flu-close button
        page.locator("#flu-close").click()
        self.assertFalse(drawer.evaluate("el => el.open"))
        self.assertEqual(
            page.evaluate("() => document.activeElement?.getAttribute('data-record')"),
            "EV-REF-GARTEN|fluevidence-v1",
        )

        # Dismiss 2: Escape key
        trigger.focus()
        trigger.click()
        self.assertTrue(drawer.evaluate("el => el.open"))
        page.keyboard.press("Escape")
        self.assertFalse(drawer.evaluate("el => el.open"))
        self.assertEqual(
            page.evaluate("() => document.activeElement?.getAttribute('data-record')"),
            "EV-REF-GARTEN|fluevidence-v1",
        )

        # Dismiss 3: Backdrop click (left of right-docked drawer)
        trigger.focus()
        trigger.click()
        self.assertTrue(drawer.evaluate("el => el.open"))
        dbox = drawer.bounding_box()
        self.assertIsNotNone(dbox)
        click_x = max(12.0, dbox["x"] - 40.0)
        click_y = min(400.0, dbox["y"] + 80.0)
        page.mouse.click(click_x, click_y)
        self.assertFalse(drawer.evaluate("el => el.open"), "Backdrop click did not close #flu-drawer.")
        self.assertEqual(
            page.evaluate("() => document.activeElement?.getAttribute('data-record')"),
            "EV-REF-GARTEN|fluevidence-v1",
        )
        errors.assert_clean(self)

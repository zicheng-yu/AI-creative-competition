"""Tier 3: Cross-Feature Pairwise Combination E2E Tests (19 tests).

Covers:
- Cross-page Theme, Canvas Repaint, Header Nav & Accent Pairwise: XPAGE_T3_01..06 (6 tests)
- Track 1 Multi-Step Pairwise Journeys: ELEC_T3_01..05 (5 tests)
- Track 2 Multi-Step Pairwise Journeys: SC_T3_01..04 (4 tests)
- Track 3 Multi-Step Pairwise Journeys: FV_T3_01..04 (4 tests)
"""

from __future__ import annotations

import io
import json
import re
import zipfile

from e2e.helpers import (
    DESKTOP_VIEWPORT,
    JS_CANVAS_CORNER_LUMINANCE,
    JS_CANVAS_STATE,
    JS_CHECK_CONTRAST,
    JS_CHECK_HEADER_AND_ATF,
    JS_CHECK_OVERFLOW,
    MOBILE_VIEWPORT,
    BaseE2ETest,
    find_theme_toggle,
    get_theme,
    goto_electrical,
    goto_fluvax,
    goto_hub,
    goto_sucompute,
    parse_css_color_to_rgb,
    read_download_bytes,
    relative_luminance,
    toggle_theme,
)


def _wait_electrical_ready(page) -> None:
    page.wait_for_function(
        """() => {
            const img = document.getElementById('plate');
            const rows = document.querySelectorAll('#bom tbody tr').length;
            const c = document.querySelector('#graph canvas');
            return Boolean(img && img.complete && img.naturalWidth > 0 && rows > 0 && c && c.width > 0);
        }""",
        timeout=12_000,
    )


def _wait_sucompute_ready(page) -> None:
    page.wait_for_function(
        """() => {
            const d = document.getElementById('dashboard');
            const c = document.getElementById('network-map');
            const ch = document.querySelector('#chart canvas');
            return Boolean(d && !d.hidden && c && c.width > 0 && ch && ch.width > 0);
        }""",
        timeout=12_000,
    )


def _wait_fluvax_ready(page) -> None:
    page.wait_for_function(
        """() => {
            const t = document.getElementById('app')?.textContent || '';
            return t.includes('fluevidence-v1.1') && (
                t.includes('本地接口未连接') || t.includes('本地接口在线') || t.includes('快照与当前版本不一致')
            );
        }""",
        timeout=12_000,
    )


# ===========================================================================
# Cross-Page Pairwise Combinations (6 Tests: XPAGE_T3_01..06)
# ===========================================================================


class TestTier3CrossPage(BaseE2ETest):
    """Tier 3 cross-page theme, canvas repaint, header navigation & accent token tests."""

    def test_XPAGE_T3_01_forward_dark_theme_persistence_all_four_pages(self) -> None:
        """XPAGE-T3-01: Toggling Dark on Hub persists across index->electrical->sucompute->fluvax with painted canvases."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        toggle_theme(page, "dark")

        def _assert_dark_surface(label: str) -> None:
            self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "dark", f"{label} storage")
            self.assertEqual(get_theme(page), "dark", f"{label} dataset.theme")
            self.assertEqual(find_theme_toggle(page).get_attribute("aria-pressed"), "true", f"{label} aria-pressed")
            contrast = page.evaluate(JS_CHECK_CONTRAST)
            self.assertLessEqual(contrast["bodyLum"], 0.15, f"{label} dark bodyLum too bright: {contrast}")

        _assert_dark_surface("Hub")

        # Navigate -> electrical.html
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="electrical.html"], header a[href*="electrical.html"]').first.click()
        _wait_electrical_ready(page)
        _assert_dark_surface("Track 1")
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#graph canvas")["ok"])

        # Navigate -> sucompute.html
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="sucompute.html"], header a[href*="sucompute.html"]').first.click()
        _wait_sucompute_ready(page)
        _assert_dark_surface("Track 2")
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#network-map")["ok"])
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])

        # Navigate -> fluvax.html & timeline chart
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="fluvax.html"], header a[href*="fluvax.html"]').first.click()
        _wait_fluvax_ready(page)
        _assert_dark_surface("Track 3")
        page.locator('[data-view="timeline"]').click()
        page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 100); }", timeout=8000)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")["ok"])
        errors.assert_clean(self)

    def test_XPAGE_T3_02_reverse_dark_to_light_persistence_and_reload_survival(self) -> None:
        """XPAGE-T3-02: Toggling Dark->Light on Track 3 survives reload and persists back through all 4 pages."""
        page, errors = self.new_page(DESKTOP_VIEWPORT, storage_theme="dark")
        goto_fluvax(page)
        self.assertEqual(get_theme(page), "dark")

        def _assert_light_surface(label: str) -> None:
            self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "light", f"{label} storage")
            self.assertEqual(get_theme(page), "light", f"{label} dataset.theme")
            self.assertEqual(find_theme_toggle(page).get_attribute("aria-pressed"), "false", f"{label} aria-pressed")
            contrast = page.evaluate(JS_CHECK_CONTRAST)
            self.assertGreaterEqual(contrast["bodyLum"], 0.70, f"{label} light bodyLum too dark: {contrast}")

        # Toggle Dark -> Light on Track 3 and verify reload survival
        toggle_theme(page, "light")
        _assert_light_surface("Track 3 post-toggle")

        page.reload(wait_until="domcontentloaded")
        _wait_fluvax_ready(page)
        _assert_light_surface("Track 3 post-reload")

        # Navigate reverse: fluvax -> sucompute -> electrical -> index
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="sucompute.html"], header a[href*="sucompute.html"]').first.click()
        _wait_sucompute_ready(page)
        _assert_light_surface("Track 2")

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="electrical.html"], header a[href*="electrical.html"]').first.click()
        _wait_electrical_ready(page)
        _assert_light_surface("Track 1")

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="index.html"], header a[href*="index.html"]').first.click()
        page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)
        page.wait_for_function(
            """() => ![...document.querySelectorAll('.state-note, [role="status"]')].some(n => (n.textContent || '').includes('正在加载'))""",
            timeout=8000,
        )
        _assert_light_surface("Hub")
        errors.assert_clean(self)

    def test_XPAGE_T3_03_in_page_canvas_and_echarts_theme_repaint(self) -> None:
        """XPAGE-T3-03: In-page theme toggle repaints Track 1 #graph/#chart, Track 2 #network-map/#chart, Track 3 #flu-chart."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)

        # 1. Track 1: #graph canvas + eval #chart canvas
        goto_electrical(page)
        g_light = page.evaluate(JS_CANVAS_STATE, "#graph canvas")
        self.assertTrue(g_light["ok"])
        toggle_theme(page, "dark", settle_ms=320)
        g_dark = page.evaluate(JS_CANVAS_STATE, "#graph canvas")
        self.assertTrue(g_dark["ok"])
        self.assertNotEqual(g_dark["hash"], g_light["hash"], "Track 1 #graph canvas did not repaint on dark switch.")
        page.locator('[data-view="eval"]').click()
        page.wait_for_function("() => { const c = document.querySelector('#chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])
        toggle_theme(page, "light", settle_ms=320)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])

        # 2. Track 2: #network-map + #chart canvas
        goto_sucompute(page)
        m_light = page.evaluate(JS_CANVAS_STATE, "#network-map")
        ch_light = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(m_light["ok"] and ch_light["ok"])
        toggle_theme(page, "dark", settle_ms=320)
        m_dark = page.evaluate(JS_CANVAS_STATE, "#network-map")
        ch_dark = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(m_dark["ok"] and ch_dark["ok"])
        self.assertNotEqual(m_dark["hash"], m_light["hash"], "Track 2 #network-map did not repaint on dark switch.")
        toggle_theme(page, "light", settle_ms=320)

        # 3. Track 3: compare radar #flu-chart canvas
        goto_fluvax(page)
        page.locator('[data-view="compare"]').click()
        page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
        f_light = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
        self.assertTrue(f_light["ok"])
        toggle_theme(page, "dark", settle_ms=320)
        f_dark = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
        self.assertTrue(f_dark["ok"])
        self.assertNotEqual(f_dark["hash"], f_light["hash"], "Track 3 compare radar chart did not repaint on dark switch.")
        errors.assert_clean(self)

    def test_XPAGE_T3_04_cross_track_header_navigation_and_aria_current_matrix(self) -> None:
        """XPAGE-T3-04: All 4 pages show 4 cross-track header links with exactly 1 accurate aria-current='page'."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        expected_pages = [
            ("index", goto_hub, {"/", "/index.html"}),
            ("electrical", goto_electrical, {"/electrical.html"}),
            ("sucompute", goto_sucompute, {"/sucompute.html"}),
            ("fluvax", goto_fluvax, {"/fluvax.html"}),
        ]
        for key, loader, valid_current in expected_pages:
            loader(page)
            hdr = page.evaluate(JS_CHECK_HEADER_AND_ATF)
            self.assertTrue(hdr["ok"], f"Header missing on {key}")
            norm_hrefs = {"/index.html" if p == "/" else p for p in hdr["navHrefs"]}
            for target in ("/index.html", "/electrical.html", "/sucompute.html", "/fluvax.html"):
                self.assertIn(target, norm_hrefs, f"Missing nav link {target} on {key}: {hdr['navHrefs']}")
            self.assertEqual(
                len(hdr["currentLinks"]),
                1,
                f"Expected exactly 1 aria-current='page' link on {key}, got {hdr['currentLinks']}",
            )
            self.assertIn(
                hdr["currentLinks"][0]["resolved"],
                valid_current,
                f"Wrong aria-current='page' on {key}: {hdr['currentLinks']}",
            )
        errors.assert_clean(self)

    def test_XPAGE_T3_05_offline_hub_launch_and_return_loop(self) -> None:
        """XPAGE-T3-05: Offline Hub launches all 3 standalone tracks, verifies live offline fixtures, and returns cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)

        for target, ready_fn in (
            ("electrical.html", _wait_electrical_ready),
            ("sucompute.html", _wait_sucompute_ready),
            ("fluvax.html", _wait_fluvax_ready),
        ):
            with page.expect_navigation(wait_until="domcontentloaded"):
                page.locator(f'a[href*="{target}"]').first.click()
            ready_fn(page)
            with page.expect_navigation(wait_until="domcontentloaded"):
                page.locator('.app-header a[href*="index.html"], header a[href*="index.html"]').first.click()
            page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)
        errors.assert_clean(self)

    def test_XPAGE_T3_06_subject_tailored_track_accent_token_differentiation(self) -> None:
        """XPAGE-T3-06: Track 1/2/3 carry distinct --accent mineral colors in Light & Dark, brighter in Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        tracks = [
            ("electrical", goto_electrical),
            ("sucompute", goto_sucompute),
            ("fluvax", goto_fluvax),
        ]
        light_accents: dict[str, tuple[float, float, float]] = {}
        dark_accents: dict[str, tuple[float, float, float]] = {}

        for cls_name, loader in tracks:
            loader(page)
            if get_theme(page) != "light":
                toggle_theme(page, "light")
            self.assertTrue(
                page.evaluate("(c) => document.body.classList.contains(c)", cls_name),
                f"Missing body.{cls_name} scope class",
            )
            l_val = page.evaluate("() => getComputedStyle(document.body).getPropertyValue('--accent').trim()")
            l_rgb = parse_css_color_to_rgb(l_val)
            self.assertIsNotNone(l_rgb, f"Empty/invalid light --accent on {cls_name}: {l_val!r}")
            light_accents[cls_name] = l_rgb

            toggle_theme(page, "dark")
            d_val = page.evaluate("() => getComputedStyle(document.body).getPropertyValue('--accent').trim()")
            d_rgb = parse_css_color_to_rgb(d_val)
            self.assertIsNotNone(d_rgb, f"Empty/invalid dark --accent on {cls_name}: {d_val!r}")
            dark_accents[cls_name] = d_rgb

            self.assertGreater(
                relative_luminance(d_rgb),
                relative_luminance(l_rgb) + 0.08,
                f"Dark --accent on {cls_name} should be lighter than Light --accent: light={l_val}, dark={d_val}",
            )
            toggle_theme(page, "light")

        self.assertEqual(len(set(light_accents.values())), 3, f"Light track accents not distinct: {light_accents}")
        self.assertEqual(len(set(dark_accents.values())), 3, f"Dark track accents not distinct: {dark_accents}")
        errors.assert_clean(self)


# ===========================================================================
# Track 1 Multi-Step Pairwise Combinations (5 Tests: ELEC_T3_01..05)
# ===========================================================================


class TestTier3Electrical(BaseE2ETest):
    """Tier 3 multi-step pairwise workflows for Track 1 ElectronicBOM (`electrical.html`)."""

    def test_ELEC_T3_01_sel_triage_clause_fix_copilot_filter_undo_eval_roundtrip(self) -> None:
        """ELEC-T3-01: Full EBJS-D-SEL-001 triage -> clause -> fix preview -> Copilot -> filter -> dirty block -> undo -> eval."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-finding="133"]').wait_for(state="visible", timeout=8000)

        # Locate finding 133
        page.locator('[data-finding="133"]').click()
        self.assertTrue(page.locator("#drawing-stage").evaluate("el => el.classList.contains('finding-location')"))

        # Clause drawer -> highlight -> close + focus restore
        clause_btn = page.locator('[data-clause="GB 50054-2011 6.1.2"]').first
        clause_btn.focus()
        clause_btn.click()
        self.assertNotIn("—", page.locator("#evidence-dialog").inner_text())
        page.locator("#evidence-dialog [data-highlight]").click()
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "highlight")
        page.locator("#evidence-dialog [data-close]").click()
        self.assertEqual(page.evaluate("() => document.activeElement?.getAttribute('data-clause')"), "GB 50054-2011 6.1.2")

        # Fix preview -> verify op -> close + focus restore
        fix_btn = page.locator('[data-fix="133"]').first
        fix_btn.focus()
        fix_btn.click()
        self.assertIn("EB-MCCB-315/315", page.locator("#fix-content").inner_text())
        page.locator('[data-close="fix"]').click()
        self.assertEqual(page.evaluate("() => document.activeElement?.getAttribute('data-fix')"), "133")

        # Copilot replace + BOM filter + dirty guard block
        page.locator("#command").fill("把 EB-MCCB-250/100 替换为 EB-MCCB-315/315")
        page.locator('#command-form button[type="submit"]').click()
        page.locator("#bom-filter").fill("EB-MCCB-315/315")
        self.assertEqual(page.locator("#bom tbody tr").count(), 1)
        self.assertFalse(page.locator("#undo").is_disabled())

        page.locator('[data-fix="133"]').click()
        self.assertFalse(page.locator("#fix-dialog").evaluate("el => el.open"))
        self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "error")

        # Clear filter + undo -> clean
        page.locator("#bom-filter").fill("")
        page.locator("#undo").click()
        self.assertEqual(page.locator('[data-bom-id="i003"][data-bom-key="model"]').input_value(), "EB-MCCB-250/100")
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "1 严重 / 9 警告 / 157 通过")
        self.assertTrue(page.locator("#undo").is_disabled())

        # Eval latency tab round-trip
        page.locator('[data-view="eval"]').click()
        lat = page.locator('[data-chart="track01-e2e-latency"]')
        lat.wait_for(state="visible", timeout=8000)
        self.assertNotIn("消融", lat.inner_text())
        lat.click()
        page.wait_for_timeout(200)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])
        page.locator('[data-view="review"]').click()
        self.assertEqual(page.locator("#fixture").input_value(), "EBJS-D-SEL-001")
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#graph canvas")["ok"])
        errors.assert_clean(self)

    def test_ELEC_T3_02_zoom_theme_canvas_repaint_sample_switch_hub_persistence(self) -> None:
        """ELEC-T3-02: Theme toggle preserves 150% zoom & repaints #graph; sample switch resets zoom & keeps dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator('[data-zoom="1"]').click()
        page.locator('[data-zoom="1"]').click()
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "150%")
        light_png = page.evaluate("() => document.querySelector('#graph canvas').toDataURL('image/png')")

        toggle_theme(page, "dark", settle_ms=300)
        dark_png = page.evaluate("() => document.querySelector('#graph canvas').toDataURL('image/png')")
        self.assertNotEqual(dark_png, light_png)
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "150%", "Theme toggle reset zoom unexpectedly.")

        page.locator("#fixture").select_option("EBJS-P-KYN-004")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('10 kV 开关柜 KYN28')",
            timeout=8000,
        )
        self.assertEqual(get_theme(page), "dark")
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "100%")
        kyn_png = page.evaluate("() => document.querySelector('#graph canvas').toDataURL('image/png')")
        self.assertNotEqual(kyn_png, dark_png)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#graph canvas")["ok"])

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="index.html"], header a[href*="index.html"]').first.click()
        page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)
        self.assertEqual(get_theme(page), "dark")
        toggle_theme(page, "light")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "light")
        errors.assert_clean(self)

    def test_ELEC_T3_03_sibling_tag_propagation_and_multi_sample_isolation(self) -> None:
        """ELEC-T3-03: Renaming KM1->KM17 on DOL propagates to all 4 sibling overlays and isolates GGD edits."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-S-DOL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('电机启停控制')",
            timeout=8000,
        )
        km1_before = page.evaluate(
            "() => [...document.querySelectorAll('.symbol-box')].filter(el => el.textContent.trim() === 'KM1').length"
        )
        self.assertEqual(km1_before, 4)

        km1_in = page.locator('[data-bom-id="i002"][data-bom-key="tag"]')
        km1_in.fill("KM17")
        km1_in.blur()

        km17_after = page.evaluate(
            "() => [...document.querySelectorAll('.symbol-box')].filter(el => el.textContent.trim() === 'KM17').length"
        )
        km1_rem = page.evaluate(
            "() => [...document.querySelectorAll('.symbol-box')].filter(el => el.textContent.trim() === 'KM1').length"
        )
        self.assertEqual(km17_after, 4)
        self.assertEqual(km1_rem, 0)

        # Independent edit on GGD
        page.locator("#fixture").select_option("EBJS-P-GGD-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('低压配电柜 GGD')",
            timeout=8000,
        )
        qf2_spec = page.locator('[data-bom-id="i011"][data-bom-key="spec"]')
        qf2_spec.fill("In=200A 3P Icu=50kA")
        qf2_spec.blur()
        self.assertEqual(page.locator("#log .log-line").count(), 1)

        # Return to DOL -> undo -> verify KM1 restored
        page.locator("#fixture").select_option("EBJS-S-DOL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('电机启停控制')",
            timeout=8000,
        )
        self.assertEqual(page.locator('[data-bom-id="i002"][data-bom-key="tag"]').input_value(), "KM17")
        page.locator("#undo").click()
        km1_restored = page.evaluate(
            "() => [...document.querySelectorAll('.symbol-box')].filter(el => el.textContent.trim() === 'KM1').length"
        )
        self.assertEqual(km1_restored, 4)

        # Return to GGD -> verify GGD edit untouched by DOL undo
        page.locator("#fixture").select_option("EBJS-P-GGD-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('低压配电柜 GGD')",
            timeout=8000,
        )
        self.assertEqual(page.locator('[data-bom-id="i011"][data-bom-key="spec"]').input_value(), "In=200A 3P Icu=50kA")
        self.assertFalse(page.locator("#undo").is_disabled())
        errors.assert_clean(self)

    def test_ELEC_T3_04_formula_injection_bom_edit_safe_exports_dirty_and_undo(self) -> None:
        """ELEC-T3-04: Formula string '=2+2' in BOM is escaped in CSV/XLSX downloads, blocks fix while dirty, and recovers via undo."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-fix="133"]').wait_for(state="visible", timeout=8000)

        qf1_m = page.locator('[data-bom-id="i003"][data-bom-key="model"]')
        qf1_m.fill("=2+2")
        qf1_m.blur()

        # CSV formula escaping ('=2+2)
        with page.expect_download() as dl_csv:
            page.locator('[data-export="csv"]').click()
        _, csv_bytes = read_download_bytes(dl_csv.value)
        csv_txt = csv_bytes.decode("utf-8")
        self.assertIn('"\'=2+2"', csv_txt)
        self.assertNotIn('"=2+2"', csv_txt)

        # XLSX inlineStr (no <f> formula tag)
        with page.expect_download() as dl_xlsx:
            page.locator('[data-export="xlsx"]').click()
        _, xlsx_bytes = read_download_bytes(dl_xlsx.value)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
            xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn('t="inlineStr"', xml)
            self.assertIn("=2+2", xml)
            self.assertNotIn("<f>", xml)

        # JSON raw value
        with page.expect_download() as dl_json:
            page.locator('[data-export="json"]').click()
        _, json_bytes = read_download_bytes(dl_json.value)
        data = json.loads(json_bytes.decode("utf-8"))
        qf1_row = next(r for r in data["rows"] if r["tag"] == "QF1")
        self.assertEqual(qf1_row["model"], "=2+2")

        # Blocked fix while dirty -> undo -> fix dialog opens cleanly
        page.locator('[data-fix="133"]').click()
        self.assertFalse(page.locator("#fix-dialog").evaluate("el => el.open"))
        page.locator("#undo").click()
        self.assertEqual(page.locator('[data-bom-id="i003"][data-bom-key="model"]').input_value(), "EB-MCCB-250/100")
        page.locator('[data-fix="133"]').click()
        self.assertTrue(page.locator("#fix-dialog").evaluate("el => el.open"))
        page.locator('[data-close="fix"]').click()
        errors.assert_clean(self)

    def test_ELEC_T3_05_mobile_390_hub_to_electrical_drawer_copilot_eval_dark(self) -> None:
        """ELEC-T3-05: Mobile 390x844 Hub->Track 1->SEL->clause drawer->Copilot->eval->dark has zero overflow throughout."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_hub(page)
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])

        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('a[href*="electrical.html"]').first.click()
        _wait_electrical_ready(page)
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-finding="133"]').wait_for(state="visible", timeout=8000)
        page.locator('[data-finding="133"]').click()
        page.locator('[data-clause="GB 50054-2011 6.1.2"]').first.click()
        self.assertTrue(page.locator("#evidence-dialog").evaluate("el => el.open"))
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])
        page.locator("#evidence-dialog [data-close]").click()

        page.locator("#command").fill("查 QF1 的回路")
        page.locator('#command-form button[type="submit"]').click()
        self.assertIn("QF1", page.locator("#command-result").inner_text())

        page.locator('[data-view="eval"]').click()
        lat = page.locator('[data-chart="track01-e2e-latency"]')
        lat.wait_for(state="visible", timeout=8000)
        lat.click()
        toggle_theme(page, "dark", settle_ms=280)
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])
        chart = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        self.assertTrue(chart["ok"], f"Mobile eval chart failed to paint: {chart}")
        self.assertLessEqual(chart["w"], 392)
        errors.assert_clean(self)


# ===========================================================================
# Track 2 Multi-Step Pairwise Combinations (4 Tests: SC_T3_01..04)
# ===========================================================================


class TestTier3SuCompute(BaseE2ETest):
    """Tier 3 multi-step pairwise workflows for Track 2 SuCompute (`sucompute.html`)."""

    def test_SC_T3_01_fault_stress_nantong_pue_jump_audit_cost_first_exports(self) -> None:
        """SC-T3-01: fault_stress -> Nantong -> #jump-fault (hr 74 PUE) -> audit matrix -> Cost-First PUE chart -> exports."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator('[data-scene="fault_stress"]').click()
        page.wait_for_function(
            "() => (document.getElementById('compare-scope')?.textContent || '').includes('节点故障压测')",
            timeout=8000,
        )
        page.locator('.node-hit[aria-label="查看南通节点"]').click()
        page.locator("#jump-fault").click()
        page.locator("#node-fault .fault-event").wait_for(state="visible", timeout=8000)

        self.assertEqual(page.locator("#hour").input_value(), "74")
        self.assertEqual(page.locator("#map-clock").inner_text().strip(), "周四 02:00")
        ftxt = page.locator("#node-fault .fault-event").inner_text()
        for tok in ("南通", "PUE 上升", "240 分钟"):
            self.assertIn(tok, ftxt)

        # Audit drawer -> 2nd task -> 16x6 matrix -> close + focus restore
        page.locator("#open-audit").focus()
        page.locator("#open-audit").click()
        val2 = page.locator("#audit-task option").nth(1).get_attribute("value")
        page.locator("#audit-task").select_option(val2)
        self.assertRegex(page.locator("code.receipt-hash").inner_text().strip(), r"^[0-9a-f]{64}$")
        details = page.locator("#audit-body details.receipt-section").first
        details.locator("summary").click()
        self.assertEqual(details.locator("tbody tr").count(), 16)
        page.locator('[data-close="audit"]').click()
        self.assertEqual(page.evaluate("() => document.activeElement?.id"), "open-audit")

        # Cost-First + PUE chart + CSV/MD exports
        page.locator("#strategy").select_option("Cost-First")
        self.assertTrue(page.locator("#comparison tbody tr").nth(2).evaluate("el => el.classList.contains('selected-run')"))
        page.locator('[data-chart="pue"]').click()
        page.wait_for_timeout(200)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#chart canvas")["ok"])

        with page.expect_download() as dl_csv:
            page.locator("#export-csv").click()
        c_name, c_bytes = read_download_bytes(dl_csv.value)
        self.assertEqual(c_name, "sucompute-fault_stress.csv")
        c_txt = c_bytes.decode("utf-8").lstrip("\ufeff")
        self.assertEqual(len([ln for ln in c_txt.splitlines() if ln.strip()]), 101)
        self.assertIn('"fault_stress"', c_txt)

        with page.expect_download() as dl_md:
            page.locator("#export-md").click()
        m_name, m_bytes = read_download_bytes(dl_md.value)
        self.assertEqual(m_name, "sucompute-fault_stress.md")
        self.assertIn("节点故障压测", m_bytes.decode("utf-8"))
        errors.assert_clean(self)

    def test_SC_T3_02_light_dark_map_luminance_chart_and_strategy_dots_sync(self) -> None:
        """SC-T3-02: Light<->Dark flips #network-map corner luminance (>=40), repaints #chart, and syncs .strategy-dot with --series-1..4."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        def _capture_series_sync() -> tuple[list[str], list[str]]:
            return page.evaluate(
                """() => {
                    const cs = getComputedStyle(document.body);
                    const tokens = ['--series-1', '--series-2', '--series-3', '--series-4'].map(k => cs.getPropertyValue(k).trim());
                    const dots = [...document.querySelectorAll('#comparison .strategy-dot')].map(el => getComputedStyle(el).backgroundColor);
                    return [tokens, dots];
                }"""
            )

        l_map = page.evaluate(JS_CANVAS_STATE, "#network-map")
        l_lum = page.evaluate(JS_CANVAS_CORNER_LUMINANCE, "#network-map")
        l_ch = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        l_tokens, l_dots = _capture_series_sync()
        self.assertIsNotNone(l_lum)
        for tok, dot in zip(l_tokens, l_dots):
            self.assertEqual(parse_css_color_to_rgb(dot), parse_css_color_to_rgb(tok), f"Light dot/token mismatch: {dot} vs {tok}")

        toggle_theme(page, "dark", settle_ms=320)
        d_map = page.evaluate(JS_CANVAS_STATE, "#network-map")
        d_lum = page.evaluate(JS_CANVAS_CORNER_LUMINANCE, "#network-map")
        d_ch = page.evaluate(JS_CANVAS_STATE, "#chart canvas")
        d_tokens, d_dots = _capture_series_sync()

        self.assertNotEqual(d_map["hash"], l_map["hash"])
        self.assertNotEqual(d_ch["hash"], l_ch["hash"])
        self.assertIsNotNone(d_lum)
        self.assertGreaterEqual(
            l_lum - d_lum,
            40.0,
            f"Map background luminance did not invert Light->Dark (light={l_lum}, dark={d_lum})",
        )
        for tok, dot in zip(d_tokens, d_dots):
            self.assertEqual(parse_css_color_to_rgb(dot), parse_css_color_to_rgb(tok), f"Dark dot/token mismatch: {dot} vs {tok}")

        toggle_theme(page, "light", settle_ms=320)
        r_lum = page.evaluate(JS_CANVAS_CORNER_LUMINANCE, "#network-map")
        self.assertGreaterEqual(r_lum - d_lum, 40.0)
        errors.assert_clean(self)

    def test_SC_T3_03_playback_day_autopause_scene_reset_strategy_chart_table(self) -> None:
        """SC-T3-03: Play -> day switch auto-pauses -> scene switch resets hour=14 -> strategy & chart table update."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#play").click()
        page.wait_for_function("() => Number(document.getElementById('hour').value) >= 15", timeout=3500)

        page.locator("#day").select_option("2")
        self.assertEqual(page.locator("#play").get_attribute("aria-pressed"), "false")
        self.assertIn("周三", page.locator("#map-clock").inner_text())

        page.locator('[data-scene="high_renewable"]').click()
        page.wait_for_function(
            "() => (document.getElementById('compare-scope')?.textContent || '').includes('绿电大发日')",
            timeout=8000,
        )
        self.assertEqual(page.locator("#hour").input_value(), "14")
        self.assertEqual(page.locator("#map-clock").inner_text().strip(), "周一 14:00")
        self.assertIn("49.38", page.locator("#kpis").inner_text())

        page.locator("#strategy").select_option("RR-Local")
        self.assertTrue(page.locator("#comparison tbody tr").nth(0).evaluate("el => el.classList.contains('selected-run')"))

        details = page.locator("#delta-chart details.chart-table").first
        details.locator("summary").click()
        self.assertEqual(details.locator("tbody tr").count(), 4)
        self.assertIn("周一", page.locator("#delta-chart").inner_text())
        errors.assert_clean(self)

    def test_SC_T3_04_sucompute_to_fluvax_cross_track_theme_roundtrip(self) -> None:
        """SC-T3-04: Dark theme toggled on Track 2 persists to Track 3 via header nav, then Light persists back."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        toggle_theme(page, "dark", settle_ms=280)
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="fluvax.html"], header a[href*="fluvax.html"]').first.click()
        _wait_fluvax_ready(page)
        self.assertEqual(get_theme(page), "dark")
        self.assertEqual(find_theme_toggle(page).get_attribute("aria-pressed"), "true")

        page.locator('[data-view="timeline"]').click()
        page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")["ok"])

        toggle_theme(page, "light", settle_ms=280)
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('.app-header a[href*="sucompute.html"], header a[href*="sucompute.html"]').first.click()
        _wait_sucompute_ready(page)
        self.assertEqual(get_theme(page), "light")
        self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#network-map")["ok"])
        errors.assert_clean(self)


# ===========================================================================
# Track 3 Multi-Step Pairwise Combinations (4 Tests: FV_T3_01..04)
# ===========================================================================


class TestTier3FluVax(BaseE2ETest):
    """Tier 3 multi-step pairwise workflows for Track 3 FluVax-Evidence (`fluvax.html`)."""

    def test_FV_T3_01_filter_ime_drawer_q3_trace_signoff_export_reset_journey(self) -> None:
        """FV-T3-01: Filter T1 + char-by-char '3GBN' -> drawer Escape -> Q3 trace -> signoff -> export -> reset."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator("#flu-tier").select_option("T1_WET_LAB_ASSAY")
        page.locator("#flu-query").focus()
        page.evaluate("() => { window.__qEl = document.getElementById('flu-query'); }")
        for idx, ch in enumerate("3GBN", start=1):
            page.keyboard.type(ch)
            page.wait_for_timeout(35)
            self.assertTrue(page.evaluate("() => document.activeElement === window.__qEl"))
            self.assertEqual(page.evaluate("() => document.activeElement?.selectionStart"), idx)
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 2)

        rec = page.locator('[data-record="EV-PDB-3GBN|fluevidence-v1"]').first
        rec.focus()
        rec.click()
        self.assertTrue(page.locator("#flu-drawer").evaluate("el => el.open"))
        page.keyboard.press("Escape")
        self.assertFalse(page.locator("#flu-drawer").evaluate("el => el.open"))
        self.assertEqual(page.evaluate("() => document.activeElement?.getAttribute('data-record')"), "EV-PDB-3GBN|fluevidence-v1")

        # Q3 trace check -> review signoff for Q3
        page.locator('[data-view="qa"]').click()
        page.locator('[data-question="2"]').click()
        self.assertRegex(page.locator("#flu-panel").inner_text(), r"(?:dense|稠密)[^\d\n]{0,8}\b1\b|15\s*/\s*1\s*/\s*15")

        page.locator('[data-view="review"]').click()
        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        for sid, disp in zip(stmt_ids, ("accept", "accept", "flag_doubt", "reject", "flag_doubt")):
            page.locator(f'[data-statement="{sid}"][data-disposition="{disp}"]').click()
        page.locator("#flu-sign").click()

        with page.expect_download() as dl_md:
            page.locator("#flu-export").click()
        _, raw = read_download_bytes(dl_md.value)
        md = raw.decode("utf-8")
        self.assertIn("专家已签批", md)
        self.assertIn("不以实验有效性或临床效果作为承诺", md)
        self.assertIn("[EV-CONS-CARTER | PMID:26912624 | fluevidence-v1]", md)
        self.assertIn("[EV-CONS-CARTER-CORR | PMID:38819164 | fluevidence-v1.1]", md)
        self.assertNotIn("PMID:19465683", md)
        self.assertNotIn("—", md)

        page.locator("#flu-reset").click()
        self.assertIn("AI 辅助草稿", page.locator(".flu-watermark").inner_text())
        errors.assert_clean(self)

    def test_FV_T3_02_four_echarts_views_remount_across_light_dark_switches(self) -> None:
        """FV-T3-02: Timeline line, Compare radar, Review Recall@5 bar, and Review Latency bar all repaint cleanly on Light<->Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        def _check_chart_theme_repaint(label: str) -> None:
            page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150 && c.height > 120); }", timeout=8000)
            c_light = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
            self.assertTrue(c_light["ok"], f"{label} Light chart not painted: {c_light}")
            toggle_theme(page, "dark", settle_ms=300)
            c_dark = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
            self.assertTrue(c_dark["ok"], f"{label} Dark chart not painted: {c_dark}")
            self.assertNotEqual(c_dark["hash"], c_light["hash"], f"{label} did not repaint on dark switch.")
            toggle_theme(page, "light", settle_ms=300)
            c_back = page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")
            self.assertTrue(c_back["ok"], f"{label} reverted Light chart not painted: {c_back}")

        page.locator('[data-view="timeline"]').click()
        _check_chart_theme_repaint("timeline")

        page.locator('[data-view="compare"]').click()
        _check_chart_theme_repaint("compare")

        page.locator('[data-view="review"]').click()
        _check_chart_theme_repaint("review-recall")

        chart_tabs = page.locator("#flu-panel [data-eval-chart], #flu-panel [data-chart]")
        lat_idx = next(
            i for i in range(chart_tabs.count()) if re.search(r"延迟|Latency", chart_tabs.nth(i).inner_text(), re.I)
        )
        chart_tabs.nth(lat_idx).click()
        page.wait_for_timeout(200)
        _check_chart_theme_repaint("review-latency")
        errors.assert_clean(self)

    def test_FV_T3_03_compare_anchor_drawer_and_qa_switch_clears_review_draft(self) -> None:
        """FV-T3-03: Compare anchor opens drawer (backdrop closes); switching QA Q1->Q4 resets review draft cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="compare"]').click()
        conflict_anchor = page.locator('.flu-card [data-record^="EV-CONS-CARTER"]').first
        conflict_anchor.click()
        drawer = page.locator("#flu-drawer")
        self.assertTrue(drawer.evaluate("el => el.open"))
        dbox = drawer.bounding_box()
        self.assertIsNotNone(dbox)
        page.mouse.click(max(12.0, dbox["x"] - 40.0), min(400.0, dbox["y"] + 80.0))
        self.assertFalse(drawer.evaluate("el => el.open"))

        # Partially dispose Q1 in review
        page.locator('[data-view="review"]').click()
        s_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        page.locator(f'[data-statement="{s_ids[0]}"][data-disposition="accept"]').click()
        page.locator(f'[data-statement="{s_ids[1]}"][data-disposition="reject"]').click()
        self.assertRegex(page.locator("#flu-panel").inner_text(), r"2\s*/\s*5")

        # Switch to Q4 in QA -> return to review -> verify reset to 0/5 for Q4
        page.locator('[data-view="qa"]').click()
        page.locator('[data-question="3"]').click()
        page.locator('[data-view="review"]').click()
        rev_txt = page.locator("#flu-panel").inner_text()
        self.assertIn("AI 辅助草稿", rev_txt)
        self.assertRegex(rev_txt, r"0\s*/\s*5")
        self.assertRegex(rev_txt, r"PDB:3GBN|PDB:5C0S")
        errors.assert_clean(self)

    def test_FV_T3_04_dark_theme_reload_persistence_and_direct_dark_charts(self) -> None:
        """FV-T3-04: Dark theme on Track 3 survives full page.reload() and boots timeline/compare directly in Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        toggle_theme(page, "dark", settle_ms=260)
        page.locator("#flu-source").select_option("PDB_STRUCTURE")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 4)
        page.locator("#flu-panel [data-record]").first.click()
        page.locator("#flu-close").click()

        page.reload(wait_until="domcontentloaded")
        _wait_fluvax_ready(page)
        self.assertEqual(get_theme(page), "dark")
        self.assertEqual(page.evaluate("() => localStorage.getItem('workbench-theme')"), "dark")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 24)

        for v in ("timeline", "compare"):
            page.locator(f'[data-view="{v}"]').click()
            page.wait_for_function("() => { const c = document.querySelector('#flu-chart canvas'); return Boolean(c && c.width > 150); }", timeout=8000)
            self.assertTrue(page.evaluate(JS_CANVAS_STATE, "#flu-chart canvas")["ok"])
        errors.assert_clean(self)

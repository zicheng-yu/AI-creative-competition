"""Tier 2: Boundary, Corner & `SKILL.md` Quality Invariant E2E Tests (67 tests).

Covers:
- Hub functional edge/negative guards: HUB_T2_01..02 (2 tests)
- Track 1 functional edge/negative guards: ELEC_T2_01..11 (11 tests)
- Track 2 functional edge/negative guards: SC_T2_01..03, 05..08 (7 tests; SC_T2_04 merged into SKILL_T2_06)
- Track 3 functional edge/negative guards: FV_T2_01..06, 08 (7 tests; FV_T2_07 merged into SKILL_T2_30)
- Cross-page `gemini-frontend-design/SKILL.md` invariants: SKILL_T2_01..40 (40 tests)
"""

from __future__ import annotations

import re

from e2e.helpers import (
    DESKTOP_VIEWPORT,
    EM_DASH_RE,
    JS_CHECK_CONTRAST,
    JS_CHECK_DASHES,
    JS_CHECK_EYEBROWS,
    JS_CHECK_FAKE_DOTS_AND_PREFIXES,
    JS_CHECK_FLUVAX_NO_PILL_WALL,
    JS_CHECK_HEADER_AND_ATF,
    JS_CHECK_MIN_FONT_ATF,
    JS_CHECK_MONOSPACE,
    JS_CHECK_OVERFLOW,
    JS_CHECK_REDUCED_MOTION,
    JS_CHECK_TRANSITIONS,
    MINIMAL_PNG_BYTES,
    MOBILE_VIEWPORT,
    BaseE2ETest,
    find_theme_toggle,
    get_config,
    goto_electrical,
    goto_fluvax,
    goto_hub,
    goto_sucompute,
    install_hub_workspace_routes,
    read_download_bytes,
    toggle_theme,
)


# ===========================================================================
# Hub Functional Edge & Negative Boundaries (2 Tests: HUB_T2_01..02)
# ===========================================================================


class TestTier2HubBoundaries(BaseE2ETest):
    """Tier 2 negative & edge guards for Shared Hub (`index.html`)."""

    def test_HUB_T2_01_offline_mode_switch_and_retry_resilience(self) -> None:
        """HUB-T2-01: Switching mode or clicking retry on offline Hub never blanks #app or hides track links."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)

        real_btn = page.locator('[data-mode="real"]')
        if real_btn.count() > 0 and real_btn.first.is_visible():
            real_btn.first.click()
            page.wait_for_timeout(300)

        retry_btn = page.locator("[data-retry]")
        if retry_btn.count() > 0 and retry_btn.first.is_visible():
            retry_btn.first.click()
            page.wait_for_timeout(300)

        # #app remains populated with graceful status/offline messaging and all 3 track links intact
        self.assertGreater(len(page.locator("#app").inner_text().strip()), 20)
        for target in ("electrical.html", "sucompute.html", "fluvax.html"):
            links = page.locator(f'a[href*="{target}"]')
            self.assertTrue(
                any(links.nth(i).is_visible() for i in range(links.count())),
                f"Direct link to {target} disappeared after offline mode switch / retry.",
            )
        errors.assert_clean(self)

    def test_HUB_T2_02_invalid_and_oversize_import_rejected(self) -> None:
        """HUB-T2-02: Route-mocked Hub rejects malformed JSON and >2MB CSV uploads with clear Chinese errors."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        install_hub_workspace_routes(page)
        goto_hub(page)
        page.locator("#import-file").wait_for(state="attached", timeout=8000)

        # (a) Malformed JSON
        page.locator("#import-file").set_input_files(
            {"name": "broken.json", "mimeType": "application/json", "buffer": b"{bad"}
        )
        note = page.locator(".import-note")
        note.wait_for(state="visible", timeout=5000)
        self.assertIn("JSON 语法有误", note.inner_text())
        self.assertGreaterEqual(page.locator("#chart canvas").count(), 1)

        # (b) Oversize (> 2 MB) CSV
        big_buf = b"id,title,kind,unit,axis,series,value\n" + (b"x,t,bar,%,a,s,1\n" * 140_000)
        self.assertGreater(len(big_buf), 2 * 1024 * 1024)
        page.locator("#import-file").set_input_files(
            {"name": "oversize.csv", "mimeType": "text/csv", "buffer": big_buf}
        )
        page.wait_for_function(
            "() => (document.querySelector('.import-note')?.textContent || '').includes('2 MB')",
            timeout=6000,
        )
        self.assertIn("2 MB", note.inner_text())
        errors.assert_clean(self)


# ===========================================================================
# Track 1 Functional Edge & Negative Boundaries (11 Tests: ELEC_T2_01..11)
# ===========================================================================


class TestTier2ElectricalBoundaries(BaseE2ETest):
    """Tier 2 negative & boundary guards for Track 1 ElectronicBOM (`electrical.html`)."""

    def test_ELEC_T2_01_duplicate_and_empty_bom_tag_rejected(self) -> None:
        """ELEC-T2-01: Exact duplicate, case-insensitive duplicate, and empty BOM tags are rejected cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        tag_in = page.locator('[data-bom-id="i003"][data-bom-key="tag"]')
        for dup in ("QF2", "qf2"):
            tag_in.fill(dup)
            tag_in.blur()
            self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "error")
            self.assertIn("此位号已用于其他器件", page.locator("#notice").inner_text())
            self.assertEqual(tag_in.input_value(), "QF1")
            self.assertTrue(page.locator("#undo").is_disabled())
            self.assertEqual(page.locator("#log .log-line").count(), 0)

        tag_in.fill("   ")
        tag_in.blur()
        self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "error")
        self.assertIn("请填写有效的位号或规格", page.locator("#notice").inner_text())
        self.assertEqual(tag_in.input_value(), "QF1")
        self.assertTrue(page.locator("#undo").is_disabled())
        errors.assert_clean(self)

    def test_ELEC_T2_02_invalid_upload_extension_rejected_client_side(self) -> None:
        """ELEC-T2-02: Uploading a .txt file is rejected client-side without sending any backend parse request."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        parse_requests: list[str] = []
        page.on(
            "request",
            lambda req: parse_requests.append(req.url) if "/electrical-api/" in req.url else None,
        )

        page.locator("#file").set_input_files(
            {"name": "spec.txt", "mimeType": "text/plain", "buffer": b"hello"}
        )
        self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "error")
        self.assertIn("支持 10 MB 以内的 DXF、单页 PDF 和 PNG", page.locator("#notice").inner_text())
        self.assertEqual(parse_requests, [], f"Unexpected network request for .txt upload: {parse_requests}")
        self.assertEqual(page.locator("#fixture").input_value(), "EBJS-P-GGD-001")
        errors.assert_clean(self)

    def test_ELEC_T2_03_oversize_upload_gt_10mb_rejected_client_side(self) -> None:
        """ELEC-T2-03: Uploading a >10 MB .png file is rejected client-side with zero backend requests."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        parse_requests: list[str] = []
        page.on(
            "request",
            lambda req: parse_requests.append(req.url) if "/electrical-api/" in req.url else None,
        )

        oversize = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (10 * 1024 * 1024 + 1024))
        page.locator("#file").set_input_files(
            {"name": "huge.png", "mimeType": "image/png", "buffer": oversize}
        )
        self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "error")
        self.assertIn("支持 10 MB 以内的 DXF、单页 PDF 和 PNG", page.locator("#notice").inner_text())
        self.assertEqual(parse_requests, [], f"Unexpected network request for >10MB upload: {parse_requests}")
        errors.assert_clean(self)

    def test_ELEC_T2_04_offline_valid_png_upload_graceful_error(self) -> None:
        """ELEC-T2-04: Valid .png upload with :8066 offline shows clear Chinese error and keeps active CAD drawing."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#file").set_input_files(
            {"name": "panel.png", "mimeType": "image/png", "buffer": MINIMAL_PNG_BYTES}
        )
        page.wait_for_function(
            """() => {
                const n = document.getElementById('notice');
                return Boolean(n && n.dataset.kind === 'error' && n.textContent.trim().length > 0);
            }""",
            timeout=8000,
        )
        msg = page.locator("#notice").inner_text().strip()
        self.assertRegex(msg, r"未连接本地审图服务|本地审图服务未返回有效数据|服务|接口")
        self.assertEqual(page.locator("#sheet-heading").inner_text().strip(), "低压配电柜 GGD")
        self.assertEqual(page.evaluate("() => document.getElementById('plate').naturalWidth"), 1680)
        errors.assert_clean(self)

    def test_ELEC_T2_05_dirty_state_blocks_fix_preview_dialog(self) -> None:
        """ELEC-T2-05: Mutating BOM on EBJS-D-SEL-001 marks working copy dirty and blocks #fix-dialog preview."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-fix="133"]').wait_for(state="visible", timeout=8000)

        qf2_model = page.locator('[data-bom-id="i011"][data-bom-key="model"]')
        qf2_model.fill("EB-MCCB-250/200")
        qf2_model.blur()

        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "工作副本已更改，待重新体检。")
        page.locator('[data-fix="133"]').click()
        self.assertFalse(page.locator("#fix-dialog").evaluate("el => el.open"))
        self.assertEqual(page.locator("#notice").get_attribute("data-kind"), "error")
        self.assertIn("工作副本已修改，请先重新体检，再应用规则修订", page.locator("#notice").inner_text())
        errors.assert_clean(self)

    def test_ELEC_T2_06_zoom_clamped_between_100_and_250_percent(self) -> None:
        """ELEC-T2-06: CAD zoom clamps strictly to [100%, 250%] (--zoom 1..2.5)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        for _ in range(3):
            page.locator('[data-zoom="-1"]').click()
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "100%")
        self.assertEqual(
            page.evaluate("() => document.getElementById('drawing-stage').style.getPropertyValue('--zoom').trim()"),
            "1",
        )

        for _ in range(8):
            page.locator('[data-zoom="1"]').click()
        self.assertEqual(page.locator("#zoom-value").inner_text().strip(), "250%")
        self.assertEqual(
            page.evaluate("() => document.getElementById('drawing-stage').style.getPropertyValue('--zoom').trim()"),
            "2.5",
        )
        errors.assert_clean(self)

    def test_ELEC_T2_07_bom_fluid_input_widths_and_zero_match_recovery(self) -> None:
        """ELEC-T2-07: Desktop BOM inline inputs have fluid non-crushed width (>=120px/130px) & zero-match recovers cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        widths = page.evaluate(
            """() => {
                const m = document.querySelector('[data-bom-id="i003"][data-bom-key="model"]');
                const s = document.querySelector('[data-bom-id="i003"][data-bom-key="spec"]');
                const mTd = m.closest('td');
                const sTd = s.closest('td');
                const mPad = parseFloat(getComputedStyle(mTd).paddingLeft) + parseFloat(getComputedStyle(mTd).paddingRight);
                const sPad = parseFloat(getComputedStyle(sTd).paddingLeft) + parseFloat(getComputedStyle(sTd).paddingRight);
                return {
                    mw: m.getBoundingClientRect().width,
                    mInner: mTd.getBoundingClientRect().width - mPad,
                    sw: s.getBoundingClientRect().width,
                    sInner: sTd.getBoundingClientRect().width - sPad,
                };
            }"""
        )
        self.assertGreaterEqual(widths["mw"], 120.0, f"BOM model input cramped: {widths}")
        self.assertGreaterEqual(widths["sw"], 130.0, f"BOM spec input cramped: {widths}")
        self.assertGreaterEqual(widths["mw"] / max(1.0, widths["mInner"]), 0.75, f"Model input not fluid: {widths}")
        self.assertGreaterEqual(widths["sw"] / max(1.0, widths["sInner"]), 0.75, f"Spec input not fluid: {widths}")

        page.locator("#bom-filter").fill("NON_EXISTENT_XYZ_999")
        self.assertEqual(page.locator("#bom tbody tr").count(), 0)
        self.assertIn("当前筛选没有物料", page.locator("#bom .small-empty").inner_text())

        page.locator("#bom-filter").fill("")
        self.assertEqual(page.locator("#bom .small-empty").count(), 0)
        self.assertEqual(page.locator("#bom tbody tr").count(), 23)
        errors.assert_clean(self)

    def test_ELEC_T2_08_offline_recheck_graceful_error_and_unlock(self) -> None:
        """ELEC-T2-08: Offline #recheck displays Chinese error notice and re-enables button cleanly."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#recheck").click()
        page.wait_for_function(
            """() => {
                const n = document.getElementById('notice');
                const btn = document.getElementById('recheck');
                return Boolean(n && n.dataset.kind === 'error' && n.textContent.trim().length > 0 && btn && !btn.disabled);
            }""",
            timeout=8000,
        )
        self.assertRegex(
            page.locator("#notice").inner_text().strip(),
            r"未连接本地审图服务|本地审图服务未返回有效数据|服务|接口",
        )
        self.assertTrue(page.locator("#recheck").is_enabled())
        errors.assert_clean(self)

    def test_ELEC_T2_09_per_sample_working_copies_strictly_isolated(self) -> None:
        """ELEC-T2-09: Editing GGD working copy never leaks into EBJS-D-SEL-001 and survives switching back."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        qf1 = page.locator('[data-bom-id="i003"][data-bom-key="model"]')
        qf1.fill("EB-ACB-800/TEST")
        qf1.blur()

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('级差问题样图')",
            timeout=8000,
        )
        self.assertEqual(page.locator('[data-bom-id="i003"][data-bom-key="model"]').input_value(), "EB-MCCB-250/100")
        self.assertTrue(page.locator("#undo").is_disabled())
        self.assertIn("本工作副本暂无更改", page.locator("#log").inner_text())
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "1 严重 / 9 警告 / 157 通过")

        page.locator("#fixture").select_option("EBJS-P-GGD-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('低压配电柜 GGD')",
            timeout=8000,
        )
        self.assertEqual(page.locator('[data-bom-id="i003"][data-bom-key="model"]').input_value(), "EB-ACB-800/TEST")
        self.assertFalse(page.locator("#undo").is_disabled())
        self.assertIn("编辑 BOM", page.locator("#log").inner_text())
        self.assertEqual(page.locator("#check-meta").inner_text().strip(), "工作副本已更改，待重新体检。")
        errors.assert_clean(self)

    def test_ELEC_T2_10_offline_apply_fix_renders_inline_modal_error(self) -> None:
        """ELEC-T2-10: Clicking #apply-fix offline keeps #fix-dialog open, shows inline #fix-message, and unlocks button."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.locator('[data-fix="133"]').wait_for(state="visible", timeout=8000)
        page.locator('[data-fix="133"]').click()
        self.assertTrue(page.locator("#fix-dialog").evaluate("el => el.open"))

        page.locator("#apply-fix").click()
        page.wait_for_function(
            """() => {
                const m = document.getElementById('fix-message');
                const btn = document.getElementById('apply-fix');
                return Boolean(m && m.textContent.trim().length > 0 && btn && !btn.disabled);
            }""",
            timeout=8000,
        )
        self.assertTrue(page.locator("#fix-dialog").evaluate("el => el.open"))
        self.assertRegex(
            page.locator("#fix-message").inner_text().strip(),
            r"未连接本地审图服务|本地审图服务未返回有效数据|服务|接口",
        )
        errors.assert_clean(self)

    def test_ELEC_T2_11_copilot_negative_paths_speech_fallback_and_dol_empty_checks(self) -> None:
        """ELEC-T2-11: Copilot negative commands, Speech API absence fallback, and DOL empty compliance filter recovery."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)

        # 1. Selectivity jump on clean GGD
        page.locator("#command").fill("查级差")
        page.locator('#command-form button[type="submit"]').click()
        self.assertEqual(page.locator("#command-result").inner_text().strip(), "当前报告没有匹配的级差告警。")

        # 2. Non-matching model replace
        page.locator("#command").fill("把 NO-SUCH-MODEL 替换为 NEW-MODEL")
        page.locator('#command-form button[type="submit"]').click()
        self.assertEqual(page.locator("#command-result").inner_text().strip(), "当前 BOM 未找到匹配的旧型号。")
        self.assertTrue(page.locator("#undo").is_disabled())

        # 3. Unknown prompt
        page.locator("#command").fill("帮我随便换一个型号")
        page.locator('#command-form button[type="submit"]').click()
        self.assertIn("可用指令包括", page.locator("#command-result").inner_text())

        # 4. Speech fallback in headless Chromium
        page.locator("#voice").click()
        self.assertIn("语音识别", page.locator("#command-result").inner_text())

        # 5. EBJS-S-DOL-001 empty non-pass compliance state -> pass filter reveals 93 cards
        page.locator("#fixture").select_option("EBJS-S-DOL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('电机启停控制')",
            timeout=8000,
        )
        self.assertIn("当前筛选没有报告条目", page.locator("#checks .small-empty").inner_text())
        page.locator("#severity").select_option("pass")
        self.assertEqual(page.locator("#checks .check-item").count(), 93)
        errors.assert_clean(self)


# ===========================================================================
# Track 2 Functional Edge & Negative Boundaries (7 Tests: SC_T2_01..03, 05..08)
# ===========================================================================


class TestTier2SuComputeBoundaries(BaseE2ETest):
    """Tier 2 negative & boundary guards for Track 2 SuCompute (`sucompute.html`)."""

    def test_SC_T2_01_pue_fault_severity_max_clamped_to_1(self) -> None:
        """SC-T2-01: Fault dialog clamps PUE #fault-severity max='1' (fixing FastAPI le=1 HTTP 422 bug)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#open-inject").click()
        self.assertTrue(page.locator("#fault-dialog").evaluate("el => el.open"))

        page.locator("#fault-kind").select_option("pue")
        self.assertEqual(page.locator("#fault-severity").get_attribute("max"), "1")
        self.assertTrue(page.locator("#fault-severity").is_enabled())
        unit_txt = page.locator("#fault-unit").inner_text()
        self.assertNotIn("0–3", unit_txt)
        self.assertNotIn("0-3", unit_txt)
        self.assertRegex(unit_txt, r"0[–-]1|0\.01")

        page.locator("#fault-kind").select_option("outage")
        self.assertTrue(page.locator("#fault-severity").is_disabled())
        self.assertEqual(page.locator("#fault-severity").input_value(), "1")

        page.locator("#fault-kind").select_option("capacity")
        self.assertTrue(page.locator("#fault-severity").is_enabled())
        self.assertEqual(page.locator("#fault-severity").get_attribute("max"), "1")
        errors.assert_clean(self)

    def test_SC_T2_02_offline_simulate_graceful_error_and_unlock(self) -> None:
        """SC-T2-02: Clicking #simulate offline shows error banner, retains replay mode, and unlocks UI controls."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#simulate").click()
        page.wait_for_function(
            """() => {
                const op = document.getElementById('operation');
                const btn = document.getElementById('simulate');
                return Boolean(op && op.dataset.kind === 'error' && op.textContent.trim().length > 0 && btn && !btn.disabled);
            }""",
            timeout=8000,
        )
        self.assertRegex(
            page.locator("#operation").inner_text().strip(),
            r"未连接|接口返回|失败|错误|500|502|503|504|服务",
        )
        self.assertIn("固定仿真回放", page.locator("#source-label").inner_text())
        self.assertTrue(page.locator("#simulate").is_enabled())
        self.assertTrue(page.locator("#open-inject").is_enabled())
        errors.assert_clean(self)

    def test_SC_T2_03_offline_copilot_and_fault_submit_graceful_recovery(self) -> None:
        """SC-T2-03: Offline Copilot submit & fault form submit report graceful errors and re-enable controls."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#command").fill("优先绿电消纳")
        page.locator('#command-form button[type="submit"]').click()
        page.wait_for_function(
            """() => {
                const r = (document.getElementById('command-result')?.textContent || '').trim();
                const b = document.querySelector('#command-form button[type="submit"]');
                return r.length > 0 && Boolean(b && !b.disabled);
            }""",
            timeout=8000,
        )

        page.locator("#open-inject").click()
        page.locator('#fault-form button[type="submit"]').click()
        page.wait_for_function(
            """() => {
                const s = (document.getElementById('fault-status')?.textContent || '').trim();
                const b = document.querySelector('#fault-form button[type="submit"]');
                return s.length > 0 && Boolean(b && !b.disabled);
            }""",
            timeout=8000,
        )
        self.assertTrue(page.locator("#fault-dialog").evaluate("el => el.open"))
        errors.assert_clean(self)

    def test_SC_T2_05_sha256_voucher_integrity_and_verbatim_accounting_note(self) -> None:
        """SC-T2-05: Audit receipts preserve exact 64-hex SHA-256 hashes and verbatim ACCOUNTING_NOTE across tasks."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#open-audit").click()
        self.assertTrue(page.locator("#audit-dialog").evaluate("el => el.open"))

        for idx in (0, 1, 2):
            opt_val = page.locator("#audit-task option").nth(idx).get_attribute("value")
            page.locator("#audit-task").select_option(opt_val)
            sha = page.locator("code.receipt-hash").inner_text().strip()
            self.assertRegex(sha, r"^[0-9a-f]{64}$", f"Receipt #{idx} SHA-256 invalid: {sha!r}")
            note = page.locator(".accounting-note").inner_text()
            for tok in ("GRID=0.55 kgCO₂/kWh", "2024 年第 33 号", "0.5617", "不含中文选中理由"):
                self.assertIn(tok, note, f"Missing verbatim ACCOUNTING_NOTE clause {tok!r}")
        errors.assert_clean(self)

    def test_SC_T2_06_unsampled_route_fallback_and_audit_picker_recovery(self) -> None:
        """SC-T2-06: Clicking an un-sampled hour-14 route shows fallback message and recovers via #audit-task picker."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#routes [data-task]").first.click()
        self.assertTrue(page.locator("#audit-dialog").evaluate("el => el.open"))
        self.assertIn("固定样例未收录对应凭证", page.locator("#audit-body .receipt-message").inner_text())
        self.assertEqual(page.locator("#audit-task").evaluate("el => el.selectedIndex"), -1)
        self.assertEqual(page.locator("#audit-task option").count(), 23)

        first_val = page.locator("#audit-task option").first.get_attribute("value")
        page.locator("#audit-task").select_option(first_val)
        self.assertRegex(page.locator("#audit-body").inner_text(), r"算力当量")
        self.assertRegex(page.locator("code.receipt-hash").inner_text().strip(), r"^[0-9a-f]{64}$")
        errors.assert_clean(self)

    def test_SC_T2_07_jump_fault_non_sucompute_strategy_graceful_error(self) -> None:
        """SC-T2-07: Clicking #jump-fault under RR-Local shows graceful error without switching scene or crashing."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#strategy").select_option("RR-Local")
        page.locator("#jump-fault").click()
        self.assertEqual(page.locator("#operation").get_attribute("data-kind"), "error")
        self.assertIn("此策略没有预置故障记录", page.locator("#operation").inner_text())
        self.assertEqual(page.locator("#strategy").input_value(), "RR-Local")
        self.assertEqual(page.locator('[data-scene="normal_weekday"]').get_attribute("aria-pressed"), "true")
        errors.assert_clean(self)

    def test_SC_T2_08_outage_hour_zero_pue_zero_em_dash_placeholders(self) -> None:
        """SC-T2-08: During Nanjing outage hour 72 (pue=0, green=0) and dialogs, zero em-dashes render."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)

        page.locator("#jump-fault").click()
        page.locator("#node-fault .fault-event").wait_for(state="visible", timeout=8000)

        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [])
        stats_txt = page.locator("#node-stats").inner_text()
        self.assertIsNone(EM_DASH_RE.search(stats_txt), f"Em-dash in outage #node-stats: {stats_txt}")

        page.locator("#open-audit").click()
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [])
        page.locator('[data-close="audit"]').click()

        page.locator("#open-inject").click()
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [])
        page.locator('[data-close="fault"]').click()
        errors.assert_clean(self)


# ===========================================================================
# Track 3 Functional Edge & Negative Boundaries (7 Tests: FV_T2_01..06, 08)
# ===========================================================================


class TestTier2FluVaxBoundaries(BaseE2ETest):
    """Tier 2 negative & boundary guards for Track 3 FluVax-Evidence (`fluvax.html`)."""

    def test_FV_T2_01_query_keystroke_by_keystroke_ime_focus_and_caret_preserved(self) -> None:
        """FV-T2-01: Typing char-by-char and mid-string editing in #flu-query preserves exact DOM node, focus, and caret."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator("#flu-query").focus()
        page.evaluate("() => { window.__qEl = document.getElementById('flu-query'); }")

        for idx, ch in enumerate("H3N2", start=1):
            page.keyboard.type(ch)
            page.wait_for_timeout(40)
            state = page.evaluate(
                """() => ({
                    sameNode: document.activeElement === window.__qEl,
                    selStart: document.activeElement?.selectionStart,
                    val: document.activeElement?.value,
                })"""
            )
            self.assertTrue(state["sameNode"], f"Input destroyed/blurred on char {ch!r}: {state}")
            self.assertEqual(state["selStart"], idx, f"Caret jumped after char {ch!r}: {state}")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 1)

        # Mid-string caret edit: insert 'X' at index 1 -> 'HX3N2' (0 rows), then Backspace -> 'H3N2' (1 row)
        page.evaluate("() => { window.__qEl.setSelectionRange(1, 1); }")
        page.keyboard.type("X")
        page.wait_for_timeout(40)
        mid_state = page.evaluate(
            "() => ({ same: document.activeElement === window.__qEl, pos: document.activeElement?.selectionStart, val: document.activeElement?.value })"
        )
        self.assertTrue(mid_state["same"], f"Input recreated on mid-string insert: {mid_state}")
        self.assertEqual(mid_state["pos"], 2)
        self.assertEqual(mid_state["val"], "HX3N2")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 0)

        page.keyboard.press("Backspace")
        page.wait_for_timeout(40)
        back_state = page.evaluate(
            "() => ({ same: document.activeElement === window.__qEl, pos: document.activeElement?.selectionStart, val: document.activeElement?.value })"
        )
        self.assertTrue(back_state["same"], f"Input recreated on Backspace: {back_state}")
        self.assertEqual(back_state["pos"], 1)
        self.assertEqual(back_state["val"], "H3N2")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 1)
        errors.assert_clean(self)

    def test_FV_T2_02_long_427_char_title_wraps_without_overflow_desktop_and_mobile(self) -> None:
        """FV-T2-02: 427-char EV-IEDB-226309 title wraps cleanly (not nowrap) with zero overflow on desktop & mobile."""
        for vp in (DESKTOP_VIEWPORT, MOBILE_VIEWPORT):
            page, errors = self.new_page(vp)
            goto_fluvax(page)

            ov = page.evaluate(JS_CHECK_OVERFLOW)
            self.assertFalse(ov["overflow"], f"Overflow on fluvax snapshot at {vp}: {ov}")

            title_info = page.evaluate(
                """() => {
                    const btn = document.querySelector('[data-record^="EV-IEDB-226309"]');
                    if (!btn) return null;
                    const tr = btn.closest('tr');
                    const tds = [...tr.querySelectorAll('td')];
                    const titleTd = tds.reduce((best, td) => (td.textContent.length > (best?.textContent.length || 0) ? td : best), null);
                    const s = getComputedStyle(titleTd);
                    const r = titleTd.getBoundingClientRect();
                    return {
                        whiteSpace: s.whiteSpace,
                        height: Number(r.height.toFixed(1)),
                        width: Number(r.width.toFixed(1)),
                        vw: window.innerWidth,
                    };
                }"""
            )
            self.assertIsNotNone(title_info, "Could not locate EV-IEDB-226309 row in snapshot table.")
            self.assertNotEqual(
                title_info["whiteSpace"],
                "nowrap",
                f"EV-IEDB-226309 title still uses white-space:nowrap at {vp}: {title_info}",
            )
            self.assertGreater(title_info["height"], 40.0, f"427-char title failed to wrap onto multiple lines: {title_info}")
            errors.assert_clean(self)

    def test_FV_T2_03_premature_signoff_blocked_and_unsigned_export_guarded(self) -> None:
        """FV-T2-03: Signing with 0/5 or 4/5 dispositions is blocked, and unsigned export refuses citation output."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="review"]').click()
        # (a) 0/5 disposed -> sign blocked
        page.locator("#flu-sign").click()
        self.assertIn("签批前需要逐条处置", page.locator("#flu-sign-note").inner_text())
        self.assertIn("AI 辅助草稿", page.locator(".flu-watermark").inner_text())
        self.assertTrue(page.locator("#flu-sign").is_enabled())

        # (b) Unsigned export either disabled OR downloads draft notice without accepted citation badges
        export_btn = page.locator("#flu-export")
        if export_btn.is_enabled():
            with page.expect_download() as dl_unsigned:
                export_btn.click()
            _, raw = read_download_bytes(dl_unsigned.value)
            txt = raw.decode("utf-8")
            self.assertRegex(txt, r"签批前不导出")
            self.assertNotIn("[EV-REF-GARTEN", txt)
        else:
            self.assertTrue(export_btn.is_disabled())

        # (c) 4/5 disposed -> still blocked
        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        for sid in stmt_ids[:4]:
            page.locator(f'[data-statement="{sid}"][data-disposition="accept"]').click()
        page.locator("#flu-sign").click()
        self.assertIn("签批前需要逐条处置", page.locator("#flu-sign-note").inner_text())
        self.assertIn("AI 辅助草稿", page.locator(".flu-watermark").inner_text())
        errors.assert_clean(self)

    def test_FV_T2_04_post_signoff_immutability_enforced(self) -> None:
        """FV-T2-04: Signed review locks state immutably so rejected edits cannot alter exported accepted citations."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        page.locator('[data-view="review"]').click()
        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        for idx, sid in enumerate(stmt_ids):
            disp = "accept" if idx == 0 else "reject"
            page.locator(f'[data-statement="{sid}"][data-disposition="{disp}"]').click()
        page.locator("#flu-sign").click()

        self.assertTrue(page.locator("#flu-sign").is_disabled())
        self.assertIn("专家已签批", page.locator(".flu-watermark").inner_text())

        s1_reject = page.locator(f'[data-statement="{stmt_ids[0]}"][data-disposition="reject"]')
        if s1_reject.is_enabled():
            s1_reject.click()
            self.assertIn("已签批", page.locator("#flu-sign-note").inner_text())
        else:
            self.assertTrue(s1_reject.is_disabled())

        with page.expect_download() as dl_signed:
            page.locator("#flu-export").click()
        _, raw = read_download_bytes(dl_signed.value)
        md = raw.decode("utf-8")
        self.assertIn("PMID:19465683", md)
        self.assertNotIn("PMID:29081496", md)
        errors.assert_clean(self)

    def test_FV_T2_05_zero_file_upload_tokens_in_rendered_dom_and_main_js_source(self) -> None:
        """FV-T2-05: Zero type='file' or 'upload' tokens in rendered Track 3 DOM (all 5 views + drawer) and src/fluvax/main.js."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        forbidden_re = re.compile(r'type="file"|upload', re.I)
        for view_key in ("snapshot", "timeline", "qa", "compare", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            self.assertEqual(page.locator('input[type="file"]').count(), 0)
            html_src = page.evaluate("() => document.documentElement.outerHTML")
            self.assertIsNone(
                forbidden_re.search(html_src),
                f"Forbidden upload/file-input token in rendered fluvax DOM on view {view_key}.",
            )

        page.locator('[data-view="snapshot"]').click()
        page.locator('[data-record]').first.click()
        drawer_html = page.locator("#flu-drawer").evaluate("el => el.outerHTML")
        self.assertIsNone(forbidden_re.search(drawer_html), "Forbidden upload/file token in #flu-drawer.")
        page.locator("#flu-close").click()

        main_js_path = get_config().frontend_dir / "src" / "fluvax" / "main.js"
        main_js_src = main_js_path.read_text(encoding="utf-8")
        self.assertIsNone(
            forbidden_re.search(main_js_src),
            f"Forbidden /type=\"file\"|upload/i match found in {main_js_path} (breaks fluvax.test.js red line).",
        )
        errors.assert_clean(self)

    def test_FV_T2_06_snapshot_zero_match_empty_state_and_recovery_preserves_focus(self) -> None:
        """FV-T2-06: Non-matching query displays '没有匹配记录' and clearing restores all 24 rows without losing focus."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        q = page.locator("#flu-query")
        q.focus()
        page.evaluate("() => { window.__qEl = document.getElementById('flu-query'); }")
        q.fill("zzz_nonexistent_xyz")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 0)
        self.assertIn("没有匹配记录", page.locator("#flu-panel tbody").inner_text())

        q.fill("")
        self.assertEqual(page.locator("#flu-panel [data-record]").count(), 24)
        self.assertTrue(page.evaluate("() => document.activeElement === window.__qEl"))
        errors.assert_clean(self)

    def test_FV_T2_08_mobile_390_drawer_fit_and_header_controls_clickable(self) -> None:
        """FV-T2-08: Mobile 390x844 Track 3 header back-link & theme toggle stay usable and #flu-drawer fits <=390px."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_fluvax(page)

        back = page.locator('.app-header a[href*="index.html"], header a[href*="index.html"]').first
        self.assertTrue(back.is_visible(), "Back link to index.html hidden on mobile fluvax.")
        toggle = find_theme_toggle(page)
        self.assertTrue(toggle.is_visible(), "Theme toggle hidden on mobile fluvax.")
        toggle_theme(page, "dark")
        toggle_theme(page, "light")

        page.locator('[data-record="EV-REF-GARTEN|fluevidence-v1"]').first.click()
        drawer = page.locator("#flu-drawer")
        self.assertTrue(drawer.evaluate("el => el.open"))
        dbox = drawer.bounding_box()
        self.assertIsNotNone(dbox)
        self.assertLessEqual(dbox["width"], 392.0, f"#flu-drawer wider than mobile viewport: {dbox}")
        self.assertLessEqual(dbox["x"] + dbox["width"], 392.0, f"#flu-drawer overflows mobile right edge: {dbox}")
        page.locator("#flu-close").click()
        errors.assert_clean(self)


# ===========================================================================
# Cross-Page SKILL.md Quality Invariants (40 Tests: SKILL_T2_01..40)
# ===========================================================================


class TestTier2SkillInvariants(BaseE2ETest):
    """Tier 2 `gemini-frontend-design/SKILL.md` visual, layout, responsive, contrast & motion invariants."""

    # --- Overflow (01..08) ---

    def test_SKILL_T2_01_hub_no_overflow_desktop_light_and_dark(self) -> None:
        """SKILL-T2-01: Hub has zero horizontal overflow at 1440x900 in both Light and Dark themes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        ov_l = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov_l["overflow"], f"Hub desktop Light overflow: {ov_l}")
        toggle_theme(page, "dark")
        ov_d = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov_d["overflow"], f"Hub desktop Dark overflow: {ov_d}")
        errors.assert_clean(self)

    def test_SKILL_T2_02_hub_no_overflow_mobile_390(self) -> None:
        """SKILL-T2-02: Hub has zero horizontal overflow at mobile 390x844."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_hub(page)
        ov = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov["overflow"], f"Hub mobile overflow: {ov}")
        errors.assert_clean(self)

    def test_SKILL_T2_03_electrical_no_overflow_desktop_ggd_sel_eval(self) -> None:
        """SKILL-T2-03: Track 1 has zero horizontal overflow at 1440x900 across GGD, SEL, and eval views."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])
        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('级差问题样图')",
            timeout=8000,
        )
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])
        page.locator('[data-view="eval"]').click()
        page.locator("#eval-view").wait_for(state="visible", timeout=8000)
        self.assertFalse(page.evaluate(JS_CHECK_OVERFLOW)["overflow"])
        errors.assert_clean(self)

    def test_SKILL_T2_04_electrical_no_overflow_mobile_390(self) -> None:
        """SKILL-T2-04: Track 1 has zero horizontal overflow at mobile 390x844 in review and eval views."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_electrical(page)
        ov1 = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov1["overflow"], f"Track 1 mobile review overflow: {ov1}")
        page.locator('[data-view="eval"]').click()
        page.locator("#eval-view").wait_for(state="visible", timeout=8000)
        ov2 = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov2["overflow"], f"Track 1 mobile eval overflow: {ov2}")
        errors.assert_clean(self)

    def test_SKILL_T2_05_sucompute_no_overflow_desktop_normal_and_fault(self) -> None:
        """SKILL-T2-05: Track 2 has zero horizontal overflow at 1440x900 on normal_weekday and fault_stress."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        ov1 = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov1["overflow"], f"Track 2 desktop normal overflow: {ov1}")
        page.locator('[data-scene="fault_stress"]').click()
        page.wait_for_function(
            "() => (document.getElementById('compare-scope')?.textContent || '').includes('节点故障压测')",
            timeout=8000,
        )
        ov2 = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov2["overflow"], f"Track 2 desktop fault_stress overflow: {ov2}")
        errors.assert_clean(self)

    def test_SKILL_T2_06_sucompute_no_overflow_mobile_390_and_visible_back_link(self) -> None:
        """SKILL-T2-06 (covers SC-T2-04): Track 2 mobile 390x844 has zero overflow and visible index.html back-link."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_sucompute(page)

        ov = page.evaluate(JS_CHECK_OVERFLOW)
        self.assertFalse(ov["overflow"], f"Track 2 mobile overflow: {ov}")

        back_info = page.evaluate(
            """() => {
                const a = document.querySelector('.app-header a[href*="index.html"], header a[href*="index.html"]');
                if (!a) return null;
                const s = getComputedStyle(a);
                const r = a.getBoundingClientRect();
                return {
                    display: s.display,
                    visibility: s.visibility,
                    width: r.width,
                    height: r.height,
                    left: r.left,
                    right: r.right,
                };
            }"""
        )
        self.assertIsNotNone(back_info, "Header link to index.html missing on mobile Track 2.")
        self.assertNotEqual(back_info["display"], "none", f"Mobile back-link hidden (style.css:186 regression): {back_info}")
        self.assertNotEqual(back_info["visibility"], "hidden")
        self.assertGreater(back_info["width"], 0)
        self.assertGreater(back_info["height"], 0)
        self.assertGreaterEqual(back_info["left"], 0)
        self.assertLessEqual(back_info["right"], 391.0, f"Mobile back-link overflows right edge: {back_info}")
        self.assertTrue(page.locator("#dashboard").is_visible())
        self.assertTrue(page.locator("#network-map").is_visible())
        errors.assert_clean(self)

    def test_SKILL_T2_07_fluvax_no_overflow_desktop_all_five_views(self) -> None:
        """SKILL-T2-07: Track 3 has zero horizontal overflow at 1440x900 across all 5 views."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        for view_key in ("snapshot", "timeline", "qa", "compare", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            ov = page.evaluate(JS_CHECK_OVERFLOW)
            self.assertFalse(ov["overflow"], f"Track 3 desktop overflow on {view_key}: {ov}")
        errors.assert_clean(self)

    def test_SKILL_T2_08_fluvax_no_overflow_mobile_390_all_five_views(self) -> None:
        """SKILL-T2-08: Track 3 has zero horizontal overflow at mobile 390x844 across all 5 views."""
        page, errors = self.new_page(MOBILE_VIEWPORT)
        goto_fluvax(page)
        for view_key in ("snapshot", "timeline", "qa", "compare", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            ov = page.evaluate(JS_CHECK_OVERFLOW)
            self.assertFalse(ov["overflow"], f"Track 3 mobile overflow on {view_key}: {ov}")
        errors.assert_clean(self)

    # --- Minimum font size >= 13px above the fold (09..12) ---

    def test_SKILL_T2_09_hub_min_font_13px_above_fold(self) -> None:
        """SKILL-T2-09: Hub has zero visible text or controls smaller than 13px above the fold (y < 900)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        viols = page.evaluate(JS_CHECK_MIN_FONT_ATF, 900)
        self.assertEqual(viols, [], f"Sub-13px above-the-fold text on Hub: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_10_electrical_min_font_13px_above_fold(self) -> None:
        """SKILL-T2-10: Track 1 has zero visible text or controls smaller than 13px above the fold (y < 900)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        viols = page.evaluate(JS_CHECK_MIN_FONT_ATF, 900)
        self.assertEqual(viols, [], f"Sub-13px above-the-fold text on Track 1: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_11_sucompute_min_font_13px_above_fold(self) -> None:
        """SKILL-T2-11: Track 2 has zero visible text or controls smaller than 13px above the fold (y < 900)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        viols = page.evaluate(JS_CHECK_MIN_FONT_ATF, 900)
        self.assertEqual(viols, [], f"Sub-13px above-the-fold text on Track 2: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_12_fluvax_min_font_13px_above_fold(self) -> None:
        """SKILL-T2-12: Track 3 has zero visible text or controls smaller than 13px above the fold (y < 900)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        viols = page.evaluate(JS_CHECK_MIN_FONT_ATF, 900)
        self.assertEqual(viols, [], f"Sub-13px above-the-fold text on Track 3: {viols}")
        errors.assert_clean(self)

    # --- Zero pre-heading eyebrow kickers (13..16) ---

    def test_SKILL_T2_13_hub_zero_eyebrows(self) -> None:
        """SKILL-T2-13: Hub starts sections directly with h1/h2 with zero pre-heading eyebrow kickers."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        viols = page.evaluate(JS_CHECK_EYEBROWS)
        self.assertEqual(viols, [], f"Eyebrow kickers on Hub: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_14_electrical_zero_eyebrows_and_single_eval_h2(self) -> None:
        """SKILL-T2-14: Track 1 has zero eyebrows on review & eval views and at most 1 visible h2 in #eval-view."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        viols1 = page.evaluate(JS_CHECK_EYEBROWS)
        self.assertEqual(viols1, [], f"Eyebrows on Track 1 review: {viols1}")
        page.locator('[data-view="eval"]').click()
        page.locator("#eval-view").wait_for(state="visible", timeout=8000)
        viols2 = page.evaluate(JS_CHECK_EYEBROWS)
        self.assertEqual(viols2, [], f"Eyebrows on Track 1 eval: {viols2}")
        h2_cnt = page.evaluate(
            """() => [...document.querySelectorAll('#eval-view h2')].filter(el => {
                const s = getComputedStyle(el);
                return s.display !== 'none' && s.visibility !== 'hidden' && el.getBoundingClientRect().height > 0;
            }).length"""
        )
        self.assertLessEqual(h2_cnt, 1, f"Double <h2> in #eval-view: {h2_cnt}")
        errors.assert_clean(self)

    def test_SKILL_T2_15_sucompute_zero_eyebrows_dashboard_and_dialogs(self) -> None:
        """SKILL-T2-15: Track 2 has zero eyebrows on dashboard, #audit-dialog, and #fault-dialog."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        self.assertEqual(page.evaluate(JS_CHECK_EYEBROWS), [], "Eyebrows on Track 2 dashboard")
        page.locator("#open-audit").click()
        self.assertEqual(page.evaluate(JS_CHECK_EYEBROWS), [], "Eyebrows inside #audit-dialog")
        page.locator('[data-close="audit"]').click()
        page.locator("#open-inject").click()
        self.assertEqual(page.evaluate(JS_CHECK_EYEBROWS), [], "Eyebrows inside #fault-dialog")
        page.locator('[data-close="fault"]').click()
        errors.assert_clean(self)

    def test_SKILL_T2_16_fluvax_zero_eyebrows_all_five_views(self) -> None:
        """SKILL-T2-16: Track 3 has zero eyebrows across all 5 views and opens directly with <h1>证据工作台</h1>."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        for view_key in ("snapshot", "timeline", "qa", "compare", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            viols = page.evaluate(JS_CHECK_EYEBROWS)
            self.assertEqual(viols, [], f"Eyebrows on Track 3 {view_key}: {viols}")
        errors.assert_clean(self)

    # --- Zero transition: all & explicit calibrated motion (17..20) ---

    def _assert_transitions_clean(self, page, label: str) -> None:
        res = page.evaluate(JS_CHECK_TRANSITIONS)
        self.assertEqual(res["allRuleViolations"], [], f"CSS transition:all rules on {label}: {res['allRuleViolations']}")
        self.assertEqual(res["computedAllViolations"], [], f"Computed transition:all on {label}: {res['computedAllViolations']}")
        self.assertGreaterEqual(res["explicitMotionCount"], 1, f"Expected explicit calibrated CSS motion on {label}: {res}")

    def test_SKILL_T2_17_hub_explicit_transitions_no_transition_all(self) -> None:
        """SKILL-T2-17: Hub uses explicit-property transitions and zero transition: all rules."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        self._assert_transitions_clean(page, "Hub")
        errors.assert_clean(self)

    def test_SKILL_T2_18_electrical_explicit_transitions_no_transition_all(self) -> None:
        """SKILL-T2-18: Track 1 uses explicit-property transitions and zero transition: all rules."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        self._assert_transitions_clean(page, "Track 1")
        errors.assert_clean(self)

    def test_SKILL_T2_19_sucompute_explicit_transitions_no_transition_all(self) -> None:
        """SKILL-T2-19: Track 2 uses explicit-property transitions and zero transition: all rules."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        self._assert_transitions_clean(page, "Track 2")
        errors.assert_clean(self)

    def test_SKILL_T2_20_fluvax_explicit_transitions_no_transition_all(self) -> None:
        """SKILL-T2-20: Track 3 uses explicit-property transitions and zero transition: all rules."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        self._assert_transitions_clean(page, "Track 3")
        errors.assert_clean(self)

    # --- Zero monospace font misuse outside <code>/<pre> (21..24) ---

    def test_SKILL_T2_21_hub_zero_monospace_misuse(self) -> None:
        """SKILL-T2-21: Hub uses zero monospace font outside <code>/<pre>."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        viols = page.evaluate(JS_CHECK_MONOSPACE)
        self.assertEqual(viols, [], f"Monospace font misuse on Hub: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_22_electrical_zero_monospace_misuse(self) -> None:
        """SKILL-T2-22: Track 1 uses zero monospace font on symbols, topology nodes, zoom, or BOM."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        viols = page.evaluate(JS_CHECK_MONOSPACE)
        self.assertEqual(viols, [], f"Monospace font misuse on Track 1: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_23_sucompute_zero_monospace_misuse_and_receipt_hash_code(self) -> None:
        """SKILL-T2-23: Track 2 uses zero monospace outside <code> (only code.receipt-hash permitted)."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        viols1 = page.evaluate(JS_CHECK_MONOSPACE)
        self.assertEqual(viols1, [], f"Monospace font misuse on Track 2 dashboard: {viols1}")

        page.locator("#open-audit").click()
        self.assertEqual(page.locator("code.receipt-hash").count(), 1)
        viols2 = page.evaluate(JS_CHECK_MONOSPACE)
        self.assertEqual(viols2, [], f"Monospace font misuse inside Track 2 #audit-dialog: {viols2}")
        page.locator('[data-close="audit"]').click()
        errors.assert_clean(self)

    def test_SKILL_T2_24_fluvax_zero_monospace_misuse(self) -> None:
        """SKILL-T2-24: Track 3 uses zero monospace font across snapshot, qa, and review views."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        for view_key in ("snapshot", "qa", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            viols = page.evaluate(JS_CHECK_MONOSPACE)
            self.assertEqual(viols, [], f"Monospace font misuse on Track 3 {view_key}: {viols}")
        errors.assert_clean(self)

    # --- Zero fake telemetry dots / decorative prefixes / pill walls (25..26) ---

    def test_SKILL_T2_25_all_pages_zero_fake_dots_station_mark_or_numbered_prefixes(self) -> None:
        """SKILL-T2-25: All 4 pages contain zero .mode-dot, .station-mark, pseudo-element dots, or 01/02 heading prefixes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        for name, loader in (
            ("index", goto_hub),
            ("electrical", goto_electrical),
            ("sucompute", goto_sucompute),
            ("fluvax", goto_fluvax),
        ):
            loader(page)
            issues = page.evaluate(JS_CHECK_FAKE_DOTS_AND_PREFIXES)
            self.assertEqual(issues, [], f"Fake telemetry dots or decorative prefixes on {name}: {issues}")
        errors.assert_clean(self)

    def test_SKILL_T2_26_fluvax_no_999px_pill_wall_and_distinct_primary_cta(self) -> None:
        """SKILL-T2-26: Track 3 removes 999px pill button wall (<20px radius) and distinguishes primary #flu-sign CTA."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        for view_key in ("snapshot", "qa", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            res = page.evaluate(JS_CHECK_FLUVAX_NO_PILL_WALL)
            self.assertGreater(res["checkedCount"], 0, f"No controls checked on fluvax {view_key}")
            self.assertEqual(
                res["pillViolations"],
                [],
                f"Pill wall (>=20px border-radius) detected on fluvax {view_key}: {res['pillViolations']}",
            )
            if view_key == "review":
                self.assertTrue(
                    res["primaryDistinct"],
                    "#flu-sign must be visually distinguished as primary CTA from #flu-export/#flu-reset.",
                )
        errors.assert_clean(self)

    # --- Zero em-dashes & spaced en-dashes (27..30) ---

    def test_SKILL_T2_27_hub_zero_em_dashes(self) -> None:
        """SKILL-T2-27: Hub rendered UI copy contains zero em-dashes or spaced en-dashes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        viols = page.evaluate(JS_CHECK_DASHES)
        self.assertEqual(viols, [], f"Em-dash violations on Hub: {viols}")
        errors.assert_clean(self)

    def test_SKILL_T2_28_electrical_zero_em_dashes_ui_and_csv_export(self) -> None:
        """SKILL-T2-28: Track 1 UI (GGD, SEL, eval) and downloaded BOM CSV contain zero em-dashes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [], "Em-dash on Track 1 GGD")

        with page.expect_download() as dl_csv:
            page.locator('[data-export="csv"]').click()
        _, csv_bytes = read_download_bytes(dl_csv.value)
        self.assertIsNone(EM_DASH_RE.search(csv_bytes.decode("utf-8")), "Em-dash in Track 1 BOM CSV")

        page.locator("#fixture").select_option("EBJS-D-SEL-001")
        page.wait_for_function(
            "() => (document.getElementById('sheet-heading')?.textContent || '').includes('级差问题样图')",
            timeout=8000,
        )
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [], "Em-dash on Track 1 SEL")

        page.locator('[data-view="eval"]').click()
        page.locator("#eval-view").wait_for(state="visible", timeout=8000)
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [], "Em-dash on Track 1 eval")
        errors.assert_clean(self)

    def test_SKILL_T2_29_sucompute_zero_em_dashes_ui_dialogs_and_exports(self) -> None:
        """SKILL-T2-29: Track 2 UI (normal & fault scenarios, dialogs) and CSV/MD exports contain zero em-dashes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [], "Em-dash on Track 2 normal_weekday")

        with page.expect_download() as dl_csv:
            page.locator("#export-csv").click()
        _, csv_bytes = read_download_bytes(dl_csv.value)
        self.assertIsNone(EM_DASH_RE.search(csv_bytes.decode("utf-8")), "Em-dash in Track 2 CSV export")

        with page.expect_download() as dl_md:
            page.locator("#export-md").click()
        _, md_bytes = read_download_bytes(dl_md.value)
        self.assertIsNone(EM_DASH_RE.search(md_bytes.decode("utf-8")), "Em-dash in Track 2 MD export")

        page.locator('[data-scene="fault_stress"]').click()
        page.wait_for_function(
            "() => (document.getElementById('compare-scope')?.textContent || '').includes('节点故障压测')",
            timeout=8000,
        )
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [], "Em-dash on Track 2 fault_stress")
        errors.assert_clean(self)

    def test_SKILL_T2_30_fluvax_zero_em_dashes_all_views_drawer_and_md_export(self) -> None:
        """SKILL-T2-30 (covers FV-T2-07): Track 3 all 5 views, #flu-drawer, and signed fluvax-review.md have zero em-dashes."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)

        for view_key in ("snapshot", "timeline", "qa", "compare", "review"):
            page.locator(f'[data-view="{view_key}"]').click()
            viols = page.evaluate(JS_CHECK_DASHES)
            self.assertEqual(viols, [], f"Em-dash on Track 3 {view_key}: {viols}")

        # Inspect drawer
        page.locator('[data-view="snapshot"]').click()
        page.locator('[data-record="EV-REF-GARTEN|fluevidence-v1"]').first.click()
        self.assertEqual(page.evaluate(JS_CHECK_DASHES), [], "Em-dash inside #flu-drawer")
        page.locator("#flu-close").click()

        # Sign & export fluvax-review.md (catches model.js:77 em-dash!)
        page.locator('[data-view="review"]').click()
        stmt_ids = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('[data-statement]')].map(el => el.dataset.statement))]"""
        )
        for sid in stmt_ids:
            page.locator(f'[data-statement="{sid}"][data-disposition="accept"]').click()
        page.locator("#flu-sign").click()
        with page.expect_download() as dl_md:
            page.locator("#flu-export").click()
        _, md_bytes = read_download_bytes(dl_md.value)
        md_txt = md_bytes.decode("utf-8")
        self.assertIsNone(EM_DASH_RE.search(md_txt), f"Em-dash leaked in signed fluvax-review.md:\n{md_txt}")
        errors.assert_clean(self)

    # --- Header height, single-line nav, brand prominence, immediate workspace (31..34) ---

    def _assert_header_prominence(self, page, label: str) -> dict:
        hdr = page.evaluate(JS_CHECK_HEADER_AND_ATF)
        self.assertTrue(hdr["ok"], f"Missing header on {label}: {hdr}")
        self.assertTrue(40.0 <= hdr["height"] <= 72.0, f"Header height out of [40,72]px on {label}: {hdr}")
        self.assertLessEqual(hdr["navTopDelta"], 6.0, f"Header nav links wrapped on {label}: {hdr}")
        self.assertTrue(hdr["brandMoreProminent"], f"Brand not more prominent than nav links on {label}: {hdr}")
        return hdr

    def test_SKILL_T2_31_hub_header_prominence_and_immediate_workspace(self) -> None:
        """SKILL-T2-31: Hub header <=72px single-line, prominent brand, and interactive content starts top < 520."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        self._assert_header_prominence(page, "Hub")
        main_box = page.locator("main, #main").first.bounding_box()
        self.assertIsNotNone(main_box)
        self.assertLess(main_box["y"], 520.0, f"Hub <main> pushed too far down: {main_box}")
        errors.assert_clean(self)

    def test_SKILL_T2_32_electrical_header_prominence_and_immediate_cad_stage(self) -> None:
        """SKILL-T2-32: Track 1 header <=72px single-line, prominent brand, CAD/graph start <360px, height >=320px."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        self._assert_header_prominence(page, "Track 1")
        stage_box = page.locator("#drawing-stage").bounding_box()
        scroll_box = page.locator("#drawing-scroll").bounding_box()
        graph_box = page.locator("#graph").bounding_box()
        self.assertIsNotNone(stage_box)
        self.assertIsNotNone(scroll_box)
        self.assertIsNotNone(graph_box)
        self.assertLess(stage_box["y"], 360.0, f"#drawing-stage too low: {stage_box}")
        self.assertLess(graph_box["y"], 360.0, f"#graph too low: {graph_box}")
        self.assertGreaterEqual(scroll_box["height"], 320.0, f"#drawing-scroll too short: {scroll_box}")
        errors.assert_clean(self)

    def test_SKILL_T2_33_sucompute_header_prominence_and_immediate_map_stage(self) -> None:
        """SKILL-T2-33: Track 2 header <=72px single-line, prominent brand, map/stats start <360px, map height >=300px."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        self._assert_header_prominence(page, "Track 2")
        map_box = page.locator("#network-map").bounding_box()
        stats_box = page.locator("#node-stats").bounding_box()
        self.assertIsNotNone(map_box)
        self.assertIsNotNone(stats_box)
        self.assertLess(map_box["y"], 360.0, f"#network-map too low: {map_box}")
        self.assertLess(stats_box["y"], 360.0, f"#node-stats too low: {stats_box}")
        self.assertGreaterEqual(map_box["height"], 300.0, f"#network-map too short: {map_box}")
        errors.assert_clean(self)

    def test_SKILL_T2_34_fluvax_header_prominence_and_immediate_evidence_panel(self) -> None:
        """SKILL-T2-34: Track 3 header <=72px single-line, prominent brand, #flu-panel starts <420px with rows above fold."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        self._assert_header_prominence(page, "Track 3")
        panel_box = page.locator("#flu-panel").bounding_box()
        self.assertIsNotNone(panel_box)
        self.assertLess(panel_box["y"], 420.0, f"#flu-panel pushed too far down: {panel_box}")
        first_row_box = page.locator("#flu-panel tbody tr").first.bounding_box()
        self.assertIsNotNone(first_row_box)
        self.assertLess(first_row_box["y"], 900.0, f"First evidence row pushed below 900px fold: {first_row_box}")
        errors.assert_clean(self)

    # --- WCAG 2.1 AA Contrast in Light & Dark modes (35..38) ---

    def _assert_contrast_light_and_dark(self, page, label: str) -> None:
        light = page.evaluate(JS_CHECK_CONTRAST)
        self.assertGreaterEqual(light["bodyLum"], 0.70, f"{label} Light bodyLum too dark: {light}")
        self.assertGreaterEqual(light["checkedCount"], 5, f"{label} Light checked too few nodes: {light}")
        self.assertEqual(light["failures"], [], f"{label} Light WCAG AA contrast failures: {light['failures']}")

        toggle_theme(page, "dark")
        dark = page.evaluate(JS_CHECK_CONTRAST)
        self.assertEqual(dark["theme"], "dark", f"{label} failed to enter dark theme: {dark}")
        self.assertLessEqual(dark["bodyLum"], 0.15, f"{label} Dark bodyLum too bright: {dark}")
        self.assertGreaterEqual(dark["checkedCount"], 5, f"{label} Dark checked too few nodes: {dark}")
        self.assertEqual(dark["failures"], [], f"{label} Dark WCAG AA contrast failures: {dark['failures']}")

    def test_SKILL_T2_35_hub_wcag_contrast_light_and_dark(self) -> None:
        """SKILL-T2-35: Hub meets WCAG 2.1 AA contrast & Porcelain/Obsidian luminance bounds in Light & Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_hub(page)
        self._assert_contrast_light_and_dark(page, "Hub")
        errors.assert_clean(self)

    def test_SKILL_T2_36_electrical_wcag_contrast_light_and_dark(self) -> None:
        """SKILL-T2-36: Track 1 meets WCAG 2.1 AA contrast & Porcelain/Obsidian luminance bounds in Light & Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_electrical(page)
        self._assert_contrast_light_and_dark(page, "Track 1")
        errors.assert_clean(self)

    def test_SKILL_T2_37_sucompute_wcag_contrast_light_and_dark(self) -> None:
        """SKILL-T2-37: Track 2 meets WCAG 2.1 AA contrast & Porcelain/Obsidian luminance bounds in Light & Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_sucompute(page)
        self._assert_contrast_light_and_dark(page, "Track 2")
        errors.assert_clean(self)

    def test_SKILL_T2_38_fluvax_wcag_contrast_light_and_dark(self) -> None:
        """SKILL-T2-38: Track 3 meets WCAG 2.1 AA contrast & Porcelain/Obsidian luminance bounds in Light & Dark."""
        page, errors = self.new_page(DESKTOP_VIEWPORT)
        goto_fluvax(page)
        self._assert_contrast_light_and_dark(page, "Track 3")
        errors.assert_clean(self)

    # --- Reduced Motion (39..40) ---

    def _assert_reduced_motion(self, page, label: str) -> None:
        res = page.evaluate(JS_CHECK_REDUCED_MOTION)
        self.assertTrue(res["mediaMatches"], f"matchMedia(prefers-reduced-motion: reduce) false on {label}")
        self.assertTrue(res["hasReducedRule"], f"No @media (prefers-reduced-motion: reduce) CSS rule found on {label}")
        self.assertEqual(res["violations"], [], f"Non-reduced transitions/animations on {label}: {res['violations']}")

    def test_SKILL_T2_39_hub_and_electrical_reduced_motion(self) -> None:
        """SKILL-T2-39: Hub and Track 1 honor @media (prefers-reduced-motion: reduce) with durations <=0.02s."""
        page, errors = self.new_page(DESKTOP_VIEWPORT, reduced_motion="reduce")
        goto_hub(page)
        self._assert_reduced_motion(page, "Hub")
        goto_electrical(page)
        self._assert_reduced_motion(page, "Track 1")
        errors.assert_clean(self)

    def test_SKILL_T2_40_sucompute_and_fluvax_reduced_motion(self) -> None:
        """SKILL-T2-40: Track 2 and Track 3 (including timeline view) honor prefers-reduced-motion: reduce."""
        page, errors = self.new_page(DESKTOP_VIEWPORT, reduced_motion="reduce")
        goto_sucompute(page)
        self._assert_reduced_motion(page, "Track 2")
        goto_fluvax(page)
        self._assert_reduced_motion(page, "Track 3 snapshot")
        page.locator('[data-view="timeline"]').click()
        self._assert_reduced_motion(page, "Track 3 timeline")
        errors.assert_clean(self)

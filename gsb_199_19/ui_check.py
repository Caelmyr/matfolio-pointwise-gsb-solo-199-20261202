#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Headless Chromium UI check (CSP-safe: no page evaluate) for gsb_solo_199_19."""
import re
import sys

import os
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/pointwise-env/browsers")
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8293"
WS = "327e56fb18db43da9467331ca97e232c"
SHELL = "/opt/pointwise-env/browsers/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell"
OUT_PNG = "/workspace/gsb_199_19/ui_order_card.png"

checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))
    print(("PASS" if ok else "FAIL"), name, detail)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=SHELL, headless=True,
                                args=["--no-sandbox", "--disable-dev-shm-usage"])
    page = browser.new_page(viewport={"width": 1500, "height": 1000})
    page.goto(BASE + "/", wait_until="networkidle", timeout=30000)

    page.locator(f"#survey-select option[value='{WS}']").wait_for(state="attached", timeout=15000)
    page.select_option("#survey-select", WS)
    page.wait_for_selector("#capture-list .capture-button", timeout=15000)
    cap_count = page.locator("#capture-list .capture-button").count()
    check("two captures listed", cap_count == 2, f"count={cap_count}")

    # Original viewer image should have a blob/src set by the app
    img_src = page.locator("#capture-image").get_attribute("src") or ""
    check("original viewer image source set", img_src.startswith("blob:") or "view.png" in img_src,
          img_src[:60])

    page.click("#results-tab")
    page.wait_for_selector("#saved-list button", timeout=10000)
    card_btn = page.get_by_role("button", name=re.compile("影带灯槽单"))
    card_btn.wait_for(timeout=10000)
    card_btn.click()

    title_loc = page.locator("#saved-title", has_text="gsb_solo_199_19")
    title_loc.wait_for(timeout=15000)
    title = page.text_content("#saved-title") or ""
    check("order-card title visible", "采用 R3" in title and "A_x16" in title, title[:90])

    eligible = page.text_content("#eligible") or ""
    check("Verify gated pre-return", "not be Verify'd" in eligible or "not measured" in eligible,
          eligible[:140])
    check("Verify button disabled", page.is_disabled("#verify-result"),
          f"disabled={page.is_disabled('#verify-result')}")

    body = page.text_content("#saved-detail") or ""
    for needle in ["R3", "L3", "x25", "x17", "ELIMINATED", "SURVIVES",
                   "REJECT_PHOTO", "PENDING_FURTHER_EVIDENCE", "READY_TO_VERIFY",
                   "BBBBMDDDDMDDBBMDDDD", "DDDDMBBDDMDDDDMBBBB",
                   "height set ledger"]:
        check(f"detail contains {needle}", needle in body)

    # tables render headers through itemLabel (underscores -> spaces); they live
    # inside collapsed <details>, so count DOM rows without a visibility wait.
    ledger = page.locator("table", has_text="ELIMINATED")
    ledger.wait_for(state="attached", timeout=10000)
    rows = ledger.locator("tr").count()
    check("ledger table header+8 rows", rows == 9, f"rows={rows}")

    scope = page.locator("table", has_text="COMMITTED on this R3 order")
    check("signable scope table shows committed A", scope.count() >= 1)

    # Expand every data table so the screenshot shows the ledgers.
    summaries = page.locator("#saved-data details > summary")
    n = summaries.count()
    for i in range(n):
        try:
            summaries.nth(i).click(timeout=3000)
        except Exception:
            pass
    page.wait_for_timeout(800)

    page.screenshot(path=OUT_PNG, full_page=True)
    print("screenshot:", OUT_PNG)
    browser.close()

failed = [c for c in checks if not c[1]]
print("\n%d/%d checks passed" % (len(checks) - len(failed), len(checks)))
sys.exit(1 if failed else 0)

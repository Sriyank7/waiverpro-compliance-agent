"""
WaiverPro UI Scraper
--------------------
Uses Playwright to:
1. Visit the landing page (public)
2. Log in with provided credentials
3. Navigate every known route
4. Simulate clicks to capture modal content (New Application panel)
5. Extract UI elements (text, buttons, labels, headings, nav items)
6. Take screenshots of each page
7. Save structured JSON output

Why Playwright over Selenium:
- Built-in async support and auto-wait for dynamic JS rendering
- Native screenshot API
- Cleaner Python API
- Better handling of SPAs (single page applications)

Trade-off accepted:
- Playwright requires a browser binary (~150MB). Accepted for reliability.
- We scrape known routes explicitly rather than crawling, since the app
  is a SPA and URL discovery via href links is unreliable.

Fix log:
- v1.1: Added modal scraping for New Application panel (Fix 1)
- v1.1: Added longer wait for landing page dynamic content (Fix 3)
- v1.1: Added coverage report with explicit gap documentation (Fix 2)
- v1.1: Fixed Windows encoding issues (utf-8 everywhere)
"""

import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

# ── Config ────────────────────────────────────────────────────────────────────
BASE_URL = "https://white-cliff-0bca3ed00.1.azurestaticapps.net"
EMAIL    = "admin@gmail.com"
PASSWORD = "password"

OUTPUT_DIR      = Path(__file__).parent.parent / "data" / "extracted"
SCREENSHOT_DIR  = Path(__file__).parent.parent / "data" / "screenshots"
LOG_DIR         = Path(__file__).parent.parent / "logs"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# All known routes in the app (from the guidelines PDF)
ROUTES = [
    {"path": "/",                            "name": "landing",          "auth": False},
    {"path": "/login",                       "name": "login",            "auth": False},
    {"path": "/privacy",                     "name": "privacy",          "auth": False},
    {"path": "/terms",                       "name": "terms",            "auth": False},
    {"path": "/dashboard/my-applications",   "name": "my_applications",  "auth": True},
    {"path": "/dashboard/facilities",        "name": "facilities",       "auth": True},
    {"path": "/dashboard/action-items",      "name": "action_items",     "auth": True},
    {"path": "/dashboard/user-management",   "name": "user_management",  "auth": True},
    {"path": "/dashboard/announcements",     "name": "announcements",    "auth": True},
    {"path": "/dashboard/settings",          "name": "settings",         "auth": True},
    {"path": "/dashboard/faqs",              "name": "faqs",             "auth": True},
    {"path": "/dashboard/tickets",           "name": "tickets",          "auth": True},
    {"path": "/dashboard/contact",           "name": "contact",          "auth": True},
]

# ── Helpers ───────────────────────────────────────────────────────────────────

def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")
    with open(LOG_DIR / "scraper.log", "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {msg}\n")


async def wait_for_page_stable(page, timeout=10000):
    """Wait for network idle + a short buffer for JS rendering."""
    try:
        await page.wait_for_load_state("networkidle", timeout=timeout)
    except PlaywrightTimeout:
        log("  [WARN] networkidle timeout — proceeding anyway")
    await page.wait_for_timeout(800)


async def extract_elements(page, page_url: str, page_name: str) -> list[dict]:
    """
    Extract meaningful UI elements from the current page.

    Why these selectors:
    - h1/h2/h3: page titles and section headings
    - button: interactive elements the guidelines describe explicitly
    - a: navigation links and footer links
    - input [placeholder]: form field hints described in guidelines
    - p: key descriptive text including contact info
    - th: table column headers
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    elements  = []

    selectors = [
        ("heading_h1",   "h1"),
        ("heading_h2",   "h2"),
        ("heading_h3",   "h3"),
        ("button",       "button"),
        ("link",         "a"),
        ("input_field",  "input"),
        ("label",        "label"),
        ("nav_item",     "nav a, aside a, [role='navigation'] a"),
        ("paragraph",    "p"),
        ("badge_or_chip","[class*='badge'], [class*='chip'], [class*='status'], [class*='tag']"),
        ("table_header", "th"),
        ("sidebar_item", "[class*='sidebar'] a, [class*='nav'] a"),
        ("span_text",    "span"),
    ]

    for component_type, selector in selectors:
        try:
            handles = await page.query_selector_all(selector)
            for handle in handles:
                try:
                    text = (await handle.inner_text()).strip()
                    if not text:
                        text = await handle.get_attribute("placeholder") or ""
                    if not text:
                        text = await handle.get_attribute("aria-label") or ""

                    tag        = await handle.evaluate("el => el.tagName.toLowerCase()")
                    class_name = await handle.get_attribute("class") or ""
                    id_attr    = await handle.get_attribute("id") or ""
                    href       = await handle.get_attribute("href") or ""

                    selector_path = tag
                    if id_attr:
                        selector_path = f"{tag}#{id_attr}"
                    elif class_name:
                        first_class   = class_name.strip().split()[0] if class_name.strip() else ""
                        selector_path = f"{tag}.{first_class}" if first_class else tag

                    elements.append({
                        "page_url":              page_url,
                        "page_name":             page_name,
                        "component_type":        component_type,
                        "component_selector":    selector_path,
                        "actual_text_content":   text,
                        "expected_text_content": None,
                        "guideline_reference":   None,
                        "discrepancy_flag":      None,
                        "discrepancy_reason":    None,
                        "screenshot_path":       None,
                        "href":                  href,
                        "retrieved_at":          timestamp,
                    })
                except Exception as e:
                    log(f"  [WARN] element extraction error ({selector}): {e}")
        except Exception as e:
            log(f"  [WARN] selector error ({selector}): {e}")

    return elements


# ── Login ─────────────────────────────────────────────────────────────────────

async def login(page):
    """
    Perform login flow. Retries once on failure.
    Assumption: login page at /login, fields match guidelines.
    """
    log("Logging in...")
    for attempt in range(2):
        try:
            await page.goto(f"{BASE_URL}/login", wait_until="commit", timeout=60000)
            await wait_for_page_stable(page)
            await page.fill("input[type='email'], input[name='email'], input[placeholder*='email' i]", EMAIL)
            await page.fill("input[type='password'], input[name='password']", PASSWORD)
            await page.click("button[type='submit'], button:has-text('Login'), button:has-text('Sign In')")
            await page.wait_for_url("**/dashboard/**", timeout=30000)
            log("  [OK] Login successful")
            return True
        except Exception as e:
            log(f"  [FAIL] Login attempt {attempt+1} failed: {e}")
            await page.wait_for_timeout(2000)

    log("  [FAIL] Login failed after 2 attempts")
    return False


# ── Fix 1: Modal scraping — New Application panel ─────────────────────────────

async def scrape_new_application_modal(page) -> dict:
    """
    The New Application panel has no dedicated URL — it opens as an overlay
    when clicking '+ New Application' in the sidebar.

    Strategy:
    1. Navigate to my-applications (panel can be opened from any dashboard page)
    2. Click the '+ New Application' button
    3. Wait for the modal to render
    4. Extract elements and take screenshot
    5. Close the modal

    Why this matters: Section 6 of the guidelines describes this panel in detail.
    Without this step, 6 rules would always be flagged as missing.
    """
    log("Scraping: new_application (modal)")

    result = {
        "page_name":  "new_application",
        "page_url":   BASE_URL + "/dashboard/my-applications#new-application-modal",
        "path":       "/dashboard/my-applications (modal overlay)",
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "status":     "pending",
        "elements":   [],
        "screenshot": None,
        "error":      None,
        "note":       "Captured via simulated click on '+ New Application' button — no dedicated URL",
    }

    try:
        # Navigate to dashboard first
        await page.goto(BASE_URL + "/dashboard/my-applications", wait_until="commit", timeout=60000)
        await wait_for_page_stable(page)

        # Try clicking the New Application button
        btn_selectors = [
            "button:has-text('New Application')",
            "button:has-text('+ New Application')",
            "[class*='new'] button",
            "button:has-text('New Waiver')",
        ]

        clicked = False
        for sel in btn_selectors:
            try:
                await page.click(sel, timeout=5000)
                clicked = True
                log(f"  [OK] Clicked New Application button using: {sel}")
                break
            except Exception:
                continue

        if not clicked:
            result["status"] = "skipped"
            result["error"]  = "Could not find '+ New Application' button to click"
            log("  [WARN] Could not click New Application button — modal not captured")
            return result

        # Wait for modal to appear
        await page.wait_for_timeout(2000)
        await wait_for_page_stable(page, timeout=5000)

        # Screenshot of the modal
        screenshot_path = SCREENSHOT_DIR / "new_application.png"
        await page.screenshot(path=str(screenshot_path), full_page=True)
        result["screenshot"] = str(screenshot_path)
        log("  [screenshot] Screenshot saved: new_application.png")

        # Extract elements from the modal
        elements = await extract_elements(page, result["page_url"], "new_application")
        for el in elements:
            el["screenshot_path"] = str(screenshot_path)

        result["elements"] = elements
        result["status"]   = "success"
        log(f"  [OK] Extracted {len(elements)} elements from modal")

        # Close the modal (press Escape or click X)
        try:
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(500)
        except Exception:
            pass

    except Exception as e:
        result["status"] = "error"
        result["error"]  = str(e)
        log(f"  [FAIL] Modal scraping error: {e}")

    return result


# ── Fix 3: Landing page with longer wait ──────────────────────────────────────

async def scrape_landing_with_wait(page) -> dict:
    """
    The landing page renders waiver program cards dynamically via JS.
    Standard networkidle timeout misses these. We use a longer explicit wait
    and scroll down to trigger lazy loading.
    """
    log("Scraping: landing (extended wait for dynamic content)")

    result = {
        "page_name":  "landing",
        "page_url":   BASE_URL + "/",
        "path":       "/",
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "status":     "pending",
        "elements":   [],
        "screenshot": None,
        "error":      None,
    }

    try:
        await page.goto(BASE_URL + "/", wait_until="commit", timeout=60000)

        # Extended wait specifically for this page's dynamic content
        await page.wait_for_timeout(4000)

        # Scroll down to trigger any lazy-loaded content
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(1500)
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_timeout(500)

        screenshot_path = SCREENSHOT_DIR / "landing.png"
        await page.screenshot(path=str(screenshot_path), full_page=True)
        result["screenshot"] = str(screenshot_path)
        log("  [screenshot] Screenshot saved: landing.png")

        elements = await extract_elements(page, BASE_URL + "/", "landing")
        for el in elements:
            el["screenshot_path"] = str(screenshot_path)

        result["elements"] = elements
        result["status"]   = "success"
        log(f"  [OK] Extracted {len(elements)} elements from landing")

    except Exception as e:
        result["status"] = "error"
        result["error"]  = str(e)
        log(f"  [FAIL] Landing page error: {e}")

    return result


# ── Fix 2: Coverage report ────────────────────────────────────────────────────

def generate_coverage_report(all_results: list) -> dict:
    """
    Produces an explicit coverage report documenting:
    - Which pages were fully scraped
    - Which had gaps and why
    - Which were skipped entirely

    This is important for honest reporting — a partially correct but
    well-instrumented system is better than a silent incomplete one.
    """
    coverage = {
        "generated_at":    datetime.now(timezone.utc).isoformat(),
        "total_pages":     len(all_results),
        "fully_covered":   [],
        "partially_covered": [],
        "not_covered":     [],
        "known_gaps":      [],
        "total_elements":  sum(len(r.get("elements", [])) for r in all_results),
    }

    for r in all_results:
        name     = r["page_name"]
        status   = r["status"]
        count    = len(r.get("elements", []))
        note     = r.get("note", "")

        if status == "success" and count > 20:
            coverage["fully_covered"].append({"page": name, "elements": count})
        elif status == "success" and count > 0:
            coverage["partially_covered"].append({
                "page":     name,
                "elements": count,
                "reason":   "Low element count — dynamic content may not have fully rendered"
            })
        else:
            coverage["not_covered"].append({
                "page":   name,
                "status": status,
                "error":  r.get("error", "unknown")
            })

    # Document known structural gaps
    coverage["known_gaps"] = [
        {
            "area":   "New Application modal (Section 6)",
            "reason": "Panel opens as a JS overlay with no dedicated URL. "
                      "Captured via simulated click — coverage may be incomplete "
                      "if the button selector changed.",
        },
        {
            "area":   "Individual application detail pages",
            "reason": "These require specific waiver IDs in the URL which vary per account. "
                      "Not covered in this run.",
        },
        {
            "area":   "Visual/styling compliance",
            "reason": "This agent checks text content only. Colors, fonts, spacing, "
                      "and iconography are not verified.",
        },
        {
            "area":   "Contact page dynamic content",
            "reason": "Contact info (email, phone, address) may be rendered inside "
                      "a component that requires scrolling or JS interaction to display. "
                      "Flagged discrepancies here should be manually verified.",
        },
    ]

    return coverage


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    log("=" * 60)
    log("WaiverPro Scraper v1.1 — Starting")
    log("=" * 60)

    all_results = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        # Phase 1: Public pages
        # Landing uses extended wait (Fix 3), others use standard scraping
        log(f"\nPhase 1: Public pages")

        landing_result = await scrape_landing_with_wait(page)
        all_results.append(landing_result)

        other_public = [r for r in ROUTES if not r["auth"] and r["name"] != "landing"]
        for route in other_public:
            result = await scrape_page(page, route, is_logged_in=False)
            all_results.append(result)

        # Phase 2: Authenticated pages
        log(f"\nPhase 2: Authenticated pages")
        logged_in = await login(page)

        if logged_in:
            auth_routes = [r for r in ROUTES if r["auth"]]
            for route in auth_routes:
                result = await scrape_page(page, route, is_logged_in=True)
                all_results.append(result)

            # Fix 1: Scrape the New Application modal
            log(f"\nPhase 3: Modal content")
            modal_result = await scrape_new_application_modal(page)
            all_results.append(modal_result)
        else:
            log("Skipping authenticated routes — login failed")

        await browser.close()

    # Save outputs
    output_file = OUTPUT_DIR / "extracted_ui.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)
    log(f"\n[OK] Saved extraction to {output_file}")

    all_elements = []
    for page_result in all_results:
        all_elements.extend(page_result.get("elements", []))

    elements_file = OUTPUT_DIR / "all_elements.json"
    with open(elements_file, "w", encoding="utf-8") as f:
        json.dump(all_elements, f, indent=2)
    log(f"[OK] Saved {len(all_elements)} total elements to {elements_file}")

    # Fix 2: Generate coverage report
    coverage = generate_coverage_report(all_results)
    coverage_file = OUTPUT_DIR / "coverage_report.json"
    with open(coverage_file, "w", encoding="utf-8") as f:
        json.dump(coverage, f, indent=2)
    log(f"[OK] Coverage report saved to {coverage_file}")

    # Print summary
    log("\n── Coverage Summary ──────────────────────────────────────")
    success = sum(1 for r in all_results if r["status"] == "success")
    failed  = sum(1 for r in all_results if r["status"] not in ("success", "skipped"))
    log(f"  Pages scraped successfully : {success}/{len(all_results)}")
    log(f"  Pages failed               : {failed}/{len(all_results)}")
    log(f"  Total elements extracted   : {len(all_elements)}")
    for r in all_results:
        icon  = "[OK]" if r["status"] == "success" else "[SKIP]" if r["status"] == "skipped" else "[FAIL]"
        count = len(r.get("elements", []))
        log(f"  {icon} {r['page_name']:<25} {count} elements  [{r['status']}]")

    return all_results


async def scrape_page(page, route: dict, is_logged_in: bool) -> dict:
    path     = route["path"]
    name     = route["name"]
    full_url = BASE_URL + path

    log(f"Scraping: {name} ({full_url})")

    result = {
        "page_name":  name,
        "page_url":   full_url,
        "path":       path,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "status":     "pending",
        "elements":   [],
        "screenshot": None,
        "error":      None,
    }

    try:
        await page.goto(full_url, wait_until="commit", timeout=60000)
        await wait_for_page_stable(page)

        if "/login" in page.url and route["auth"]:
            log("  [WARN] Session expired, re-logging in...")
            success = await login(page)
            if not success:
                result["status"] = "auth_failed"
                result["error"]  = "Could not re-authenticate"
                return result
            await page.goto(full_url, wait_until="commit", timeout=60000)
            await wait_for_page_stable(page)

        screenshot_path = SCREENSHOT_DIR / f"{name}.png"
        await page.screenshot(path=str(screenshot_path), full_page=True)
        result["screenshot"] = str(screenshot_path)
        log(f"  [screenshot] Screenshot saved: {screenshot_path.name}")

        elements = await extract_elements(page, full_url, name)
        for el in elements:
            el["screenshot_path"] = str(screenshot_path)

        result["elements"] = elements
        result["status"]   = "success"
        log(f"  [OK] Extracted {len(elements)} elements")

    except PlaywrightTimeout:
        result["status"] = "timeout"
        result["error"]  = "Page load timed out"
        log(f"  [FAIL] Timeout on {name}")
    except Exception as e:
        result["status"] = "error"
        result["error"]  = str(e)
        log(f"  [FAIL] Error on {name}: {e}")

    return result


if __name__ == "__main__":
    asyncio.run(main())

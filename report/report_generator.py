"""
WaiverPro Compliance Report Generator
---------------------------------------
Reads the JSON compliance report and coverage report and produces a
human-readable Markdown report with citations, discrepancy details,
screenshot references, and coverage gaps.
"""

import json
from pathlib import Path
from datetime import datetime

DATA_DIR      = Path(__file__).parent.parent / "data"
REPORT_FILE   = DATA_DIR / "report" / "compliance_report.json"
COVERAGE_FILE = DATA_DIR / "extracted" / "coverage_report.json"
OUTPUT_FILE   = DATA_DIR / "report" / "COMPLIANCE_REPORT.md"


def generate_markdown(report: dict, coverage: dict) -> str:
    s   = report["summary"]
    now = datetime.fromisoformat(report["generated_at"]).strftime("%B %d, %Y %H:%M UTC")

    lines = [
        "# WaiverPro Compliance Report",
        f"**Generated:** {now}  ",
        f"**Tool:** Automated Brand Guidelines Compliance Agent  ",
        "",
        f"> [WARNING] **{report['disclaimer']}**",
        "",
        "---",
        "",
        "## Summary",
        "",
        f"| Metric | Count |",
        f"|--------|-------|",
        f"| Total rules checked | {s['total_rules_checked']} |",
        f"| [PASS] Compliant    | {s['compliant']} |",
        f"| [FAIL] Discrepancies | {s['discrepancies_found']} |",
        f"| [?] Uncertain       | {s['uncertain']} |",
        "",
        "---",
        "",
    ]

    # Coverage section (Fix 2)
    if coverage:
        total_el = coverage.get("total_elements", 0)
        lines += [
            "## Coverage Report",
            "",
            f"**Total elements extracted:** {total_el} across {coverage.get('total_pages', 0)} pages",
            "",
            "### Fully Covered Pages",
            "",
            "| Page | Elements Extracted |",
            "|------|--------------------|",
        ]
        for p in coverage.get("fully_covered", []):
            lines.append(f"| {p['page']} | {p['elements']} |")

        if coverage.get("partially_covered"):
            lines += [
                "",
                "### Partially Covered Pages",
                "",
                "| Page | Elements | Reason |",
                "|------|----------|--------|",
            ]
            for p in coverage.get("partially_covered", []):
                lines.append(f"| {p['page']} | {p['elements']} | {p['reason']} |")

        if coverage.get("not_covered"):
            lines += [
                "",
                "### Not Covered",
                "",
                "| Page | Status | Reason |",
                "|------|--------|--------|",
            ]
            for p in coverage.get("not_covered", []):
                lines.append(f"| {p['page']} | {p['status']} | {p.get('error', 'unknown')} |")

        if coverage.get("known_gaps"):
            lines += ["", "### Known Gaps & Limitations", ""]
            for gap in coverage["known_gaps"]:
                lines.append(f"- **{gap['area']}** — {gap['reason']}")

        lines += ["", "---", ""]

    # Discrepancies
    if report["discrepancies"]:
        lines += [
            "## [FAIL] Discrepancies Found",
            "",
            f"The following **{len(report['discrepancies'])} issues** were found where the live site deviates from the guidelines:",
            "",
        ]

        by_page: dict[str, list] = {}
        for d in report["discrepancies"]:
            by_page.setdefault(d["page_name"], []).append(d)

        for page_name, items in sorted(by_page.items()):
            lines += [f"### Page: `{page_name}`", ""]
            for i, d in enumerate(items, 1):
                screenshot    = d.get("screenshot_path")
                screenshot_note = f"`{Path(screenshot).name}`" if screenshot else "_(no screenshot)_"

                lines += [
                    f"#### Discrepancy {i}: {d['component_type']}",
                    "",
                    f"| Field | Value |",
                    f"|-------|-------|",
                    f"| **Expected** | `{d['expected_text_content']}` |",
                    f"| **Actual** | `{d['actual_text_content']}` |",
                    f"| **Guideline ref** | {d['guideline_reference']} |",
                    f"| **Component** | {d['component_type']} |",
                    f"| **Confidence** | {d.get('llm_confidence', 'n/a')} |",
                    f"| **Screenshot** | {screenshot_note} |",
                    "",
                    f"**Reason:** {d['discrepancy_reason']}",
                    "",
                ]
                if d.get("notes"):
                    lines.append(f"> [note] Notes: {d['notes']}")
                    lines.append("")
                lines.append("---")
                lines.append("")
    else:
        lines += [
            "## [PASS] No Discrepancies Found",
            "",
            "All checked rules passed.",
            "",
            "---",
            "",
        ]

    # Compliant items
    lines += [
        "## [PASS] Compliant Items",
        "",
        f"{len(report['compliant_items'])} rules passed. Sample of verified items:",
        "",
        "| Page | Component | Expected Text | Guideline |",
        "|------|-----------|---------------|-----------|",
    ]
    for c in report["compliant_items"][:25]:
        lines.append(
            f"| {c['page_name']} | {c['component_type']} | `{c['expected_text_content'][:40]}` | {c['guideline_reference'][:40]} |"
        )
    if len(report["compliant_items"]) > 25:
        lines.append(f"\n_...and {len(report['compliant_items']) - 25} more. See `compliance_report.json` for full list._")

    lines += [
        "",
        "---",
        "",
        "## Methodology",
        "",
        "This report was generated by a 4-stage automated pipeline:",
        "",
        "1. **PDF Parsing** — The official WaiverPro User Guidelines PDF was parsed into 121 structured, checkable rules using `pdfplumber`.",
        "2. **UI Extraction** — The live WaiverPro web application was scraped using `Playwright` (headless Chromium), capturing rendered UI elements and screenshots from all 13 pages plus the New Application modal.",
        "3. **Comparison Agent** — A two-pass comparison was performed:",
        "   - Pass 1: Rule-based exact/substring matching (fast, no LLM)",
        "   - Pass 2: Groq LLM (llama-3.3-70b) review for unmatched rules",
        "4. **Report Generation** — This Markdown report with citations, coverage analysis, and screenshot references.",
        "",
        "**Tools used:** Python, Playwright, pdfplumber, Groq API (llama-3.3-70b)",
        "",
        "**Why Groq over other LLM providers:**",
        "- Free tier with generous rate limits",
        "- Very fast inference via custom LPU hardware",
        "- OpenAI-compatible API — easy to swap models",
        "",
        "**Known limitations:**",
        "- Text-only compliance — visual styling not checked",
        "- Data-driven fields not checked (waiver IDs, counts, etc.)",
        "- Contact page dynamic content may require manual verification",
        "",
    ]

    return "\n".join(lines)


def main():
    if not REPORT_FILE.exists():
        print(f"ERROR: Report not found at {REPORT_FILE}")
        print("Run agent/compliance_agent.py first.")
        return

    with open(REPORT_FILE, encoding="utf-8") as f:
        report = json.load(f)

    coverage = {}
    if COVERAGE_FILE.exists():
        with open(COVERAGE_FILE, encoding="utf-8") as f:
            coverage = json.load(f)

    md = generate_markdown(report, coverage)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"[OK] Markdown report saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

"""
WaiverPro Compliance Agent
---------------------------
Compares extracted UI elements against guidelines rules using Groq API.

Design decisions:
- Uses structured prompting (not RAG/vector DB) because:
  * The guidelines are small enough to fit in context
  * Structured rule objects are more reliable than semantic search for exact text matching
  * Reduces hallucination risk by giving the model explicit expected vs actual pairs

- Two-pass approach:
  1. Rule-based exact matching (fast, no API call) for simple text comparisons
  2. LLM-based fuzzy matching for cases where exact match fails but semantics matter

- Every discrepancy includes a guideline citation and explanation

- Why Groq over Anthropic API:
  * Free tier available — no billing setup required
  * Very fast inference (runs on custom LPU hardware)
  * OpenAI-compatible API — easy to swap models later
  * llama-3.3-70b is capable enough for structured compliance checking

DISCLAIMER: This is an automated compliance check. It is not a substitute
for manual QA review. False positives may occur, especially for dynamic
content and data-driven fields.
"""

import json
import os
import re
from pathlib import Path
from datetime import datetime, timezone
from groq import Groq

# ── Config ────────────────────────────────────────────────────────────────────
DATA_DIR       = Path(__file__).parent.parent / "data"
RULES_FILE     = DATA_DIR / "guidelines" / "guidelines_rules.json"
ELEMENTS_FILE  = DATA_DIR / "extracted"  / "all_elements.json"
OUTPUT_DIR     = DATA_DIR / "report"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
GROQ_MODEL = "llama-3.3-70b-versatile"

# ── Helpers ───────────────────────────────────────────────────────────────────

def load_json(path: Path) -> list | dict:
    with open(path) as f:
        return json.load(f)


def normalize(text: str) -> str:
    """Lowercase and strip for fuzzy comparison."""
    return re.sub(r"\s+", " ", text or "").strip().lower()


def rule_based_match(actual: str, expected: str) -> bool:
    """
    Fast exact/substring check before calling the LLM.
    Returns True if the actual text satisfies the expected text.
    """
    a = normalize(actual)
    e = normalize(expected)
    return e in a or a == e


# ── Pass 1: Rule-based matching ───────────────────────────────────────────────

def match_rules_to_elements(rules: list, elements: list) -> list:
    """
    For each rule, find the best matching element on the correct page.
    Returns list of comparison results.
    """
    results = []

    # Group elements by page for faster lookup
    elements_by_page: dict[str, list] = {}
    for el in elements:
        page = el.get("page_name", "")
        elements_by_page.setdefault(page, [])
        elements_by_page[page].append(el)

    # Also group sidebar/header rules against all dashboard pages
    dashboard_elements = []
    for page_name, els in elements_by_page.items():
        if "dashboard" in page_name or page_name in [
            "my_applications", "facilities", "action_items",
            "user_management", "announcements", "settings",
            "faqs", "tickets", "contact"
        ]:
            dashboard_elements.extend(els)

    for rule in rules:
        page_name     = rule["page_name"]
        expected_text = rule["expected_text_content"]
        component     = rule["component_type"]
        section_ref   = rule["guideline_reference"]
        notes         = rule.get("notes", "")

        # Choose which elements pool to search
        if page_name in ("sidebar", "header"):
            candidate_elements = dashboard_elements
        else:
            candidate_elements = elements_by_page.get(page_name, [])

        if not candidate_elements:
            results.append({
                "rule":             rule,
                "matched_element":  None,
                "match_type":       "no_elements",
                "discrepancy_flag": True,
                "discrepancy_reason": f"No elements were extracted from '{page_name}' page. "
                                      f"This may indicate a scraping gap or a missing page.",
                "needs_llm_review": False,
            })
            continue

        # Try to find any element whose text matches
        matched = None
        for el in candidate_elements:
            actual = el.get("actual_text_content", "")
            if rule_based_match(actual, expected_text):
                matched = el
                break

        if matched:
            results.append({
                "rule":             rule,
                "matched_element":  matched,
                "match_type":       "exact",
                "discrepancy_flag": False,
                "discrepancy_reason": None,
                "needs_llm_review": False,
            })
        else:
            # No exact match — flag for LLM review
            # Collect top candidates by partial similarity for context
            candidates = []
            for el in candidate_elements:
                actual = el.get("actual_text_content", "")
                if actual and len(actual) > 2:
                    candidates.append(actual)

            # Deduplicate and limit
            seen = set()
            unique_candidates = []
            for c in candidates:
                nc = normalize(c)
                if nc not in seen:
                    seen.add(nc)
                    unique_candidates.append(c)

            results.append({
                "rule":             rule,
                "matched_element":  None,
                "match_type":       "no_match",
                "discrepancy_flag": None,  # TBD by LLM
                "discrepancy_reason": None,
                "needs_llm_review": True,
                "candidates":       unique_candidates[:30],  # top 30 for LLM context
            })

    return results


# ── Pass 2: LLM review of unmatched rules ─────────────────────────────────────

def llm_review_batch(unmatched: list) -> list:
    """
    Send unmatched rules to Claude in batches for intelligent review.
    Claude determines: is this a real discrepancy, or just a phrasing difference?
    """
    if not unmatched:
        return []

    reviewed = []

    for item in unmatched:
        rule       = item["rule"]
        candidates = item.get("candidates", [])

        expected   = rule["expected_text_content"]
        page       = rule["page_name"]
        section    = rule["guideline_reference"]
        comp_type  = rule["component_type"]
        notes      = rule.get("notes", "")

        candidates_text = "\n".join(f"  - {c}" for c in candidates[:20]) if candidates else "  (none found)"

        prompt = f"""You are a UI compliance checker for a healthcare web application called WaiverPro.

I am checking whether the live web application matches its official guidelines.

GUIDELINE RULE:
- Page: {page}
- Component type: {comp_type}
- Expected text: "{expected}"
- Guideline reference: {section}
- Notes: {notes}

ACTUAL TEXT FOUND on the '{page}' page (all extracted text elements):
{candidates_text}

TASK:
1. Determine if the expected text "{expected}" is present on the page in any form.
   - It might be present but slightly differently worded
   - It might be a clear mismatch (wrong text, missing element, or different label)
   - It might be genuinely absent

2. Return a JSON object (and ONLY the JSON object, no other text) with:
{{
  "discrepancy_flag": true or false,
  "match_found": "the actual text that matches, or null if none",
  "discrepancy_reason": "one clear sentence explaining the mismatch, or null if no discrepancy",
  "confidence": "high / medium / low"
}}

Rules:
- If the text is present but with minor formatting differences, set discrepancy_flag to false.
- If the text is clearly different or absent, set discrepancy_flag to true.
- Be specific in discrepancy_reason — cite both the expected and actual text.
- DISCLAIMER: This is automated — flag uncertain cases as discrepancy_flag true with low confidence."""

        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                max_tokens=400,
                messages=[{"role": "user", "content": prompt}]
            )
            raw = response.choices[0].message.content.strip()

            # Strip markdown code fences if present
            raw = re.sub(r"```json|```", "", raw).strip()
            verdict = json.loads(raw)

            item["discrepancy_flag"]   = verdict.get("discrepancy_flag", True)
            item["discrepancy_reason"] = verdict.get("discrepancy_reason")
            item["match_found"]        = verdict.get("match_found")
            item["llm_confidence"]     = verdict.get("confidence", "medium")
            item["needs_llm_review"]   = False

            if item["discrepancy_flag"] and verdict.get("match_found"):
                # Update matched element text for report
                item["matched_element"] = {
                    "actual_text_content": verdict["match_found"],
                    "page_name": page,
                }

        except Exception as e:
            item["discrepancy_flag"]   = True
            item["discrepancy_reason"] = f"LLM review failed: {e}. Manual review required."
            item["needs_llm_review"]   = True

        reviewed.append(item)

    return reviewed


# ── Build final report ────────────────────────────────────────────────────────

def build_report(results: list) -> dict:
    """Compile all comparison results into a structured report."""
    discrepancies = [r for r in results if r.get("discrepancy_flag") is True]
    compliant     = [r for r in results if r.get("discrepancy_flag") is False]
    uncertain     = [r for r in results if r.get("discrepancy_flag") is None]

    report = {
        "generated_at":       datetime.now(timezone.utc).isoformat(),
        "disclaimer":         (
            "AUTOMATED COMPLIANCE CHECK — This report is generated by an AI agent "
            "and is NOT a substitute for manual QA review. Results should be "
            "verified by a human reviewer before acting on them."
        ),
        "summary": {
            "total_rules_checked": len(results),
            "compliant":           len(compliant),
            "discrepancies_found": len(discrepancies),
            "uncertain":           len(uncertain),
            "coverage_note":       (
                "Rules with 'no_elements' match type indicate pages that could not "
                "be scraped — these require manual verification."
            ),
        },
        "discrepancies": [],
        "compliant_items": [],
    }

    for r in discrepancies:
        rule    = r["rule"]
        matched = r.get("matched_element") or {}
        report["discrepancies"].append({
            "page_name":             rule["page_name"],
            "component_type":        rule["component_type"],
            "expected_text_content": rule["expected_text_content"],
            "actual_text_content":   matched.get("actual_text_content", "NOT FOUND"),
            "guideline_reference":   rule["guideline_reference"],
            "discrepancy_reason":    r.get("discrepancy_reason", "Element not found on page"),
            "screenshot_path":       matched.get("screenshot_path"),
            "match_type":            r.get("match_type"),
            "llm_confidence":        r.get("llm_confidence", "n/a"),
            "notes":                 rule.get("notes", ""),
        })

    for r in compliant:
        rule    = r["rule"]
        matched = r.get("matched_element") or {}
        report["compliant_items"].append({
            "page_name":             rule["page_name"],
            "component_type":        rule["component_type"],
            "expected_text_content": rule["expected_text_content"],
            "actual_text_content":   matched.get("actual_text_content", ""),
            "guideline_reference":   rule["guideline_reference"],
        })

    return report


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("WaiverPro Compliance Agent")
    print("=" * 60)

    # Load data
    if not RULES_FILE.exists():
        print(f"ERROR: Rules file not found at {RULES_FILE}")
        print("Run parser/pdf_parser.py first.")
        return

    if not ELEMENTS_FILE.exists():
        print(f"ERROR: Elements file not found at {ELEMENTS_FILE}")
        print("Run scraper/scraper.py first.")
        return

    rules    = load_json(RULES_FILE)
    elements = load_json(ELEMENTS_FILE)

    print(f"Loaded {len(rules)} rules and {len(elements)} UI elements")

    # Pass 1: Rule-based matching
    print("\nPass 1: Rule-based matching...")
    results = match_rules_to_elements(rules, elements)

    exact_matches = sum(1 for r in results if r["match_type"] == "exact")
    needs_llm     = sum(1 for r in results if r.get("needs_llm_review"))
    no_elements   = sum(1 for r in results if r["match_type"] == "no_elements")

    print(f"  ✓ Exact matches  : {exact_matches}")
    print(f"  ? Needs LLM      : {needs_llm}")
    print(f"  ✗ No elements    : {no_elements}")

    # Pass 2: LLM review
    if needs_llm > 0:
        print(f"\nPass 2: LLM review of {needs_llm} unmatched rules...")
        unmatched = [r for r in results if r.get("needs_llm_review")]
        reviewed  = llm_review_batch(unmatched)

        # Merge back
        reviewed_map = {id(r): r for r in reviewed}
        results = [reviewed_map.get(id(r), r) for r in results]

    # Build report
    report = build_report(results)

    # Save
    report_file  = OUTPUT_DIR / "compliance_report.json"
    details_file = OUTPUT_DIR / "full_comparison.json"

    with open(report_file, "w") as f:
        json.dump(report, f, indent=2)

    with open(details_file, "w") as f:
        json.dump(results, f, indent=2, default=str)

    # Print summary
    s = report["summary"]
    print(f"\n── Results ───────────────────────────────────────────────")
    print(f"  Total rules checked  : {s['total_rules_checked']}")
    print(f"  Compliant            : {s['compliant']}")
    print(f"  Discrepancies found  : {s['discrepancies_found']}")
    print(f"  Uncertain            : {s['uncertain']}")
    print(f"\n  Report saved to: {report_file}")

    if report["discrepancies"]:
        print(f"\n── Discrepancies ─────────────────────────────────────────")
        for d in report["discrepancies"]:
            print(f"\n  PAGE    : {d['page_name']}")
            print(f"  TYPE    : {d['component_type']}")
            print(f"  EXPECTED: {d['expected_text_content']}")
            print(f"  ACTUAL  : {d['actual_text_content']}")
            print(f"  REASON  : {d['discrepancy_reason']}")
            print(f"  REF     : {d['guideline_reference']}")


if __name__ == "__main__":
    main()

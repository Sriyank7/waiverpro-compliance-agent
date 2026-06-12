"""
WaiverPro Compliance Agent — Full Pipeline Runner
---------------------------------------------------
Runs all 4 stages in sequence:
  1. Parse PDF guidelines       → 121 structured rules
  2. Scrape live application    → UI elements + screenshots
  3. Run compliance agent       → discrepancy detection
  4. Generate report            → COMPLIANCE_REPORT.md

Usage:
  python run_all.py

Requirements:
  - GROQ_API_KEY environment variable set
  - WaiverPro-User-Guidelines.pdf in project root
  - Dependencies installed (see README)
"""

import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).parent

STAGES = [
    {
        "name":   "Stage 1 — PDF Parser",
        "script": BASE / "parser" / "pdf_parser.py",
        "desc":   "Parsing guidelines PDF into structured rules...",
    },
    {
        "name":   "Stage 2 — UI Scraper",
        "script": BASE / "scraper" / "scraper.py",
        "desc":   "Scraping live WaiverPro application...",
    },
    {
        "name":   "Stage 3 — Compliance Agent",
        "script": BASE / "agent" / "compliance_agent.py",
        "desc":   "Running AI compliance comparison...",
    },
    {
        "name":   "Stage 4 — Report Generator",
        "script": BASE / "report" / "report_generator.py",
        "desc":   "Generating final compliance report...",
    },
]


def run_stage(stage: dict) -> bool:
    print(f"\n{'='*60}")
    print(f"  {stage['name']}")
    print(f"  {stage['desc']}")
    print(f"{'='*60}")

    start = time.time()
    result = subprocess.run(
        [sys.executable, str(stage["script"])],
        capture_output=False,
    )
    elapsed = round(time.time() - start, 1)

    if result.returncode == 0:
        print(f"\n  [OK] {stage['name']} completed in {elapsed}s")
        return True
    else:
        print(f"\n  [FAIL] {stage['name']} failed after {elapsed}s")
        print(f"  Check output above for details.")
        return False


def main():
    print("\n" + "="*60)
    print("  WaiverPro Brand Guidelines Compliance Agent")
    print(f"  Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)

    # Check API key
    import os
    if not os.environ.get("GROQ_API_KEY"):
        print("\n  [WARN] GROQ_API_KEY not set in environment.")
        print("  Stage 3 (Compliance Agent) will fail without it.")
        print("  Set it with: set GROQ_API_KEY=your_key_here\n")

    # Check PDF exists
    pdf = BASE / "WaiverPro-User-Guidelines.pdf"
    if not pdf.exists():
        print(f"\n  [FAIL] Guidelines PDF not found at {pdf}")
        print("  Please place WaiverPro-User-Guidelines.pdf in the project root.")
        sys.exit(1)

    results = []
    for stage in STAGES:
        success = run_stage(stage)
        results.append((stage["name"], success))
        if not success:
            print(f"\n  Pipeline stopped at {stage['name']}.")
            print("  Fix the error above and re-run.")
            break

    # Final summary
    print(f"\n{'='*60}")
    print("  Pipeline Summary")
    print(f"{'='*60}")
    for name, success in results:
        icon = "[OK]  " if success else "[FAIL]"
        print(f"  {icon}  {name}")

    all_passed = all(s for _, s in results)
    if all_passed:
        report = BASE / "data" / "report" / "COMPLIANCE_REPORT.md"
        print(f"\n  [OK] All stages completed successfully!")
        print(f"  Report: {report}")
    else:
        print(f"\n  [FAIL] Pipeline did not complete fully.")

    print("="*60 + "\n")


if __name__ == "__main__":
    main()

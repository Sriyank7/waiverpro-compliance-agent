# WaiverPro Brand Guidelines Compliance Agent

An automated system that verifies whether the live WaiverPro web application conforms to its official User Guidelines PDF.

---

## How It Works

The system runs a 4-stage pipeline:

```
PDF Guidelines  →  Structured Rules  →  Live UI Extraction  →  AI Comparison  →  Report
```

| Stage | Script | Description |
|-------|--------|-------------|
| 1. Parse | `parser/pdf_parser.py` | Reads the guidelines PDF → 121 checkable rules |
| 2. Scrape | `scraper/scraper.py` | Visits the live app with Playwright → UI elements + screenshots |
| 3. Compare | `agent/compliance_agent.py` | Two-pass matching (exact + LLM) → discrepancy flags |
| 4. Report | `report/report_generator.py` | Generates `COMPLIANCE_REPORT.md` with citations |

---

## Setup

```bash
# 1. Install Python dependencies
pip install playwright pdfplumber anthropic python-dotenv rich

# 2. Install Playwright browser
python -m playwright install chromium

# 3. Set your Groq API key (free at console.groq.com)
set GROQ_API_KEY=your_key_here        # Windows
export GROQ_API_KEY=your_key_here     # Mac/Linux

# 4. Place the guidelines PDF in the project root
# File: WaiverPro-User-Guidelines.pdf
```

---

## Running the Pipeline

```bash
# Step 1 — Parse the guidelines PDF
python parser/pdf_parser.py

# Step 2 — Scrape the live application
python scraper/scraper.py

# Step 3 — Run the compliance agent
python agent/compliance_agent.py

# Step 4 — Generate the markdown report
python report/report_generator.py
```

---

## Output Files

```
data/
  guidelines/
    guidelines_rules.json     ← 121 structured rules from the PDF
    guidelines_pages.json     ← Raw text per PDF page
  extracted/
    extracted_ui.json         ← Full page-by-page extraction results
    all_elements.json         ← Flat list of all UI elements
  screenshots/
    landing.png               ← One screenshot per page
    login.png
    my_applications.png
    ... (13 pages total)
  report/
    compliance_report.json    ← Structured report with all results
    full_comparison.json      ← Detailed comparison with matched elements
    COMPLIANCE_REPORT.md      ← Human-readable final report
logs/
  scraper.log                 ← Detailed scraper run log
```

---

## Architectural Decisions

### Why Playwright over Selenium?
The live app is a modern React SPA that renders content dynamically via JavaScript. Selenium requires additional setup (WebDriverWait, explicit waits) and has less reliable auto-waiting. Playwright was chosen because:
- Built-in auto-wait for network idle and element visibility
- Native screenshot API with full-page support
- Cleaner Python async API
- Better SPA handling out of the box

**Trade-off accepted:** Playwright requires a ~150MB Chromium binary. Acceptable for this use case.

### Why structured prompting over RAG/vector DB?
The guidelines PDF is small enough (~27 pages, 121 checkable rules) to process directly. A vector database (e.g. ChromaDB) adds infrastructure complexity with minimal benefit at this scale. The structured rule objects are also more reliable for exact text compliance checks than semantic similarity search, which can surface irrelevant passages.

**Trade-off accepted:** For a significantly larger guidelines document (hundreds of pages), RAG would be the better choice.

### Why a two-pass comparison?
- **Pass 1 (rule-based):** Exact substring matching is fast, free, and reliable for simple text checks. No API call needed.
- **Pass 2 (LLM):** Only unmatched rules go to Claude, reducing API cost and latency. The LLM handles phrasing variations, context-dependent matches, and ambiguous cases.

### Why pdfplumber over PyMuPDF?
pdfplumber provides layout-aware text extraction that respects reading order. PyMuPDF is faster but less structured. For a guidelines document with clear sections, pdfplumber produced cleaner text with less post-processing required.

---

## Known Limitations

1. **Dynamic modal content** — The New Waiver Application panel (Section 6) opens as an overlay on click and has no dedicated URL. Capturing it requires a simulated click, which was implemented but may not always render fully on slow connections.

2. **Text-only compliance** — The agent checks text content only. Visual compliance (colors, fonts, spacing, iconography) is not verified. A full visual regression tool like Percy or Chromatic would be needed for that.

3. **Data-driven fields** — Fields that show live account data (e.g. specific Waiver IDs, facility names, counts) are not checked since these legitimately differ per account.

4. **IP allowlist** — The live app may restrict access by IP. If running from a restricted environment, the scraper will receive a block page. Run locally in that case.

5. **SPA navigation** — Some dashboard sub-pages (e.g. individual application detail pages) are not covered as they require specific data IDs to navigate to.

---

## What I Would Improve Next

- **Visual compliance checking** — Use screenshot diffing or a vision model to flag layout/color/font deviations
- **Interactive element capture** — Simulate clicks to open modals, dropdowns, and tooltips
- **Scheduled re-runs** — Wrap in a cron job or GitHub Action to re-check the live site daily
- **Better chunking for the PDF parser** — Use an LLM to extract rules directly from PDF text rather than manually encoding them, making it resilient to guideline document changes
- **CI integration** — Output a machine-readable SARIF or JUnit XML report for integration with QA pipelines

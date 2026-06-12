# WaiverPro Compliance Agent — Project Documentation & Learning Guide

---

## Part 1: What This Project Is and Why It Matters

### The Problem We Solved

Large software companies maintain official documentation — user guides, design specs, brand guidelines — that describe exactly how their product should look and behave. But as products evolve, the live application often drifts from the documentation. Buttons get renamed, contact details change, navigation items shift. Catching these manually is slow and expensive.

This project builds an **automated agent** that:
1. Reads the official guidelines document
2. Visits the live application
3. Compares the two automatically
4. Produces a report of every mismatch with citations

This is a real problem that real companies pay real engineers to solve.

---

## Part 2: The 4 Things They Are Evaluating You On

The assignment PDF explicitly lists 4 evaluation criteria. Here is what each one actually means and how this project demonstrates it:

---

### Criterion 1: Communication Skills

**What they mean:**
They want to see that you can explain *why* you made decisions, not just *what* you did. Any developer can write code. Few can clearly explain the trade-offs behind every choice.

**How this project demonstrates it:**
- Every file starts with a docstring explaining what it does and why
- The README has explicit sections: "Why Playwright over Selenium", "Why Groq over other LLMs", "Known Limitations"
- The coverage report explicitly documents what was missed and why
- Discrepancy reasons are human-readable, not just boolean flags

**What to say if asked:**
> "I documented every architectural decision as I made it — not after. The README explains why I chose Playwright, why I used structured prompting instead of RAG, and honestly what the system can't do. I think being clear about limitations is more valuable than pretending the system is perfect."

---

### Criterion 2: Ability to Leverage Modern LLMs

**What they mean:**
They don't want you to reinvent things from scratch. They want to see that you used AI tools intelligently — to reason, plan, and handle the hard parts — rather than brute-forcing everything manually.

**How this project demonstrates it:**
- The comparison agent uses Groq's LLM for Pass 2 — the fuzzy matching cases that rule-based logic can't handle
- The two-pass approach is itself an LLM-smart design: use cheap exact matching first, only call the LLM when needed
- The prompt is carefully structured to get back JSON, not free text — showing you understand how to engineer reliable LLM outputs
- Claude was used throughout to help design, debug, and refine the system

**What to say if asked:**
> "I used LLMs in two ways — as a tool during development to help design the architecture and debug issues, and as a component inside the system itself for the fuzzy comparison pass. The key engineering decision was to not call the LLM for every rule — only the 12 that exact matching couldn't resolve. That reduced cost and latency significantly."

---

### Criterion 3: Fearlessness in Approaching Non-Trivial Problems

**What they mean:**
The problem is deliberately large and ambiguous. They want to see that you didn't freeze, didn't wait for perfect clarity, and broke the problem down into manageable pieces.

**How this project demonstrates it:**
- You started building before all information was available (no PDF initially)
- The problem was broken into 4 clear stages with defined inputs/outputs
- When the scraper returned 0 elements (JS rendering issue), the problem was diagnosed and fixed
- When the modal had no URL (New Application panel), a click-simulation approach was designed
- When Windows encoding broke the logs, it was fixed immediately

**What to say if asked:**
> "The hardest part was the New Application modal — it has no URL, it only exists when you click a button. I could have just noted it as a gap and moved on. Instead I built a click-simulation approach using Playwright. It's not perfect — if the button selector ever changes, it breaks — but I documented that honestly in the coverage report."

---

### Criterion 4: Engineering Judgment and Decision Making

**What they mean:**
They want to see that you chose tools deliberately, simplified where appropriate, and showed end-to-end ownership of the problem.

**How this project demonstrates it:**

| Decision | What was chosen | Why |
|----------|----------------|-----|
| Browser automation | Playwright | Better SPA handling, built-in auto-wait, cleaner API than Selenium |
| PDF parsing | pdfplumber | Layout-aware extraction, better for structured documents than PyMuPDF |
| LLM provider | Groq (llama-3.3-70b) | Free tier, fast inference, no billing setup needed |
| Comparison strategy | Two-pass (exact + LLM) | Reduces API calls, faster, more reliable for simple matches |
| Vector DB | Not used | Guidelines are small enough for direct structured prompting; RAG adds complexity without benefit at this scale |

---

## Part 3: The Technical Concepts You Should Understand

### What is Playwright?

Playwright is a browser automation library. It controls a real browser (Chrome in our case) programmatically — clicking buttons, filling forms, navigating pages, taking screenshots — all from Python code.

**Why we needed it:**
The WaiverPro app is a React Single Page Application (SPA). This means when you visit the URL, the server sends almost empty HTML. The actual content (buttons, text, tables) is created by JavaScript running in the browser. A simple HTTP request (like `requests.get(url)`) would only get the empty HTML shell.

Playwright solves this by running a real browser, waiting for JavaScript to execute, and then letting us read the fully rendered page.

**Key concept — networkidle:**
We wait for `networkidle` which means "no network requests for 500ms". This is a signal that the JavaScript has finished loading data and rendering the UI.

---

### What is a Headless Browser?

A "headless" browser is a real browser (with a full JavaScript engine) that runs without a visible window. It behaves exactly like Chrome when you use it normally, but there's no screen. This is how automated testing and scraping tools work in production.

---

### What is an Agentic Pipeline?

An "agent" in AI means a system that takes actions in a loop based on observations. Our pipeline is agentic because:

1. It **observes** — reads the PDF rules and scrapes the live UI
2. It **reasons** — compares each rule against what it found
3. It **acts** — flags discrepancies and generates citations
4. It **reports** — produces a structured output

The LLM (Groq/llama) is used in the reasoning step — it decides whether a near-match is a real discrepancy or just a phrasing variation.

---

### What is RAG (Retrieval Augmented Generation)?

RAG is a technique where instead of relying on the LLM's training data, you first **retrieve** relevant information from a database, then pass it to the LLM as context.

**Why we didn't use it:**
The guidelines PDF is only 27 pages with 121 rules. It's small enough to fit directly in the LLM's context window. RAG adds infrastructure (a vector database, embedding models) that is only worth the complexity when your knowledge base is large (hundreds of documents).

If this project needed to check against 500+ pages of guidelines across multiple documents, RAG would be the right choice.

---

### What is Structured Prompting?

Instead of asking the LLM a free-form question, we ask it to return a specific JSON structure:

```json
{
  "discrepancy_flag": true,
  "match_found": null,
  "discrepancy_reason": "Expected 'support@waiverpro.com' but found 'support@waiver-pro.org'",
  "confidence": "high"
}
```

This makes the output reliable and machine-readable. The agent can then programmatically read `discrepancy_flag` without trying to parse natural language.

---

### What is a Two-Pass Comparison?

**Pass 1 — Rule-based (no LLM):**
Check if the expected text appears anywhere on the page using simple string matching. Fast, free, reliable for exact matches.

**Pass 2 — LLM-based:**
Only for rules that didn't match in Pass 1. Send the rule + all page text to the LLM and ask it to decide. Handles cases like "Members" vs "Member (4)" where exact matching fails but the meaning is close.

**Why this matters:**
Calling the LLM for all 121 rules would be wasteful and slow. By using exact matching first, we only needed the LLM for 12 rules — a 90% reduction in API calls.

---

## Part 4: The Discrepancies We Found and What They Mean

### Real Discrepancies (Actual Bugs)

**1. Support email mismatch (Contact page)**
- Guidelines say: `support@waiverpro.com`
- Live site shows: `support@waiver-pro.org`
- This is a real content bug — the wrong email is displayed to users

**2. "Members" tab label (User Management)**
- Guidelines say: `Members`
- Live site shows: `Member (4)` (count appended)
- Minor — the count is dynamic data, but the base label changed

### Scraping Gaps (Not Necessarily Bugs)

**3. New Application modal (6 rules)**
- The panel opens as a JS overlay — no dedicated URL
- Captured via click simulation but may have missed some elements
- Needs manual verification

**4. Landing page filter buttons (3 rules)**
- Only 8 elements extracted from landing page
- Dynamic waiver program cards rendered slowly
- Needs a longer wait or scroll trigger

**5. Contact page details (phone, address, hours)**
- These may be rendered inside a component that wasn't captured
- Could be a scraping gap rather than a real bug
- Requires manual verification against the live site

---

## Part 5: What to Say in the Interview

**"Walk me through your architecture"**
> "The system has 4 stages. First I parse the guidelines PDF into 121 structured rules using pdfplumber. Then Playwright scrapes the live app — all 13 pages plus the New Application modal which required click simulation. Then a comparison agent does two passes — exact matching first, then Groq LLM for the fuzzy cases. Finally a report generator produces a cited Markdown report."

**"Why Playwright and not Selenium?"**
> "The app is a React SPA — the content is rendered by JavaScript after page load. Playwright has better built-in auto-waiting for dynamic content, a cleaner async Python API, and native screenshot support. Selenium would have worked but required more manual wait configuration."

**"Why not use RAG?"**
> "The guidelines are 27 pages — small enough to handle with direct structured prompting. RAG adds a vector database and embedding pipeline which only pays off at scale. I noted in the README that for a larger document set, RAG would be the right choice."

**"What would you improve?"**
> "Four things. Visual compliance checking — the agent only checks text, not colors or layout. Better modal capture — the New Application panel needs more robust click detection. Scheduled re-runs — wrap this in a GitHub Action to run nightly. And a proper test suite for the comparison logic."

**"What didn't work?"**
> "The contact page scraper didn't capture the phone number, address, and business hours — they're in a component that needs scrolling or a different selector strategy. I flagged these explicitly in the coverage report rather than silently missing them."

---

## Part 6: Key Things to Learn Next

Based on what this assignment tests, these are the areas worth investing time in:

1. **Python async/await** — Playwright uses async Python. Understanding `async def`, `await`, and `asyncio.run()` is essential.

2. **DOM and CSS selectors** — Understanding how `h1`, `button`, `[class*='nav']` selectors work will help you write better scrapers.

3. **LLM prompt engineering** — Learn how to write prompts that reliably return structured JSON. This is one of the most valuable skills in AI engineering right now.

4. **REST APIs** — The Groq API uses the same pattern as most AI APIs. Understanding how to make authenticated HTTP requests and parse JSON responses is foundational.

5. **Git and GitHub** — Version control is non-negotiable in any engineering role.

6. **System design thinking** — Practice breaking any problem into stages with defined inputs and outputs before writing code.

---

*This document was written to help you understand not just what was built, but why every decision was made — so you can speak to it confidently in any technical conversation.*

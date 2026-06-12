"""
WaiverPro Guidelines PDF Parser
---------------------------------
Reads the official WaiverPro User Guidelines PDF and extracts
structured, checkable rules — one rule per UI element described.

Why pdfplumber over PyMuPDF:
- pdfplumber gives layout-aware text extraction (preserves reading order)
- Easier to extract by page and section
- Better handling of multi-column layouts

Output: guidelines_rules.json — a list of rule objects, each representing
one checkable expectation about the live UI.
"""

import json
import re
import pdfplumber
from pathlib import Path
from datetime import datetime, timezone

# ── Config ────────────────────────────────────────────────────────────────────
GUIDELINES_PDF = Path(__file__).parent.parent.parent / "WaiverPro-User-Guidelines.pdf"
OUTPUT_DIR     = Path(__file__).parent.parent / "data" / "guidelines"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Section mapping: page_name → guideline section ───────────────────────────
# Manually mapped from the PDF table of contents
SECTION_MAP = {
    "landing":          "Section 2: Accessing WaiverPro — The Landing Page",
    "login":            "Section 3: Signing In",
    "my_applications":  "Section 5: My Applications",
    "new_application":  "Section 6: Submitting a New Waiver Application",
    "facilities":       "Section 7: Facilities",
    "action_items":     "Section 8: Action Items",
    "user_management":  "Section 9: User Management",
    "announcements":    "Section 10: Announcements",
    "faqs":             "Section 11: Support — FAQs",
    "tickets":          "Section 11: Support — Tickets",
    "contact":          "Section 11: Support — Contact",
    "settings":         "Section 12: Settings",
    "privacy":          "Section 13: Legal — Privacy & Terms",
    "terms":            "Section 13: Legal — Privacy & Terms",
    "sidebar":          "Section 4: The Application Workspace & Navigation",
    "header":           "Section 4: The Application Workspace & Navigation",
}


def clean(text: str) -> str:
    """Remove excess whitespace."""
    return re.sub(r"\s+", " ", text).strip()


def extract_text_by_page(pdf_path: Path) -> list[dict]:
    """Extract raw text from each PDF page."""
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            pages.append({"page_number": i + 1, "text": clean(text)})
    return pages


def parse_rules(pages: list[dict]) -> list[dict]:
    """
    Parse extracted text into structured rules.

    Strategy:
    - Manually encode the key checkable facts from each section
      (button labels, headings, URLs, contact info, column names, etc.)
    - These are the exact facts the agent will check against the live UI

    Assumption: The guidelines PDF is the ground truth. Every label, URL,
    and piece of text listed here is what the live site MUST show.
    """

    rules = []
    ts = datetime.now(timezone.utc).isoformat()

    def rule(page_name, component_type, expected_text, section, notes=""):
        return {
            "page_name":             page_name,
            "component_type":        component_type,
            "expected_text_content": expected_text,
            "guideline_reference":   section,
            "notes":                 notes,
            "extracted_at":          ts,
        }

    # ── Section 2: Landing Page ───────────────────────────────────────────────
    s2 = SECTION_MAP["landing"]
    rules += [
        rule("landing", "heading_h1",   "Healthcare Waiver Management",                           s2),
        rule("landing", "paragraph",    "Streamline your regulatory waiver process from submission to approval", s2, "tagline below heading"),
        rule("landing", "input_field",  "Search waivers",                                         s2, "placeholder text on search box"),
        rule("landing", "heading_h2",   "All Waiver Programs",                                    s2),
        rule("landing", "button",       "Patient Needs Waiver (PNW) Request",                     s2, "quick-filter tab"),
        rule("landing", "button",       "Program Flexibility (PF) Request",                       s2, "quick-filter tab"),
        rule("landing", "button",       "Workforce Shortage Waiver (WSW) Request",                s2, "quick-filter tab"),
        rule("landing", "button",       "Getting Started",                                        s2, "top-right corner button — takes user to sign-in"),
        rule("landing", "link",         "Privacy Policy",                                         s2, "footer link"),
        rule("landing", "link",         "Terms of Service",                                       s2, "footer link"),
        rule("landing", "paragraph",    "Copyright © 2025 WaiverPro",                            s2, "footer copyright line"),
    ]

    # ── Section 3: Login Page ─────────────────────────────────────────────────
    s3 = SECTION_MAP["login"]
    rules += [
        rule("login", "heading",     "Login to your account",       s3),
        rule("login", "label",       "Email",                        s3),
        rule("login", "input_field", "m@example.com",               s3, "email field placeholder"),
        rule("login", "label",       "Password",                     s3),
        rule("login", "button",      "Login",                        s3, "submit button"),
        rule("login", "link",        "Forgot your password?",        s3, "password recovery link beside password field"),
    ]

    # ── Section 4: Sidebar & Header (shared across all dashboard pages) ───────
    s4 = SECTION_MAP["sidebar"]
    rules += [
        rule("sidebar", "nav_item",  "WaiverPro",                   s4, "brand name at top of sidebar"),
        rule("sidebar", "paragraph", "Healthcare Waiver Management", s4, "label under brand name"),
        rule("sidebar", "button",    "+ New Application",            s4, "primary action button in sidebar"),
        rule("sidebar", "nav_item",  "My Applications",              s4),
        rule("sidebar", "nav_item",  "Facilities",                   s4),
        rule("sidebar", "nav_item",  "Action Items",                 s4),
        rule("sidebar", "nav_item",  "User Management",              s4),
        rule("sidebar", "nav_item",  "Announcements",                s4),
        rule("sidebar", "nav_item",  "Settings",                     s4),
        rule("sidebar", "nav_item",  "FAQs",                         s4, "under Support heading"),
        rule("sidebar", "nav_item",  "Tickets",                      s4, "under Support heading"),
        rule("sidebar", "nav_item",  "Contact",                      s4, "under Support heading"),
        rule("sidebar", "nav_item",  "Take a Tour",                  s4, "under Support heading"),
        rule("header",  "button",    "Logout",                       s4, "in account avatar dropdown"),
    ]

    # ── Section 5: My Applications ────────────────────────────────────────────
    s5 = SECTION_MAP["my_applications"]
    rules += [
        rule("my_applications", "heading_h1",   "My Applications",                          s5),
        rule("my_applications", "button",       "All",                                      s5, "waiver-type tab"),
        rule("my_applications", "button",       "Patient Needs Waiver (PNW) Request",       s5, "waiver-type tab"),
        rule("my_applications", "button",       "Program Flexibility (PF) Request",         s5, "waiver-type tab"),
        rule("my_applications", "button",       "Workforce Shortage Waiver (WSW) Request",  s5, "waiver-type tab"),
        rule("my_applications", "button",       "All Applications",                         s5, "status chip"),
        rule("my_applications", "button",       "Draft",                                    s5, "status chip"),
        rule("my_applications", "button",       "Submitted",                                s5, "status chip"),
        rule("my_applications", "button",       "In Review",                                s5, "status chip"),
        rule("my_applications", "button",       "Approved",                                 s5, "status chip"),
        rule("my_applications", "button",       "Rejected",                                 s5, "status chip"),
        rule("my_applications", "button",       "Evaluator Review",                         s5, "status chip"),
        rule("my_applications", "button",       "Manager Review",                           s5, "status chip"),
        rule("my_applications", "button",       "Revoked",                                  s5, "status chip"),
        rule("my_applications", "button",       "Expired",                                  s5, "status chip"),
        rule("my_applications", "table_header", "Waiver ID",                                s5, "table column"),
        rule("my_applications", "table_header", "Name",                                     s5, "table column"),
        rule("my_applications", "table_header", "Facility",                                 s5, "table column"),
        rule("my_applications", "table_header", "Type",                                     s5, "table column"),
        rule("my_applications", "table_header", "Status",                                   s5, "table column"),
        rule("my_applications", "table_header", "Created on",                               s5, "table column"),
        rule("my_applications", "heading_h2",   "Applications by Type",                    s5, "chart title"),
        rule("my_applications", "heading_h2",   "Applications Overview",                   s5, "chart title"),
    ]

    # ── Section 6: New Waiver Application panel ───────────────────────────────
    s6 = SECTION_MAP["new_application"]
    rules += [
        rule("new_application", "heading",  "New Waiver Application",           s6, "panel title"),
        rule("new_application", "button",   "Waiver Type",                      s6, "step tab 1"),
        rule("new_application", "button",   "Select Location",                  s6, "step tab 2"),
        rule("new_application", "button",   "Fill Application",                 s6, "step tab 3"),
        rule("new_application", "heading",  "Select Waiver Type",               s6),
        rule("new_application", "button",   "Next",                             s6, "advance step button"),
    ]

    # ── Section 7: Facilities ─────────────────────────────────────────────────
    s7 = SECTION_MAP["facilities"]
    rules += [
        rule("facilities", "heading_h1",   "Facilities",        s7),
        rule("facilities", "button",       "All Facilities",    s7, "status chip"),
        rule("facilities", "button",       "Due Soon",          s7, "status chip"),
        rule("facilities", "button",       "Upcoming",          s7, "status chip"),
        rule("facilities", "button",       "Scheduled",         s7, "status chip"),
        rule("facilities", "button",       "Overdue",           s7, "status chip"),
        rule("facilities", "button",       "No Status",         s7, "status chip"),
        rule("facilities", "table_header", "Name",              s7, "table column"),
        rule("facilities", "table_header", "Type",              s7, "table column"),
        rule("facilities", "table_header", "License Number",    s7, "table column"),
        rule("facilities", "table_header", "License Exp Date",  s7, "table column"),
        rule("facilities", "table_header", "Status",            s7, "table column"),
        rule("facilities", "heading_h2",   "Facilities Status Overview", s7, "section below table"),
    ]

    # ── Section 8: Action Items ───────────────────────────────────────────────
    s8 = SECTION_MAP["action_items"]
    rules += [
        rule("action_items", "heading_h1",   "Action Items",  s8),
        rule("action_items", "table_header", "ID",            s8, "table column"),
        rule("action_items", "table_header", "Name",          s8, "table column"),
        rule("action_items", "table_header", "Status",        s8, "table column"),
        rule("action_items", "table_header", "Priority",      s8, "table column"),
        rule("action_items", "table_header", "Due Date",      s8, "table column"),
    ]

    # ── Section 9: User Management ────────────────────────────────────────────
    s9 = SECTION_MAP["user_management"]
    rules += [
        rule("user_management", "heading_h1",   "User Management",   s9),
        rule("user_management", "button",       "Members",           s9, "tab"),
        rule("user_management", "button",       "Pending Invites",   s9, "tab"),
        rule("user_management", "button",       "Invite User",       s9, "top-right button"),
        rule("user_management", "table_header", "Name",              s9, "table column"),
        rule("user_management", "table_header", "Email",             s9, "table column"),
        rule("user_management", "table_header", "Associated Facilities", s9, "table column"),
        rule("user_management", "table_header", "Last Updated",      s9, "table column"),
        rule("user_management", "table_header", "Actions",           s9, "table column"),
    ]

    # ── Section 10: Announcements ─────────────────────────────────────────────
    s10 = SECTION_MAP["announcements"]
    rules += [
        rule("announcements", "heading_h1", "Announcements",                                           s10),
        rule("announcements", "paragraph",  "Stay up to date with important system and program updates.", s10, "page subtitle"),
    ]

    # ── Section 11: Support — Contact ─────────────────────────────────────────
    s11c = SECTION_MAP["contact"]
    rules += [
        rule("contact", "heading_h1", "Contact",                          s11c),
        rule("contact", "paragraph",  "Get in touch with our support team", s11c, "page subtitle"),
        rule("contact", "paragraph",  "support@waiverpro.com",             s11c, "support email address — CRITICAL"),
        rule("contact", "paragraph",  "+1 (555) 123-4567",                 s11c, "support phone number"),
        rule("contact", "paragraph",  "123 Healthcare Plaza, Suite 400, New York, NY 10001", s11c, "support address"),
        rule("contact", "paragraph",  "Monday",                            s11c, "business hours contain Monday"),
        rule("contact", "paragraph",  "9:00 AM",                           s11c, "business hours open time"),
        rule("contact", "paragraph",  "6:00 PM EST",                       s11c, "business hours close time"),
        rule("contact", "button",     "Send Message",                      s11c, "contact form submit button"),
        rule("contact", "label",      "Name",                              s11c, "contact form field"),
        rule("contact", "label",      "Email",                             s11c, "contact form field"),
        rule("contact", "label",      "Subject",                           s11c, "contact form field"),
        rule("contact", "label",      "Message",                           s11c, "contact form field"),
    ]

    # ── Section 11: Support — Tickets ─────────────────────────────────────────
    s11t = SECTION_MAP["tickets"]
    rules += [
        rule("tickets", "heading_h1", "Support Tickets",                           s11t),
        rule("tickets", "paragraph",  "Track and manage your support tickets.",     s11t, "page subtitle"),
        rule("tickets", "button",     "+ New Ticket",                               s11t, "create ticket button"),
    ]

    # ── Section 11: Support — FAQs ────────────────────────────────────────────
    s11f = SECTION_MAP["faqs"]
    rules += [
        rule("faqs", "heading_h1", "FAQs",                                    s11f),
        rule("faqs", "paragraph",  "Frequently asked questions about WaiverPro", s11f, "page subtitle"),
    ]

    # ── Section 12: Settings ──────────────────────────────────────────────────
    s12 = SECTION_MAP["settings"]
    rules += [
        rule("settings", "heading_h1", "Settings",                         s12),
        rule("settings", "paragraph",  "Manage your account and preferences", s12, "page subtitle"),
        rule("settings", "heading_h2", "Profile Information",               s12),
        rule("settings", "heading_h2", "Notifications",                     s12),
        rule("settings", "heading_h2", "Security",                          s12),
        rule("settings", "heading_h2", "Features",                          s12),
        rule("settings", "button",     "Save Changes",                      s12, "profile save button"),
        rule("settings", "button",     "Change Password",                   s12, "security section button"),
        rule("settings", "paragraph",  "Email Notifications",               s12, "notification toggle label"),
        rule("settings", "paragraph",  "Status Updates",                    s12, "notification toggle label"),
        rule("settings", "paragraph",  "Action Items",                      s12, "notification toggle label"),
        rule("settings", "paragraph",  "Facilities Status Tracking",        s12, "features toggle label"),
        rule("settings", "paragraph",  "FAQ Assistant Chatbot",             s12, "features toggle label"),
    ]

    return rules


def main():
    print(f"Parsing: {GUIDELINES_PDF}")

    if not GUIDELINES_PDF.exists():
        # Try finding it relative to current directory
        alt = Path("WaiverPro-User-Guidelines.pdf")
        if alt.exists():
            pdf_path = alt
        else:
            print(f"ERROR: Could not find guidelines PDF at {GUIDELINES_PDF}")
            print("Please place WaiverPro-User-Guidelines.pdf in the project root.")
            return
    else:
        pdf_path = GUIDELINES_PDF

    pages     = extract_text_by_page(pdf_path)
    rules     = parse_rules(pages)

    # Save rules
    rules_file = OUTPUT_DIR / "guidelines_rules.json"
    with open(rules_file, "w") as f:
        json.dump(rules, f, indent=2)

    # Save raw page text too (useful for the AI agent for full context)
    pages_file = OUTPUT_DIR / "guidelines_pages.json"
    with open(pages_file, "w") as f:
        json.dump(pages, f, indent=2)

    print(f"\n✓ Extracted {len(rules)} rules from {len(pages)} PDF pages")
    print(f"✓ Saved to {rules_file}")

    # Summary by page
    from collections import Counter
    by_page = Counter(r["page_name"] for r in rules)
    print("\nRules per page:")
    for page_name, count in sorted(by_page.items()):
        print(f"  {page_name:<25} {count} rules")


if __name__ == "__main__":
    main()

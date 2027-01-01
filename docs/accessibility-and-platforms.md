# Accessibility and Platform Notes

Checked 25 Dec 2026 by automated tests and manual code review, with HTML print layout and redaction checklist added 1 Jan 2027. This is not a formal accessibility audit.

HTML report:

* Language attribute, title, viewport, skip link, main landmark, heading order, table caption and scoped headers.
* Contents list with in page anchors, a scannable summary of key metrics, and category share bars that repeat the table text values, so no meaning is carried by colour or bar length alone.
* No scripts, no external assets, inline style only. The file works offline.
* Dark mode colour scheme, forced colours support, visible focus outlines, and visible text contrast by design.
* Print layout: black on white even in dark mode, contents and skip link hidden, table header repeats on each page, and sections, list items and rows avoid breaking across pages where the browser supports it.
* A redaction checklist with labelled checkboxes to work through before sharing or printing the report for someone else. Redaction is pattern based and is not a guarantee.
* Repeated previews are text, redacted and truncated. Long words and long source names wrap instead of overflowing.
* Remaining risk: screen reader and keyboard testing with external users is still needed, and print layout is checked by tests on the generated markup and style rules, not by printing from every browser.

CLI:

* Help lists every command, input types, price config rule and privacy rule.
* Errors go to standard error with exit code 2 for usage and input errors, exit code 1 for budget failure, exit code 0 for success.
* Paths use Python pathlib. Tests cover spaces and Unicode in file names, nested output directories and refusal to overwrite the transcript or write through a symlink.
* Windows and macOS are not directly tested in this environment. Code avoids shell specific paths, uses UTF 8 with replacement on redact input, and writes UTF 8 output. CI matrix should test Linux, macOS and Windows once workflow push is unblocked.

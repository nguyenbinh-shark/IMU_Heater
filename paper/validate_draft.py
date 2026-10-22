"""Audit manuscript/build artifacts and save a report under paper/notes/."""
from pathlib import Path
import hashlib
import json
import re
import sys

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
issues = []
abstract_words = len((PAPER / "sections/00_abstract.tex").read_text(encoding="utf-8").split())
print("Abstract:", abstract_words, "source words (limit 200)")
if abstract_words > 200:
    issues.append("Abstract exceeds 200 source words")
sections = sorted((PAPER / "sections").glob("*.tex"))
sources = [PAPER / "main.tex", PAPER / "generated/macros.tex", *sections]
text = "\n".join(p.read_text(encoding="utf-8") for p in sources)
bib = (PAPER / "refs.bib").read_text(encoding="utf-8")
notes = (PAPER / "notes/related_work.md").read_text(encoding="utf-8")
keys = set(re.findall(r"@\w+\s*\{\s*([^,]+)", bib))
cited = {k.strip() for group in re.findall(r"\\cite\w*\*?(?:\[[^\]]*\])*\{([^}]+)\}", text) for k in group.split(",")}
for key in sorted(cited - keys):
    issues.append("Missing bibliography key: " + key)
for key in sorted(keys):
    if key not in notes:
        issues.append("Missing verification note: " + key)
for p in sections:
    for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = re.split(r"(?<!\\)%", line)[0]
        # Layout fractions are style, not reported measurements.
        line = re.sub(r"(?:width|height)=\d*\.\d+\\(?:textwidth|linewidth|columnwidth)", "", line)
        if re.search(r"(?<![\w/])\d+\.\d+", line):
            issues.append(f"Numeric quantity outside generated macro: {p.name}:{lineno}: {line.strip()}")
log_path = PAPER / "main.log"
if log_path.exists():
    log = log_path.read_text(encoding="utf-8", errors="replace")
    for marker in ("undefined references", "undefined citations", "Citation `", "! LaTeX Error", "! Undefined control sequence", "Overfull \\hbox", "Overfull \\vbox"):
        if marker in log:
            issues.append("Build log requires review: " + marker)
else:
    issues.append("No main.log; compile the manuscript first")
manifest = json.loads((PAPER / "generated/provenance.json").read_text(encoding="utf-8"))
context_drift = []
for name, expected in manifest["sources"].items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
        issues.append("Simulation source changed since macros were generated: " + name)
for name, expected in manifest.get("context_sources", {}).items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
        context_drift.append(name)
if context_drift:
    print("NOTE: live source context changed after the frozen results snapshot:", ", ".join(context_drift))
print(f"Sources: {len(sections)} sections; {len(cited)} cited keys; {len(keys)} bibliography entries")
pages = None
try:
    import fitz
    doc = fitz.open(PAPER / "main.pdf")
    pages = len(doc)
    pdf_text = "\n".join(page.get_text() for page in doc)
    print(f"PDF: {len(doc)} pages; {len(pdf_text.split())} words including captions, references and placeholders")
    if "TBD" not in pdf_text:
        issues.append("Expected visible TBD placeholders were not found in PDF")
except Exception as exc:
    issues.append("PDF read failed: " + str(exc))
for issue in issues:
    print("FAIL:", issue)
if not issues:
    print("PASS: citation coverage, numeric-macro checks, build log and source hashes")
report = {
    "status": "pass" if not issues else "fail", "issues": issues,
    "pdf_pages": pages, "abstract_source_words": abstract_words,
    "cited_keys": sorted(cited), "bibliography_entries": len(keys),
    "pdf_sha256": hashlib.sha256((PAPER / "main.pdf").read_bytes()).hexdigest() if (PAPER / "main.pdf").exists() else None,
    "source_provenance": "generated/provenance.json",
    "live_context_changes_since_snapshot": context_drift,
    "scope": "Draft validation only; does not validate hardware results or complete outstanding author decisions.",
}
(PAPER / "notes/validation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
sys.exit(bool(issues))

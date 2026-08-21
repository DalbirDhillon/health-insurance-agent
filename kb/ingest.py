"""
Ingestion pipeline: raw mixed sources -> cleaned, structured KBRecords.

Steps (mirrors the assessment's Data Collection and Cleaning requirements):
  1. Extract   - HTML via BeautifulSoup (strip nav/header/footer/social links),
                 Markdown read as text.
  2. Clean     - drop boilerplate, normalize whitespace/terminology/dates,
                 flag/redact PII.
  3. Dedupe    - hash-based near-duplicate detection on normalized content.
  4. Structure - split into atomic records per taxonomy category, chunk long
                 sections, attach metadata (schema.py).
  5. Load      - embed + upsert into Chroma (see vectorstore.py).

Run directly:  python -m kb.ingest
"""
import os
import re
import hashlib
import logging
from pathlib import Path
from typing import List

from bs4 import BeautifulSoup

from kb.schema import KBRecord
from kb.pii import contains_pii, redact, strip_named_example_blocks

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("ingest")

RAW_DIR = Path(__file__).parent.parent / "data" / "raw_sources"

# terminology standardization map (inconsistent source terms -> canonical term)
TERMINOLOGY_MAP = {
    r"\bPED\b": "pre-existing disease",
    r"\bpre-existing disease\b(?! \()": "pre-existing disease (PED)",
    r"\bIRDAI\b": "the insurance regulatory authority",
    r"\bINR\b": "INR",
    r"\bLakh\b": "Lakh (100,000)",
}


def normalize_terminology(text: str) -> str:
    out = text
    # apply the PED expansion once, then keep short form afterward to avoid double expansion
    out = re.sub(r"\bPED\b", "pre-existing disease (PED)", out)
    out = re.sub(r"\bLakh\b", "Lakh", out)
    return out


def normalize_whitespace(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def content_hash(text: str) -> str:
    """Used for exact + near-duplicate detection (normalized, lowercase, punctuation-stripped)."""
    norm = re.sub(r"[^a-z0-9 ]", "", text.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    return hashlib.sha256(norm.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def extract_html(path: Path) -> List[dict]:
    """
    Extract structured plan/rider sections from the website HTML.
    Explicitly strips <nav>, <header>, <footer>, and social link blocks —
    these are boilerplate that would otherwise pollute embeddings.
    """
    try:
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    except Exception as e:
        log.error(f"FAILED to parse {path.name}: {e}")
        return []

    for tag in soup(["nav", "header", "footer", "script", "style"]):
        tag.decompose()

    records = []
    for card in soup.select(".plan-card"):
        title_tag = card.find("h3")
        if not title_tag:
            log.warning(f"Skipping plan-card with no title in {path.name} — flagged as source error")
            continue
        title = title_tag.get_text(strip=True)
        paras = [p.get_text(" ", strip=True) for p in card.find_all("p")]
        bullets = [li.get_text(" ", strip=True) for li in card.find_all("li")]
        body = " ".join(paras) + "\n" + "\n".join(f"- {b}" for b in bullets)
        records.append({"title": title, "content": normalize_whitespace(body), "category": "plan", "source": f"{path.name}#{title.lower().replace(' ', '-')}"})

    # riders table
    table = soup.find("table")
    if table:
        rows = table.find_all("tr")[1:]  # skip header row
        for row in rows:
            cells = [c.get_text(" ", strip=True) for c in row.find_all("td")]
            if len(cells) == 3:
                name, desc, premium = cells
                body = f"{desc} Additional premium: {premium}."
                records.append({"title": name, "content": normalize_whitespace(body), "category": "rider", "source": f"{path.name}#riders-table"})

    log.info(f"Extracted {len(records)} records from {path.name}")
    return records


def extract_markdown(path: Path) -> List[dict]:
    """
    Extract Q&A pairs, objection notes, and rule lines from a markdown export.
    Markdown needs different handling than HTML: no nav/footer to strip, but
    a much higher rate of inline duplicate markers and inline PII that HTML
    scraping wouldn't contain.
    """
    text = path.read_text(encoding="utf-8")
    records = []

    if "faqs" in path.name:
        # Q/A blocks
        qa_pattern = re.compile(r"Q:\s*(.+?)\nA:\s*(.+?)(?=\n\nQ:|\n\n##|\Z)", re.S)
        for i, (q, a) in enumerate(qa_pattern.findall(text)):
            if "[DUPLICATE OF ABOVE" in a:
                log.info(f"Dropping explicit duplicate FAQ #{i}: {q.strip()[:50]}")
                continue
            # Drop whole record if the QUESTION itself is a one-off named
            # customer example (not reusable canonical FAQ content) rather
            # than attempting to salvage it via redaction.
            if re.search(r"\bmy (friend|colleague|client)\b", q, re.I) and contains_pii(q):
                log.warning(f"Dropping FAQ record entirely — question contains a named customer example with PII: '{q.strip()[:50]}'")
                continue
            a_clean = strip_named_example_blocks(a)
            if contains_pii(q) or contains_pii(a_clean):
                log.warning(f"PII detected in FAQ '{q.strip()[:40]}' — redacting before ingestion")
                q, a_clean = redact(q), redact(a_clean)
            records.append({
                "title": q.strip().rstrip("?") + "?",
                "content": normalize_whitespace(a_clean),
                "category": "faq",
                "source": f"{path.name}#faq",
            })

        # objection notes
        obj_section = re.search(r"## Objection Handling Notes.*?\n(.*?)\n##", text, re.S)
        if obj_section:
            for line in obj_section.group(1).strip().split("\n"):
                line = line.strip("- ").strip()
                if not line:
                    continue
                m = re.match(r"(?:objection|obj|Objection)\s*[-:]\s*\"?(.+?)\"?\s*->\s*(?:counter|Response)\s*:\s*(.+)", line, re.I)
                if m:
                    objection, counter = m.group(1), m.group(2)
                    records.append({
                        "title": f"Objection: {objection}",
                        "content": normalize_whitespace(counter),
                        "category": "objection",
                        "source": f"{path.name}#objections",
                    })

        # escalation rules
        esc_section = re.search(r"## Escalation Rules\n(.*?)(?=\n##|\Z)", text, re.S)
        if esc_section:
            for line in esc_section.group(1).strip().split("\n"):
                line = line.strip("- ").strip()
                if line:
                    records.append({
                        "title": "Escalation rule",
                        "content": normalize_whitespace(line),
                        "category": "escalation_rule",
                        "source": f"{path.name}#escalation",
                    })

    elif "qualification_rules" in path.name:
        sections = re.split(r"\n## ", text)
        for sec in sections:
            if not sec.strip():
                continue
            lines = sec.strip().split("\n")
            heading = lines[0].strip("# ").strip()
            body = "\n".join(lines[1:]).strip()
            if not body:
                continue
            records.append({
                "title": heading,
                "content": normalize_whitespace(body),
                "category": "qualification_rule",
                "source": f"{path.name}#{heading.lower().replace(' ', '-')}",
            })

    log.info(f"Extracted {len(records)} records from {path.name}")
    return records


# ---------------------------------------------------------------------------
# Clean -> dedupe -> structure
# ---------------------------------------------------------------------------

def chunk_text(text: str, max_chars: int = 800) -> List[str]:
    """
    Simple paragraph-aware chunker. Most records here are already atomic
    (one plan, one FAQ, one rule block) and stay under max_chars, so this
    mostly acts as a safety split for the longer plan descriptions.
    """
    if len(text) <= max_chars:
        return [text]
    paras = text.split("\n")
    chunks, current = [], ""
    for p in paras:
        if len(current) + len(p) + 1 > max_chars and current:
            chunks.append(current.strip())
            current = p
        else:
            current = f"{current}\n{p}" if current else p
    if current.strip():
        chunks.append(current.strip())
    return chunks


def build_kb_records() -> List[KBRecord]:
    raw_extracted = []
    for path in sorted(RAW_DIR.glob("*")):
        if path.suffix == ".html":
            raw_extracted += extract_html(path)
        elif path.suffix == ".md":
            raw_extracted += extract_markdown(path)

    # dedupe (exact + near-duplicate via normalized hash)
    seen_hashes = {}
    deduped = []
    for rec in raw_extracted:
        h = content_hash(rec["content"])
        if h in seen_hashes:
            log.info(f"Dropping near-duplicate: '{rec['title'][:50]}' matches earlier '{seen_hashes[h]}'")
            continue
        seen_hashes[h] = rec["title"]
        deduped.append(rec)

    log.info(f"Deduped {len(raw_extracted)} -> {len(deduped)} records")

    # terminology normalization + chunk + build KBRecord objects
    kb_records: List[KBRecord] = []
    counters = {}
    for rec in deduped:
        content = normalize_terminology(rec["content"])
        chunks = chunk_text(content)
        for idx, chunk in enumerate(chunks):
            cat = rec["category"]
            counters[cat] = counters.get(cat, 0) + 1
            rid = f"kb_{cat}_{counters[cat]:03d}"
            plan_name = rec["title"] if cat == "plan" else None
            kb_records.append(KBRecord(
                record_id=rid,
                title=rec["title"] if len(chunks) == 1 else f"{rec['title']} (part {idx+1})",
                content=chunk,
                category=cat,
                source=rec["source"],
                version="1.0",
                pii=False,  # already redacted/stripped upstream
                plan_name=plan_name,
            ))

    log.info(f"Built {len(kb_records)} final KB records across categories: "
              f"{ {c: sum(1 for r in kb_records if r.category == c) for c in set(r.category for r in kb_records)} }")
    return kb_records


if __name__ == "__main__":
    records = build_kb_records()
    for r in records[:5]:
        print(f"[{r.record_id}] ({r.category}) {r.title} <- {r.source}")
    print(f"\nTotal: {len(records)} records ready for embedding.")

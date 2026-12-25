"""Create a cleaner, topic-prioritized manifest from MedlinePlus Medical Test pages.

Only pages under https://medlineplus.gov/lab-tests/ are collected. The script
keeps the complete catalogue available, but puts OneHealthNet cardiometabolic
and related investigations first so a small sample is useful for QA.

Raw response bytes are passed to BeautifulSoup so HTML charset declarations
are honored. Common site-wide US government banners/navigation are excluded.
The output is reference material only; it does not create medical rules.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

INDEX_URL = "https://medlineplus.gov/lab-tests/"
BASE_HOST = "medlineplus.gov"
SOURCE_POLICY_URL = "https://medlineplus.gov/about/using/usingcontent/"
USER_AGENT = "OneHealthNet-ClinicalKnowledgeIndexer/1.1 (contact: project administrator)"
MAX_CHUNK_CHARS = 2200

# Prioritize this project’s seven cardiometabolic disease areas in small QA
# samples; this does NOT exclude any catalogue pages from a full download.
PRIORITY_TERMS = (
    "diabetes", "a1c", "hba1c", "hemoglobin a1c", "blood glucose", "glucose test",
    "cholesterol", "lipid", "triglyceride", "hdl", "ldl",
    "creatinine", "glomerular filtration", "egfr", "gfr test", "kidney function",
    "kidney test", "microalbumin", "albumin creatinine", "urine albumin",
    "protein in urine", "urinalysis", "bun", "blood urea nitrogen",
    "liver function", "alt blood", "ast test", "alkaline phosphatase", "bilirubin",
    "electrolyte", "sodium blood", "potassium blood", "chloride blood", "calcium blood",
    "blood pressure", "electrocardiogram", "ecg", "ekg", "troponin", "natriuretic peptide",
    "bnp", "nt-probnp", "stress test", "complete blood count", "platelet",
)

BOILERPLATE_MARKERS = (
    "official websites use .gov",
    "a .gov website belongs to an official government organization",
    "a lock ( lock locked padlock icon )",
    "safely connected to the .gov website",
    "an official website of the united states government",
    "share this page",
    "print this page",
)


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _is_boilerplate(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in BOILERPLATE_MARKERS)


def _priority_score(label: str, url: str) -> int:
    haystack = f"{label} {urlparse(url).path}".replace("-", " ").replace("_", " ").casefold()
    score = 0
    for term in PRIORITY_TERMS:
        if term in haystack:
            # Stronger weighting for explicit test names than generic terms.
            score += 3 if len(term) > 8 else 1
    return score


def extract_test_urls(index_html: str | bytes) -> list[str]:
    soup = BeautifulSoup(index_html, "html.parser")
    container = soup.find("main") or soup.find(id="main") or soup.body or soup
    discovered: dict[str, tuple[str, int]] = {}
    for anchor in container.find_all("a", href=True):
        url = urljoin(INDEX_URL, anchor["href"])
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() not in {BASE_HOST, "www." + BASE_HOST}:
            continue
        path = parsed.path.rstrip("/")
        if not path.startswith("/lab-tests/"):
            continue
        canonical = "https://medlineplus.gov" + path + "/"
        label = _clean_text(anchor.get_text(" ", strip=True))
        score = _priority_score(label, canonical)
        if canonical not in discovered or score > discovered[canonical][1]:
            discovered[canonical] = (label, score)

    # Higher relevance first, then stable alphabetical order. The full list is
    # retained; --max-pages simply takes the first N after prioritization.
    return sorted(discovered, key=lambda url: (-discovered[url][1], url))


def extract_page_chunks(page_html: str | bytes, page_url: str) -> tuple[str, list[dict[str, str]]]:
    # BeautifulSoup decodes bytes using the page's declared charset and
    # UnicodeDammit fallback detection. Passing response.text can preserve a
    # wrongly-decoded string (e.g. â€™) and make the corruption permanent.
    soup = BeautifulSoup(page_html, "html.parser")
    title_node = soup.find("h1")
    title = _clean_text(title_node.get_text(" ", strip=True) if title_node else "Medical test")
    container = soup.find("main") or soup.find(id="main") or soup.find(id="main-content") or soup.body or soup

    for node in container.select(
        "nav, footer, header, script, style, noscript, form, aside, "
        "[aria-label='breadcrumb'], [role='navigation'], [role='banner'], "
        "[role='contentinfo'], .usa-banner, .usa-header, .usa-footer, "
        ".site-banner, .site-header, .site-footer, #official-website-banner"
    ):
        node.decompose()

    # Remove page-wide government identity/connection notices, which some
    # versions of the page place inside the main element rather than <header>.
    for node in list(container.find_all(["div", "section", "p", "li"])):
        value = _clean_text(node.get_text(" ", strip=True))
        if _is_boilerplate(value) and node.parent is not None:
            node.decompose()

    chunks: list[dict[str, str]] = []
    current_heading = title
    current_parts: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current_parts, current_len
        text = _clean_text(" ".join(current_parts))
        if len(text) >= 80 and not _is_boilerplate(text):
            chunks.append({
                "section_title": f"{title} — {current_heading}"[:240],
                "page_reference": page_url,
                "language": "en",
                "excerpt_text": text,
            })
        current_parts = []
        current_len = 0

    for node in container.find_all(["h2", "h3", "h4", "p", "li", "td", "th"]):
        # Avoid duplicating paragraph text that is already included in its
        # parent list/table cell.
        if node.name in {"p", "li", "td", "th"} and node.find_parent(["li", "td", "th"]):
            continue
        if node.name in {"h2", "h3", "h4"}:
            flush()
            heading = _clean_text(node.get_text(" ", strip=True))
            if heading:
                current_heading = heading
            continue
        value = _clean_text(node.get_text(" ", strip=True))
        if len(value) < 25 or _is_boilerplate(value) or value.casefold() in {"print", "share", "subscribe"}:
            continue
        if current_len and current_len + len(value) > MAX_CHUNK_CHARS:
            flush()
        current_parts.append(value)
        current_len += len(value)
    flush()
    return title, chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Download MedlinePlus Medical Test reference passages into a review manifest.")
    parser.add_argument("--output", default="clinical_knowledge/medlineplus_tests_manifest.json")
    parser.add_argument("--max-pages", type=int, default=1000)
    parser.add_argument("--delay-seconds", type=float, default=0.5)
    parser.add_argument("--timeout-seconds", type=int, default=25)
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 2000:
        raise SystemExit("--max-pages must be between 1 and 2000")
    if args.delay_seconds < 0.25 or args.delay_seconds > 10:
        raise SystemExit("--delay-seconds must be between 0.25 and 10")

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        response = session.get(INDEX_URL, timeout=args.timeout_seconds)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise SystemExit(f"Could not reach MedlinePlus ({type(exc).__name__}). Check this computer's internet connection and retry. No manifest was written.") from exc
    urls = extract_test_urls(response.content)[:args.max_pages]
    if not urls:
        raise SystemExit("No medical-test article links were discovered. Check the index page structure before proceeding.")

    all_excerpts: list[dict[str, str]] = []
    failures: list[dict[str, str]] = []
    for index, url in enumerate(urls, start=1):
        try:
            page = session.get(url, timeout=args.timeout_seconds)
            page.raise_for_status()
            title, chunks = extract_page_chunks(page.content, url)
            if not chunks:
                failures.append({"url": url, "reason": "No readable article text found"})
            else:
                all_excerpts.extend(chunks)
            print(f"[{index}/{len(urls)}] {title}: {len(chunks)} sections")
        except Exception as exc:  # Report page-specific failures without hiding them.
            failures.append({"url": url, "reason": type(exc).__name__})
            print(f"[{index}/{len(urls)}] FAILED {url}: {type(exc).__name__}")
        time.sleep(args.delay_seconds)

    if not all_excerpts:
        raise SystemExit("No article excerpts were extracted. No manifest was written.")

    today = date.today().isoformat()
    manifest = {
        "source": {
            "source_code": f"NLM-MEDLINEPLUS-MEDICAL-TESTS-{date.today().strftime('%Y%m%d')}",
            "title": "MedlinePlus Medical Tests",
            "issuing_organization": "U.S. National Library of Medicine (National Institutes of Health)",
            "version": f"Retrieved {today}; verify source pages before every production refresh",
            "jurisdiction": "GLOBAL",
            "source_url": INDEX_URL,
            "license_note": "MedlinePlus identifies Medical Test information in English and Spanish as public domain. This manifest collects only /lab-tests/ pages; excludes A.D.A.M. Medical Encyclopedia, drug monographs, third-party images and unrelated content. Attribution required: Source: MedlinePlus, National Library of Medicine.",
            "reuse_permission_status": "authorized",
            "permission_reference": SOURCE_POLICY_URL + "#public-domain-medical-test-information",
        },
        "excerpts": all_excerpts,
        "recommendations": [],
        "download_report": {
            "index_url": INDEX_URL,
            "retrieved_date": today,
            "article_urls_discovered": len(urls),
            "excerpts_created": len(all_excerpts),
            "failed_pages": failures,
            "ordering": "OneHealthNet cardiometabolic relevance priority, then URL",
            "note": "Reference material only. No tests, referrals, diagnoses or treatment rules were generated. Imports remain pending review.",
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nManifest created: {output.resolve()}")
    print(f"Articles discovered: {len(urls)} | Excerpts: {len(all_excerpts)} | Failed: {len(failures)}")
    print("Ordering: OneHealthNet cardiometabolic relevance first; remaining catalogue pages follow.")
    print("Next: inspect the manifest; do not import until extraction quality is acceptable.")


if __name__ == "__main__":
    main()

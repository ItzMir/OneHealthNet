"""Import a PDF as pending excerpts only after explicit reuse authorization.
No OCR is performed. Extracted chunks must be manually reviewed. This tool
does NOT author clinical rules or approve any content.
"""
from __future__ import annotations
import argparse, hashlib, re
from pathlib import Path
import pdfplumber
from sqlalchemy import select
from .db.models import GuidelineExcerpt, GuidelineSource
from .db.session import SessionLocal


def chunks_for_page(text: str, max_chars: int = 1100, overlap: int = 160):
    text=re.sub(r"\s+", " ", (text or "")).strip()
    if not text: return []
    out=[]; start=0
    while start < len(text):
        end=min(start+max_chars,len(text))
        if end < len(text):
            boundary=max(text.rfind(". ",start,end),text.rfind("; ",start,end),text.rfind("? ",start,end),text.rfind("! ",start,end))
            if boundary > start + max_chars//2: end=boundary+1
        piece=text[start:end].strip()
        if piece: out.append(piece)
        if end >= len(text): break
        start=max(end-overlap,start+1)
    return out


def main():
    p=argparse.ArgumentParser()
    p.add_argument("pdf")
    p.add_argument("--source-code",required=True)
    p.add_argument("--title",required=True)
    p.add_argument("--organization",required=True)
    p.add_argument("--version",required=True)
    p.add_argument("--jurisdiction",required=True,choices=["BD","GLOBAL","INTL"])
    p.add_argument("--source-url",required=True)
    p.add_argument("--language",default="en")
    p.add_argument("--license-note",required=True)
    p.add_argument("--permission-reference",required=True,help="License identifier or written-permission document/reference; not a free-text guess.")
    p.add_argument("--commercial-use-confirmed",action="store_true",help="Explicitly confirm that text reuse, storage and commercial use are permitted for this exact PDF/version.")
    p.add_argument("--max-chars",type=int,default=1100)
    args=p.parse_args()
    file=Path(args.pdf).resolve()
    if not file.is_file(): raise SystemExit(f"PDF not found: {file}")
    if not args.commercial_use_confirmed:
        raise SystemExit("Refusing import. Confirm documented permission for text extraction, storage, redistribution to users and commercial use with --commercial-use-confirmed.")
    permission_reference=args.permission_reference.strip()
    if len(permission_reference)<6 or permission_reference.lower().startswith(("replace","pending","unknown","tbd")) or len(args.license_note.strip())<10:
        raise SystemExit("Provide a real license identifier or written-permission reference and a specific license note; placeholders are rejected.")
    if args.max_chars<400 or args.max_chars>1800: raise SystemExit("--max-chars must be 400..1800")
    page_chunks=[]
    with pdfplumber.open(file) as pdf:
        for index,page in enumerate(pdf.pages, start=1):
            page_text=page.extract_text() or ""
            for chunk in chunks_for_page(page_text,args.max_chars):
                page_chunks.append((index,chunk))
    if not page_chunks: raise SystemExit("No text layer extracted. Scanned/OCR PDFs are not handled by this importer; prepare reviewed text manually.")
    checksum=hashlib.sha256(file.read_bytes()).hexdigest()
    with SessionLocal() as db:
        source=db.scalar(select(GuidelineSource).where(GuidelineSource.source_code==args.source_code))
        if source is None:
            source=GuidelineSource(source_code=args.source_code,title=args.title,issuing_organization=args.organization,
                version=args.version,jurisdiction=args.jurisdiction,source_url=args.source_url,
                license_note=f"{args.license_note}; PDF sha256={checksum}",
                reuse_permission_status="authorized",permission_reference=permission_reference,
                review_status="pending_review")
            db.add(source); db.flush()
        else:
            if source.review_status=="approved": raise SystemExit("Source already approved; use a new source_code for a new edition.")
            if source.reuse_permission_status!="authorized" or source.permission_reference!=permission_reference:
                raise SystemExit("Existing source rights record differs. Create a new source code/version after rights review.")
        created=0
        for page,chunk in page_chunks:
            digest=hashlib.sha256(chunk.encode("utf-8")).hexdigest()
            exists=db.scalar(select(GuidelineExcerpt.id).where(GuidelineExcerpt.guideline_source_id==source.id,GuidelineExcerpt.checksum_sha256==digest))
            if exists: continue
            db.add(GuidelineExcerpt(guideline_source_id=source.id,section_title=None,page_reference=str(page),
                language=args.language,excerpt_text=chunk,checksum_sha256=digest,review_status="pending_review"))
            created+=1
        db.commit()
        print(f"Imported {created} new chunks as pending review from {len(page_chunks)} extracted chunks.")
        print(f"Source={source.source_code}; rights=authorized (recorded); source_review={source.review_status}")
        print("Review text and references, and confirm reuse scope before approving. No rules or patient suggestions were created.")

if __name__=="__main__": main()

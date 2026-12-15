"""Create multilingual-E5 vectors for imported guideline excerpts.
Run after rights-cleared excerpts have been imported. Embeddings are stored as
JSON arrays in SQLite/PostgreSQL; for large corpora move to pgvector later.
"""
from __future__ import annotations
import argparse
from sqlalchemy import select
from .core.config import get_settings
from .db.models import GuidelineExcerpt
from .db.session import SessionLocal


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--include-pending", action="store_true", help="Embed pending excerpts for later clinician review; they remain unretrievable until approved.")
    args=parser.parse_args()
    if args.batch_size < 1 or args.batch_size > 128:
        raise SystemExit("--batch-size must be between 1 and 128")
    settings=get_settings()
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise SystemExit("sentence-transformers is optional. Install it with: pip install -r requirements-rag-shap.txt") from exc
    model=SentenceTransformer(settings.RAG_EMBEDDING_MODEL)
    with SessionLocal() as db:
        stmt=select(GuidelineExcerpt).where(GuidelineExcerpt.embedding_json.is_(None))
        if not args.include_pending:
            stmt=stmt.where(GuidelineExcerpt.review_status == "approved")
        rows=db.scalars(stmt.order_by(GuidelineExcerpt.created_at)).all()
        total=len(rows)
        for start in range(0,total,args.batch_size):
            batch=rows[start:start+args.batch_size]
            texts=["passage: " + " ".join(filter(None,[r.section_title or "",r.excerpt_text])) for r in batch]
            vectors=model.encode(texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
            for row, vector in zip(batch,vectors):
                row.embedding_json=[float(x) for x in vector]
                row.embedding_model=settings.RAG_EMBEDDING_MODEL
            db.commit()
            print(f"Embedded {min(start+len(batch),total)}/{total}")
        print(f"Done. Model={settings.RAG_EMBEDDING_MODEL}; embeddings created={total}")
        print("Note: only approved source + excerpt + rule records are retrievable.")

if __name__ == "__main__": main()

"""Create multilingual-E5 vectors only for excerpts with authorized source rights.

Pending-review excerpts may be embedded for staging with --include-pending,
but no embedding changes approval state or makes content retrievable.
"""
from __future__ import annotations

import argparse

from sqlalchemy import or_, select

from .core.config import get_settings
from .db.models import GuidelineExcerpt, GuidelineSource
from .db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument(
        "--include-pending", action="store_true",
        help="Create staging vectors for pending excerpts; source rights must still be authorized.",
    )
    parser.add_argument(
        "--rebuild", action="store_true",
        help="Recompute vectors for eligible excerpts even if a vector already exists.",
    )
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 128:
        raise SystemExit("--batch-size must be between 1 and 128")

    settings = get_settings()
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise SystemExit(
            "sentence-transformers is optional. Install it with: "
            "pip install -r requirements-rag-shap.txt"
        ) from exc

    model = SentenceTransformer(settings.RAG_EMBEDDING_MODEL)
    with SessionLocal() as db:
        statement = (
            select(GuidelineExcerpt)
            .join(GuidelineSource, GuidelineSource.id == GuidelineExcerpt.guideline_source_id)
            .where(GuidelineSource.reuse_permission_status == "authorized")
        )
        if args.include_pending:
            statement = statement.where(GuidelineExcerpt.review_status.in_(["pending_review", "approved"]))
        else:
            statement = statement.where(
                GuidelineExcerpt.review_status == "approved",
                GuidelineSource.review_status == "approved",
            )
        if not args.rebuild:
            statement = statement.where(
                or_(
                    GuidelineExcerpt.embedding_json.is_(None),
                    GuidelineExcerpt.embedding_model != settings.RAG_EMBEDDING_MODEL,
                )
            )
        rows = db.scalars(statement.order_by(GuidelineExcerpt.created_at, GuidelineExcerpt.id)).all()
        total = len(rows)
        print(f"Eligible excerpts: {total}; model: {settings.RAG_EMBEDDING_MODEL}")
        for start in range(0, total, args.batch_size):
            batch = rows[start:start + args.batch_size]
            passages = [
                "passage: " + " ".join(filter(None, [row.section_title or "", row.excerpt_text]))
                for row in batch
            ]
            vectors = model.encode(
                passages, normalize_embeddings=True, convert_to_numpy=True,
                show_progress_bar=False,
            )
            if len(vectors) != len(batch):
                raise RuntimeError("Embedding model returned an unexpected batch size.")
            for row, vector in zip(batch, vectors):
                row.embedding_json = [float(value) for value in vector]
                row.embedding_model = settings.RAG_EMBEDDING_MODEL
            db.commit()
            print(f"Embedded {min(start + len(batch), total)}/{total}")

        print(f"Done. Vectors created/rebuilt: {total}")
        print("Approval state was not changed. Retrieval still requires an approved source, excerpt and rule.")


if __name__ == "__main__":
    main()

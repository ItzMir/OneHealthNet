"""Create multilingual-E5 vectors only for rights-eligible excerpts.

`--include-pending` is for internal staging only. It does not approve a source,
excerpt or rule and does not make the content retrievable by patients.
"""
from __future__ import annotations

import argparse

from sqlalchemy import select

from .core.config import get_settings
from .db.models import GuidelineExcerpt, GuidelineSource
from .db.rights_models import GuidelineSourceRights
from .db.session import SessionLocal
from .services.source_rights import can_source_activity


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument(
        "--include-pending", action="store_true",
        help="Embed rights-cleared pending-review excerpts for internal staging only.",
    )
    parser.add_argument(
        "--rebuild", action="store_true",
        help="Recompute vectors for eligible excerpts even if a vector already exists.",
    )
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 128:
        raise SystemExit("--batch-size must be between 1 and 128")

    settings = get_settings()
    with SessionLocal() as db:
        statement = (
            select(GuidelineExcerpt, GuidelineSource)
            .join(GuidelineSource, GuidelineSource.id == GuidelineExcerpt.guideline_source_id)
            .order_by(GuidelineExcerpt.created_at, GuidelineExcerpt.id)
        )
        pairs = db.execute(statement).all()
        source_ids = sorted({source.id for _, source in pairs})
        rights_rows = db.scalars(
            select(GuidelineSourceRights).where(
                GuidelineSourceRights.guideline_source_id.in_(source_ids)
            )
        ).all() if source_ids else []
        rights_by_source = {row.guideline_source_id: row for row in rights_rows}

        eligible = []
        skipped_rights = 0
        skipped_review = 0
        for excerpt, source in pairs:
            rights = rights_by_source.get(source.id)
            if not can_source_activity(source, rights, "embedding"):
                skipped_rights += 1
                continue
            if args.include_pending:
                if excerpt.review_status not in {"pending_review", "approved"}:
                    skipped_review += 1
                    continue
            else:
                if excerpt.review_status != "approved" or source.review_status != "approved":
                    skipped_review += 1
                    continue
            eligible.append(excerpt)

        if not args.rebuild:
            eligible = [
                row for row in eligible
                if row.embedding_json is None or row.embedding_model != settings.RAG_EMBEDDING_MODEL
            ]

        total = len(eligible)
        print(
            f"Eligible excerpts: {total}; skipped by rights: {skipped_rights}; "
            f"skipped by review state: {skipped_review}; model: {settings.RAG_EMBEDDING_MODEL}"
        )
        if total == 0:
            print("Nothing to embed. No source or clinical approval state was changed.")
            return

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise SystemExit(
                "sentence-transformers is optional. Install it with: "
                "pip install -r requirements-rag-shap.txt"
            ) from exc

        model = SentenceTransformer(settings.RAG_EMBEDDING_MODEL)
        for start in range(0, total, args.batch_size):
            batch = eligible[start:start + args.batch_size]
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
        print("Approval state was not changed. Patient retrieval still requires approved source, excerpt and rule.")


if __name__ == "__main__":
    main()

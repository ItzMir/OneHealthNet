"""Prepare per-seed SHAP background arrays from canonical training-split data.

Input CSV must contain exactly the 104 columns in artifacts/onehealthnet/models/
kg_feature_order.json; no IDs, names, dates or direct identifiers are accepted.
Use only the training split that trained this model, not validation/test rows or
BDHS rows from another distribution. The operator must confirm legal authority.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib

from .ml_service import SEEDS, MODEL_DIR, SCALER_DIR


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--split-name",required=True,choices=["training"])
    parser.add_argument("--source-dataset",required=True)
    parser.add_argument("--permission-reference",required=True)
    parser.add_argument("--confirm-authorized-training-data",action="store_true")
    parser.add_argument("--max-rows",type=int,default=100)
    args=parser.parse_args()
    if not args.confirm_authorized_training_data:
        raise SystemExit("Confirm that the file is authorized, de-identified, and is the actual model training split.")
    if len(args.permission_reference.strip())<6 or not args.source_dataset.strip():
        raise SystemExit("Provide a verifiable permission reference and dataset name.")
    if args.max_rows<32 or args.max_rows>500:
        raise SystemExit("--max-rows must be between 32 and 500.")
    artifacts=Path(__file__).resolve().parents[1]/"artifacts"/"onehealthnet"
    feature_order=json.loads((artifacts/"models"/"kg_feature_order.json").read_text(encoding="utf-8"))
    csv_path=Path(args.csv).resolve()
    frame=pd.read_csv(csv_path)
    actual=list(frame.columns)
    if len(actual)!=len(set(actual)) or set(actual)!=set(feature_order):
        missing=sorted(set(feature_order)-set(actual)); extra=sorted(set(actual)-set(feature_order))
        raise SystemExit(f"CSV must contain exactly the canonical {len(feature_order)} feature columns. Missing={missing[:8]} Extra={extra[:8]}")
    frame=frame[feature_order].apply(pd.to_numeric,errors="coerce")
    frame=frame.dropna(how="all")
    if len(frame)<32:
        raise SystemExit("At least 32 non-empty training rows are required.")
    if len(frame)>args.max_rows:
        frame=frame.sample(n=args.max_rows,random_state=2026)
    raw=frame.to_numpy(dtype=np.float64)
    if np.isinf(raw).any():
        raise SystemExit("CSV contains infinite values. Remove/repair them before preparing backgrounds.")
    output=artifacts/"explainability"
    output.mkdir(parents=True,exist_ok=True)
    metadata={"dataset":args.source_dataset,"split":"training","permission_reference":args.permission_reference,
        "input_file_sha256":__import__("hashlib").sha256(csv_path.read_bytes()).hexdigest(),
        "rows":int(raw.shape[0]),"feature_count":len(feature_order),"feature_order":feature_order,
        "sampling_seed":2026,"warning":"De-identified authorized training split only; not a held-out evaluation set."}
    for seed in SEEDS:
        imputer=joblib.load(SCALER_DIR/f"seed{seed}_imputer.pkl")
        scaler=joblib.load(SCALER_DIR/f"seed{seed}_scaler.pkl")
        transformed=scaler.transform(imputer.transform(raw)).astype(np.float32)
        if not np.isfinite(transformed).all():
            raise SystemExit(f"Non-finite transformed background for seed {seed}; aborting.")
        np.savez_compressed(output/f"shap_background_seed{seed}.npz",
            background_scaled=transformed,feature_order=np.asarray(feature_order,dtype=str))
        print(f"Saved SHAP background for seed {seed}: {transformed.shape}")
    (output/"manifest.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    print(f"Completed. Background directory: {output}")
    print("Enable EXPLAINABILITY_METHOD=shap only after reviewing manifest and testing additivity/residuals.")

if __name__=="__main__": main()

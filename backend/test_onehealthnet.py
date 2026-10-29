"""Smoke test for the integrated OneHealth-Net web backend."""

from app.ml_service import get_ml_service

payload = {
    "age": 45,
    "sex": 1,
    "race_ethnicity": 3,
    "weight": 78,
    "height": 172,
    "bmi": 26.4,
    "waist_circumference": 94,
    "systolic_bp": 124,
    "diastolic_bp": 80,
    "pulse_rate": 72,
    "fasting_glucose": 96,
    "hba1c": 5.6,
    "creatinine": 0.9,
    "blood_urea_nitrogen": 14,
    "albumin": 4.3,
    "total_cholesterol": 195,
    "hdl": 49,
    "triglycerides": 140,
    "alt": 24,
    "ast": 22,
    "ggt": 28,
    "insulin": 8,
    "smoking_status": 1,
    "alcohol_use": 2,
    "physical_activity": 2,
}

service = get_ml_service()
results, imputed, trace = service.predict_all(payload)
assert trace["model_name"] == "OneHealthNet v3"
assert trace["n_features"] == 104
assert "ensemble" in trace["stages"]
print("Loaded seeds:", sorted(service.models))
print("Feature count:", len(service.all_features))
print("Imputed fields:", len(imputed))
for r in results:
    print(f"{r['disease']:22s} {r['risk']:.4f}  {r['level']:10s}  {r['top_factors']}")
print("Smoke test: OK")

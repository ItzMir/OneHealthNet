"""
Crosswalk from the old web app's friendly health fields to the raw NHANES
feature codes expected by OneHealth-Net v3.

The current OneHealth-Net model uses a shared union of 104 curated raw NHANES
features. The form still collects the same friendly fields as the older web
application; fields not representable from that form are intentionally left
missing and handled by each seed's training-time median imputer.
"""

import math

DIRECT_MAP = {
    "RIDAGEYR": "age",
    "RIAGENDR": "sex",
    "RIDRETH3": "race_ethnicity",
    "BMXBMI": "bmi",
    "BMXWAIST": "waist_circumference",
    "BMXHIP": "hip_circumference",
    "BMXWT": "weight",
    "BMXHT": "height",
    "BPXPLS": "pulse_rate",
    "LBXGH": "hba1c",
    "LBXGLU": "fasting_glucose",
    "LBXIN": "insulin",
    "LBXSCR": "creatinine",
    "LBXSBU": "blood_urea_nitrogen",
    "LBXSAL": "albumin",
    "LBXSTP": "total_protein",
    "LBXSCA": "calcium",
    "LBXSNASI": "sodium",
    "LBXSKSI": "potassium",
    "LBXSCLSI": "chloride",
    "LBXSTB": "total_bilirubin",
    "LBXSAPSI": "alp",
    "LBXSATSI": "alt",
    "LBXSASSI": "ast",
    "LBXSGTSI": "ggt",
    "LBXSPH": "phosphorus",
    "LBXSC3SI": "bicarbonate",
    "LBXSUA": "uric_acid",
    "LBXSIR": "iron",
    "LBXSGB": "globulin",
    "LBXSCK": "creatine_kinase",
    "LBXSLDSI": "lactate_dehydrogenase",
    "LBXSOSSI": "osmolality",
    "LBXTC": "total_cholesterol",
    "LBDHDD": "hdl",
    "LBXTR": "triglycerides",
    "LBXHSCRP": "hs_crp",
    "URDACT": "urine_albumin_creatinine_ratio",
    "LBXWBCSI": "wbc",
    "LBXHGB": "hemoglobin",
    "LBXPLTSI": "platelet",
    "LBXNEPCT": "neutrophil_pct",
    "LBXLYPCT": "lymphocyte_pct",
}

REPLICATE_MAP = {
    "BPXSY1": "systolic_bp", "BPXSY2": "systolic_bp",
    "BPXSY3": "systolic_bp", "BPXSY4": "systolic_bp",
    "BPXDI1": "diastolic_bp", "BPXDI2": "diastolic_bp",
    "BPXDI3": "diastolic_bp", "BPXDI4": "diastolic_bp",
}


def _smoking_to_smq020(payload):
    status = payload.get("smoking_status")
    if status is None:
        return None
    return 2.0 if int(status) == 1 else 1.0


def _alcohol_to_alq111(payload):
    use = payload.get("alcohol_use")
    if use is None:
        return None
    return 2.0 if int(use) == 1 else 1.0


def _activity_to_paq605(payload):
    activity = payload.get("physical_activity")
    if activity is None:
        return None
    return 2.0 if int(activity) == 1 else 1.0


BINARY_LIFESTYLE_MAP = {
    "SMQ020": _smoking_to_smq020,
    "ALQ111": _alcohol_to_alq111,
    "PAQ605": _activity_to_paq605,
}

CONSTANT_DEFAULTS = {
    "BPXPULS": 1.0,
}


def _to_float(value):
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _compute_bmi(payload):
    bmi = _to_float(payload.get("bmi"))
    if bmi is not None:
        return bmi
    weight = _to_float(payload.get("weight"))
    height_cm = _to_float(payload.get("height"))
    if weight is None or height_cm is None or height_cm <= 0:
        return None
    height_m = height_cm / 100.0
    return weight / (height_m * height_m)


DERIVED_MAP = {
    "BMXBMI": _compute_bmi,
}

PRETTY_NAMES = {
    "ALQ111": "Alcohol Use", "ALQ121": "Alcohol Frequency", "ALQ130": "Alcohol Amount",
    "ALQ142": "Alcohol Frequency", "ALQ151": "Binge Drinking",
    "BMXARMC": "Arm Circumference", "BMXARML": "Arm Length", "BMXBMI": "BMI",
    "BMXHIP": "Hip Circumference", "BMXHT": "Height", "BMXLEG": "Leg Length",
    "BMXWAIST": "Waist Circumference", "BMXWT": "Weight",
    "BPXPLS": "Pulse Rate", "BPXPULS": "Pulse Rhythm",
    "BPXSY1": "Systolic BP", "BPXSY2": "Systolic BP", "BPXSY3": "Systolic BP", "BPXSY4": "Systolic BP",
    "BPXDI1": "Diastolic BP", "BPXDI2": "Diastolic BP", "BPXDI3": "Diastolic BP", "BPXDI4": "Diastolic BP",
    "DBD895": "Dietary Habit", "DBD900": "Dietary Habit", "DBD905": "Dietary Habit", "DBD910": "Dietary Habit",
    "DBQ197": "Dietary Intake", "DBQ700": "Diet Quality",
    "DID040": "Age at Diabetes Diagnosis", "DIQ080": "Doctor Told Prediabetes",
    "DIQ010": "Doctor Told Diabetes", "DIQ160": "Diabetes Treatment",
    "DMDBORN4": "Birthplace", "DMDEDUC2": "Education", "DMDHHSIZ": "Household Size",
    "DMDMARTL": "Marital Status", "DMDYRSUS": "Years in US", "HSD010": "General Health",
    "INDFMPIR": "Income-to-Poverty Ratio", "INDHHIN2": "Household Income",
    "KIQ022": "Kidney Problem History", "KIQ025": "Kidney Treatment", "KIQ026": "Kidney Problem Duration",
    "LBDHDD": "HDL Cholesterol", "LBXGH": "HbA1c", "LBXGLU": "Fasting Glucose",
    "LBXHGB": "Hemoglobin", "LBXHSCRP": "hs-CRP", "LBXIN": "Insulin",
    "LBXLYPCT": "Lymphocyte %", "LBXNEPCT": "Neutrophil %", "LBXPLTSI": "Platelets",
    "LBXRDW": "Red Cell Distribution Width", "LBXSAL": "Albumin", "LBXSAPSI": "ALP",
    "LBXSASSI": "AST", "LBXSATSI": "ALT", "LBXSBU": "Blood Urea Nitrogen (BUN)",
    "LBXSC3SI": "Bicarbonate", "LBXSCA": "Calcium", "LBXSCK": "Creatine Kinase",
    "LBXSCLSI": "Chloride", "LBXSCR": "Creatinine", "LBXSGB": "Globulin",
    "LBXSGTSI": "GGT", "LBXSIR": "Iron", "LBXSKSI": "Potassium",
    "LBXSLDSI": "Lactate Dehydrogenase (LDH)", "LBXSNASI": "Sodium", "LBXSOSSI": "Osmolality",
    "LBXSPH": "Phosphorus", "LBXSTB": "Total Bilirubin", "LBXSTP": "Total Protein",
    "LBXSUA": "Uric Acid", "LBXTC": "Total Cholesterol", "LBXTR": "Triglycerides",
    "LBXWBCSI": "White Blood Cell Count", "MCQ160B": "Congestive Heart Failure History",
    "MCQ160C": "Coronary Heart Disease History", "MCQ160D": "Angina History",
    "MCQ160E": "Heart Attack History", "MCQ160F": "Stroke History", "MCQ160L": "Liver Condition History",
    "MCQ300A": "Family Heart Disease History", "MCQ300C": "Family Diabetes History",
    "PAD680": "Sedentary Minutes", "PAQ605": "Physical Activity",
    "PAQ620": "Vigorous Activity", "PAQ635": "Moderate Activity", "PAQ650": "Walking Activity", "PAQ665": "Strength Activity",
    "RIAGENDR": "Sex", "RIDAGEYR": "Age", "RIDEXMON": "Exam Month", "RIDRETH3": "Race / Ethnicity",
    "SMQ020": "Smoking History", "SMQ040": "Current Smoking Status", "SMQ890": "Smoking Frequency",
    "SMQ900": "Smoking Quantity", "SMQ910": "Smoking Duration", "SMD030": "Age Started Smoking",
    "SMD057": "Cigarettes per Day", "SMD650": "Smoking Exposure",
    "URDACT": "Urine Albumin-to-Creatinine Ratio",
}


def resolve_raw_code(code: str, payload: dict):
    if code in DIRECT_MAP:
        val = payload.get(DIRECT_MAP[code])
        return (_to_float(val), "user" if val is not None and val != "" else "unmapped")

    if code in REPLICATE_MAP:
        val = payload.get(REPLICATE_MAP[code])
        return (_to_float(val), "user" if val is not None and val != "" else "unmapped")

    if code in BINARY_LIFESTYLE_MAP:
        val = BINARY_LIFESTYLE_MAP[code](payload)
        return (val, "user" if val is not None else "unmapped")

    if code in DERIVED_MAP:
        val = DERIVED_MAP[code](payload)
        return (val, "derived" if val is not None else "unmapped")

    if code in CONSTANT_DEFAULTS:
        return (CONSTANT_DEFAULTS[code], "constant")

    return (None, "unmapped")

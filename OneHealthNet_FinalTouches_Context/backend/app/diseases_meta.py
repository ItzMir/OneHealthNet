"""Static clinical metadata for the 7 diseases — guideline references,
descriptions, and lifestyle recommendation pools shown on the results,
disease-detail, and research pages."""

DISEASES = {
    "diabetes": {
        "id": "diabetes",
        "label_key": "label_diabetes",
        "name": "Type 2 Diabetes Mellitus",
        "guideline": "ADA 2024",
        "short_description": "Chronic elevated blood sugar from insulin resistance or insufficient insulin production.",
        "description": (
            "Type 2 diabetes develops when the body becomes resistant to insulin or "
            "stops producing enough of it, causing glucose to build up in the blood. "
            "Left unmanaged it raises the risk of nerve, kidney, and cardiovascular damage, "
            "but it responds well to early lifestyle intervention and monitoring."
        ),
        "recommendations": [
            {"category": "Monitoring", "text": "Get a fasting glucose or HbA1c test annually, or every 3-6 months if already elevated."},
            {"category": "Diet", "text": "Reduce refined carbohydrates and added sugars; favor fiber-rich whole foods."},
            {"category": "Exercise", "text": "Aim for 150 minutes/week of moderate activity to improve insulin sensitivity."},
            {"category": "Weight", "text": "Even a 5-7% reduction in body weight meaningfully lowers diabetes risk."},
        ],
    },
    "hypertension": {
        "id": "hypertension",
        "label_key": "label_hypertension",
        "name": "Hypertension",
        "guideline": "ACC/AHA 2017",
        "short_description": "Persistently elevated blood pressure that strains the heart and blood vessels.",
        "description": (
            "Hypertension means the force of blood against artery walls is consistently "
            "too high. It's often symptomless for years while quietly damaging the heart, "
            "brain, kidneys, and eyes, which is why routine measurement matters."
        ),
        "recommendations": [
            {"category": "Monitoring", "text": "Check blood pressure regularly, ideally with a home cuff at consistent times of day."},
            {"category": "Diet", "text": "Cut sodium intake and follow a DASH-style diet rich in vegetables and potassium."},
            {"category": "Exercise", "text": "Regular aerobic activity can lower systolic pressure by several points."},
            {"category": "Lifestyle", "text": "Limit alcohol and manage stress; both directly affect blood pressure."},
        ],
    },
    "ckd": {
        "id": "ckd",
        "label_key": "label_ckd",
        "name": "Chronic Kidney Disease",
        "guideline": "KDIGO 2024",
        "short_description": "Gradual loss of kidney filtering function over months to years.",
        "description": (
            "Chronic kidney disease is a gradual decline in the kidneys' ability to filter "
            "waste from the blood. Early stages have no symptoms, so it's usually caught "
            "through routine blood and urine tests rather than how a person feels."
        ),
        "recommendations": [
            {"category": "Monitoring", "text": "Track eGFR and urine albumin-to-creatinine ratio periodically, especially with diabetes or hypertension."},
            {"category": "Diet", "text": "Moderate sodium and protein intake as advised by a clinician."},
            {"category": "Medication", "text": "Manage blood pressure and blood sugar tightly, as both accelerate kidney damage."},
            {"category": "Lifestyle", "text": "Avoid unnecessary NSAIDs and stay well hydrated."},
        ],
    },
    "dyslipidemia": {
        "id": "dyslipidemia",
        "label_key": "label_dyslipidemia",
        "name": "Dyslipidemia",
        "guideline": "AHA / NCEP ATP III",
        "short_description": "Abnormal cholesterol or triglyceride levels that raise cardiovascular risk.",
        "description": (
            "Dyslipidemia covers unhealthy levels of cholesterol or triglycerides in the "
            "blood — too much LDL or triglycerides, or too little protective HDL. It's a "
            "major driver of plaque buildup in the arteries over time."
        ),
        "recommendations": [
            {"category": "Diet", "text": "Reduce saturated and trans fats; increase soluble fiber and omega-3 sources."},
            {"category": "Exercise", "text": "Regular cardio activity helps raise HDL and lower triglycerides."},
            {"category": "Monitoring", "text": "Recheck a full lipid panel periodically to track trends."},
            {"category": "Lifestyle", "text": "Quitting smoking measurably improves HDL cholesterol."},
        ],
    },
    "cvd": {
        "id": "cvd",
        "label_key": "label_cvd",
        "name": "Cardiovascular Disease",
        "guideline": "NHANES Medical Conditions Questionnaire",
        "short_description": "Conditions affecting the heart and blood vessels, including heart attack and stroke.",
        "description": (
            "Cardiovascular disease covers conditions like coronary heart disease, angina, "
            "heart attack, and stroke. Risk builds silently from blood pressure, "
            "cholesterol, blood sugar, and lifestyle factors accumulating over years."
        ),
        "recommendations": [
            {"category": "Monitoring", "text": "Keep blood pressure, cholesterol, and blood sugar within target ranges."},
            {"category": "Lifestyle", "text": "Avoid tobacco entirely — it's one of the strongest modifiable risk factors."},
            {"category": "Exercise", "text": "Consistent moderate exercise strengthens the heart and improves circulation."},
            {"category": "Diet", "text": "A Mediterranean-style diet is well supported for cardiovascular protection."},
        ],
    },
    "metabolic_syndrome": {
        "id": "metabolic_syndrome",
        "label_key": "label_metabolic_syndrome",
        "name": "Metabolic Syndrome",
        "guideline": "IDF / NCEP ATP III",
        "short_description": "A cluster of conditions — excess abdominal fat, high blood pressure, and abnormal labs — that occur together.",
        "description": (
            "Metabolic syndrome is diagnosed when three or more of five risk factors — "
            "abdominal obesity, high triglycerides, low HDL, elevated blood pressure, and "
            "elevated fasting glucose — occur together, compounding cardiometabolic risk."
        ),
        "recommendations": [
            {"category": "Weight", "text": "Reducing waist circumference is one of the highest-leverage changes for this cluster."},
            {"category": "Exercise", "text": "Combine aerobic and resistance training for the biggest metabolic benefit."},
            {"category": "Diet", "text": "Limit refined carbohydrates and prioritize whole, minimally processed foods."},
            {"category": "Monitoring", "text": "Recheck waist circumference, lipids, blood pressure, and glucose together each visit."},
        ],
    },
    "liver_disease": {
        "id": "liver_disease",
        "label_key": "label_liver_disease",
        "name": "Liver Disease / NAFLD",
        "guideline": "AASLD",
        "short_description": "Fat accumulation in the liver not caused by alcohol, linked closely to obesity and metabolic health.",
        "description": (
            "Non-alcoholic fatty liver disease (NAFLD) is fat buildup in the liver that "
            "isn't from heavy alcohol use. It's closely tied to obesity and insulin "
            "resistance, and can progress silently toward inflammation and scarring."
        ),
        "recommendations": [
            {"category": "Weight", "text": "Gradual weight loss (7-10% of body weight) is the most evidence-backed intervention."},
            {"category": "Diet", "text": "Limit added sugars and fructose-heavy beverages, which drive liver fat accumulation."},
            {"category": "Monitoring", "text": "Track liver enzymes (ALT, AST, GGT) periodically."},
            {"category": "Lifestyle", "text": "Limit alcohol intake and increase regular physical activity."},
        ],
    },
}

DISEASE_ORDER = [
    "diabetes", "hypertension", "ckd", "dyslipidemia", "cvd", "metabolic_syndrome", "liver_disease",
]


def risk_level(prob: float) -> str:
    if prob < 0.2:
        return "Low"
    if prob < 0.5:
        return "Moderate"
    if prob < 0.75:
        return "High"
    return "Very High"

// Mirrors backend/app/diseases_meta.py so the frontend renders identically
// whether or not the FastAPI server is running. Swap-in point noted in
// AssessmentPage.vue: real predictions come from POST /api/predict once the
// backend is up; this file only powers the disconnected demo fallback.

export const MOCK_DISEASES = [
  {
    id: "diabetes",
    name: "Type 2 Diabetes Mellitus",
    guideline: "ADA 2024",
    short_description: "Chronic elevated blood sugar from insulin resistance or insufficient insulin production.",
    description:
      "Type 2 diabetes develops when the body becomes resistant to insulin or stops producing enough of it, causing glucose to build up in the blood. Left unmanaged it raises the risk of nerve, kidney, and cardiovascular damage, but it responds well to early lifestyle intervention and monitoring.",
    recommendations: [
      { category: "Monitoring", text: "Get a fasting glucose or HbA1c test annually, or every 3-6 months if already elevated." },
      { category: "Diet", text: "Reduce refined carbohydrates and added sugars; favor fiber-rich whole foods." },
      { category: "Exercise", text: "Aim for 150 minutes/week of moderate activity to improve insulin sensitivity." },
      { category: "Weight", text: "Even a 5-7% reduction in body weight meaningfully lowers diabetes risk." },
    ],
  },
  {
    id: "hypertension",
    name: "Hypertension",
    guideline: "ACC/AHA 2017",
    short_description: "Persistently elevated blood pressure that strains the heart and blood vessels.",
    description:
      "Hypertension means the force of blood against artery walls is consistently too high. It's often symptomless for years while quietly damaging the heart, brain, kidneys, and eyes, which is why routine measurement matters.",
    recommendations: [
      { category: "Monitoring", text: "Check blood pressure regularly, ideally with a home cuff at consistent times of day." },
      { category: "Diet", text: "Cut sodium intake and follow a DASH-style diet rich in vegetables and potassium." },
      { category: "Exercise", text: "Regular aerobic activity can lower systolic pressure by several points." },
      { category: "Lifestyle", text: "Limit alcohol and manage stress; both directly affect blood pressure." },
    ],
  },
  {
    id: "ckd",
    name: "Chronic Kidney Disease",
    guideline: "KDIGO 2024",
    short_description: "Gradual loss of kidney filtering function over months to years.",
    description:
      "Chronic kidney disease is a gradual decline in the kidneys' ability to filter waste from the blood. Early stages have no symptoms, so it's usually caught through routine blood and urine tests rather than how a person feels.",
    recommendations: [
      { category: "Monitoring", text: "Track eGFR and urine albumin-to-creatinine ratio periodically, especially with diabetes or hypertension." },
      { category: "Diet", text: "Moderate sodium and protein intake as advised by a clinician." },
      { category: "Medication", text: "Manage blood pressure and blood sugar tightly, as both accelerate kidney damage." },
      { category: "Lifestyle", text: "Avoid unnecessary NSAIDs and stay well hydrated." },
    ],
  },
  {
    id: "dyslipidemia",
    name: "Dyslipidemia",
    guideline: "AHA / NCEP ATP III",
    short_description: "Abnormal cholesterol or triglyceride levels that raise cardiovascular risk.",
    description:
      "Dyslipidemia covers unhealthy levels of cholesterol or triglycerides in the blood — too much LDL or triglycerides, or too little protective HDL. It's a major driver of plaque buildup in the arteries over time.",
    recommendations: [
      { category: "Diet", text: "Reduce saturated and trans fats; increase soluble fiber and omega-3 sources." },
      { category: "Exercise", text: "Regular cardio activity helps raise HDL and lower triglycerides." },
      { category: "Monitoring", text: "Recheck a full lipid panel periodically to track trends." },
      { category: "Lifestyle", text: "Quitting smoking measurably improves HDL cholesterol." },
    ],
  },
  {
    id: "cvd",
    name: "Cardiovascular Disease",
    guideline: "NHANES Medical Conditions Questionnaire",
    short_description: "Conditions affecting the heart and blood vessels, including heart attack and stroke.",
    description:
      "Cardiovascular disease covers conditions like coronary heart disease, angina, heart attack, and stroke. Risk builds silently from blood pressure, cholesterol, blood sugar, and lifestyle factors accumulating over years.",
    recommendations: [
      { category: "Monitoring", text: "Keep blood pressure, cholesterol, and blood sugar within target ranges." },
      { category: "Lifestyle", text: "Avoid tobacco entirely — it's one of the strongest modifiable risk factors." },
      { category: "Exercise", text: "Consistent moderate exercise strengthens the heart and improves circulation." },
      { category: "Diet", text: "A Mediterranean-style diet is well supported for cardiovascular protection." },
    ],
  },
  {
    id: "metabolic_syndrome",
    name: "Metabolic Syndrome",
    guideline: "IDF / NCEP ATP III",
    short_description: "A cluster of conditions — excess abdominal fat, high blood pressure, and abnormal labs — that occur together.",
    description:
      "Metabolic syndrome is diagnosed when three or more of five risk factors — abdominal obesity, high triglycerides, low HDL, elevated blood pressure, and elevated fasting glucose — occur together, compounding cardiometabolic risk.",
    recommendations: [
      { category: "Weight", text: "Reducing waist circumference is one of the highest-leverage changes for this cluster." },
      { category: "Exercise", text: "Combine aerobic and resistance training for the biggest metabolic benefit." },
      { category: "Diet", text: "Limit refined carbohydrates and prioritize whole, minimally processed foods." },
      { category: "Monitoring", text: "Recheck waist circumference, lipids, blood pressure, and glucose together each visit." },
    ],
  },
  {
    id: "liver_disease",
    name: "Liver Disease / NAFLD",
    guideline: "AASLD",
    short_description: "Fat accumulation in the liver not caused by alcohol, linked closely to obesity and metabolic health.",
    description:
      "Non-alcoholic fatty liver disease (NAFLD) is fat buildup in the liver that isn't from heavy alcohol use. It's closely tied to obesity and insulin resistance, and can progress silently toward inflammation and scarring.",
    recommendations: [
      { category: "Weight", text: "Gradual weight loss (7-10% of body weight) is the most evidence-backed intervention." },
      { category: "Diet", text: "Limit added sugars and fructose-heavy beverages, which drive liver fat accumulation." },
      { category: "Monitoring", text: "Track liver enzymes (ALT, AST, GGT) periodically." },
      { category: "Lifestyle", text: "Limit alcohol intake and increase regular physical activity." },
    ],
  },
];

export const MOCK_METRICS = {
  label_diabetes: { disease: "diabetes", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.8690735774, test_auprc: 0.6361288030, n_samples: 3397, prevalence: 0.1959493671 },
  label_hypertension: { disease: "hypertension", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.7986004890, test_auprc: 0.8201946112, n_samples: 3425, prevalence: 0.5649635036 },
  label_ckd: { disease: "ckd", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.8831676114, test_auprc: 0.5879916687, n_samples: 3425, prevalence: 0.0896350365 },
  label_dyslipidemia: { disease: "dyslipidemia", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.7113001283, test_auprc: 0.7669397197, n_samples: 3101, prevalence: 0.5920670751 },
  label_cvd: { disease: "cvd", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.8473384824, test_auprc: 0.4468625931, n_samples: 3425, prevalence: 0.1267153285 },
  label_metabolic_syndrome: { disease: "metabolic_syndrome", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.8507248373, test_auprc: 0.7005700272, n_samples: 2892, prevalence: 0.3309121729 },
  label_liver_disease: { disease: "liver_disease", best_model: "OneHealth-Net v3 (4-seed ensemble)", test_auroc: 0.8251561805, test_auprc: 0.4491724047, n_samples: 3069, prevalence: 0.1384815894 },
};

function clamp01(x) {
  return Math.max(0.02, Math.min(0.97, x));
}

function levelFor(risk) {
  if (risk < 0.2) return "Low";
  if (risk < 0.5) return "Moderate";
  if (risk < 0.75) return "High";
  return "Very High";
}

// Rough, client-side approximation of risk so the demo "works" with no
// backend running. Not a substitute for the real trained models.
export function mockPredict(input) {
  const age = Number(input.age) || 45;
  const bmi = Number(input.bmi) || 26;
  const sbp = Number(input.systolic_bp) || 118;
  const glucose = Number(input.fasting_glucose) || 95;
  const hdl = Number(input.hdl) || 50;
  const tg = Number(input.triglycerides) || 120;
  const alt = Number(input.alt) || 22;

  const base = (age - 40) / 90 + (bmi - 25) / 40;

  const risks = {
    diabetes: clamp01(base + (glucose - 95) / 120),
    hypertension: clamp01(base + (sbp - 118) / 60),
    ckd: clamp01(base * 0.6 + (age - 50) / 100),
    dyslipidemia: clamp01(base * 0.5 + (tg - 120) / 250 + (55 - hdl) / 100),
    cvd: clamp01(base * 0.7 + (sbp - 118) / 90),
    metabolic_syndrome: clamp01(base * 0.9 + (tg - 120) / 220),
    liver_disease: clamp01(base * 0.6 + (alt - 22) / 80),
  };

  const factorPool = {
    diabetes: ["Fasting Glucose", "BMI", "Age"],
    hypertension: ["Systolic BP", "Age", "BMI"],
    ckd: ["Age", "eGFR", "Blood Urea Nitrogen (BUN)"],
    dyslipidemia: ["Triglycerides", "HDL Cholesterol", "Total Cholesterol"],
    cvd: ["Systolic BP", "Age", "Total Cholesterol"],
    metabolic_syndrome: ["Waist Circumference", "Triglycerides", "Fasting Glucose"],
    liver_disease: ["ALT", "BMI", "GGT"],
  };

  const results = MOCK_DISEASES.map((d) => ({
    disease: d.id,
    name: d.name,
    guideline: d.guideline,
    risk: Number(risks[d.id].toFixed(4)),
    level: levelFor(risks[d.id]),
    top_factors: factorPool[d.id],
    recommendations: d.recommendations.slice(0, 3).map((r) => r.text),
  }));

  return { results, imputed_fields: [] };
}

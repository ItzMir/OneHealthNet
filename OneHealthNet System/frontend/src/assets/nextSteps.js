// Structured "what to actually do next" content per disease. This feeds
// both the Assessment/Results side panel and the Progress roadmap page.
// Intent: let a person walk into a doctor's visit having already done the
// basic groundwork (tests done, symptoms noted), instead of a first visit
// that's entirely spent ordering tests to be repeated at a second visit.

export const NEXT_STEPS = {
  diabetes: {
    doctor: { type: "Endocrinologist or your primary care physician", note: "Bring your HbA1c and fasting glucose results if you have them — it saves a visit." },
    tests: ["Fasting plasma glucose", "HbA1c", "Fasting insulin (if available)", "Lipid panel"],
    medications: ["If already diagnosed, take metformin or other prescribed medication exactly as directed — don't skip doses.", "Track any new symptoms (excess thirst, frequent urination, fatigue) to report at your visit."],
    lifestyle: ["Cut refined carbs and added sugar", "Walk 30 minutes daily, 5x/week", "Recheck fasting glucose in 3 months"],
  },
  hypertension: {
    doctor: { type: "Primary care physician or Cardiologist", note: "Bring a week of home blood-pressure readings if you can — one office reading isn't enough to diagnose." },
    tests: ["Home blood pressure log (morning + evening, 7 days)", "Basic metabolic panel", "ECG if BP is very high or you have symptoms"],
    medications: ["If already prescribed antihypertensives, take them at the same time daily — don't stop even if you feel fine.", "Note any dizziness, headaches, or vision changes."],
    lifestyle: ["Reduce sodium intake (aim under 2,300mg/day)", "Limit alcohol", "30 minutes of aerobic activity most days"],
  },
  ckd: {
    doctor: { type: "Nephrologist or primary care physician", note: "Ask specifically for an eGFR and urine albumin-to-creatinine ratio — not always ordered by default." },
    tests: ["Serum creatinine + eGFR", "Urine albumin-to-creatinine ratio (ACR)", "Blood urea nitrogen (BUN)"],
    medications: ["Avoid NSAIDs (ibuprofen, naproxen) unless cleared by your doctor — they stress the kidneys.", "If you have diabetes or hypertension, keep both tightly controlled — they're the leading causes of CKD progression."],
    lifestyle: ["Moderate protein and sodium intake", "Stay well hydrated", "Recheck kidney function every 6-12 months"],
  },
  dyslipidemia: {
    doctor: { type: "Primary care physician or Cardiologist", note: "A 9-12 hour fasting lipid panel gives the most accurate triglyceride reading." },
    tests: ["Fasting lipid panel (Total Cholesterol, LDL, HDL, Triglycerides)", "Thyroid function (TSH) — thyroid issues can affect lipids"],
    medications: ["If prescribed a statin, take it consistently, usually in the evening — don't stop without talking to your doctor even if labs improve."],
    lifestyle: ["Reduce saturated/trans fat, increase soluble fiber", "Add omega-3 sources (fish, flaxseed)", "Recheck lipid panel in 3 months"],
  },
  cvd: {
    doctor: { type: "Cardiologist", note: "Mention any chest discomfort, shortness of breath, or unusual fatigue right away — don't wait for a scheduled visit." },
    tests: ["ECG (EKG)", "Lipid panel", "Blood pressure check", "Stress test if recommended by your doctor"],
    medications: ["Take any prescribed heart medications (aspirin, statins, beta-blockers) exactly as directed.", "Keep a list of all current medications to bring to appointments."],
    lifestyle: ["No tobacco use, including secondhand smoke exposure", "Mediterranean-style diet", "Moderate aerobic exercise as cleared by your doctor"],
  },
  metabolic_syndrome: {
    doctor: { type: "Primary care physician or Endocrinologist", note: "Ask for all five components checked together: waist, blood pressure, glucose, triglycerides, and HDL." },
    tests: ["Waist circumference measurement", "Fasting glucose", "Fasting lipid panel", "Blood pressure check"],
    medications: ["Take any medications for blood pressure, glucose, or cholesterol consistently — treating one component often improves the others."],
    lifestyle: ["Focus on waist circumference reduction first", "Combine cardio + resistance training", "Recheck all five components in 3-6 months"],
  },
  liver_disease: {
    doctor: { type: "Hepatologist or Gastroenterologist", note: "A liver ultrasound (FibroScan if available) alongside blood work gives a much clearer picture than labs alone." },
    tests: ["Liver function panel (ALT, AST, GGT, ALP, bilirubin)", "Liver ultrasound", "Fasting glucose and lipid panel (NAFLD is closely tied to metabolic health)"],
    medications: ["Avoid unnecessary acetaminophen/paracetamol and limit alcohol completely.", "Review all supplements and medications with your doctor — several common ones stress the liver."],
    lifestyle: ["Gradual weight loss (7-10% of body weight)", "Cut added sugars and sugary drinks", "Recheck liver enzymes in 3-6 months"],
  },
};

export const AWARENESS_NOTES = [
  "This is a screening tool for early awareness, not a diagnosis — a real diagnosis always requires a clinician and lab-confirmed results.",
  "Don't stop or change any prescribed medication based on these results alone. Talk to your doctor first.",
  "A single 'High' score isn't a certainty — retest after making changes, and bring trends (not just one number) to your doctor.",
  "If you have chest pain, severe shortness of breath, one-sided weakness, or sudden vision changes, seek emergency care immediately rather than waiting on any of this.",
];

// Grouped field definitions for the multi-step assessment form.
// type: "number" | "select". range is used for client-side validation hints.

export const FORM_STEPS = [
  {
    key: "demographics",
    title: "Demographics",
    description: "A few basics to calibrate your baseline risk.",
    fields: [
      { key: "age", label: "Age", type: "number", unit: "years", range: [1, 120], placeholder: "45" },
      {
        key: "sex", label: "Sex", type: "select",
        options: [{ value: 1, label: "Male" }, { value: 2, label: "Female" }],
      },
      {
        key: "race_ethnicity", label: "Race / Ethnicity", type: "select", optional: true,
        options: [
          { value: 1, label: "Mexican American" }, { value: 2, label: "Other Hispanic" },
          { value: 3, label: "Non-Hispanic White" }, { value: 4, label: "Non-Hispanic Black" },
          { value: 5, label: "Other / Multiracial" },
        ],
      },
    ],
  },
  {
    key: "body",
    title: "Body Measurements",
    description: "Height, weight, and body composition.",
    fields: [
      { key: "weight", label: "Weight", type: "number", unit: "kg", range: [20, 300], placeholder: "78" },
      { key: "height", label: "Height", type: "number", unit: "cm", range: [100, 230], placeholder: "172" },
      { key: "bmi", label: "BMI", type: "number", unit: "kg/m²", range: [10, 70], placeholder: "26.4" },
      { key: "waist_circumference", label: "Waist Circumference", type: "number", unit: "cm", range: [40, 200], placeholder: "94" },
      { key: "hip_circumference", label: "Hip Circumference", type: "number", unit: "cm", range: [40, 200], placeholder: "102", optional: true },
    ],
  },
  {
    key: "vitals",
    title: "Vital Signs",
    description: "Blood pressure and pulse from your last check.",
    fields: [
      { key: "systolic_bp", label: "Systolic BP", type: "number", unit: "mmHg", range: [70, 250], placeholder: "124" },
      { key: "diastolic_bp", label: "Diastolic BP", type: "number", unit: "mmHg", range: [40, 150], placeholder: "80" },
      { key: "pulse_rate", label: "Pulse Rate", type: "number", unit: "bpm", range: [30, 200], placeholder: "72", optional: true },
    ],
  },
  {
    key: "labs",
    title: "Laboratory Results",
    description: "From a recent basic metabolic panel, lipid panel, or CBC. Leave anything you don't have blank — we'll estimate it.",
    fields: [
      { key: "fasting_glucose", label: "Fasting Glucose", type: "number", unit: "mg/dL", range: [40, 500] },
      { key: "hba1c", label: "HbA1c", type: "number", unit: "%", range: [3, 18] },
      { key: "creatinine", label: "Creatinine", type: "number", unit: "mg/dL", range: [0.1, 15], optional: true },
      { key: "blood_urea_nitrogen", label: "Blood Urea Nitrogen", type: "number", unit: "mg/dL", range: [2, 150], optional: true },
      { key: "albumin", label: "Albumin", type: "number", unit: "g/dL", range: [1, 6], optional: true },
      { key: "total_cholesterol", label: "Total Cholesterol", type: "number", unit: "mg/dL", range: [80, 500] },
      { key: "hdl", label: "HDL Cholesterol", type: "number", unit: "mg/dL", range: [10, 150] },
      { key: "triglycerides", label: "Triglycerides", type: "number", unit: "mg/dL", range: [20, 1000] },
      { key: "ldl", label: "LDL Cholesterol", type: "number", unit: "mg/dL", range: [20, 400], optional: true },
      { key: "alt", label: "ALT", type: "number", unit: "U/L", range: [2, 300], optional: true },
      { key: "ast", label: "AST", type: "number", unit: "U/L", range: [2, 300], optional: true },
      { key: "ggt", label: "GGT", type: "number", unit: "U/L", range: [2, 400], optional: true },
      { key: "hs_crp", label: "hs-CRP", type: "number", unit: "mg/L", range: [0.01, 30], optional: true },
      { key: "insulin", label: "Insulin", type: "number", unit: "µU/mL", range: [0.5, 150], optional: true },
      { key: "urine_albumin_creatinine_ratio", label: "Urine ACR", type: "number", unit: "mg/g", range: [0, 2000], optional: true },
      { key: "wbc", label: "White Blood Cells", type: "number", unit: "10³/µL", range: [1, 30], optional: true },
      { key: "hemoglobin", label: "Hemoglobin", type: "number", unit: "g/dL", range: [5, 22], optional: true },
      { key: "platelet", label: "Platelets", type: "number", unit: "10³/µL", range: [20, 800], optional: true },
    ],
  },
  {
    key: "extended",
    title: "Extended Panel",
    description: "From a comprehensive metabolic panel or CBC with differential, if you have one. All optional — leave blank and we'll estimate.",
    fields: [
      { key: "total_protein", label: "Total Protein", type: "number", unit: "g/dL", range: [4, 10], optional: true },
      { key: "calcium", label: "Calcium", type: "number", unit: "mg/dL", range: [6, 13], optional: true },
      { key: "sodium", label: "Sodium", type: "number", unit: "mmol/L", range: [120, 160], optional: true },
      { key: "potassium", label: "Potassium", type: "number", unit: "mmol/L", range: [2, 7], optional: true },
      { key: "chloride", label: "Chloride", type: "number", unit: "mmol/L", range: [80, 120], optional: true },
      { key: "bicarbonate", label: "Bicarbonate (CO2)", type: "number", unit: "mmol/L", range: [10, 40], optional: true },
      { key: "phosphorus", label: "Phosphorus", type: "number", unit: "mg/dL", range: [1, 8], optional: true },
      { key: "uric_acid", label: "Uric Acid", type: "number", unit: "mg/dL", range: [1, 15], optional: true },
      { key: "iron", label: "Iron", type: "number", unit: "µg/dL", range: [10, 300], optional: true },
      { key: "globulin", label: "Globulin", type: "number", unit: "g/dL", range: [1, 6], optional: true },
      { key: "total_bilirubin", label: "Total Bilirubin", type: "number", unit: "mg/dL", range: [0.1, 5], optional: true },
      { key: "alp", label: "ALP", type: "number", unit: "U/L", range: [10, 400], optional: true },
      { key: "creatine_kinase", label: "Creatine Kinase (CK)", type: "number", unit: "IU/L", range: [10, 2000], optional: true },
      { key: "lactate_dehydrogenase", label: "LDH", type: "number", unit: "IU/L", range: [50, 800], optional: true },
      { key: "osmolality", label: "Osmolality", type: "number", unit: "mmol/kg", range: [240, 340], optional: true },
      { key: "neutrophil_pct", label: "Neutrophil %", type: "number", unit: "%", range: [10, 90], optional: true },
      { key: "lymphocyte_pct", label: "Lymphocyte %", type: "number", unit: "%", range: [5, 70], optional: true },
    ],
  },
  {
    key: "lifestyle",
    title: "Lifestyle",
    description: "Habits that meaningfully shift several of these risk scores.",
    fields: [
      {
        key: "smoking_status", label: "Smoking Status", type: "select",
        options: [{ value: 1, label: "Never" }, { value: 2, label: "Former" }, { value: 3, label: "Current" }],
      },
      {
        key: "alcohol_use", label: "Alcohol Use", type: "select",
        options: [{ value: 1, label: "None" }, { value: 2, label: "Moderate" }, { value: 3, label: "Heavy" }],
      },
      {
        key: "physical_activity", label: "Physical Activity", type: "select",
        options: [{ value: 1, label: "Low" }, { value: 2, label: "Moderate" }, { value: 3, label: "High" }],
      },
      {
        key: "family_history_diabetes", label: "Family History of Diabetes", type: "select", optional: true,
        options: [{ value: 0, label: "No" }, { value: 1, label: "Yes" }],
      },
    ],
  },
];

// Flat field-key -> {label, unit} lookup, derived from FORM_STEPS, used by
// the document-upload preview to show human-readable names for extracted values.
export const FIELD_LABELS = Object.fromEntries(
  FORM_STEPS.flatMap((step) => step.fields.map((f) => [f.key, { label: f.label, unit: f.unit || "" }]))
);

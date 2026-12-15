// These are appointment-preparation prompts, not clinical recommendations.
// They intentionally do not prescribe tests, medicines, doses, or lifestyle targets.
export const NEXT_STEPS = {
  diabetes: {
    preparation: [
      "Bring any blood-sugar or laboratory reports you already have, including their dates.",
      "Write down symptoms or changes you have noticed and when they began.",
      "Prepare a current list of medicines, supplements, and known allergies.",
    ],
    questions: [
      "Considering my age, history, symptoms, and existing results, what follow-up is appropriate?",
      "Would any blood-sugar test be useful, and how would an abnormal result be confirmed?",
      "When should I return or seek help sooner?",
    ],
  },
  hypertension: {
    preparation: [
      "Bring any blood-pressure readings you have already recorded, with dates and measurement context.",
      "Note symptoms, their timing, and any factors that may have affected a reading.",
      "Prepare a current list of medicines, supplements, and known allergies.",
    ],
    questions: [
      "Do these readings need to be repeated or confirmed using a particular method?",
      "How should I measure and record blood pressure correctly at home, if home monitoring is appropriate?",
      "Which symptoms should prompt urgent medical attention?",
    ],
  },
  ckd: {
    preparation: [
      "Bring any kidney-related blood or urine reports you already have, with dates.",
      "Prepare a list of current medicines, pain relievers, supplements, and allergies.",
      "Write down relevant symptoms and any known history of diabetes or high blood pressure.",
    ],
    questions: [
      "Do my existing results indicate that kidney function needs further assessment?",
      "Would repeat blood or urine testing be appropriate in my circumstances?",
      "Are any of my current medicines or supplements relevant to the interpretation of these results?",
    ],
  },
  dyslipidemia: {
    preparation: [
      "Bring previous cholesterol or lipid reports, including dates and whether you were fasting.",
      "Prepare a list of current medicines, supplements, and known allergies.",
      "Note relevant personal and family health history to discuss.",
    ],
    questions: [
      "Do I need a lipid test, and should it be fasting in my case?",
      "How should these results be interpreted alongside my other health information?",
      "When, if at all, should the results be reviewed again?",
    ],
  },
  cvd: {
    preparation: [
      "Write down any chest discomfort, breathlessness, palpitations, or unusual fatigue, including when they occur.",
      "Bring existing heart, blood-pressure, or cholesterol reports if available.",
      "Prepare a current list of medicines, supplements, and known allergies.",
    ],
    questions: [
      "Do my symptoms or history require prompt or urgent assessment?",
      "What further evaluation, if any, is appropriate based on my history and examination?",
      "Which warning symptoms mean I should seek emergency care rather than wait for an appointment?",
    ],
  },
  metabolic_syndrome: {
    preparation: [
      "Bring available blood-pressure, blood-sugar, and lipid results, including dates.",
      "Note any recent measurements you already have, such as weight or waist circumference.",
      "Prepare a current list of medicines, supplements, and known allergies.",
    ],
    questions: [
      "Which measurements or results are relevant to assess my overall metabolic health?",
      "Do any of my results need confirmation or follow-up?",
      "Which changes or monitoring priorities are appropriate for my personal circumstances?",
    ],
  },
  liver_disease: {
    preparation: [
      "Bring any liver-related blood tests or imaging reports you already have, including dates.",
      "Prepare a complete list of medicines, supplements, and any relevant exposures to discuss confidentially.",
      "Write down symptoms and when they began.",
    ],
    questions: [
      "Do my existing results need repeat testing or further assessment?",
      "Could any current medicine or supplement affect interpretation of my results?",
      "What follow-up is appropriate based on my history and examination?",
    ],
  },
};

export const AWARENESS_NOTES = [
  "OneHealthNet produces research-stage screening estimates. They are not diagnoses and cannot confirm or exclude a condition.",
  "These estimates are based on a cross-sectional model. A difference between sessions does not prove that a disease has improved or worsened.",
  "Bring the original report and its date to a qualified healthcare professional. Do not start, stop, or change medicines based on this application.",
  "Severe chest pain, severe breathing difficulty, fainting, or possible stroke symptoms require urgent emergency assessment. Do not wait for an app result or routine appointment.",
  "This progress history is stored in this browser only, is not encrypted or synced to the server, and should not be used on a shared or public device.",
];

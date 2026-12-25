#!/usr/bin/env python3
"""
Phase 1C - Build typed clinical KG edges (concept -> process -> disease).

Reads:
  data/graph/phase1b/concept_nodes.csv
  data/graph/phase1b/feature_to_concept_mapping_v1.csv
Writes to data/graph/phase1c/:
  disease_nodes.csv
  process_nodes.csv
  evidence_registry.csv
  concept_to_process_edges.csv
  process_to_disease_edges.csv
  concept_to_disease_direct_edges.csv
  diagnostic_criterion_edges.csv    (graph_layer=provenance ONLY)
  phase1c_summary.json

Design invariants enforced here:
  * Every concept ID referenced in any edge exists in Phase 1B concept_nodes.csv
  * Every process ID referenced in any edge exists in process_nodes.csv
  * Every disease ID referenced in any edge exists in DISEASES_CSV
  * Every evidence ID referenced in any edge exists in the evidence registry
  * Every concept in Phase 1B is covered by at least one outgoing edge
  * Every edge is tagged review_status=draft
  * Diagnostic-criterion edges are kept in a separate file and tagged
    graph_layer=provenance; they are NOT part of the predictive layer
  * Sodium/osmolality concepts map only to BP_BP_ELECTROLYTE_BALANCE
    (post-audit leakage safeguard for diabetes / metabolic syndrome)
"""
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P1B = ROOT / "data" / "graph" / "phase1b"
OUT = ROOT / "data" / "graph" / "phase1c"
OUT.mkdir(parents=True, exist_ok=True)

CONCEPT_NODES_CSV = P1B / "concept_nodes.csv"
FEATURE_TO_CONCEPT_MAPPING_CSV = P1B / "feature_to_concept_mapping_v1.csv"

OUT_DISEASE = OUT / "disease_nodes.csv"
OUT_PROCESS = OUT / "process_nodes.csv"
OUT_EVIDENCE = OUT / "evidence_registry.csv"
OUT_CTP = OUT / "concept_to_process_edges.csv"
OUT_PTD = OUT / "process_to_disease_edges.csv"
OUT_CTD = OUT / "concept_to_disease_direct_edges.csv"
OUT_DIAG = OUT / "diagnostic_criterion_edges.csv"
OUT_SUMMARY = OUT / "phase1c_summary.json"


def parse(block: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(block.strip()), dtype=str, keep_default_na=False)


# ---------------------------------------------------------------------------
# Data tables
# ---------------------------------------------------------------------------

DISEASES_CSV = """disease_id,disease_label,disease_category
D_DIABETES,Type 2 diabetes,metabolic
D_HYPERTENSION,Hypertension,cardiovascular
D_CKD,Chronic kidney disease,renal
D_DYSLIPIDEMIA,Dyslipidemia,metabolic
D_CVD,Cardiovascular disease,cardiovascular
D_METABOLIC_SYNDROME,Metabolic syndrome,metabolic
D_LIVER_DISEASE,Liver disease (NAFLD risk proxy),hepatic
"""

EVIDENCE_REGISTRY_CSV = """evidence_id,short_label,full_citation,citation_type,url
ADA2024,ADA 2024 Standards,American Diabetes Association Professional Practice Committee. Standards of Medical Care in Diabetes-2024. Diabetes Care 47(S1); 2024.,guideline,https://diabetesjournals.org/care/issue/47/Supplement_1
ACCAHA2017,2017 ACC/AHA HTN,Whelton PK et al. 2017 ACC/AHA Guideline for High Blood Pressure in Adults. JACC 71(19):e127-e248; 2018.,guideline,https://www.jacc.org/doi/10.1016/j.jacc.2017.11.006
KDIGO2024,KDIGO 2024 CKD,KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of CKD. Kidney Int 105(4S); 2024.,guideline,https://kdigo.org/guidelines/ckd-evaluation-and-management/
NCEP2001,NCEP ATP III,Executive Summary of the Third Report of the NCEP ATP III. JAMA 285(19):2486-2497; 2001.,guideline,https://jamanetwork.com/journals/jama/fullarticle/193774
AASLD2018,AASLD 2018 NAFLD,Chalasani N et al. The diagnosis and management of NAFLD: AASLD Practice Guidance. Hepatology 67(1):328-357; 2018.,guideline,https://aasldpubs.onlinelibrary.wiley.com/doi/10.1002/hep.29367
IDF2009,IDF/NCEP harmonized 2009,Harmonizing the metabolic syndrome - joint interim statement. Circulation 120(16):1640-1645; 2009.,consensus,https://www.ahajournals.org/doi/10.1161/CIRCULATIONAHA.109.192644
Framingham,Framingham Risk Score,Wilson PWF et al. Prediction of coronary heart disease using risk factor categories. Circulation 97(18):1837-1847; 1998.,cohort,https://www.ahajournals.org/doi/10.1161/01.CIR.97.18.1837
CKDEPI2021,CKD-EPI 2021 race-free,Inker LA et al. New creatinine- and cystatin C-based equations to estimate GFR without race. NEJM 385:1737-1749; 2021.,equation,https://www.nejm.org/doi/full/10.1056/NEJMoa2102953
Harrison,Harrison's Principles,Loscalzo J et al. Harrison's Principles of Internal Medicine; 21st ed. McGraw-Hill; 2022.,textbook,https://accessmedicine.mhmedical.com/book.aspx?bookid=3095
Williams,Williams Textbook of Endocrinology,Melmed S et al. Williams Textbook of Endocrinology; 14th ed. Elsevier; 2019.,textbook,https://www.elsevier.com/books/williams-textbook-of-endocrinology/melmed/978-0-323-55596-8
Grundy2005,Grundy metabolic syndrome,Grundy SM et al. Diagnosis and management of the metabolic syndrome - AHA/NHLBI scientific statement. Circulation 112(17):2735-2752; 2005.,consensus,https://www.ahajournals.org/doi/10.1161/CIRCULATIONAHA.105.169404
Ridker2003,Ridker hs-CRP,Ridker PM et al. Comparison of C-reactive protein and LDL cholesterol in prediction of first cardiovascular events. NEJM 348:1055-1065; 2003.,cohort,https://www.nejm.org/doi/full/10.1056/NEJMoa021993
CDC_NHANES,NHANES Documentation,National Center for Health Statistics. NHANES Data Documentation Codebooks and Frequencies. CDC; cycles 2005-2018 and 2021-2023.,documentation,https://wwwn.cdc.gov/nchs/nhanes/
WHO_CVD,WHO CVD Prevention,World Health Organization. Prevention of Cardiovascular Disease - Guidelines for assessment and management of cardiovascular risk. WHO; 2007.,guideline,https://www.who.int/publications/i/item/9789241547178
"""

PROCESS_NODES_CSV = """process_id,process_label,process_type,primary_biological_system,evidence_ids,notes
BP_GLUCOSE_REGULATION,Glucose homeostasis,biological_process,metabolic,ADA2024;NCEP2001;Williams,Central to diabetes and metabolic syndrome
BP_INSULIN_SENSITIVITY,Insulin signaling and sensitivity,biological_process,metabolic,ADA2024;Williams;Grundy2005,Upstream of glucose dysregulation and MetS
BP_LIPID_METABOLISM,Lipid metabolism and transport,biological_process,metabolic,NCEP2001;Grundy2005;Williams,Central to dyslipidemia and MetS
BP_ADIPOSITY,Adipose tissue regulation,biological_process,metabolic,NCEP2001;Grundy2005;WHO_CVD,Body fat distribution drives multiple branches
BP_URIC_ACID_METABOLISM,Uric acid metabolism,biological_process,metabolic,Harrison,Associated with gout HTN CKD and MetS
BP_HEPATIC_FUNCTION,Hepatic function and injury,biological_process,hepatic,AASLD2018;Harrison,Reflected by ALT/AST/GGT/bilirubin
BP_BP_REGULATION,Blood pressure regulation,biological_process,cardiovascular,ACCAHA2017;WHO_CVD,BP homeostasis
BP_CARDIAC_FUNCTION,Cardiac pump and structure,biological_process,cardiovascular,ACCAHA2017;Framingham,Heart failure and structural disease
BP_VASCULAR_ENDOTHELIAL_FUNCTION,Vascular and endothelial function,biological_process,cardiovascular,WHO_CVD;Framingham,Central to HTN and CVD
BP_BP_ELECTROLYTE_BALANCE,Blood-pressure electrolyte balance,biological_process,cardiovascular,ACCAHA2017;Harrison,Deliberately isolated from the glucose branch as leakage safeguard
BP_RENAL_FILTRATION,Glomerular filtration,biological_process,renal,KDIGO2024;CKDEPI2021,Central to CKD staging
BP_RENAL_TUBULAR_FUNCTION,Tubular and barrier function,biological_process,renal,KDIGO2024;Harrison,Albuminuria and stone disease
BP_ACID_BASE_BALANCE,Acid-base balance,biological_process,renal,KDIGO2024;Harrison,Bicarbonate reflects metabolic acidosis in CKD
BP_SYSTEMIC_INFLAMMATION,Systemic inflammation,biological_process,inflammatory,Ridker2003;Harrison,hs-CRP / WBC / LDH
BP_IMMUNE_RESPONSE,Leukocyte and immune activity,biological_process,inflammatory,Harrison,Lymphocyte and neutrophil percentages
BP_HEMATOPOIESIS,Blood cell production,biological_process,hematologic,Harrison,Hemoglobin / platelet / RDW
BP_IRON_METABOLISM,Iron metabolism,biological_process,hematologic,Harrison,Anemia workup
BP_PROTEIN_SYNTHESIS,Hepatic protein synthesis,biological_process,hepatic,Harrison;AASLD2018,Albumin / globulin / total protein
BP_MUSCLE_METABOLISM,Skeletal muscle metabolism,biological_process,musculoskeletal,Harrison,Creatine kinase
BP_MINERAL_BONE_METABOLISM,Mineral and bone metabolism,biological_process,musculoskeletal,KDIGO2024;Harrison,Calcium / phosphorus; CKD-MBD axis
BP_ATHEROSCLEROSIS,Atherosclerotic plaque burden,biological_process,cardiovascular,WHO_CVD;Framingham,Central to CVD and stroke
BP_MYOCARDIAL_ISCHEMIA,Myocardial ischemia,biological_process,cardiovascular,ACCAHA2017;WHO_CVD,CHD / angina / MI history
EXP_TOBACCO_EXPOSURE,Tobacco exposure,exposure_factor,exposure,WHO_CVD;Framingham;Harrison,Smoking and alternative tobacco
EXP_ALCOHOL_EXPOSURE,Alcohol exposure,exposure_factor,exposure,Harrison;AASLD2018;WHO_CVD,Liver BP and CV effects
EXP_DIETARY_PATTERN,Dietary pattern,exposure_factor,exposure,NCEP2001;Grundy2005;WHO_CVD,Diet quality and fast-food exposure
EXP_PHYSICAL_ACTIVITY,Physical activity,exposure_factor,exposure,WHO_CVD;Grundy2005,Protective on metabolic and CV risk
EXP_SEDENTARY_BEHAVIOR,Sedentary behavior,exposure_factor,exposure,WHO_CVD;Grundy2005,Independent cardiometabolic risk
SOC_SOCIOECONOMIC_STATUS,Socioeconomic status,socioeconomic_factor,exposure,WHO_CVD;Framingham,Poverty / income / education
SOC_SOCIAL_CONTEXT,Social and demographic context,socioeconomic_factor,exposure,WHO_CVD;CDC_NHANES,Marital / household / race / birth / acculturation
ENV_EXAMINATION_SEASON,Examination season,environmental_factor,environmental,CDC_NHANES,Biomarker confounding variable
"""

CONCEPT_TO_PROCESS_CSV = """source_id,relation,target_id,evidence_ids,notes
C_HBA1C,measures,BP_GLUCOSE_REGULATION,ADA2024;Williams,Glycated hemoglobin reflects chronic glucose exposure
C_FASTING_GLUCOSE,measures,BP_GLUCOSE_REGULATION,ADA2024;NCEP2001,Direct glucose measurement
C_FASTING_GLUCOSE,measures,BP_INSULIN_SENSITIVITY,ADA2024;Williams,Fasting glucose participates in insulin-resistance phenotype
C_FASTING_INSULIN,measures,BP_INSULIN_SENSITIVITY,ADA2024;Williams,Direct insulin resistance biomarker
C_DIABETES_DIAGNOSIS_AGE,measures,BP_GLUCOSE_REGULATION,ADA2024;Williams,Diabetes duration reflects cumulative glucose exposure
C_HDL_CHOLESTEROL,measures,BP_LIPID_METABOLISM,NCEP2001;Grundy2005,HDL is a lipid-metabolism marker
C_TOTAL_CHOLESTEROL,measures,BP_LIPID_METABOLISM,NCEP2001;Grundy2005,Total cholesterol is a lipid marker
C_TRIGLYCERIDES,measures,BP_LIPID_METABOLISM,NCEP2001;Grundy2005,Triglycerides are a lipid marker
C_URIC_ACID,measures,BP_URIC_ACID_METABOLISM,Harrison,Serum urate reflects uric-acid handling
C_ALT,measures,BP_HEPATIC_FUNCTION,AASLD2018;Harrison,Hepatocellular injury marker
C_AST,measures,BP_HEPATIC_FUNCTION,AASLD2018;Harrison,Hepatic (and muscle) injury marker
C_GGT,measures,BP_HEPATIC_FUNCTION,AASLD2018;Harrison,Biliary/hepatic enzyme
C_TOTAL_BILIRUBIN,measures,BP_HEPATIC_FUNCTION,Harrison,Hepatic clearance marker
C_ALP,measures,BP_HEPATIC_FUNCTION,Harrison,Hepatobiliary/bone enzyme
C_LIVER_CONDITION_HISTORY,measures,BP_HEPATIC_FUNCTION,AASLD2018,Self-reported liver condition reflects hepatic state
C_SERUM_ALBUMIN,measures,BP_PROTEIN_SYNTHESIS,Harrison;AASLD2018,Hepatic synthetic product
C_TOTAL_PROTEIN,measures,BP_PROTEIN_SYNTHESIS,Harrison,Hepatic and immune product
C_GLOBULIN,measures,BP_PROTEIN_SYNTHESIS,Harrison,Immune and hepatic protein
C_BMI,measures,BP_ADIPOSITY,NCEP2001;Grundy2005,Body mass index
C_WAIST_CIRCUMFERENCE,measures,BP_ADIPOSITY,Grundy2005,Central adiposity
C_HIP_CIRCUMFERENCE,measures,BP_ADIPOSITY,Harrison,Body fat distribution
C_BODY_WEIGHT,measures,BP_ADIPOSITY,NCEP2001,Body weight component of BMI
C_ARM_CIRCUMFERENCE,measures,BP_ADIPOSITY,Harrison,Nutritional/body composition
C_HEIGHT,measures,BP_ADIPOSITY,NCEP2001,BMI component
C_UPPER_ARM_LENGTH,measures,BP_MINERAL_BONE_METABOLISM,Harrison,Skeletal growth and proportions
C_UPPER_LEG_LENGTH,measures,BP_MINERAL_BONE_METABOLISM,Harrison,Skeletal growth and proportions
C_SYSTOLIC_BP,measures,BP_BP_REGULATION,ACCAHA2017;WHO_CVD,Direct BP component
C_DIASTOLIC_BP,measures,BP_BP_REGULATION,ACCAHA2017;WHO_CVD,Direct BP component
C_RESTING_PULSE_RATE,measures,BP_CARDIAC_FUNCTION,ACCAHA2017;Framingham,Resting heart rate
C_PULSE_REGULARITY,measures,BP_CARDIAC_FUNCTION,ACCAHA2017,Arrhythmia indicator
C_CHF_HISTORY,measures,BP_CARDIAC_FUNCTION,Framingham;WHO_CVD,Self-report of pump failure
C_CHD_HISTORY,measures,BP_MYOCARDIAL_ISCHEMIA,Framingham;WHO_CVD,Self-report of coronary ischemia
C_ANGINA_HISTORY,measures,BP_MYOCARDIAL_ISCHEMIA,Framingham;ACCAHA2017,Angina is an ischemic symptom
C_MI_HISTORY,measures,BP_MYOCARDIAL_ISCHEMIA,Framingham;WHO_CVD,MI is an ischemic event
C_STROKE_HISTORY,measures,BP_ATHEROSCLEROSIS,WHO_CVD;Framingham,Stroke is an atherothrombotic endpoint
C_SERUM_SODIUM,measures,BP_BP_ELECTROLYTE_BALANCE,Harrison;ACCAHA2017,Electrolyte/osmolar balance; deliberately NOT linked to glucose branch
C_SERUM_OSMOLALITY,measures,BP_BP_ELECTROLYTE_BALANCE,Harrison;ACCAHA2017,Osmolality; leakage safeguard - not on glucose branch
C_SERUM_POTASSIUM,measures,BP_BP_ELECTROLYTE_BALANCE,Harrison;KDIGO2024,Electrolyte balance
C_SERUM_CHLORIDE,measures,BP_BP_ELECTROLYTE_BALANCE,Harrison,Electrolyte balance
C_SERUM_CREATININE,measures,BP_RENAL_FILTRATION,KDIGO2024;CKDEPI2021,eGFR substrate
C_BUN,measures,BP_RENAL_FILTRATION,KDIGO2024,Reflects filtration; leakage safeguard - no glucose branch link
C_URINE_ACR,measures,BP_RENAL_TUBULAR_FUNCTION,KDIGO2024;Harrison,Albuminuria marker
C_KIDNEY_STONES_HISTORY,measures,BP_RENAL_TUBULAR_FUNCTION,Harrison,Stone disease reflects tubular/mineral handling
C_WEAK_KIDNEYS_HISTORY,measures,BP_RENAL_FILTRATION,KDIGO2024,Self-report of kidney dysfunction
C_DIALYSIS_12M,measures,BP_RENAL_FILTRATION,KDIGO2024,Dialysis indicates renal failure
C_BICARBONATE,measures,BP_ACID_BASE_BALANCE,KDIGO2024;Harrison,Metabolic acidosis marker
C_SERUM_CALCIUM,measures,BP_MINERAL_BONE_METABOLISM,KDIGO2024;Harrison,Calcium-phosphate axis
C_SERUM_PHOSPHORUS,measures,BP_MINERAL_BONE_METABOLISM,KDIGO2024;Harrison,Calcium-phosphate axis
C_HSCRP,measures,BP_SYSTEMIC_INFLAMMATION,Ridker2003;Harrison,Systemic inflammation marker
C_WBC_COUNT,measures,BP_SYSTEMIC_INFLAMMATION,Ridker2003;Harrison,Inflammatory marker
C_WBC_COUNT,measures,BP_IMMUNE_RESPONSE,Harrison,Leukocyte count
C_LYMPHOCYTE_PCT,measures,BP_IMMUNE_RESPONSE,Harrison,Leukocyte differential
C_NEUTROPHIL_PCT,measures,BP_IMMUNE_RESPONSE,Harrison,Leukocyte differential
C_LDH,measures,BP_SYSTEMIC_INFLAMMATION,Harrison,Nonspecific tissue-damage / inflammation marker
C_HEMOGLOBIN,measures,BP_HEMATOPOIESIS,Harrison;KDIGO2024,Erythropoiesis endpoint
C_PLATELET_COUNT,measures,BP_HEMATOPOIESIS,Harrison,Thrombopoiesis
C_RDW,measures,BP_HEMATOPOIESIS,Harrison,Erythrocyte size variability
C_SERUM_IRON,measures,BP_IRON_METABOLISM,Harrison,Iron status
C_CREATINE_KINASE,measures,BP_MUSCLE_METABOLISM,Harrison,Muscle injury marker
C_DIABETES_RETINOPATHY_HISTORY,measures,BP_VASCULAR_ENDOTHELIAL_FUNCTION,ADA2024;Harrison,Microvascular complication
C_SMOKING_EVER,measures,EXP_TOBACCO_EXPOSURE,WHO_CVD;Framingham,Ever-smoker
C_SMOKING_CURRENT_STATUS,measures,EXP_TOBACCO_EXPOSURE,WHO_CVD,Current smoking
C_SMOKING_ONSET_AGE,measures,EXP_TOBACCO_EXPOSURE,Framingham,Cumulative exposure
C_SMOKING_INTENSITY_CURRENT,measures,EXP_TOBACCO_EXPOSURE,Framingham,Dose response
C_SMOKING_INTENSITY_FORMER,measures,EXP_TOBACCO_EXPOSURE,Framingham,Historical exposure
C_TOBACCO_CIGAR_EVER,measures,EXP_TOBACCO_EXPOSURE,WHO_CVD,Cigar exposure
C_TOBACCO_ECIG_EVER,measures,EXP_TOBACCO_EXPOSURE,WHO_CVD,E-cigarette exposure
C_TOBACCO_SMOKELESS_EVER,measures,EXP_TOBACCO_EXPOSURE,WHO_CVD,Smokeless exposure
C_ALCOHOL_EVER,measures,EXP_ALCOHOL_EXPOSURE,WHO_CVD;AASLD2018,Ever-drinker
C_ALCOHOL_FREQUENCY,measures,EXP_ALCOHOL_EXPOSURE,WHO_CVD;AASLD2018,Drinking frequency
C_ALCOHOL_DRINKS_PER_DAY,measures,EXP_ALCOHOL_EXPOSURE,WHO_CVD;AASLD2018,Drinking intensity
C_ALCOHOL_BINGE_FREQUENCY,measures,EXP_ALCOHOL_EXPOSURE,WHO_CVD,Binge pattern
C_ALCOHOL_LIFETIME_HEAVY,measures,EXP_ALCOHOL_EXPOSURE,AASLD2018;WHO_CVD,Lifetime heavy exposure
C_DIET_SELF_RATED_QUALITY,measures,EXP_DIETARY_PATTERN,NCEP2001;WHO_CVD,Global diet rating
C_DIET_MILK_FREQUENCY,measures,EXP_DIETARY_PATTERN,WHO_CVD,Dairy intake proxy
C_DIET_MEALS_AWAY,measures,EXP_DIETARY_PATTERN,WHO_CVD,Eating-out exposure
C_DIET_FAST_FOOD,measures,EXP_DIETARY_PATTERN,WHO_CVD,Fast-food exposure
C_DIET_READY_TO_EAT,measures,EXP_DIETARY_PATTERN,WHO_CVD,Convenience food
C_DIET_FROZEN_MEALS,measures,EXP_DIETARY_PATTERN,WHO_CVD,Ultra-processed proxy
C_PHYSICAL_ACTIVITY_VIGOROUS_WORK,measures,EXP_PHYSICAL_ACTIVITY,WHO_CVD;Grundy2005,Vigorous work
C_PHYSICAL_ACTIVITY_MODERATE_WORK,measures,EXP_PHYSICAL_ACTIVITY,WHO_CVD,Moderate work
C_PHYSICAL_ACTIVITY_ACTIVE_TRANSPORT,measures,EXP_PHYSICAL_ACTIVITY,WHO_CVD,Active transport
C_PHYSICAL_ACTIVITY_VIGOROUS_RECREATION,measures,EXP_PHYSICAL_ACTIVITY,WHO_CVD,Vigorous recreation
C_PHYSICAL_ACTIVITY_MODERATE_RECREATION,measures,EXP_PHYSICAL_ACTIVITY,WHO_CVD,Moderate recreation
C_SEDENTARY_TIME,measures,EXP_SEDENTARY_BEHAVIOR,WHO_CVD;Grundy2005,Sedentary exposure
C_POVERTY_INCOME_RATIO,measures,SOC_SOCIOECONOMIC_STATUS,WHO_CVD;Framingham,SES indicator
C_HOUSEHOLD_INCOME,measures,SOC_SOCIOECONOMIC_STATUS,WHO_CVD,SES indicator
C_EDUCATION_LEVEL,measures,SOC_SOCIOECONOMIC_STATUS,WHO_CVD,Health-literacy proxy
C_MARITAL_STATUS,measures,SOC_SOCIAL_CONTEXT,WHO_CVD,Social support
C_HOUSEHOLD_SIZE,measures,SOC_SOCIAL_CONTEXT,WHO_CVD,Living conditions
C_BIRTH_COUNTRY,measures,SOC_SOCIAL_CONTEXT,CDC_NHANES,Environmental exposure
C_YEARS_IN_US,measures,SOC_SOCIAL_CONTEXT,CDC_NHANES,Acculturation
C_RACE_ETHNICITY,measures,SOC_SOCIAL_CONTEXT,CDC_NHANES,Demographic context
C_EXAM_SEASON,measures,ENV_EXAMINATION_SEASON,CDC_NHANES,Biomarker confounding
"""

PROCESS_TO_DISEASE_CSV = """source_id,relation,target_id,mechanism_strength,evidence_ids,notes
BP_GLUCOSE_REGULATION,contributes_to,D_DIABETES,primary,ADA2024;Williams,Central mechanism
BP_INSULIN_SENSITIVITY,contributes_to,D_DIABETES,primary,ADA2024;Williams,Upstream mechanism
BP_ADIPOSITY,contributes_to,D_DIABETES,primary,NCEP2001;Grundy2005,Obesity-diabetes axis
BP_SYSTEMIC_INFLAMMATION,contributes_to,D_DIABETES,contributing,Ridker2003;Harrison,Inflammatory contribution
BP_LIPID_METABOLISM,contributes_to,D_DIABETES,contributing,NCEP2001;Grundy2005,Lipid-glucose crosstalk
EXP_DIETARY_PATTERN,contributes_to,D_DIABETES,contributing,WHO_CVD;NCEP2001,Modifiable risk
EXP_PHYSICAL_ACTIVITY,contributes_to,D_DIABETES,contributing,WHO_CVD,Protective
EXP_SEDENTARY_BEHAVIOR,contributes_to,D_DIABETES,contributing,WHO_CVD,Risk
EXP_TOBACCO_EXPOSURE,contributes_to,D_DIABETES,contributing,WHO_CVD;Framingham,Risk
SOC_SOCIOECONOMIC_STATUS,contributes_to,D_DIABETES,contributing,WHO_CVD;Framingham,SES gradient
BP_BP_REGULATION,contributes_to,D_HYPERTENSION,primary,ACCAHA2017;WHO_CVD,Central
BP_BP_ELECTROLYTE_BALANCE,contributes_to,D_HYPERTENSION,primary,ACCAHA2017;Harrison,Sodium/osmolality-BP axis
BP_VASCULAR_ENDOTHELIAL_FUNCTION,contributes_to,D_HYPERTENSION,primary,WHO_CVD;Framingham,Endothelial mechanism
BP_RENAL_FILTRATION,contributes_to,D_HYPERTENSION,contributing,KDIGO2024,Renovascular contribution
BP_ADIPOSITY,contributes_to,D_HYPERTENSION,contributing,NCEP2001,Obesity-HTN axis
BP_SYSTEMIC_INFLAMMATION,contributes_to,D_HYPERTENSION,contributing,Ridker2003,Inflammatory contribution
BP_URIC_ACID_METABOLISM,contributes_to,D_HYPERTENSION,contributing,Harrison,Uric-acid / BP axis
EXP_ALCOHOL_EXPOSURE,contributes_to,D_HYPERTENSION,contributing,WHO_CVD;Harrison,Alcohol-BP axis
EXP_DIETARY_PATTERN,contributes_to,D_HYPERTENSION,contributing,WHO_CVD;NCEP2001,Modifiable risk
SOC_SOCIOECONOMIC_STATUS,contributes_to,D_HYPERTENSION,contributing,WHO_CVD,SES gradient
BP_RENAL_FILTRATION,contributes_to,D_CKD,primary,KDIGO2024;CKDEPI2021,Central
BP_RENAL_TUBULAR_FUNCTION,contributes_to,D_CKD,primary,KDIGO2024,Albuminuria marker
BP_ACID_BASE_BALANCE,contributes_to,D_CKD,primary,KDIGO2024,Metabolic acidosis in CKD
BP_MINERAL_BONE_METABOLISM,contributes_to,D_CKD,contributing,KDIGO2024,CKD-MBD axis
BP_BP_REGULATION,contributes_to,D_CKD,contributing,KDIGO2024;ACCAHA2017,Hypertensive nephropathy
BP_GLUCOSE_REGULATION,contributes_to,D_CKD,contributing,ADA2024;KDIGO2024,Diabetic nephropathy
BP_SYSTEMIC_INFLAMMATION,contributes_to,D_CKD,contributing,Ridker2003;KDIGO2024,Inflammatory contribution
BP_HEMATOPOIESIS,contributes_to,D_CKD,contributing,KDIGO2024,Anemia of CKD
BP_URIC_ACID_METABOLISM,contributes_to,D_CKD,contributing,Harrison,Uric-acid nephropathy
BP_IRON_METABOLISM,contributes_to,D_CKD,contributing,KDIGO2024,Anemia of CKD
BP_IMMUNE_RESPONSE,contributes_to,D_CKD,contributing,KDIGO2024,Inflammatory contribution
BP_LIPID_METABOLISM,contributes_to,D_DYSLIPIDEMIA,primary,NCEP2001;Grundy2005,Central
BP_HEPATIC_FUNCTION,contributes_to,D_DYSLIPIDEMIA,primary,AASLD2018;NCEP2001,Hepatic lipid output
BP_ADIPOSITY,contributes_to,D_DYSLIPIDEMIA,primary,NCEP2001;Grundy2005,Obesity-dyslipidemia
BP_INSULIN_SENSITIVITY,contributes_to,D_DYSLIPIDEMIA,contributing,Grundy2005,Insulin-resistant dyslipidemia
EXP_DIETARY_PATTERN,contributes_to,D_DYSLIPIDEMIA,contributing,NCEP2001;WHO_CVD,Modifiable
EXP_PHYSICAL_ACTIVITY,contributes_to,D_DYSLIPIDEMIA,contributing,WHO_CVD,Protective
EXP_ALCOHOL_EXPOSURE,contributes_to,D_DYSLIPIDEMIA,contributing,AASLD2018;NCEP2001,Alcohol-lipid axis
BP_ATHEROSCLEROSIS,contributes_to,D_CVD,primary,WHO_CVD;Framingham,Central
BP_MYOCARDIAL_ISCHEMIA,contributes_to,D_CVD,primary,Framingham;ACCAHA2017,Central
BP_VASCULAR_ENDOTHELIAL_FUNCTION,contributes_to,D_CVD,primary,WHO_CVD;Framingham,Endothelial
BP_LIPID_METABOLISM,contributes_to,D_CVD,primary,NCEP2001;Framingham,Lipid risk
BP_CARDIAC_FUNCTION,contributes_to,D_CVD,contributing,ACCAHA2017;Framingham,Heart failure / arrhythmia risk
BP_BP_REGULATION,contributes_to,D_CVD,contributing,ACCAHA2017;Framingham,BP risk
BP_SYSTEMIC_INFLAMMATION,contributes_to,D_CVD,contributing,Ridker2003;Framingham,Inflammatory risk
BP_GLUCOSE_REGULATION,contributes_to,D_CVD,contributing,ADA2024;WHO_CVD,Diabetes-CVD axis
BP_HEMATOPOIESIS,contributes_to,D_CVD,contributing,Harrison,Thrombotic risk
BP_IRON_METABOLISM,contributes_to,D_CVD,contributing,Harrison,Iron-CVD axis
BP_IMMUNE_RESPONSE,contributes_to,D_CVD,contributing,Harrison,Inflammatory contribution
EXP_TOBACCO_EXPOSURE,contributes_to,D_CVD,primary,WHO_CVD;Framingham,Modifiable
EXP_PHYSICAL_ACTIVITY,contributes_to,D_CVD,contributing,WHO_CVD,Protective
SOC_SOCIOECONOMIC_STATUS,contributes_to,D_CVD,contributing,WHO_CVD,SES gradient
SOC_SOCIAL_CONTEXT,contributes_to,D_CVD,contributing,WHO_CVD,Social context
BP_GLUCOSE_REGULATION,contributes_to,D_METABOLIC_SYNDROME,primary,NCEP2001;Grundy2005,Component criterion
BP_INSULIN_SENSITIVITY,contributes_to,D_METABOLIC_SYNDROME,primary,Grundy2005;ADA2024,Upstream
BP_LIPID_METABOLISM,contributes_to,D_METABOLIC_SYNDROME,primary,NCEP2001;Grundy2005,Component criterion
BP_ADIPOSITY,contributes_to,D_METABOLIC_SYNDROME,primary,NCEP2001;Grundy2005,Component criterion
BP_BP_REGULATION,contributes_to,D_METABOLIC_SYNDROME,primary,ACCAHA2017;Grundy2005,Component criterion
EXP_DIETARY_PATTERN,contributes_to,D_METABOLIC_SYNDROME,contributing,WHO_CVD;Grundy2005,Modifiable
EXP_PHYSICAL_ACTIVITY,contributes_to,D_METABOLIC_SYNDROME,contributing,WHO_CVD,Protective
EXP_SEDENTARY_BEHAVIOR,contributes_to,D_METABOLIC_SYNDROME,contributing,WHO_CVD,Risk
BP_MUSCLE_METABOLISM,contributes_to,D_METABOLIC_SYNDROME,contributing,Harrison;Grundy2005,Skeletal muscle is the principal site of insulin-mediated glucose uptake
BP_HEPATIC_FUNCTION,contributes_to,D_LIVER_DISEASE,primary,AASLD2018;Harrison,Central
BP_LIPID_METABOLISM,contributes_to,D_LIVER_DISEASE,primary,AASLD2018;NCEP2001,Hepatic lipid
BP_INSULIN_SENSITIVITY,contributes_to,D_LIVER_DISEASE,primary,AASLD2018;ADA2024,Insulin resistance drives NAFLD
BP_ADIPOSITY,contributes_to,D_LIVER_DISEASE,contributing,AASLD2018;Grundy2005,Obesity-NAFLD
BP_GLUCOSE_REGULATION,contributes_to,D_LIVER_DISEASE,contributing,ADA2024;AASLD2018,Diabetes-NAFLD
BP_SYSTEMIC_INFLAMMATION,contributes_to,D_LIVER_DISEASE,contributing,AASLD2018;Ridker2003,Inflammatory contribution
BP_PROTEIN_SYNTHESIS,contributes_to,D_LIVER_DISEASE,contributing,AASLD2018;Harrison,Hepatic synthetic dysfunction
EXP_ALCOHOL_EXPOSURE,contributes_to,D_LIVER_DISEASE,primary,AASLD2018;WHO_CVD,Alcohol-liver axis
EXP_DIETARY_PATTERN,contributes_to,D_LIVER_DISEASE,contributing,AASLD2018;WHO_CVD,Modifiable
"""

CONCEPT_TO_DISEASE_CSV = """source_id,relation,target_id,evidence_ids,notes
C_AGE,associated_with,D_DIABETES,ADA2024;Framingham,Age is a dominant risk factor
C_AGE,associated_with,D_HYPERTENSION,ACCAHA2017,Age is a dominant risk factor
C_AGE,associated_with,D_CKD,KDIGO2024,Age is a dominant risk factor
C_AGE,associated_with,D_DYSLIPIDEMIA,NCEP2001,Age is a dominant risk factor
C_AGE,associated_with,D_CVD,Framingham;WHO_CVD,Age is a dominant risk factor
C_AGE,associated_with,D_METABOLIC_SYNDROME,Grundy2005,Age is a dominant risk factor
C_AGE,associated_with,D_LIVER_DISEASE,AASLD2018,Age is a dominant risk factor
C_BIOLOGICAL_SEX,associated_with,D_CVD,Framingham;WHO_CVD,Sex-specific CVD risk profile
C_BIOLOGICAL_SEX,associated_with,D_CKD,KDIGO2024,Sex-specific CKD progression
C_FAMILY_HISTORY_PREMATURE_MI,risk_factor_for,D_CVD,Framingham;ACCAHA2017,Family history of premature MI; risk-factor edge (not a diagnostic criterion)
C_FAMILY_HISTORY_DIABETES,risk_factor_for,D_DIABETES,ADA2024,Family history of diabetes; risk-factor edge (not a diagnostic criterion)
C_SELF_RATED_HEALTH,associated_with,D_DIABETES,WHO_CVD;CDC_NHANES,Self-rated health association
C_SELF_RATED_HEALTH,associated_with,D_CVD,WHO_CVD;CDC_NHANES,Self-rated health association
C_SELF_RATED_HEALTH,associated_with,D_CKD,KDIGO2024;CDC_NHANES,Self-rated health association
C_SELF_RATED_HEALTH,associated_with,D_METABOLIC_SYNDROME,Grundy2005;CDC_NHANES,Self-rated health association
C_PREDIABETES_AWARENESS,associated_with,D_DIABETES,ADA2024,Prediabetes awareness predicts incident diabetes
C_LIVER_CONDITION_HISTORY,associated_with,D_LIVER_DISEASE,AASLD2018,Self-report of liver condition; needs_review due to catalog/deployed inconsistency
"""

DIAGNOSTIC_CRITERIA_CSV = """source_id,relation,target_id,criterion_type,evidence_ids,notes
C_HBA1C,diagnostic_criterion_for,D_DIABETES,primary_criterion,ADA2024,HbA1c >= 6.5 percent
C_FASTING_GLUCOSE,diagnostic_criterion_for,D_DIABETES,primary_criterion,ADA2024,FPG >= 126 mg/dL
C_SYSTOLIC_BP,diagnostic_criterion_for,D_HYPERTENSION,primary_criterion,ACCAHA2017,Mean SBP >= 130 mmHg
C_DIASTOLIC_BP,diagnostic_criterion_for,D_HYPERTENSION,primary_criterion,ACCAHA2017,Mean DBP >= 80 mmHg
C_SERUM_CREATININE,diagnostic_criterion_for,D_CKD,primary_criterion,KDIGO2024,eGFR < 60 derived from creatinine
C_URINE_ACR,diagnostic_criterion_for,D_CKD,primary_criterion,KDIGO2024,UACR >= 30 mg/g
C_WEAK_KIDNEYS_HISTORY,diagnostic_criterion_for,D_CKD,self_report_criterion,KDIGO2024,KIQ022 = 1
C_DIALYSIS_12M,diagnostic_criterion_for,D_CKD,self_report_criterion,KDIGO2024,KIQ025 = 1
C_TOTAL_CHOLESTEROL,diagnostic_criterion_for,D_DYSLIPIDEMIA,primary_criterion,NCEP2001,TC >= 200 mg/dL
C_HDL_CHOLESTEROL,diagnostic_criterion_for,D_DYSLIPIDEMIA,primary_criterion,NCEP2001,HDL < 40/50 mg/dL M/F
C_TRIGLYCERIDES,diagnostic_criterion_for,D_DYSLIPIDEMIA,primary_criterion,NCEP2001,TG >= 150 mg/dL
C_CHF_HISTORY,diagnostic_criterion_for,D_CVD,self_report_criterion,Framingham,MCQ160B = 1
C_CHD_HISTORY,diagnostic_criterion_for,D_CVD,self_report_criterion,Framingham,MCQ160C = 1
C_ANGINA_HISTORY,diagnostic_criterion_for,D_CVD,self_report_criterion,Framingham,MCQ160D = 1
C_MI_HISTORY,diagnostic_criterion_for,D_CVD,self_report_criterion,Framingham,MCQ160E = 1
C_STROKE_HISTORY,diagnostic_criterion_for,D_CVD,self_report_criterion,Framingham,MCQ160F = 1
C_WAIST_CIRCUMFERENCE,diagnostic_criterion_for,D_METABOLIC_SYNDROME,component_criterion,Grundy2005,Waist > 102/88 cm M/F
C_TRIGLYCERIDES,diagnostic_criterion_for,D_METABOLIC_SYNDROME,component_criterion,Grundy2005,TG >= 150 mg/dL
C_HDL_CHOLESTEROL,diagnostic_criterion_for,D_METABOLIC_SYNDROME,component_criterion,Grundy2005,HDL < 40/50 mg/dL M/F
C_SYSTOLIC_BP,diagnostic_criterion_for,D_METABOLIC_SYNDROME,component_criterion,Grundy2005,BP >= 130/85 mmHg
C_DIASTOLIC_BP,diagnostic_criterion_for,D_METABOLIC_SYNDROME,component_criterion,Grundy2005,BP >= 130/85 mmHg
C_FASTING_GLUCOSE,diagnostic_criterion_for,D_METABOLIC_SYNDROME,component_criterion,Grundy2005,FPG >= 100 mg/dL
C_ALT,diagnostic_criterion_for,D_LIVER_DISEASE,primary_criterion,AASLD2018,ALT > upper limit
C_AST,diagnostic_criterion_for,D_LIVER_DISEASE,primary_criterion,AASLD2018,AST > upper limit
C_GGT,diagnostic_criterion_for,D_LIVER_DISEASE,primary_criterion,AASLD2018,GGT > ~50 U/L
C_BMI,diagnostic_criterion_for,D_LIVER_DISEASE,component_criterion,AASLD2018,BMI >= 25 required with elevated enzymes
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_phase1b():
    if not CONCEPT_NODES_CSV.exists():
        raise FileNotFoundError(f"Phase 1B concept nodes not found: {CONCEPT_NODES_CSV}")
    concepts = pd.read_csv(CONCEPT_NODES_CSV, dtype=str, keep_default_na=False)
    required = {"concept_id", "concept_label", "concept_type", "measurement_domain"}
    missing = required - set(concepts.columns)
    if missing:
        raise ValueError(f"concept_nodes.csv missing columns: {missing}")
    return concepts


def explode_evidence(cell: str) -> list:
    return [e.strip() for e in cell.split(";") if e.strip()]


def validate_ids(df: pd.DataFrame, col: str, valid_set: set, label: str, errors: list):
    bad = sorted({v for v in df[col].tolist() if v not in valid_set})
    if bad:
        errors.append({"check": f"{label}_invalid_ids", "column": col, "invalid": bad})


def validate_evidence(df: pd.DataFrame, evidence_ids: set, table_name: str, errors: list):
    if "evidence_ids" not in df.columns:
        return
    bad = set()
    for cell in df["evidence_ids"]:
        for e in explode_evidence(cell):
            if e not in evidence_ids:
                bad.add(e)
    if bad:
        errors.append({
            "check": "unknown_evidence_ids",
            "table": table_name,
            "unknown": sorted(bad),
        })


def compute_reachability(
    concept_to_process: pd.DataFrame,
    process_to_disease: pd.DataFrame,
    concept_to_disease: pd.DataFrame,
    disease_ids: set,
) -> dict:
    """BFS from every concept over the predictive layer; return which diseases each reaches."""
    adj = defaultdict(set)
    for _, r in concept_to_process.iterrows():
        adj[r["source_id"]].add(r["target_id"])
    for _, r in process_to_disease.iterrows():
        adj[r["source_id"]].add(r["target_id"])
    for _, r in concept_to_disease.iterrows():
        adj[r["source_id"]].add(r["target_id"])

    reach = {}
    for start in list(adj.keys()):
        seen = set()
        frontier = [start]
        while frontier:
            n = frontier.pop()
            if n in seen:
                continue
            seen.add(n)
            for nxt in adj.get(n, ()):
                if nxt not in seen:
                    frontier.append(nxt)
        reach[start] = {s for s in seen if s in disease_ids}
    return reach


def shortest_path(
    concept_to_process: pd.DataFrame,
    process_to_disease: pd.DataFrame,
    concept_to_disease: pd.DataFrame,
    start: str,
    goal: str,
    max_len: int = 6,
) -> list:
    """Return the shortest path start -> ... -> goal in the predictive layer, or []."""
    adj = defaultdict(list)
    for _, r in concept_to_process.iterrows():
        adj[r["source_id"]].append(r["target_id"])
    for _, r in process_to_disease.iterrows():
        adj[r["source_id"]].append(r["target_id"])
    for _, r in concept_to_disease.iterrows():
        adj[r["source_id"]].append(r["target_id"])

    from collections import deque
    q = deque([(start, [start])])
    seen = {start}
    while q:
        node, path = q.popleft()
        if node == goal and len(path) > 1:
            return path
        if len(path) >= max_len:
            continue
        for nxt in adj.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append((nxt, path + [nxt]))
    return []


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    errors = []
    warnings = []

    # -- Load Phase 1B --
    concepts_df = load_phase1b()
    valid_concepts = set(concepts_df["concept_id"])
    print(f"Loaded {len(valid_concepts)} concepts from Phase 1B.")

    # -- Parse our tables --
    diseases = parse(DISEASES_CSV)
    processes = parse(PROCESS_NODES_CSV)
    evidence = parse(EVIDENCE_REGISTRY_CSV)
    ctp = parse(CONCEPT_TO_PROCESS_CSV)
    ptd = parse(PROCESS_TO_DISEASE_CSV)
    ctd = parse(CONCEPT_TO_DISEASE_CSV)
    diag = parse(DIAGNOSTIC_CRITERIA_CSV)

    valid_diseases = set(diseases["disease_id"])
    valid_processes = set(processes["process_id"])
    valid_evidence = set(evidence["evidence_id"])

    # -- Validate IDs --
    validate_ids(ctp, "source_id", valid_concepts, "ctp.source", errors)
    validate_ids(ctp, "target_id", valid_processes, "ctp.target", errors)
    validate_ids(ptd, "source_id", valid_processes, "ptd.source", errors)
    validate_ids(ptd, "target_id", valid_diseases, "ptd.target", errors)
    validate_ids(ctd, "source_id", valid_concepts, "ctd.source", errors)
    validate_ids(ctd, "target_id", valid_diseases, "ctd.target", errors)
    validate_ids(diag, "source_id", valid_concepts, "diag.source", errors)
    validate_ids(diag, "target_id", valid_diseases, "diag.target", errors)

    # -- Validate evidence references --
    validate_evidence(ctp, valid_evidence, "concept_to_process", errors)
    validate_evidence(ptd, valid_evidence, "process_to_disease", errors)
    validate_evidence(ctd, valid_evidence, "concept_to_disease_direct", errors)
    validate_evidence(diag, valid_evidence, "diagnostic_criteria", errors)
    validate_evidence(processes, valid_evidence, "process_nodes", errors)

    # -- Coverage: every concept must have at least one outgoing edge --
    covered = (
        set(ctp["source_id"])
        | set(ctd["source_id"])
        | set(diag["source_id"])
    )
    uncovered = sorted(valid_concepts - covered)
    if uncovered:
        errors.append({
            "check": "concepts_without_outgoing_edges",
            "concepts": uncovered,
        })

    # -- Every process must have >=1 incoming concept edge --
    incoming = Counter(ctp["target_id"])
    orphan_processes = sorted(valid_processes - set(incoming))
    if orphan_processes:
        errors.append({
            "check": "orphan_processes_no_incoming_concept",
            "processes": orphan_processes,
        })

    # -- Every disease must have >=3 'primary' process edges --
    primary_count = (
        ptd[ptd["mechanism_strength"] == "primary"]
        .groupby("target_id")
        .size()
        .to_dict()
    )
    thin_diseases = [
        {"disease": d, "primary_process_count": primary_count.get(d, 0)}
        for d in valid_diseases
        if primary_count.get(d, 0) < 3
    ]
    if thin_diseases:
        errors.append({
            "check": "diseases_with_lt_3_primary_process_edges",
            "detail": thin_diseases,
        })

    # -- Safety: sodium/osmolality restricted to BP electrolyte balance only --
    sod_osm = {"C_SERUM_SODIUM", "C_SERUM_OSMOLALITY"}
    bad_targets = ctp[ctp["source_id"].isin(sod_osm) & (ctp["target_id"] != "BP_BP_ELECTROLYTE_BALANCE")]
    if len(bad_targets):
        errors.append({
            "check": "sodium_osmolality_restriction_violated",
            "detail": bad_targets.to_dict(orient="records"),
        })

    # -- Safety: BP electrolyte balance must not feed diabetes or MetS --
    banned_targets = {"D_DIABETES", "D_METABOLIC_SYNDROME"}
    bad_bp_electrolyte = ptd[(ptd["source_id"] == "BP_BP_ELECTROLYTE_BALANCE") & (ptd["target_id"].isin(banned_targets))]
    if len(bad_bp_electrolyte):
        errors.append({
            "check": "bp_electrolyte_leaks_into_diabetes_or_mets",
            "detail": bad_bp_electrolyte.to_dict(orient="records"),
        })

    # -- Add review_status + graph_layer columns --
    for df in (ctp, ptd, ctd):
        df["review_status"] = "draft"
        df["graph_layer"] = "predictive"
    diag["review_status"] = "draft"
    diag["graph_layer"] = "provenance"

    # -- Leakage audit: predictive-layer paths from diagnostic sources to own disease --
    predictive_reach = compute_reachability(ctp, ptd, ctd, valid_diseases)
    leakage_audit = []
    for _, r in diag.iterrows():
        src = r["source_id"]
        tgt = r["target_id"]
        path = shortest_path(ctp, ptd, ctd, src, tgt)
        if path:
            leakage_audit.append({
                "concept": src,
                "disease": tgt,
                "path_exists": True,
                "example_path": path,
                "note": "Diagnostic concept is reachable from itself to its own disease via a process. Phase 2 patient-graph masking will need to neutralise this concept node for this disease's view.",
            })

    # -- Emit files --
    diseases.to_csv(OUT_DISEASE, index=False)
    processes.to_csv(OUT_PROCESS, index=False)
    evidence.to_csv(OUT_EVIDENCE, index=False)
    ctp.to_csv(OUT_CTP, index=False)
    ptd.to_csv(OUT_PTD, index=False)
    ctd.to_csv(OUT_CTD, index=False)
    diag.to_csv(OUT_DIAG, index=False)

    # -- Per-disease reachability summary --
    per_disease = {}
    for d_id, d_label in zip(diseases["disease_id"], diseases["disease_label"]):
        direct_concepts = set(ctd[ctd["target_id"] == d_id]["source_id"])
        processes_feed = set(ptd[ptd["target_id"] == d_id]["source_id"])
        # Which concepts feed any of those processes?
        upstream = set(
            ctp[ctp["target_id"].isin(processes_feed)]["source_id"]
        )
        all_contributing = direct_concepts | upstream
        primaries = (
            ptd[(ptd["target_id"] == d_id) & (ptd["mechanism_strength"] == "primary")]["source_id"].tolist()
        )
        contribs = (
            ptd[(ptd["target_id"] == d_id) & (ptd["mechanism_strength"] == "contributing")]["source_id"].tolist()
        )
        per_disease[d_id] = {
            "disease_label": d_label,
            "primary_processes": primaries,
            "contributing_processes": contribs,
            "direct_concept_associations": sorted(direct_concepts),
            "concepts_reaching_disease_via_process": sorted(upstream - direct_concepts),
            "total_concepts_contributing": len(all_contributing),
        }

    summary = {
        "verdict": "PASS" if not errors else "FAIL",
        "errors": errors,
        "warnings": warnings,
        "counts": {
            "diseases": len(diseases),
            "processes": len(processes),
            "evidence_sources": len(evidence),
            "concept_to_process_edges": len(ctp),
            "process_to_disease_edges": len(ptd),
            "concept_to_disease_direct_edges": len(ctd),
            "diagnostic_criterion_edges": len(diag),
            "total_edges": len(ctp) + len(ptd) + len(ctd) + len(diag),
        },
        "validation_checks": {
            "all_concepts_have_outgoing_edge": len(uncovered) == 0,
            "no_orphan_processes": len(orphan_processes) == 0,
            "every_disease_has_ge3_primary": len(thin_diseases) == 0,
            "sodium_osmolality_isolated": len(bad_targets) == 0,
            "bp_electrolyte_does_not_reach_diabetes_or_mets": len(bad_bp_electrolyte) == 0,
        },
        "per_disease_reachability": per_disease,
        "predictive_layer_leakage_audit": {
            "total_flagged": len(leakage_audit),
            "entries": leakage_audit,
            "interpretation": (
                "Each entry below is a diagnostic-criterion concept that, in the "
                "current predictive-layer graph, is reachable to its own disease "
                "through a concept -> process -> disease path. Phase 2 patient-graph "
                "construction must neutralise (mask) the feature values for these "
                "concepts within that disease's view. This is the graph-side analogue "
                "of the tabular-branch pre-attention leakage mask."
            ),
        },
        "outputs": {
            "disease_nodes": str(OUT_DISEASE.relative_to(ROOT)),
            "process_nodes": str(OUT_PROCESS.relative_to(ROOT)),
            "evidence_registry": str(OUT_EVIDENCE.relative_to(ROOT)),
            "concept_to_process_edges": str(OUT_CTP.relative_to(ROOT)),
            "process_to_disease_edges": str(OUT_PTD.relative_to(ROOT)),
            "concept_to_disease_direct_edges": str(OUT_CTD.relative_to(ROOT)),
            "diagnostic_criterion_edges": str(OUT_DIAG.relative_to(ROOT)),
        },
    }
    with open(OUT_SUMMARY, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # -- Console --
    print("=" * 78)
    print(f"PHASE 1C BUILD   [{summary['verdict']}]")
    print("=" * 78)
    for k, v in summary["counts"].items():
        print(f"  {k:34s}: {v}")
    print()
    print("Validation checks:")
    for k, v in summary["validation_checks"].items():
        print(f"  {'[PASS]' if v else '[FAIL]'}  {k}")
    print()
    if errors:
        print("--- ERRORS ---")
        for e in errors:
            print(json.dumps(e, indent=2))
        print()
    print("Per-disease reachability:")
    for d_id, info in per_disease.items():
        print(f"  {d_id:24s}  primary={len(info['primary_processes'])}  "
              f"contributing={len(info['contributing_processes'])}  "
              f"direct_concepts={len(info['direct_concept_associations'])}  "
              f"concepts_via_process={len(info['concepts_reaching_disease_via_process'])}  "
              f"total={info['total_concepts_contributing']}")
    print()
    print(f"Leakage audit flagged: {len(leakage_audit)} concept/disease pair(s) "
          "where a diagnostic concept reaches its own disease through a process.")
    for entry in leakage_audit:
        print(f"  {entry['concept']:34s} -> {entry['disease']:24s}  via {' -> '.join(entry['example_path'])}")
    print()
    print("Outputs written to:", OUT.relative_to(ROOT))
    for k, v in summary["outputs"].items():
        print(f"  {k:34s} -> {v}")
    print()
    return 0 if not errors else 2


if __name__ == "__main__":
    sys.exit(main())
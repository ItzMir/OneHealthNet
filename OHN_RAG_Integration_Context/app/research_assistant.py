import logging
import os
import re
import threading
import time
from collections import deque
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from google import genai
from google.genai import types
from pydantic import BaseModel, Field, field_validator


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/research-assistant",
    tags=["Research Assistant"],
)

MODEL_ID = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

# A small request limit protects the public demo from excessive API usage.
MAX_CALLS_PER_HOUR = 40
_call_times = deque()
_call_lock = threading.Lock()


class ResearchQuestion(BaseModel):
    question: str = Field(min_length=4, max_length=500)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 4:
            raise ValueError("Please enter a longer question.")
        return value


# This is the assistant's retrieval corpus.
# It contains project documentation only, never assessment records.
KNOWLEDGE_BASE = [
    {
        "title": "Project overview and purpose",
        "content": """
        OneHealthNet is a research-stage multi-disease risk-screening
        application. It explores whether routinely collected health
        information can support simultaneous risk estimation across
        interconnected chronic diseases.

        It produces seven risk estimates: type 2 diabetes,
        hypertension, chronic kidney disease, dyslipidemia,
        cardiovascular disease, metabolic syndrome, and a liver
        disease risk proxy.

        The application is for research and early risk awareness.
        It is not a medical diagnosis, does not replace a clinician,
        and does not provide treatment recommendations.
        """,
    },
    {
        "title": "Model architecture and inference",
        "content": """
        OneHealth-Net v3 is a custom multi-task transformer model.
        The input pipeline uses a canonical 104-feature representation.
        A feature tokenizer projects individual features into a
        96-dimensional representation.

        The shared transformer has two encoder layers, six attention
        heads, and a feed-forward width of 384. Disease-specific
        leakage masks are applied before attention. Seven learned
        disease queries pool the relevant representations, followed
        by seven binary prediction heads.

        The deployed inference service loads four independently
        trained model seeds: 42, 123, 456, and 789. Each seed has its
        own saved median imputer and StandardScaler. Each model
        produces seven probabilities. The deployed output is the
        mean of the four probability vectors.

        The deployed inference calculation is performed by the
        OneHealth-Net transformer ensemble, not by Gemini. Gemini
        is used only to answer questions about project documentation.
        """,
    },
    {
        "title": "Data sources and evaluation design",
        "content": """
        The project uses public, de-identified data from the United
        States National Health and Nutrition Examination Survey
        (NHANES), including demographic, examination, laboratory,
        and questionnaire information.

        The application maps assessment fields to a canonical
        104-feature input order. Each ensemble seed has its own
        saved preprocessing artifacts.

        The project documentation reports metrics for a
        NHANES 2021-2023 evaluation cohort. That later cohort was
        consulted during development and is not an untouched,
        independent confirmatory test set. Exact training-cohort
        provenance for the deployed checkpoints still requires
        reconciliation with the latest experiment manifests.

        These figures describe retrospective model evaluation.
        They are not clinical validation results and do not establish
        performance in Bangladesh.
        """,
    },
    {
        "title": "Recorded model performance",
        "content": """
        The deployed inference service records these retrospective
        evaluation metrics for the NHANES 2021-2023 cohort:

        Type 2 diabetes: AUROC 0.8691, AUPRC 0.6361.
        Hypertension: AUROC 0.7986, AUPRC 0.8202.
        Chronic kidney disease: AUROC 0.8832, AUPRC 0.5880.
        Dyslipidemia: AUROC 0.7113, AUPRC 0.7669.
        Cardiovascular disease: AUROC 0.8473, AUPRC 0.4469.
        Metabolic syndrome: AUROC 0.8507, AUPRC 0.7006.
        Liver disease risk proxy: AUROC 0.8252, AUPRC 0.4492.

        The mean AUROC across the seven targets is approximately
        0.8265. AUROC measures ranking discrimination; AUPRC is
        especially useful when the positive class is less common.
        Metrics do not by themselves establish clinical usefulness.
        """,
    },
    {
        "title": "Leakage prevention and operational labels",
        "content": """
        The model uses disease-specific leakage masks. Variables
        used to define a disease target are excluded from that
        disease's model view to reduce direct target leakage.

        The seven targets are operational research labels derived
        from survey-based rules. They are not equivalent to
        clinician-confirmed diagnoses in every case.

        For example, a single estimated glomerular filtration rate
        does not establish chronic kidney disease over time.
        The liver disease output is a risk proxy, not a confirmed
        diagnosis of a specific liver condition. Cardiovascular
        disease labels include self-reported survey information.

        These definitions and limitations should be considered
        when interpreting the model's performance.
        """,
    },
    {
        "title": "Document extraction and user workflow",
        "content": """
        The web application uses a Vue 3 frontend and a FastAPI
        backend. The backend exposes endpoints for health status,
        disease metadata, research metrics, risk prediction,
        and document extraction.

        Document extraction uses PDF text extraction and optional
        OCR, followed by rule-based field matching and plausible
        range checks. Extracted values are shown in an editable
        preview and require user confirmation before being applied.

        This document extraction feature is not an LLM-based
        document understanding system.
        """,
    },
    {
        "title": "Model sensitivity and interpretation",
        "content": """
        The application displays model-sensitivity indicators
        derived from gradients multiplied by standardized inputs.
        These indicators are intended as lightweight signals about
        model sensitivity.

        They are not causal explanations, are not SHAP values,
        and should not be interpreted as proof that a particular
        factor caused a person's risk estimate.
        """,
    },
    {
        "title": "Limitations and responsible use",
        "content": """
        OneHealthNet is research-stage. It has not been clinically
        validated or validated for use in Bangladesh. The reported
        NHANES cohort was consulted during development and is not
        an untouched independent confirmation set.

        Survey-derived operational labels may differ from
        clinician-confirmed diagnoses. Cross-sectional survey
        data do not establish future disease onset. Model metrics
        do not establish clinical utility, fairness, or suitability
        for individual medical decisions.

        The application does not diagnose disease, prescribe
        treatment, or replace advice from a qualified healthcare
        professional.
        """,
    },
]


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "of", "on", "or",
    "our", "the", "this", "to", "was", "we", "what", "when", "where",
    "which", "why", "with", "you", "your", "can", "could", "explain",
    "tell", "about", "work",
}

ALIASES = {
    "performance": {"auroc", "auprc", "metrics", "evaluation"},
    "metrics": {"auroc", "auprc", "performance", "evaluation"},
    "accuracy": {"auroc", "auprc", "performance", "evaluation"},
    "leakage": {"mask", "masking", "target", "label"},
    "masking": {"leakage", "target", "label"},
    "transformer": {"encoder", "attention", "heads", "architecture"},
    "architecture": {"transformer", "encoder", "attention", "model"},
    "data": {"nhanes", "cohort", "survey", "features"},
    "dataset": {"nhanes", "cohort", "survey", "features"},
    "privacy": {"patient", "assessment", "personal", "data"},
    "explainability": {"sensitivity", "gradient", "shap", "causal"},
}


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if token not in STOP_WORDS and len(token) > 1
    }


def retrieve_context(question: str, top_k: int = 4) -> list[dict]:
    query_tokens = _tokens(question)

    expanded_tokens = set(query_tokens)
    for token in query_tokens:
        expanded_tokens.update(ALIASES.get(token, set()))

    if not expanded_tokens:
        return []

    scored = []

    for item in KNOWLEDGE_BASE:
        content_tokens = _tokens(item["content"])
        title_tokens = _tokens(item["title"])

        overlap = expanded_tokens.intersection(content_tokens)
        title_overlap = expanded_tokens.intersection(title_tokens)

        if not overlap and not title_overlap:
            continue

        # Lexical retrieval: word overlap with a small title relevance boost.
        score = (
            len(overlap) / max(len(expanded_tokens), 1)
            + 0.35 * len(title_overlap)
        )

        scored.append((score, item))

    scored.sort(key=lambda result: result[0], reverse=True)

    if not scored or scored[0][0] < 0.04:
        return []

    return [item for _, item in scored[:top_k]]


SYSTEM_INSTRUCTIONS = """
You are the OneHealthNet Research Assistant.

Your role is to answer questions about the OneHealthNet project,
its research documentation, machine-learning architecture,
datasets, retrospective evaluation, API, and limitations.

Use only the supplied project context. Do not invent facts,
metrics, validation results, references, or capabilities.
If the supplied context does not answer the question, say so.

Do not provide personal medical advice, diagnosis, treatment,
or interpretation of a person's health measurements.
If asked for these, explain that this assistant only discusses
project documentation and recommend consulting a qualified
healthcare professional.

Do not claim that Gemini generates the disease-risk predictions.
Those are generated by the separate OneHealth-Net transformer
ensemble.

Be clear, concise, and technically accurate. Distinguish reported
retrospective evaluation from independent or clinical validation.
"""


@lru_cache(maxsize=1)
def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="The research assistant is not configured on the server.",
        )

    return genai.Client(api_key=api_key)


def check_request_limit():
    now = time.monotonic()

    with _call_lock:
        while _call_times and now - _call_times[0] > 3600:
            _call_times.popleft()

        if len(_call_times) >= MAX_CALLS_PER_HOUR:
            raise HTTPException(
                status_code=429,
                detail="The research assistant has reached its hourly demo limit. Please try again later.",
            )

        _call_times.append(now)


@router.post("/ask")
def ask_research_assistant(payload: ResearchQuestion):
    sources = retrieve_context(payload.question)

    if not sources:
        return {
            "answer": (
                "I couldn't find enough information about that topic "
                "in the current OneHealthNet documentation. Try asking "
                "about the model architecture, NHANES data, evaluation "
                "metrics, leakage prevention, or project limitations."
            ),
            "sources": [],
            "model": MODEL_ID,
        }

    source_text = "\n\n".join(
        f"[Source: {item['title']}]\n{item['content'].strip()}"
        for item in sources
    )

    prompt = f"""
PROJECT DOCUMENTATION CONTEXT:
{source_text}

QUESTION:
{payload.question}

Answer using the project context above. Mention uncertainty
when the documentation does not establish a fact. Do not add
outside facts or medical advice.
"""

    check_request_limit()

    try:
        client = get_gemini_client()

        response = client.models.generate_content(
            model=MODEL_ID,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTIONS,
                temperature=0.2,
                max_output_tokens=500,
            ),
        )

        answer = (response.text or "").strip()

        if not answer:
            raise RuntimeError("Gemini returned an empty response.")

        return {
            "answer": answer,
            "sources": [{"title": item["title"]} for item in sources],
            "model": MODEL_ID,
        }

    except HTTPException:
        raise
    except Exception as exc:
        error_message = str(exc)

        api_key = os.getenv("GEMINI_API_KEY", "")
        if api_key:
            error_message = error_message.replace(api_key, "[REDACTED]")

        logger.error(
            "Gemini API error [%s]: %s",
            type(exc).__name__,
            error_message[:1000],
        )

        raise HTTPException(
            status_code=502,
            detail="Gemini request failed. Check the backend terminal log.",
        ) from None
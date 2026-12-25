from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "OneHealthNet"
    APP_ENV: str = "development"
    FRONTEND_BASE_URL: str = "http://127.0.0.1:5173"
    DATABASE_URL: str = "sqlite:///./onehealthnet_dev.db"

    JWT_SECRET_KEY: str = "DEV_ONLY_CHANGE_THIS_SECRET_BEFORE_DEPLOYMENT_32_CHARS_MIN"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 14

    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: str | None = None

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    EMAIL_VERIFICATION_REQUIRED: bool = True
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    SMTP_FROM_NAME: str = "OneHealthNet"
    SMTP_USE_TLS: bool = True
    DEV_SHOW_AUTH_LINKS: bool = True

    MAX_UPLOAD_BYTES: int = 15 * 1024 * 1024

    # Clinical source-rights policy. Unknown fails closed for content processing.
    CLINICAL_RAG_DEPLOYMENT_CONTEXT: str = "unknown"

    # Clinical RAG and explainability. Optional packages are installed separately.
    RAG_EMBEDDING_MODEL: str = "intfloat/multilingual-e5-small"
    RAG_ENABLE_EMBEDDINGS: bool = True
    EXPLAINABILITY_METHOD: str = "integrated_gradients"
    SHAP_NSAMPLES: int = 64
    SHAP_BACKGROUND_DIR: str = "./artifacts/onehealthnet/explainability"

    # Local-only synthetic research simulator. Production startup rejects this flag.
    DEV_RAG_PREVIEW_ENABLED: bool = False
    DEV_RAG_INDEX_DIR: str | None = None
    DEV_RAG_RULES_PATH: str | None = None
    DEV_RAG_RETRIEVAL: str = "auto"
    DEV_RAG_TOP_K: int = 3

    # On-premise language model: drafts evidence summaries only; never selects tests.
    LLM_ENABLED: bool = False
    LLM_PROVIDER: str = "ollama"
    LLM_BASE_URL: str = "http://127.0.0.1:11434"
    LLM_MODEL: str = "qwen3.5:9b"
    LLM_TIMEOUT_SECONDS: int = 45
    LLM_NUM_PREDICT: int = 768
    # Optional Ollama reasoning control. Leave unset unless the model diagnostic
    # confirms that think=false is supported and returns usable JSON content.
    LLM_THINK: bool | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production:
        if settings.DEV_RAG_PREVIEW_ENABLED:
            raise RuntimeError("DEV_RAG_PREVIEW_ENABLED must be false in production.")
        if settings.JWT_SECRET_KEY.startswith("DEV_ONLY") or len(settings.JWT_SECRET_KEY) < 32:
            raise RuntimeError("Set a strong JWT_SECRET_KEY (at least 32 characters) before production.")
        if not settings.COOKIE_SECURE:
            raise RuntimeError("COOKIE_SECURE must be true in production.")
        if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
            raise RuntimeError("Configure SMTP_HOST and SMTP_FROM_EMAIL in production.")
        if settings.DEV_SHOW_AUTH_LINKS:
            raise RuntimeError("DEV_SHOW_AUTH_LINKS must be false in production.")
    if settings.EXPLAINABILITY_METHOD not in {"integrated_gradients", "shap"}:
        raise RuntimeError("EXPLAINABILITY_METHOD must be integrated_gradients or shap.")
    if settings.SHAP_NSAMPLES < 16 or settings.SHAP_NSAMPLES > 512:
        raise RuntimeError("SHAP_NSAMPLES must be between 16 and 512.")
    if settings.LLM_PROVIDER != "ollama":
        raise RuntimeError("Only the local Ollama provider is supported by this build.")
    if not settings.LLM_BASE_URL.startswith(("http://", "https://")):
        raise RuntimeError("LLM_BASE_URL must be an HTTP(S) URL.")
    if settings.LLM_TIMEOUT_SECONDS < 5 or settings.LLM_TIMEOUT_SECONDS > 180:
        raise RuntimeError("LLM_TIMEOUT_SECONDS must be between 5 and 180.")
    if settings.LLM_NUM_PREDICT < 64 or settings.LLM_NUM_PREDICT > 1024:
        raise RuntimeError("LLM_NUM_PREDICT must be between 64 and 1024.")
    if settings.COOKIE_SAMESITE not in {"lax", "strict", "none"}:
        raise RuntimeError("COOKIE_SAMESITE must be lax, strict, or none.")
    if settings.COOKIE_SAMESITE == "none" and not settings.COOKIE_SECURE:
        raise RuntimeError("SameSite=None requires COOKIE_SECURE=true.")
    return settings

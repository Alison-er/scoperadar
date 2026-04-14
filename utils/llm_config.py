import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv():
        return False

load_dotenv()


def _load_env_fallback():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_env_fallback()

DEFAULT_LLM_API_BASE = "https://api.siliconflow.cn/v1"
DEFAULT_LLM_MODEL = "deepseek-ai/DeepSeek-V3.2"


def get_llm_api_key() -> str:
    return (
        os.getenv("LLM_API_KEY", "").strip()
        or os.getenv("SILICONFLOW_API_KEY", "").strip()
    )


def get_llm_api_base() -> str:
    return (
        os.getenv("LLM_API_BASE", "").strip()
        or os.getenv("SILICONFLOW_BASE_URL", "").strip()
        or DEFAULT_LLM_API_BASE
    )


def get_llm_model() -> str:
    return (
        os.getenv("LLM_MODEL", "").strip()
        or os.getenv("SILICONFLOW_MODEL", "").strip()
        or DEFAULT_LLM_MODEL
    )


def get_llm_model_label() -> str:
    label = os.getenv("LLM_MODEL_LABEL", "").strip()
    if label:
        return label
    return get_llm_model().rsplit("/", 1)[-1]


def create_llm_client(api_key: str | None = None):
    from openai import OpenAI

    return OpenAI(
        api_key=api_key or get_llm_api_key(),
        base_url=get_llm_api_base(),
    )

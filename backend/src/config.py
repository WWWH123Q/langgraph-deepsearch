import os
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field


# ============================================================
# Load .env
# ============================================================
# 当前文件一般在：
# backend/src/config.py
#
# 所以：
# Path(__file__).resolve().parent        -> backend/src
# Path(__file__).resolve().parent.parent -> backend
#
# 最终加载：
# backend/.env
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BACKEND_DIR / ".env"

load_dotenv(ENV_PATH, override=True)


class SearchAPI(Enum):
    """Supported search backends."""

    PERPLEXITY = "perplexity"
    TAVILY = "tavily"
    DUCKDUCKGO = "duckduckgo"
    SEARXNG = "searxng"
    ADVANCED = "advanced"

    # Local knowledge-base retrieval
    LOCAL_RAG = "local_rag"

    # Local knowledge-base retrieval + web search
    HYBRID_RAG = "hybrid_rag"


class Configuration(BaseModel):
    """Configuration options for the deep research assistant."""

    # ============================================================
    # Research settings
    # ============================================================

    max_web_research_loops: int = Field(
        default=3,
        title="Research Depth",
        description="Number of research iterations to perform",
    )

    search_api: SearchAPI = Field(
        default=SearchAPI.DUCKDUCKGO,
        title="Search API",
        description="Search backend to use",
    )

    fetch_full_page: bool = Field(
        default=True,
        title="Fetch Full Page",
        description="Include full page content in search results when possible",
    )

    # ============================================================
    # Local RAG settings
    # ============================================================

    local_rag_dir: str = Field(
        default="./knowledge_base",
        title="Local RAG Directory",
        description="Directory containing local knowledge-base files",
    )

    local_rag_top_k: int = Field(
        default=5,
        title="Local RAG Top K",
        description="Number of local knowledge chunks to retrieve",
    )

    hybrid_web_search_api: str = Field(
        default="duckduckgo",
        title="Hybrid Web Search API",
        description="Web search backend used when search_api=hybrid_rag",
    )

    # ============================================================
    # LLM settings
    # ============================================================

    local_llm: str = Field(
        default="llama3.2",
        title="Local Model Name",
        description="Name of the locally hosted LLM, such as Ollama or LM Studio model name",
    )

    llm_provider: str = Field(
        default="ollama",
        title="LLM Provider",
        description="Provider identifier: ollama, lmstudio, or custom",
    )

    llm_api_key: Optional[str] = Field(
        default=None,
        title="LLM API Key",
        description="Optional API key when using custom OpenAI-compatible services",
    )

    llm_base_url: Optional[str] = Field(
        default=None,
        title="LLM Base URL",
        description="Optional base URL when using custom OpenAI-compatible services",
    )

    llm_model_id: Optional[str] = Field(
        default=None,
        title="LLM Model ID",
        description="Optional model identifier for custom OpenAI-compatible services",
    )

    ollama_base_url: str = Field(
        default="http://localhost:11434",
        title="Ollama Base URL",
        description="Base URL for Ollama API without /v1 suffix",
    )

    lmstudio_base_url: str = Field(
        default="http://localhost:1234/v1",
        title="LM Studio Base URL",
        description="Base URL for LM Studio OpenAI-compatible API",
    )

    # ============================================================
    # Output / tool settings
    # ============================================================

    strip_thinking_tokens: bool = Field(
        default=True,
        title="Strip Thinking Tokens",
        description="Whether to strip <think>...</think> sections from model responses",
    )

    use_tool_calling: bool = Field(
        default=False,
        title="Use Tool Calling",
        description="Use tool calling instead of text-based tool call format",
    )

    enable_notes: bool = Field(
        default=True,
        title="Enable Notes",
        description="Whether to store task progress in notes",
    )

    notes_workspace: str = Field(
        default="./notes",
        title="Notes Workspace",
        description="Directory for task notes",
    )

    # ============================================================
    # Server settings
    # ============================================================

    host: str = Field(
        default="0.0.0.0",
        title="Host",
        description="FastAPI host",
    )

    port: int = Field(
        default=8000,
        title="Port",
        description="FastAPI port",
    )

    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000",
        title="CORS Origins",
        description="Comma-separated allowed frontend origins",
    )

    log_level: str = Field(
        default="INFO",
        title="Log Level",
        description="Logging level",
    )

    @classmethod
    def from_env(cls, overrides: Optional[dict[str, Any]] = None) -> "Configuration":
        """
        Create a configuration object using environment variables and overrides.

        Priority:
        1. Field default values
        2. Environment variables / .env
        3. overrides passed by API request or code
        """

        raw_values: dict[str, Any] = {}

        # ------------------------------------------------------------
        # 1. Automatically load environment variables by field name.
        #
        # Example:
        # local_rag_dir -> LOCAL_RAG_DIR
        # search_api -> SEARCH_API
        # llm_provider -> LLM_PROVIDER
        # ------------------------------------------------------------
        for field_name in cls.model_fields.keys():
            env_key = field_name.upper()
            if env_key in os.environ:
                raw_values[field_name] = os.environ[env_key]

        # ------------------------------------------------------------
        # 2. Explicit environment variable aliases.
        #
        # 这部分主要是为了可读性和兼容性。
        # 注意：key 必须和 Configuration 里的字段名一致。
        # ------------------------------------------------------------
        env_aliases = {
            # LLM
            "local_llm": os.getenv("LOCAL_LLM"),
            "llm_provider": os.getenv("LLM_PROVIDER"),
            "llm_api_key": os.getenv("LLM_API_KEY"),
            "llm_model_id": os.getenv("LLM_MODEL_ID"),
            "llm_base_url": os.getenv("LLM_BASE_URL"),
            "ollama_base_url": os.getenv("OLLAMA_BASE_URL"),
            "lmstudio_base_url": os.getenv("LMSTUDIO_BASE_URL"),

            # Search
            "search_api": os.getenv("SEARCH_API"),
            "max_web_research_loops": os.getenv("MAX_WEB_RESEARCH_LOOPS"),
            "fetch_full_page": os.getenv("FETCH_FULL_PAGE"),

            # Local RAG
            "local_rag_dir": os.getenv("LOCAL_RAG_DIR"),
            "local_rag_top_k": os.getenv("LOCAL_RAG_TOP_K"),
            "hybrid_web_search_api": os.getenv("HYBRID_WEB_SEARCH_API"),

            # Tool / output
            "strip_thinking_tokens": os.getenv("STRIP_THINKING_TOKENS"),
            "use_tool_calling": os.getenv("USE_TOOL_CALLING"),
            "enable_notes": os.getenv("ENABLE_NOTES"),
            "notes_workspace": os.getenv("NOTES_WORKSPACE"),

            # Server
            "host": os.getenv("HOST"),
            "port": os.getenv("PORT"),
            "cors_origins": os.getenv("CORS_ORIGINS"),
            "log_level": os.getenv("LOG_LEVEL"),
        }

        for key, value in env_aliases.items():
            if value is not None:
                raw_values.setdefault(key, value)

        # ------------------------------------------------------------
        # 3. Highest priority: overrides.
        #
        # 比如 /research 请求里传：
        # {
        #   "search_api": "hybrid_rag"
        # }
        #
        # main.py 里会通过 overrides 覆盖 .env 里的 SEARCH_API。
        # ------------------------------------------------------------
        if overrides:
            for key, value in overrides.items():
                if value is not None:
                    raw_values[key] = value

        return cls(**raw_values)

    def sanitized_ollama_url(self) -> str:
        """
        Ensure Ollama base URL includes /v1 suffix required by OpenAI-compatible clients.
        """

        base = self.ollama_base_url.rstrip("/")

        if not base.endswith("/v1"):
            base = f"{base}/v1"

        return base

    def resolved_model(self) -> Optional[str]:
        """
        Resolve final model identifier.

        Priority:
        1. llm_model_id
        2. local_llm
        """

        return self.llm_model_id or self.local_llm

    def cors_origin_list(self) -> list[str]:
        """
        Convert comma-separated CORS origins into list.

        Example:
        CORS_ORIGINS=http://localhost:5173,http://localhost:3000
        """

        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
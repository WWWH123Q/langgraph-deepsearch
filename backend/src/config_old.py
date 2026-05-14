import os
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# .env 文件：真正写配置值的地方
# config.py：负责读取、解析、整理这些配置
# 其他代码：通过 Configuration 对象使用这些配置
#

# 强制加载 backend/.env
BACKEND_DIR = Path(__file__).resolve().parent.parent
#Path(__file__)：表示当前这个 Python 文件的路径。.resolve() 获取绝对路径 .parent-> backend/src; .parent.parent -> backend
ENV_PATH = BACKEND_DIR / ".env" # 得到 C:\Users\82781\Desktop\helloagents-deepresearch\backend\.env
load_dotenv(ENV_PATH, override=True)
# 读取 ENV_PATH 指向的 .env 文件，把里面的配置加载到 Python 程序的环境变量里，并且允许覆盖已有环境变量。
#override=True 如果系统环境变量里已经有同名变量，也用 .env 文件里的值覆盖它。
#os.getenv("LOCAL_LLM") 进行读取

class SearchAPI(Enum):#定义一个枚举类，用来限制搜索工具只能从几个固定选项中选择。
    # 枚举就是：
    # 提前规定一组固定可选值，后面只能从这些值里选，不能随便乱写。
    #比如这里规定了搜索 API 只能是：perplexity、tavily、duckduckgo、searxng、advanced
    PERPLEXITY = "perplexity" #定义一个枚举成员，表示使用 Perplexity 搜索。
    # 使用时可以写：SearchAPI.PERPLEXITY，它的真实值是：SearchAPI.PERPLEXITY.value 结果是："perplexity"
    TAVILY = "tavily"
    DUCKDUCKGO = "duckduckgo"
    SEARXNG = "searxng"
    ADVANCED = "advanced"
    # 新增
    LOCAL_RAG = "local_rag"
    HYBRID_RAG = "hybrid_rag"



# 1. 先看系统环境变量 / .env 里有没有配置
# 2. 如果接口或代码传了 overrides，就用 overrides 覆盖环境变量
# 3. 没有配置的字段，用 Field 里的默认值
# 4. 最后生成一个 Configuration 对象
class Configuration(BaseModel):
    """Configuration options for the deep research assistant.
    Configuration 负责定义项目有哪些配置项、每个配置项的默认值是什么、
    如何从 .env / 环境变量里读取配置，以及如何生成最终可用的配置对象
    它定义了 DeepResearch 项目需要的所有配置。
    backend/.env
       ↓
    load_dotenv 加载环境变量
       ↓
    Configuration.from_env()
       ↓
    生成 config 配置对象
       ↓
    DeepResearchAgent(config=config)
    """
    #Web 研究最多循环几轮。
    max_web_research_loops: int = Field(# Field: 给模型字段设置默认值、说明信息、校验规则等。
        default=3, #默认值是3
        title="Research Depth",
        description="Number of research iterations to perform",
    )

    #本地大模型名称。
    local_llm: str = Field(
        default="llama3.2",
        title="Local Model Name",
        description="Name of the locally hosted LLM (Ollama/LMStudio)",
    )

    #使用哪个大模型服务提供方
    llm_provider: str = Field(
        default="ollama",
        title="LLM Provider",
        description="Provider identifier (ollama, lmstudio, or custom)",
    )
    #使用哪个搜索后端
    search_api: SearchAPI = Field(
        default=SearchAPI.DUCKDUCKGO, #默认值
        title="Search API",
        description="Web search API to use",
    )
    #是否启用笔记工具，DeepResearchAgent 会创建 NoteTool，用来记录任务过程、任务总结、报告要点。都可以保存到本地 notes 目录。
    enable_notes: bool = Field(
        default=True,
        title="Enable Notes",
        description="Whether to store task progress in NoteTool",
    )
    #笔记保存目录
    notes_workspace: str = Field(
        default="./notes", #默认./notes
        title="Notes Workspace",
        description="Directory for NoteTool to persist task notes",
    )
    #搜索到网页后，是否抓取完整网页内容。True:搜索结果不仅包含标题和摘要还会尽量抓取网页正文内容
    fetch_full_page: bool = Field(
        default=True,
        title="Fetch Full Page",
        description="Include the full page content in the search results",
    )

    #Ollama 服务地址。
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        title="Ollama Base URL",
        description="Base URL for Ollama API (without /v1 suffix)",#也就是默认不带 /v1
    )
    #LM Studio 的接口地址。
    lmstudio_base_url: str = Field(
        default="http://localhost:1234/v1",
        title="LMStudio Base URL",
        description="Base URL for LMStudio OpenAI-compatible API",
    )
    #是否去掉模型输出里的 <think>...</think> 内容。 True：删掉
    strip_thinking_tokens: bool = Field(
        default=True,
        title="Strip Thinking Tokens",
        description="Whether to strip <think> tokens from model responses",
    )
    #是否使用正式的工具调用模式。False:默认可能不是用 OpenAI 那种标准 tool calling，而是用项目自己的文本工具调用格式，比如：
    #[TOOL_CALL:note:{"action":"create", ...}]
    use_tool_calling: bool = Field(
        default=False,
        title="Use Tool Calling",
        description="Use tool calling instead of JSON mode for structured output",
    )
    #大模型 API Key。
    llm_api_key: Optional[str] = Field(
        default=None,
        title="LLM API Key",
        description="Optional API key when using custom OpenAI-compatible services",
    )
    #自定义大模型 API 地址。
    # 如果你使用的是自定义OpenAI - compatible服务，比如DeepSeek，可以配置：
    # LLM_PROVIDER = custom
    # LLM_BASE_URL = https: // api.deepseek.com
    llm_base_url: Optional[str] = Field(
        default=None,
        title="LLM Base URL",
        description="Optional base URL when using custom OpenAI-compatible services",
    )
    #自定义模型id，用 DeepSeek，可以配置：LLM_MODEL_ID=deepseek-chat
    llm_model_id: Optional[str] = Field(
        default=None,
        title="LLM Model ID",
        description="Optional model identifier for custom OpenAI-compatible services",
    )
    local_rag_dir: str = Field(
        default="./knowledge_base",
        title="Local RAG Directory",
        description="Directory containing local knowledge base files",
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


    @classmethod #而 @classmethod 的第一个参数是 cls，表示“这个类本身”。
    def from_env(cls, overrides: Optional[dict[str, Any]] = None) -> "Configuration":
        """Create a configuration object using environment variables and overrides."""

        raw_values: dict[str, Any] = {}#先准备一个空字典，用来收集配置值。

        # Load values from environment variables based on field names
        for field_name in cls.model_fields.keys():#按字段名自动读取环境变量，cls.model_fields.keys() 会拿到 Configuration 里面定义的所有字段名
            env_key = field_name.upper() #会把字段名转成大写环境变量名：
            if env_key in os.environ:
                raw_values[field_name] = os.environ[env_key]

        # Additional mappings for explicit env names
        env_aliases = { #env_aliases 是显式环境变量映射，明确指定哪些环境变量对应哪些配置字段。
            "local_llm": os.getenv("LOCAL_LLM"),
            "llm_provider": os.getenv("LLM_PROVIDER"),
            "llm_api_key": os.getenv("LLM_API_KEY"),
            "llm_model_id": os.getenv("LLM_MODEL_ID"),
            "llm_base_url": os.getenv("LLM_BASE_URL"),
            "lmstudio_base_url": os.getenv("LMSTUDIO_BASE_URL"),
            "ollama_base_url": os.getenv("OLLAMA_BASE_URL"),
            "max_web_research_loops": os.getenv("MAX_WEB_RESEARCH_LOOPS"),
            "fetch_full_page": os.getenv("FETCH_FULL_PAGE"),
            "strip_thinking_tokens": os.getenv("STRIP_THINKING_TOKENS"),
            "use_tool_calling": os.getenv("USE_TOOL_CALLING"),
            "search_api": os.getenv("SEARCH_API"),
            "enable_notes": os.getenv("ENABLE_NOTES"),
            "notes_workspace": os.getenv("NOTES_WORKSPACE"),
            "rag_vector_dir": os.getenv("RAG_VECTOR_DIR"),
            "rag_top_k": os.getenv("RAG_TOP_K"),
        }

        for key, value in env_aliases.items():
            if value is not None:
                raw_values.setdefault(key, value)
                #setdefault 的意思是：如果 raw_values 里还没有这个 key，就设置它；如果已经有了，就不覆盖。
                # 例如：
                #  raw_values = {
                #     "local_llm": "llama3.2"
                #   }
                # 然后：
                # raw_values.setdefault("local_llm", "qwen2.5:3b") 不会覆盖原来的"llama3.2"。

        if overrides: #overrides 的优先级最高，所以 overrides 会覆盖前面的环境变量。
            for key, value in overrides.items():
                if value is not None:
                    raw_values[key] = value

        return cls(**raw_values) #因为 cls 就是 Configuration 类，所以它等价于：return Configuration(**raw_values)

    def sanitized_ollama_url(self) -> str:
        """Ensure Ollama base URL includes the /v1 suffix required by OpenAI clients.
        这个函数是专门处理 Ollama 地址的。所以这个函数会自动补上 /v1。
        """
        base = self.ollama_base_url.rstrip("/")  #去掉末尾的多余的斜杠
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        return base

    def resolved_model(self) -> Optional[str]:
        """Best-effort resolution of the model identifier to use.
        这个函数是决定最终用哪个模型。
        优先使用 llm_model_id
        如果 llm_model_id 没有，就使用 local_llm
        """

        return self.llm_model_id or self.local_llm


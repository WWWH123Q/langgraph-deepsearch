"""Search dispatch helpers without HelloAgents dependency.

This module is used during single-task execution:

_execute_task()
    ↓
dispatch_search() 搜索资料
    ↓
prepare_research_context() 整理搜索结果
    ↓
summarizer 总结任务

Supported search modes:
- duckduckgo
- tavily
- searxng
- perplexity
- advanced
- local_rag
- hybrid_rag

local_rag:
    Only searches local files under LOCAL_RAG_DIR / config.local_rag_dir.

hybrid_rag:
    Searches local knowledge base and web search in parallel.
    The local query and web query are separated to avoid interference.

    Example:
        Original query:
            qingyi_local_rag_test_2026 是什么意思？同时简单解释 RAG 是什么。

        local_query:
            qingyi_local_rag_test_2026 是什么意思？同时简单解释 RAG 是什么。

        web_query:
            Retrieval-Augmented Generation RAG definition

    Every result has source_type:
        "local" for local knowledge base
        "web" for web search
"""

from __future__ import annotations

import html
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional, Tuple
from urllib.parse import urljoin

import requests

from config import Configuration
from utils import get_config_value

logger = logging.getLogger(__name__)

MAX_TOKENS_PER_SOURCE = 2000
CHARS_PER_TOKEN = 4
DEFAULT_MAX_RESULTS = 5

LOCAL_RAG_CHUNK_CHARS = 1600
LOCAL_RAG_CHUNK_OVERLAP = 200

LOCAL_RAG_SUPPORTED_SUFFIXES = {
    ".txt",
    ".md",
    ".py",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
}


def dispatch_search(
    query: str,
    config: Configuration,
    loop_count: int,
) -> Tuple[dict[str, Any] | None, list[str], Optional[str], str]:
    """
    根据配置选择搜索后端，并返回统一格式的搜索结果。

    Returns:
        search_result:
            {
                "results": [
                    {
                        "title": "...",
                        "url": "...",
                        "content": "...",
                        "raw_content": "...",
                        "source_type": "local" | "web"
                    }
                ],
                "backend": "...",
                "answer": None | "...",
                "notices": []
            }

        notices:
            搜索过程中的提示、警告或错误信息。

        answer_text:
            某些搜索后端直接生成的 AI 答案，比如 Tavily / Perplexity。

        backend_label:
            实际使用的搜索后端名称。
    """

    search_api = get_config_value(config.search_api).lower().strip()
    notices: list[str] = []

    try:
        if search_api == "local_rag":
            payload = _search_local_rag(
                query=query,
                config=config,
                max_results=DEFAULT_MAX_RESULTS,
            )

        elif search_api == "hybrid_rag":
            payload = _search_hybrid_rag(
                query=query,
                config=config,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page,
            )

        elif search_api == "duckduckgo":
            payload = _search_duckduckgo(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page,
            )

        elif search_api == "tavily":
            payload = _search_tavily(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page,
            )

        elif search_api == "searxng":
            payload = _search_searxng(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page,
            )

        elif search_api == "perplexity":
            payload = _search_perplexity(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
            )

        elif search_api == "advanced":
            payload = _search_advanced(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page,
            )

        else:
            notice = f"未知搜索后端：{search_api}，已回退到 duckduckgo。"
            logger.warning(notice)
            payload = _search_duckduckgo(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page,
            )
            notices.append(notice)

    except Exception as exc:
        logger.exception("Search backend %s failed: %s", search_api, exc)
        payload = {
            "results": [],
            "backend": search_api,
            "answer": None,
            "notices": [f"搜索后端 {search_api} 执行失败：{exc}"],
        }

    if isinstance(payload, str):
        notices.append(payload)
        logger.warning("Search backend %s returned text notice: %s", search_api, payload)
        payload = {
            "results": [],
            "backend": search_api,
            "answer": None,
            "notices": notices,
        }

    payload = _normalize_payload_source_types(payload)

    backend_notices = list(payload.get("notices") or [])
    notices.extend(backend_notices)

    backend_label = str(payload.get("backend") or search_api)
    answer_text = payload.get("answer")
    results = payload.get("results", [])

    for notice in notices:
        if notice:
            logger.info("Search notice (%s): %s", backend_label, notice)

    logger.info(
        "Search backend=%s resolved_backend=%s answer=%s results=%s loop_count=%s",
        search_api,
        backend_label,
        bool(answer_text),
        len(results),
        loop_count,
    )

    payload["notices"] = notices

    return payload, notices, answer_text, backend_label


def prepare_research_context(
    search_result: dict[str, Any] | None,
    answer_text: Optional[str],
    config: Configuration,
) -> tuple[str, str]:
    """
    把搜索后端返回的 search_result 整理成两种文本：

    1. sources_summary:
        来源摘要，给前端 / 最终报告看。
        本版本会按照 source_type 分成：
            本地知识库来源
            网络搜索来源

    2. context:
        完整上下文，给 summarizer 总结任务用。
        本版本也会标注每条内容来自本地知识库还是网络搜索。
    """

    sources_summary = _format_sources_grouped(search_result)
    context = _deduplicate_and_format_sources_with_source_type(
        search_result or {"results": []},
        max_tokens_per_source=MAX_TOKENS_PER_SOURCE,
        fetch_full_page=config.fetch_full_page,
    )

    if answer_text:
        context = f"AI直接答案：\n{answer_text}\n\n{context}"

    return sources_summary, context


# ----------------------------------------------------------------------
# Local RAG implementations
# ----------------------------------------------------------------------
def _search_local_rag(
    *,
    query: str,
    config: Configuration,
    max_results: int,
) -> dict[str, Any]:
    """
    Search local knowledge base files.

    This is a lightweight local retrieval implementation:
    - scans files under LOCAL_RAG_DIR / config.local_rag_dir
    - chunks text
    - scores chunks by query term overlap
    - returns normalized results with source_type='local'

    Later you can replace this function with Chroma / FAISS / LangChain.
    """

    rag_dir = str(
        os.getenv("LOCAL_RAG_DIR")
        or getattr(config, "local_rag_dir", "./knowledge_base")
    )

    top_k = int(
        os.getenv("LOCAL_RAG_TOP_K")
        or getattr(config, "local_rag_top_k", max_results)
        or max_results
    )

    root = Path(rag_dir)

    if not root.exists():
        return {
            "results": [],
            "backend": "local_rag",
            "answer": None,
            "notices": [f"本地知识库目录不存在：{root}"],
        }

    if not root.is_dir():
        return {
            "results": [],
            "backend": "local_rag",
            "answer": None,
            "notices": [f"本地知识库路径不是目录：{root}"],
        }

    chunks = _load_local_rag_chunks(root)

    if not chunks:
        return {
            "results": [],
            "backend": "local_rag",
            "answer": None,
            "notices": [f"本地知识库目录中没有可检索文本文件：{root}"],
        }

    scored_chunks = _score_local_chunks(query, chunks)

    results: list[dict[str, Any]] = []

    for item in scored_chunks[:top_k]:
        path: Path = item["path"]
        chunk_id = item["chunk_id"]
        content = item["content"]

        relative_path = str(path.relative_to(root)).replace("\\", "/")
        url = f"local://{relative_path}#chunk-{chunk_id}"

        results.append(
            _build_result(
                title=relative_path,
                url=url,
                content=content,
                raw_content=content,
                source_type="local",
            )
        )

    return {
        "results": _deduplicate_results(results),
        "backend": "local_rag",
        "answer": None,
        "notices": [] if results else ["本地知识库未检索到相关内容"],
    }


def _search_hybrid_rag(
    *,
    query: str,
    config: Configuration,
    max_results: int,
    fetch_full_page: bool,
) -> dict[str, Any]:
    """
    Hybrid search: local RAG + web search.

    修正版：
    1. local_query 和 web_query 分开；
    2. 本地检索使用原始 query，尽量命中本地知识库；
    3. 网络检索使用清洗后的 web_query，避免被本地暗号干扰；
    4. local_rag 和 web_search 并行执行；
    5. 最终仍然合并为一个 payload，并用 source_type 区分 local/web。
    """

    local_query, web_query = _split_hybrid_queries(query)

    web_backend = str(
        os.getenv("HYBRID_WEB_SEARCH_API")
        or getattr(config, "hybrid_web_search_api", "duckduckgo")
        or "duckduckgo"
    ).lower().strip()

    logger.info(
        "Hybrid RAG split queries: local_query=%s | web_query=%s | web_backend=%s",
        local_query,
        web_query,
        web_backend,
    )

    def run_local() -> dict[str, Any]:
        return _search_local_rag(
            query=local_query,
            config=config,
            max_results=max_results,
        )

    def run_web() -> dict[str, Any]:
        return _search_web_by_backend(
            backend=web_backend,
            query=web_query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )

    local_payload: dict[str, Any]
    web_payload: dict[str, Any]

    with ThreadPoolExecutor(max_workers=2) as executor:
        local_future = executor.submit(run_local)
        web_future = executor.submit(run_web)

        try:
            local_payload = local_future.result()
        except Exception as exc:
            logger.exception("Local RAG search failed: %s", exc)
            local_payload = {
                "results": [],
                "backend": "local_rag",
                "answer": None,
                "notices": [f"本地 RAG 检索失败：{exc}"],
            }

        try:
            web_payload = web_future.result()
        except Exception as exc:
            logger.exception("Web search in hybrid_rag failed: %s", exc)
            web_payload = {
                "results": [],
                "backend": web_backend,
                "answer": None,
                "notices": [f"网络搜索失败：{exc}"],
            }

    local_results = local_payload.get("results") or []
    web_results = web_payload.get("results") or []

    for item in local_results:
        item["source_type"] = "local"

    for item in web_results:
        item["source_type"] = "web"

    all_notices: list[str] = []
    all_notices.extend(local_payload.get("notices") or [])
    all_notices.extend(web_payload.get("notices") or [])

    return {
        "results": _deduplicate_results(local_results + web_results),
        "backend": "hybrid_rag",
        "answer": web_payload.get("answer") or local_payload.get("answer"),
        "notices": all_notices,
        "metadata": {
            "local_backend": local_payload.get("backend", "local_rag"),
            "web_backend": web_payload.get("backend", web_backend),
            "local_query": local_query,
            "web_query": web_query,
            "local_count": len(local_results),
            "web_count": len(web_results),
        },
    }


def _split_hybrid_queries(query: str) -> tuple[str, str]:
    """
    Split one user/task query into:
    - local_query: for local knowledge base retrieval
    - web_query: for web search

    原则：
    1. 本地 query 尽量保留原始问题，因为本地知识库可能包含特殊暗号、项目名、文件名；
    2. 网络 query 要去掉明显只适合本地检索的特殊词；
    3. 如果识别到 RAG，就增强为 Retrieval-Augmented Generation RAG definition；
    4. 如果识别到 Harness，就增强为 Harness software delivery platform CI/CD DevOps definition；
    5. 如果清洗后为空，就回退到原始 query。
    """

    local_query = query.strip()
    web_query = _build_web_query(query)

    if not web_query:
        web_query = query.strip()

    return local_query, web_query


def _build_web_query(query: str) -> str:
    """
    Build a cleaner query for web search.

    主要解决这种问题：
    原始 query:
        qingyi_local_rag_test_2026 是什么意思？同时简单解释 RAG 是什么。

    清洗后 web_query:
        Retrieval-Augmented Generation RAG definition
    """

    text = _clean_text(query)
    original_text = text

    # 1. 删除明显的本地测试暗号 / 本地专属 token
    # 例如 qingyi_local_rag_test_2026、xxx_local_rag_xxx、local://...
    text = re.sub(r"\b[\w\-]*local_rag[\w\-]*\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\blocal://\S+\b", " ", text, flags=re.IGNORECASE)

    # 2. 判断是否包含常见需要联网解释的英文技术词
    has_rag = bool(re.search(r"\bRAG\b", original_text, flags=re.IGNORECASE))
    has_harness = bool(re.search(r"\bHarness\b", original_text, flags=re.IGNORECASE))

    if has_rag and has_harness:
        return (
            "Retrieval-Augmented Generation RAG definition "
            "Harness software delivery platform CI/CD DevOps definition"
        )

    if has_rag:
        return "Retrieval-Augmented Generation RAG definition"

    if has_harness:
        return "Harness software delivery platform CI/CD DevOps definition"

    # 3. 删除一些会干扰搜索的中文泛化问法
    noise_phrases = [
        "是什么意思",
        "什么意思",
        "是什么",
        "同时",
        "并且",
        "以及",
        "简单解释",
        "解释一下",
        "请解释",
        "联网检索",
        "本地知识库",
        "测试暗号",
        "最新进展",
        "最新动态",
    ]

    for phrase in noise_phrases:
        text = text.replace(phrase, " ")

    # 4. 清理多余符号和空格
    text = re.sub(r"[？?。！!，,；;：:（）()【】\[\]{}\"'`]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def _search_web_by_backend(
    *,
    backend: str,
    query: str,
    max_results: int,
    fetch_full_page: bool,
) -> dict[str, Any]:
    """Dispatch only web search backends for hybrid_rag."""

    backend = backend.lower().strip()

    if backend == "duckduckgo":
        return _search_duckduckgo(
            query=query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )

    if backend == "tavily":
        return _search_tavily(
            query=query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )

    if backend == "searxng":
        return _search_searxng(
            query=query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )

    if backend == "perplexity":
        return _search_perplexity(
            query=query,
            max_results=max_results,
        )

    if backend == "advanced":
        return _search_advanced(
            query=query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )

    notice = f"HYBRID_WEB_SEARCH_API={backend} 不支持，已回退到 duckduckgo。"

    payload = _search_duckduckgo(
        query=query,
        max_results=max_results,
        fetch_full_page=fetch_full_page,
    )

    payload["notices"] = list(payload.get("notices") or []) + [notice]
    return payload


def _load_local_rag_chunks(root: Path) -> list[dict[str, Any]]:
    """Load and chunk local knowledge base files."""

    chunks: list[dict[str, Any]] = []

    for path in root.rglob("*"):
        if not path.is_file():
            continue

        if path.suffix.lower() not in LOCAL_RAG_SUPPORTED_SUFFIXES:
            continue

        text = _read_local_text_file(path)

        if not text:
            continue

        file_chunks = _split_text_into_chunks(
            text=text,
            chunk_chars=LOCAL_RAG_CHUNK_CHARS,
            overlap=LOCAL_RAG_CHUNK_OVERLAP,
        )

        for index, chunk in enumerate(file_chunks, start=1):
            chunks.append(
                {
                    "path": path,
                    "chunk_id": index,
                    "content": chunk,
                }
            )

    return chunks


def _read_local_text_file(path: Path) -> str:
    """Read local text-like files safely."""

    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            return path.read_text(encoding="gbk", errors="ignore")
        except Exception:
            return ""
    except Exception as exc:
        logger.debug("Failed to read local RAG file %s: %s", path, exc)
        return ""


def _split_text_into_chunks(
    *,
    text: str,
    chunk_chars: int,
    overlap: int,
) -> list[str]:
    """Split text into overlapping chunks."""

    text = _clean_text(text)

    if not text:
        return []

    if len(text) <= chunk_chars:
        return [text]

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = start + chunk_chars
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(0, end - overlap)

    return chunks


def _score_local_chunks(
    query: str,
    chunks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Score local chunks by simple keyword overlap.

    This is not embedding search yet. It is a lightweight retrieval baseline.
    Later you can replace this with vector similarity search.
    """

    query_terms = _tokenize_for_local_search(query)

    scored: list[dict[str, Any]] = []

    for chunk in chunks:
        content = chunk.get("content", "")
        content_terms = _tokenize_for_local_search(content)

        if not content_terms:
            score = 0
        else:
            overlap = query_terms & content_terms
            score = len(overlap)

            if query and query in content:
                score += 5

        if score <= 0:
            continue

        item = dict(chunk)
        item["score"] = score
        scored.append(item)

    scored.sort(key=lambda x: x.get("score", 0), reverse=True)

    return scored


def _tokenize_for_local_search(text: str) -> set[str]:
    """
    Very small tokenizer for Chinese/English mixed text.

    English/code terms are extracted by regex.
    Chinese text additionally uses character-level fallback.
    """

    text = _clean_text(text).lower()

    words = set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{1,}|[0-9]+", text))
    chinese_chars = set(re.findall(r"[\u4e00-\u9fff]", text))

    return words | chinese_chars


# ----------------------------------------------------------------------
# Web backend implementations
# ----------------------------------------------------------------------
def _search_duckduckgo(
    *,
    query: str,
    max_results: int,
    fetch_full_page: bool,
) -> dict[str, Any]:
    """Search using DuckDuckGo."""

    notices: list[str] = []

    try:
        try:
            from ddgs import DDGS  # type: ignore
        except ImportError:
            from duckduckgo_search import DDGS  # type: ignore

    except ImportError:
        return {
            "results": [],
            "backend": "duckduckgo",
            "answer": None,
            "notices": [
                "缺少 DuckDuckGo 搜索依赖，请运行：pip install duckduckgo-search"
            ],
        }

    results: list[dict[str, Any]] = []

    try:
        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=max_results):
                title = item.get("title") or ""
                url = item.get("href") or item.get("url") or ""
                content = item.get("body") or item.get("content") or ""

                if not url:
                    continue

                result = _build_result(
                    title=title,
                    url=url,
                    content=content,
                    source_type="web",
                )

                if fetch_full_page:
                    result["raw_content"] = _fetch_page_text(url)

                results.append(result)

    except Exception as exc:
        logger.exception("DuckDuckGo search failed: %s", exc)
        notices.append(f"DuckDuckGo 搜索失败：{exc}")

    return {
        "results": _deduplicate_results(results),
        "backend": "duckduckgo",
        "answer": None,
        "notices": notices,
    }


def _search_tavily(
    *,
    query: str,
    max_results: int,
    fetch_full_page: bool,
) -> dict[str, Any]:
    """Search using Tavily."""

    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return {
            "results": [],
            "backend": "tavily",
            "answer": None,
            "notices": ["未配置 TAVILY_API_KEY，无法使用 Tavily 搜索。"],
        }

    try:
        from tavily import TavilyClient  # type: ignore
    except ImportError:
        return {
            "results": [],
            "backend": "tavily",
            "answer": None,
            "notices": ["缺少 Tavily 依赖，请运行：pip install tavily-python"],
        }

    notices: list[str] = []
    results: list[dict[str, Any]] = []
    answer_text: Optional[str] = None

    try:
        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=query,
            search_depth="basic",
            include_answer=True,
            include_raw_content=fetch_full_page,
            max_results=max_results,
        )

        answer_text = response.get("answer")

        for item in response.get("results", []):
            title = item.get("title") or ""
            url = item.get("url") or ""
            content = item.get("content") or ""
            raw_content = item.get("raw_content")

            if not url:
                continue

            result = _build_result(
                title=title,
                url=url,
                content=content,
                raw_content=raw_content,
                source_type="web",
            )
            results.append(result)

    except Exception as exc:
        logger.exception("Tavily search failed: %s", exc)
        notices.append(f"Tavily 搜索失败：{exc}")

    return {
        "results": _deduplicate_results(results),
        "backend": "tavily",
        "answer": answer_text,
        "notices": notices,
    }


def _search_searxng(
    *,
    query: str,
    max_results: int,
    fetch_full_page: bool,
) -> dict[str, Any]:
    """Search using a self-hosted SearXNG instance."""

    base_url = os.getenv("SEARXNG_BASE_URL", "").strip()
    if not base_url:
        return {
            "results": [],
            "backend": "searxng",
            "answer": None,
            "notices": ["未配置 SEARXNG_BASE_URL，无法使用 SearXNG 搜索。"],
        }

    notices: list[str] = []
    results: list[dict[str, Any]] = []

    try:
        search_url = urljoin(base_url.rstrip("/") + "/", "search")
        response = requests.get(
            search_url,
            params={
                "q": query,
                "format": "json",
                "language": "zh-CN",
                "safesearch": 1,
            },
            timeout=20,
            headers=_default_headers(),
        )
        response.raise_for_status()

        data = response.json()

        for item in data.get("results", [])[:max_results]:
            title = item.get("title") or ""
            url = item.get("url") or ""
            content = item.get("content") or ""

            if not url:
                continue

            result = _build_result(
                title=title,
                url=url,
                content=content,
                source_type="web",
            )

            if fetch_full_page:
                result["raw_content"] = _fetch_page_text(url)

            results.append(result)

    except Exception as exc:
        logger.exception("SearXNG search failed: %s", exc)
        notices.append(f"SearXNG 搜索失败：{exc}")

    return {
        "results": _deduplicate_results(results),
        "backend": "searxng",
        "answer": None,
        "notices": notices,
    }


def _search_perplexity(
    *,
    query: str,
    max_results: int,
) -> dict[str, Any]:
    """Search using Perplexity API."""

    api_key = os.getenv("PERPLEXITY_API_KEY")
    if not api_key:
        return {
            "results": [],
            "backend": "perplexity",
            "answer": None,
            "notices": ["未配置 PERPLEXITY_API_KEY，无法使用 Perplexity 搜索。"],
        }

    model = os.getenv("PERPLEXITY_MODEL", "sonar")
    notices: list[str] = []
    results: list[dict[str, Any]] = []
    answer_text: Optional[str] = None

    try:
        response = requests.post(
            "https://api.perplexity.ai/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "请进行网络研究，返回简明、准确、可追溯的答案。",
                    },
                    {
                        "role": "user",
                        "content": query,
                    },
                ],
                "temperature": 0,
            },
            timeout=60,
        )
        response.raise_for_status()

        data = response.json()
        choices = data.get("choices") or []
        if choices:
            answer_text = (
                choices[0]
                .get("message", {})
                .get("content")
            )

        citations = data.get("citations") or data.get("search_results") or []
        for index, item in enumerate(citations[:max_results], start=1):
            if isinstance(item, str):
                url = item
                title = f"Perplexity Source {index}"
                content = ""
            elif isinstance(item, dict):
                url = item.get("url") or item.get("link") or ""
                title = item.get("title") or f"Perplexity Source {index}"
                content = item.get("snippet") or item.get("content") or ""
            else:
                continue

            if not url:
                continue

            results.append(
                _build_result(
                    title=title,
                    url=url,
                    content=content,
                    source_type="web",
                )
            )

    except Exception as exc:
        logger.exception("Perplexity search failed: %s", exc)
        notices.append(f"Perplexity 搜索失败：{exc}")

    return {
        "results": _deduplicate_results(results),
        "backend": "perplexity",
        "answer": answer_text,
        "notices": notices,
    }


def _search_advanced(
    *,
    query: str,
    max_results: int,
    fetch_full_page: bool,
) -> dict[str, Any]:
    """
    Advanced mode: combine multiple available web search backends.

    Priority:
    1. DuckDuckGo
    2. Tavily if TAVILY_API_KEY exists
    3. SearXNG if SEARXNG_BASE_URL exists
    """

    all_results: list[dict[str, Any]] = []
    all_notices: list[str] = []
    answer_text: Optional[str] = None

    duck_payload = _search_duckduckgo(
        query=query,
        max_results=max_results,
        fetch_full_page=fetch_full_page,
    )
    all_results.extend(duck_payload.get("results") or [])
    all_notices.extend(duck_payload.get("notices") or [])

    if os.getenv("TAVILY_API_KEY"):
        tavily_payload = _search_tavily(
            query=query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )
        all_results.extend(tavily_payload.get("results") or [])
        all_notices.extend(tavily_payload.get("notices") or [])
        answer_text = tavily_payload.get("answer") or answer_text

    if os.getenv("SEARXNG_BASE_URL"):
        searxng_payload = _search_searxng(
            query=query,
            max_results=max_results,
            fetch_full_page=fetch_full_page,
        )
        all_results.extend(searxng_payload.get("results") or [])
        all_notices.extend(searxng_payload.get("notices") or [])

    for item in all_results:
        item["source_type"] = "web"

    return {
        "results": _deduplicate_results(all_results)[:max_results],
        "backend": "advanced",
        "answer": answer_text,
        "notices": all_notices,
    }


# ----------------------------------------------------------------------
# Source formatting helpers
# ----------------------------------------------------------------------
def _format_sources_grouped(search_results: dict[str, Any] | None) -> str:
    """Return grouped source summary for local RAG and web search."""

    if not search_results:
        return ""

    results = search_results.get("results", [])

    local_sources: list[str] = []
    web_sources: list[str] = []
    other_sources: list[str] = []

    for item in results:
        url = item.get("url")
        if not url:
            continue

        title = item.get("title") or url
        source_type = item.get("source_type")

        line = f"* {title} : {url}"

        if source_type == "local" or str(url).startswith("local://"):
            local_sources.append(line)
        elif (
            source_type == "web"
            or str(url).startswith("http://")
            or str(url).startswith("https://")
        ):
            web_sources.append(line)
        else:
            other_sources.append(line)

    sections: list[str] = []

    if local_sources:
        sections.append("### 本地知识库来源\n" + "\n".join(local_sources))

    if web_sources:
        sections.append("### 网络搜索来源\n" + "\n".join(web_sources))

    if other_sources:
        sections.append("### 其他来源\n" + "\n".join(other_sources))

    return "\n\n".join(sections)


def _deduplicate_and_format_sources_with_source_type(
    search_response: dict[str, Any] | list[dict[str, Any]],
    max_tokens_per_source: int,
    *,
    fetch_full_page: bool = False,
) -> str:
    """Format and deduplicate search results for downstream prompting."""

    if isinstance(search_response, dict):
        sources_list = search_response.get("results", [])
    else:
        sources_list = search_response

    unique_sources: dict[str, dict[str, Any]] = {}

    for source in sources_list:
        url = source.get("url")
        if not url:
            continue

        if url not in unique_sources:
            unique_sources[url] = source

    formatted_parts: list[str] = []

    for source in unique_sources.values():
        title = source.get("title") or source.get("url", "")
        url = source.get("url", "")
        content = source.get("content", "")
        source_type = source.get("source_type")

        if source_type == "local" or str(url).startswith("local://"):
            source_label = "本地知识库"
        elif (
            source_type == "web"
            or str(url).startswith("http://")
            or str(url).startswith("https://")
        ):
            source_label = "网络搜索"
        else:
            source_label = "其他来源"

        formatted_parts.append(f"来源类型: {source_label}\n\n")
        formatted_parts.append(f"信息来源: {title}\n\n")
        formatted_parts.append(f"URL: {url}\n\n")
        formatted_parts.append(f"信息内容: {content}\n\n")

        if fetch_full_page:
            raw_content = source.get("raw_content")
            if raw_content is None:
                logger.debug("raw_content missing for %s", source.get("url", ""))
                raw_content = ""

            char_limit = max_tokens_per_source * CHARS_PER_TOKEN

            if len(raw_content) > char_limit:
                raw_content = f"{raw_content[:char_limit]}... [truncated]"

            formatted_parts.append(
                f"详细信息内容限制为 {max_tokens_per_source} 个 token: {raw_content}\n\n"
            )

    return "".join(formatted_parts).strip()


# ----------------------------------------------------------------------
# General helper functions
# ----------------------------------------------------------------------
def _normalize_payload_source_types(payload: dict[str, Any]) -> dict[str, Any]:
    """Ensure every result has source_type."""

    results = payload.get("results", [])
    normalized_results: list[dict[str, Any]] = []

    for item in results:
        if not isinstance(item, dict):
            continue

        new_item = dict(item)
        url = str(new_item.get("url") or "")

        if not new_item.get("source_type"):
            if url.startswith("local://"):
                new_item["source_type"] = "local"
            elif url.startswith("http://") or url.startswith("https://"):
                new_item["source_type"] = "web"
            else:
                new_item["source_type"] = "other"

        normalized_results.append(new_item)

    payload = dict(payload)
    payload["results"] = normalized_results

    return payload


def _build_result(
    *,
    title: str,
    url: str,
    content: str,
    raw_content: Optional[str] = None,
    source_type: str = "web",
) -> dict[str, Any]:
    """Build a normalized search result item."""

    result = {
        "title": _clean_text(title) or url,
        "url": url,
        "content": _clean_text(content),
        "source_type": source_type,
    }

    if raw_content:
        result["raw_content"] = _limit_text(_clean_text(raw_content))

    return result


def _deduplicate_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate search results by URL."""

    seen: set[str] = set()
    deduplicated: list[dict[str, Any]] = []

    for item in results:
        url = item.get("url")
        if not url or url in seen:
            continue

        seen.add(url)
        deduplicated.append(item)

    return deduplicated


def _fetch_page_text(url: str) -> str:
    """Fetch and lightly clean full page text."""

    try:
        response = requests.get(
            url,
            timeout=12,
            headers=_default_headers(),
        )
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        if "text/html" not in content_type and "text/plain" not in content_type:
            return ""

        text = response.text
        text = _html_to_text(text)
        return _limit_text(text)

    except Exception as exc:
        logger.debug("Failed to fetch full page %s: %s", url, exc)
        return ""


def _html_to_text(markup: str) -> str:
    """Very small HTML-to-text helper to avoid adding BeautifulSoup dependency."""

    markup = re.sub(r"(?is)<script.*?>.*?</script>", " ", markup)
    markup = re.sub(r"(?is)<style.*?>.*?</style>", " ", markup)
    markup = re.sub(r"(?is)<noscript.*?>.*?</noscript>", " ", markup)
    markup = re.sub(r"(?is)<[^>]+>", " ", markup)
    markup = html.unescape(markup)

    return _clean_text(markup)


def _clean_text(text: Any) -> str:
    """Normalize whitespace in text."""

    if text is None:
        return ""

    value = str(text)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _limit_text(text: str, max_tokens: int = MAX_TOKENS_PER_SOURCE) -> str:
    """Limit text length by a rough token-to-char estimate."""

    char_limit = max_tokens * CHARS_PER_TOKEN

    if len(text) <= char_limit:
        return text

    return text[:char_limit] + "... [truncated]"


def _default_headers() -> dict[str, str]:
    """Default HTTP headers for web requests."""

    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0 Safari/537.36"
        )
    }
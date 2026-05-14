"""Search dispatch helpers without HelloAgents dependency.
search.py 在 agent.py 里主要用在 执行单个任务 _execute_task() 的阶段。

也就是说，它不是在规划任务时用，也不是最终写报告时用，而是在这里用：
_execute_task()
    ↓
dispatch_search() 搜索资料
    ↓
prepare_research_context() 整理搜索结果
    ↓
summarizer 总结任务

用户输入 topic
        ↓
PlanningService 规划任务
        ↓
TodoItem.query
        ↓
search.py 根据 query 搜索资料
        ↓
search.py 整理成 context
        ↓
SummarizationService 根据 context 总结任务
        ↓
ReportingService 整合最终报告
"""

from __future__ import annotations

import html
import logging
import os
import re
from typing import Any, Optional, Tuple
from urllib.parse import urljoin

import requests

from config import Configuration
from utils import (
    deduplicate_and_format_sources,
    format_sources,
    get_config_value,
)

logger = logging.getLogger(__name__)

MAX_TOKENS_PER_SOURCE = 2000
CHARS_PER_TOKEN = 4
DEFAULT_MAX_RESULTS = 5


def dispatch_search(#负责根据配置选择搜索后端并返回统一格式的搜索结果，接收三个参数，关键词、配置对象、循环次数
    query: str,
    config: Configuration,
    loop_count: int,
) -> Tuple[dict[str, Any] | None, list[str], Optional[str], str]:
    #它返回一个四元组：搜索结果主体，统一格式的 dict。搜索过程中的提示、警告、错误信息。
    # 部分搜索后端直接生成的 AI 答案，比如 Tavily / Perplexity 可能会有。 实际使用的搜索后端名称。
    """
        它返回四个东西：
    search_result, notices, answer_text, backend

    分别是：
    search_result：搜索结果主体
    notices：搜索过程中的提示、警告或错误信息
    answer_text：某些搜索后端直接给出的 AI 答案
    backend：实际使用的搜索后端名称

    比如：
    search_result = {
        "results": [
            {
                "title": "某篇文章标题",
                "url": "https://...",
                "content": "搜索结果摘要..."
            }
        ],
        "backend": "duckduckgo",
        "answer": None,
        "notices": []
    }

    search.py 里的 dispatch_search() 会根据 config.search_api 判断使用哪个后端，
    包括 duckduckgo、tavily、searxng、perplexity、advanced，如果搜索后端未知，还会回退到 DuckDuckGo。

    接收一个搜索 query
        ↓
    读取配置 config.search_api
            ↓
    判断应该使用哪个搜索后端
            ↓
    调用对应的搜索函数
            ↓
    把不同搜索后端的结果统一整理成同一种格式
            ↓
    返回给 agent.py 继续总结使用

    """

    search_api = get_config_value(config.search_api).lower().strip() #读取后端配置
    notices: list[str] = [] #创建空列表，收集搜索过程中的提示信息

    try: #根据配置选择搜索后端
        # search_api是路由条件
        # _search_xxx()是具体搜索实现
        # payload是搜索结果
        # 根据配置选择不同的搜索后端 / 搜索接口，这里选择的是 search tool / search API，
        # 用它们去完成“资料检索”这个任务，
        # 最后都返回统一格式的搜索结果payload。
        # 这些搜索能力本身不是我们自己写出来的，我们只是把外部已有的搜索服务 / 搜索API
        # 接进项目里，然后在代码里统一调用。这和之前高德地图 API 很像。
        if search_api == "duckduckgo":
            payload = _search_duckduckgo(
                query=query,
                max_results=DEFAULT_MAX_RESULTS,
                fetch_full_page=config.fetch_full_page, #是否抓取网页全文。如果 fetch_full_page=True，搜索完之后还会尝试打开网页，获取更完整的正文内容。
            )

        elif search_api == "tavily": #它可能返回一个综合性的 AI 答案。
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

    except Exception as exc: #如果搜索后端执行过程中报错，不让整个程序崩溃，而是返回一个标准格式的空搜索结果payload。
        logger.exception("Search backend %s failed: %s", search_api, exc)
        payload = {
            "results": [],
            "backend": search_api,
            "answer": None,
            "notices": [f"搜索后端 {search_api} 执行失败：{exc}"],
        }

    if isinstance(payload, str): #如果payload不是字符串类型
        #处理一种特殊兜底情况：如果某个搜索后端返回的不是标准 dict，而是一个字符串提示，
        # 那就把这个字符串当成 notice，然后重新包装成标准格式的 payload。
        notices.append(payload)
        logger.warning("Search backend %s returned text notice: %s", search_api, payload)
        payload = {
            "results": [],
            "backend": search_api,
            "answer": None,
            "notices": notices,
        }

    #从搜索结果 payload 里提取关键信息，并把提示信息统一合并起来。
    backend_notices = list(payload.get("notices") or []) #取出搜索后端返回的 notices从 payload 里取出 notices 字段。
                                                         # 如果没有 notices，就使用空列表 []。然后确保它变成 list 类型。
    notices.extend(backend_notices) #这句是把搜索后端返回的提示信息，合并到总的 notices 列表里。

    backend_label = str(payload.get("backend") or search_api) #提取实际使用的搜索后端名称
    answer_text = payload.get("answer") #提取搜索后端直接答案
    results = payload.get("results", []) #提取搜索结果列表，如果没有 "results" 这个字段，就默认使用空列表

    #记录搜索日志，不是业务处理逻辑。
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


def prepare_research_context( #负责把搜索结果整理成后续总结 Agent 可用的上下文
    search_result: dict[str, Any] | None,
    answer_text: Optional[str],
    config: Configuration,
) -> tuple[str, str]:
    """把搜索后端返回的原始 search_result
        ↓
    整理成两种文本：
    1. sources_summary：来源摘要，给前端/最终报告看
    2. context：完整上下文，给 summarizer 总结任务用
    """

    sources_summary = format_sources(search_result) #sources_summary：来源摘要，比较短，适合给前端展示或最终报告引用。
    context = deduplicate_and_format_sources(   #完整研究上下文，比较长，适合交给 summarizer 生成任务总结。
        # 1. 对搜索结果按 URL 去重
        # 2. 把每条搜索结果整理成更完整的文本
        # 3. 限制每个来源的最大文本长度
        # 4. 如果 fetch_full_page=True，就加入网页全文 raw_content
        search_result or {"results": []},
        max_tokens_per_source=MAX_TOKENS_PER_SOURCE, #这里限制每个来源最多保留多少内容。
        fetch_full_page=config.fetch_full_page,
    )

    if answer_text:#如果有 AI 直接答案，就放到 context 前面
        context = f"AI直接答案：\n{answer_text}\n\n{context}"

    return sources_summary, context


# ----------------------------------------------------------------------
# Backend implementations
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
    Advanced mode: combine multiple available search backends.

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

    return {
        "results": _deduplicate_results(all_results)[:max_results],
        "backend": "advanced",
        "answer": answer_text,
        "notices": all_notices,
    }


# ----------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------
def _build_result(
    *,
    title: str,
    url: str,
    content: str,
    raw_content: Optional[str] = None,
) -> dict[str, Any]:
    """Build a normalized search result item."""

    result = {
        "title": _clean_text(title) or url,
        "url": url,
        "content": _clean_text(content),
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
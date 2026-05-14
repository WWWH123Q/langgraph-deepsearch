"""Utility helpers shared across deep researcher services."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Union

CHARS_PER_TOKEN = 4

logger = logging.getLogger(__name__)


def get_config_value(value: Any) -> str:
    """Return configuration value as plain string."""

    return value if isinstance(value, str) else value.value


def strip_thinking_tokens(text: str) -> str:
    """Remove ``<think>`` sections from model responses."""

    while "<think>" in text and "</think>" in text:
        start = text.find("<think>")
        end = text.find("</think>") + len("</think>")
        text = text[:start] + text[end:]
    return text


def deduplicate_and_format_sources(
    search_response: Dict[str, Any] | List[Dict[str, Any]],
    max_tokens_per_source: int,
    *,
    fetch_full_page: bool = False,
) -> str:
    """Format and deduplicate search results for downstream prompting."""

    if isinstance(search_response, dict):
        sources_list = search_response.get("results", [])
    else:
        sources_list = search_response

    unique_sources: dict[str, Dict[str, Any]] = {}
    for source in sources_list:
        url = source.get("url")
        if not url:
            continue
        if url not in unique_sources:
            unique_sources[url] = source

    formatted_parts: List[str] = []
    for source in unique_sources.values():
        title = source.get("title") or source.get("url", "")
        content = source.get("content", "")
        # formatted_parts.append(f"信息来源: {title}\n\n")
        # formatted_parts.append(f"URL: {source.get('url', '')}\n\n")
        # formatted_parts.append(f"信息内容: {content}\n\n")
        source_type = source.get("source_type")
        url = source.get("url", "")

        if source_type == "local" or str(url).startswith("local://"):
            source_label = "本地知识库"
        elif source_type == "web" or str(url).startswith("http://") or str(url).startswith("https://"):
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


# def format_sources(search_results: Dict[str, Any] | None) -> str:
#     """Return bullet list summarising search sources."""
#
#     if not search_results:
#         return ""
#
#     results = search_results.get("results", [])
#     return "\n".join(
#         f"* {item.get('title', item.get('url', ''))} : {item.get('url', '')}"
#         for item in results
#         if item.get("url")
#     )
def format_sources(search_results: Dict[str, Any] | None) -> str:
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
        elif source_type == "web" or str(url).startswith("http://") or str(url).startswith("https://"):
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
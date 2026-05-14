"""Local RAG search service.

This module returns local knowledge-base chunks in the same structure
as web search results, so the downstream DeepResearch workflow can
reuse prepare_research_context(), summarizer, and reporter directly.
"""

from __future__ import annotations

from typing import Any

from config import Configuration


def local_rag_search(query: str, config: Configuration) -> dict[str, Any]:
    """
    Search local knowledge base and return a SearchTool-compatible payload.

    Important:
    Each result must include:
    - title
    - url
    - content
    - source_type = "local"

    Replace the mocked section below with your real vector DB retrieval.
    """

    # ------------------------------------------------------------
    # TODO:
    # 这里以后替换成真正的 Chroma / FAISS / LangChain 检索。
    #
    # 伪代码大概是：
    # vector_store = Chroma(persist_directory=config.rag_vector_dir, ...)
    # docs = vector_store.similarity_search(query, k=config.rag_top_k)
    # ------------------------------------------------------------

    docs = []

    # 示例结构，真实接入向量库后，docs 里应该是检索到的 chunk
    # docs = [
    #     {
    #         "title": "agent.py",
    #         "path": "agent.py",
    #         "chunk_id": 12,
    #         "content": "run_stream 方法会先 yield 初始化状态，然后生成 todo_list..."
    #     },
    #     {
    #         "title": "Hello-Agents-V1.0.2.pdf",
    #         "path": "Hello-Agents-V1.0.2.pdf",
    #         "page": 384,
    #         "content": "DeepResearch Agent 的核心流程是规划、检索、总结和报告生成..."
    #     },
    # ]

    results: list[dict[str, Any]] = []

    for index, doc in enumerate(docs, start=1):
        title = str(doc.get("title") or doc.get("path") or f"local_chunk_{index}")
        path = str(doc.get("path") or title)
        content = str(doc.get("content") or "")

        page = doc.get("page")
        chunk_id = doc.get("chunk_id", index)

        if page is not None:
            url = f"local://{path}#page-{page}"
        else:
            url = f"local://{path}#chunk-{chunk_id}"

        results.append(
            {
                "title": title,
                "url": url,
                "content": content,
                "raw_content": content,
                "source_type": "local",
            }
        )

    return {
        "backend": "local_rag",
        "answer": None,
        "results": results,
        "notices": [] if results else ["本地知识库未检索到相关内容"],
    }
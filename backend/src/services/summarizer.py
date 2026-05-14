"""Task summarization utilities based on LangChain LLM.
把搜索结果 context 交给大模型，让大模型生成“单个任务的总结”。
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Callable, Tuple

from models import SummaryState, TodoItem
from config import Configuration
from utils import strip_thinking_tokens
from services.llm import invoke_text, stream_text
from services.text_processing import strip_tool_calls


SUMMARIZER_SYSTEM_PROMPT = """
你是一名研究执行专家。

你的任务是：基于给定的检索上下文，为某个子任务生成清晰、详尽、可读的 Markdown 总结。

要求：
1. 围绕任务目标总结 3-5 条关键发现。
2. 每条发现要说明含义、价值和依据。
3. 尽量从原理、应用、优缺点、工程实践、对比、风险等角度展开。
4. 不要调用任何工具。
5. 不要输出 [TOOL_CALL:...]。
6. 如果上下文信息不足，请明确说明“暂无足够信息”，不要编造。
7. 输出必须是 Markdown。
8. 以小节标题“## 任务总结”开头。
""".strip()


class SummarizationService: #负责单个 TODO 任务的总结
    """Handles synchronous and streaming task summarization."""

    def __init__(self, llm: Any, config: Configuration) -> None:
        self._llm = llm #不负责创建 LLM，它只负责使用 LLM。这个 llm 是在 agent.py 里创建的：self.llm = create_llm(self.config)后传给 summarizer：
        self._config = config

    def summarize_task(self, state: SummaryState, task: TodoItem, context: str) -> str:
        """普通同步总结：一次性返回完整总结
        state:整个研究状态 task:当前任务 content:搜索结果整理之后的上下文
        返回str:当前任务的总结文本
        """

        prompt = self._build_prompt(state, task, context) #构造 prompt

        response = invoke_text(
            self._llm,
            SUMMARIZER_SYSTEM_PROMPT,
            prompt,
        )

        summary_text = response.strip() #去掉前后空白

        if self._config.strip_thinking_tokens: #如果配置要求，去掉think内容
            summary_text = strip_thinking_tokens(summary_text)

        summary_text = strip_tool_calls(summary_text).strip() #去掉工具调用标记

        return summary_text or "暂无可用信息"

    def stream_task_summary(
        self,
        state: SummaryState,
        task: TodoItem,
        context: str,
    ) -> Tuple[Iterator[str], Callable[[], str]]:
        """流式总结：一边生成一边返回文本片段，同时最后还能拿到完整总结。
        一边生成总结，一边把总结片段 yield 给前端；
        同时在最后还能获取完整总结。
        """

        prompt = self._build_prompt(state, task, context)
        remove_thinking = self._config.strip_thinking_tokens #读取是否移除 think

        raw_buffer = "" #保存模型已经生成的全部原始内容
        visible_output = "" #保存最终要给用户看的内容。
        emit_index = 0#表示已经处理到 raw_buffer 的哪个位置。

        def flush_visible() -> Iterator[str]: #过滤 think 并吐出可见文本
            nonlocal emit_index, raw_buffer

            while True:
                start = raw_buffer.find("<think>", emit_index) #查找think

                if start == -1:
                    if emit_index < len(raw_buffer):
                        segment = raw_buffer[emit_index:]
                        emit_index = len(raw_buffer)

                        if segment:
                            yield segment

                    break

                if start > emit_index:
                    segment = raw_buffer[emit_index:start]
                    emit_index = start

                    if segment:
                        yield segment

                end = raw_buffer.find("</think>", start)

                if end == -1:
                    break

                emit_index = end + len("</think>")

        def generator() -> Iterator[str]:
            nonlocal raw_buffer, visible_output

            for chunk in stream_text(
                self._llm,
                SUMMARIZER_SYSTEM_PROMPT,
                prompt,
            ):
                raw_buffer += chunk

                if remove_thinking:
                    for segment in flush_visible():
                        visible_output += segment
                        if segment:
                            yield segment
                else:
                    visible_output += chunk
                    if chunk:
                        yield chunk

            if remove_thinking:
                for segment in flush_visible():
                    visible_output += segment
                    if segment:
                        yield segment

        def get_summary() -> str:
            if remove_thinking:
                cleaned = strip_thinking_tokens(visible_output)
            else:
                cleaned = visible_output

            cleaned = strip_tool_calls(cleaned).strip()
            return cleaned or "暂无可用信息"

        return generator(), get_summary

    def _build_prompt(self, state: SummaryState, task: TodoItem, context: str) -> str:
        """调用 _build_prompt()，把这些信息拼起来：

        研究主题
        当前子任务标题
        任务目标
        检索查询
        检索上下文

        形成一个完整的用户提示词。
        """

        return (
            f"研究主题：{state.research_topic}\n\n"
            f"当前子任务：{task.title}\n"
            f"任务目标：{task.intent}\n"
            f"检索查询：{task.query}\n\n"
            f"检索上下文：\n{context}\n\n"
            "请基于以上上下文，生成一份面向用户的 Markdown 任务总结。"
        )
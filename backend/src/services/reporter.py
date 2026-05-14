"""Service that consolidates task results into the final report.
把前面每个子任务的总结 task.summary 和来源 task.sources_summary 汇总起来，生成最终的 Markdown 研究报告。

导入项目里的两个核心对象：

SummaryState：
整个研究流程的状态对象，里面有 research_topic、todo_items 等。

Configuration：
配置对象，里面有 strip_thinking_tokens 等配置。
"""

from __future__ import annotations

from typing import Any

from models import SummaryState
from config import Configuration
from utils import strip_thinking_tokens
from services.llm import invoke_text
from services.text_processing import strip_tool_calls


REPORT_SYSTEM_PROMPT = """
你是一名专业的研究报告撰写者。

你的任务是：根据多个子任务的总结和来源信息，生成一份结构清晰、逻辑完整的 Markdown 研究报告。

报告结构必须包含：
1. 背景概览
2. 核心洞见
3. 证据与数据
4. 风险与挑战
5. 参考来源

要求：
- 不要调用任何工具。
- 不要输出 [TOOL_CALL:...]。
- 不要编造来源。
- 如果某部分信息不足，请写“暂无相关信息”。
- 语言要清楚、自然、专业。
- 输出 Markdown。
""".strip()


class ReportingService:
    """Generates the final structured report."""

    def __init__(self, llm: Any, config: Configuration) -> None: #这个llm是：agent里面的：self.llm = create_llm(self.config)
        self._llm = llm
        self._config = config

    def generate_report(self, state: SummaryState) -> str:
        """
        它接收：
        state: SummaryState也就是整个研究状态。

        这个 state 里最重要的是：
        state.research_topic
        state.todo_items

        """

        tasks_block = []

        for task in state.todo_items:
            #遍历前面已经执行完成的所有任务。这些任务是从 planner.py 规划出来的，然后经过 _execute_task() 搜索和总结。
            #每个任务大概长这个样子：
            # TodoItem(
            #     id=1,
            #     title="背景梳理",
            #     intent="梳理主题背景",
            #     query="Deep Research Agent background",
            #     status="completed",
            #     summary="## 任务总结\n...",
            #     sources_summary="* 来源1: https://..."
            # )
            summary_block = task.summary or "暂无可用信息" #准备任务总结和来源兜底
            sources_block = task.sources_summary or "暂无来源"

            tasks_block.append( #这一步把每个任务整理成一段 Markdown 风格的文本。
                f"### 任务 {task.id}: {task.title}\n"
                f"- 任务目标：{task.intent}\n"
                f"- 检索查询：{task.query}\n"
                f"- 执行状态：{task.status}\n"
                f"- 任务总结：\n{summary_block}\n"
                f"- 来源概览：\n{sources_block}\n"
            )

        prompt = ( #构造最终报告 prompt
            f"研究主题：{state.research_topic}\n\n"
            f"任务概览：\n{''.join(tasks_block)}\n\n"
            "请根据以上任务总结和来源信息，生成最终研究报告。"
        )

        response = invoke_text( #调用 LLM 生成报告，它是同步调用，不是流式调用。
            self._llm,
            REPORT_SYSTEM_PROMPT,
            prompt,
        )

        report_text = response.strip() #去掉前后空白

        if self._config.strip_thinking_tokens: #去掉 <think>...</think>
            report_text = strip_thinking_tokens(report_text)

        report_text = strip_tool_calls(report_text).strip() #去掉工具调用标记

        return report_text or "报告生成失败，请检查输入。"

# | 文件              | 输入                                  | 输出                | 作用        |
# | --------------- | ----------------------------------- | ----------------- | --------- |
# | `summarizer.py` | 一个任务的 `context`                     | 一个 `task.summary` | 总结单个任务    |
# | `reporter.py`   | 所有任务的 `summary` 和 `sources_summary` | 最终 `report`       | 汇总成完整研究报告 |
# summarizer.py：context → task.summary
#
# reporter.py：多个 task.summary → final report

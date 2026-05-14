"""
把用户输入的研究主题 topic，交给 LLM，让它拆成多个可执行的研究任务 TodoItem。

它在整个 Deep Research 流程里是第一步：

用户输入 topic
    ↓
planner.py 规划任务
    ↓
得到 todo_items
    ↓
search.py 根据每个 task.query 搜索资料
    ↓
summarizer.py 总结每个任务
    ↓
reporter.py 生成最终报告

所以 planner.py 解决的是：

一个大主题太笼统，不能直接搜索。
先拆成几个更具体的子任务，每个子任务都有自己的搜索 query。

这个文件实现了一个类：
class PlanningService:

它的核心职责是：
1. 根据研究主题构造规划 prompt；
2. 调用 LLM，让 LLM 生成任务列表；
3. 从 LLM 输出中解析 JSON；
4. 把 JSON 任务转换成 TodoItem 对象；
5. 如果规划失败，可以创建一个兜底任务。

也就是说，它完成的是：research_topic → todo_items

比如用户输入：自动化深度研究智能体
它希望 LLM 输出类似：
{
  "tasks": [
    {
      "title": "背景梳理",
      "intent": "了解自动化深度研究智能体的基本概念和发展背景",
      "query": "automated deep research agent background"
    },
    {
      "title": "架构分析",
      "intent": "分析深度研究智能体的核心模块和执行流程",
      "query": "deep research agent architecture planning search summarization"
    }
  ]
}

然后代码把这些字典变成：
TodoItem(id=1, title="背景梳理", intent="...", query="...")
TodoItem(id=2, title="架构分析", intent="...", query="...")
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, List, Optional

from langchain_openai import ChatOpenAI

from models import SummaryState, TodoItem
from config import Configuration
from prompts import (
    get_current_date,
    todo_planner_instructions,
    todo_planner_system_prompt,
)
from utils import strip_thinking_tokens
from services.llm import invoke_text

logger = logging.getLogger(__name__)

TOOL_CALL_PATTERN = re.compile(
    r"\[TOOL_CALL:(?P<tool>[^:]+):(?P<body>[^\]]+)\]",
    re.IGNORECASE,
)#这是一个正则表达式，用来匹配类似这样的内容：[TOOL_CALL:note:{"tasks":[...]}]


class PlanningService: #根据 research_topic 生成结构化 TODO 任务。
    """Produces structured TODO items from the research topic."""

    def __init__(self, llm: ChatOpenAI, config: Configuration) -> None:
        self._llm = llm
        self._config = config

    def plan_todo_list(self, state: SummaryState) -> List[TodoItem]: #核心函数，输入state 输出任务列表
        """把 state.research_topic 拆成多个 TodoItem

        """

        prompt = todo_planner_instructions.format( #构造提示词，这一步把提示词模板填充成真正的 prompt。
            current_date=get_current_date(),
            research_topic=state.research_topic,
        )

        response = invoke_text( #调用 LLM 生成任务规划
            self._llm,
            todo_planner_system_prompt.strip(), #系统提示词
            prompt, #用户提示词
        )
        #执行后可能返回：
            # {
            #     "tasks": [
            #         {
            #             "title": "背景梳理",
            #             "intent": "收集该主题的基础背景和关键概念",
            #             "query": "Deep Research Agent background concept"
            #         },
            #         {
            #             "title": "架构分析",
            #             "intent": "分析核心模块和流程设计",
            #             "query": "Deep Research Agent architecture planning search summarization"
            #         }
            #     ]
            # }

        logger.info("Planner raw output (truncated): %s", response[:500]) #记录模型原始输出，把模型原始输出的前 500 个字符写到日志里。

        tasks_payload = self._extract_tasks(response) #解析LLM输出
        # 经过这个函数：把LLM 返回的字符串， 变成一个任务字典列表。
        # [
        #     {"title": "...", "intent": "...", "query": "..."},
        #     {"title": "...", "intent": "...", "query": "..."}
        # ]
        todo_items: List[TodoItem] = [] #创建空的TodoItem列表，准备把解析出的字典转换成真正的TodoItem对象

        for idx, item in enumerate(tasks_payload, start=1):#遍历任务字典，转换成 TodoItem
            title = str(item.get("title") or f"任务{idx}").strip()
            intent = str(item.get("intent") or "聚焦主题的关键问题").strip()
            query = str(item.get("query") or state.research_topic).strip()

            if not query:#如果没有搜索关键词就退回使用整个研究主题词
                query = state.research_topic

            todo_items.append( #这里把任务字典转换成项目内部真正使用的任务对象
                TodoItem(
                    id=idx,
                    title=title,
                    intent=intent,
                    query=query,
                )
            )

        state.todo_items = todo_items#保存到 state，把任务列表写回整个研究状态。因为后面的流程都是从：state.todo_items 里拿任务继续执行。

        # 记录任务标题日志：规划出了几个任务、任务标题分别是什么
        titles = [task.title for task in todo_items]
        logger.info("Planner produced %d tasks: %s", len(todo_items), titles)

        return todo_items

    @staticmethod #表示这个方法不依赖 self。
    def create_fallback_task(state: SummaryState) -> TodoItem:
        """这是一个兜底函数。
            如果 LLM 没有成功规划出任务，agent.py 会调用它创建一个默认任务。"""

        return TodoItem(
            id=1,
            title="基础背景梳理",
            intent="收集主题的核心背景与最新动态",
            query=f"{state.research_topic} 最新进展"
            if state.research_topic
            else "基础背景梳理",
        )

    def _extract_tasks(self, raw_response: str) -> List[dict[str, Any]]:
        """从 LLM 原始输出中提取任务列表。
        因为 LLM 的输出不一定是完美 JSON。
        可能是：
        {
          "tasks": [...]
        }
        也可能是：
        [
          {"title": "...", "intent": "...", "query": "..."}
        ]
        甚至可能前后夹杂解释文本：
        好的，下面是任务规划：
        {
          "tasks": [...]
        }
        所以它要做更鲁棒的解析。"""

        text = raw_response.strip() #去掉前后空白
        if self._config.strip_thinking_tokens: #去掉<think>...</think>
            text = strip_thinking_tokens(text)

        json_payload = self._extract_json_payload(text) #尝试解析 JSON，调用 _extract_json_payload()，尝试从文本里找出 JSON 对象或数组。
        tasks: List[dict[str, Any]] = [] #创建任务列表

        if isinstance(json_payload, dict):#如果 JSON 是 dict
            candidate = json_payload.get("tasks")
            if isinstance(candidate, list):
                for item in candidate:
                    if isinstance(item, dict):
                        tasks.append(item)

        elif isinstance(json_payload, list):#如果 JSON 是 list
            for item in json_payload:
                if isinstance(item, dict):
                    tasks.append(item)

        if not tasks: #如果还没解析出任务，尝试解析 TOOL_CALL，这是兼容旧格式或异常格式。
            tool_payload = self._extract_tool_payload(text)
            if tool_payload and isinstance(tool_payload.get("tasks"), list):
                for item in tool_payload["tasks"]:
                    if isinstance(item, dict):
                        tasks.append(item)

        return tasks
    #[
    #     {"title": "...", "intent": "...", "query": "..."},
    #     {"title": "...", "intent": "...", "query": "..."}
    # ]

    def _extract_json_payload(self, text: str) -> Optional[dict[str, Any] | list]:
        """
        从一段文本中找出 JSON 对象或 JSON 数组，并 json.loads() 成 Python 对象
        """

        #先尝试提取JSON对象{...}
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = text[start : end + 1]
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        #再尝试提取 JSON 数组 [...]
        start = text.find("[")
        end = text.rfind("]")
        if start != -1 and end != -1 and end > start:
            candidate = text[start : end + 1]
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                return None

        return None

    def _extract_tool_payload(self, text: str) -> Optional[dict[str, Any]]:
        """这个函数是为了兼容 [TOOL_CALL:...] 这种格式。"""

        match = TOOL_CALL_PATTERN.search(text)
        if not match:
            return None

        body = match.group("body")

        try:
            payload = json.loads(body)
            if isinstance(payload, dict):
                return payload
        except json.JSONDecodeError:
            pass

        parts = [segment.strip() for segment in body.split(",") if segment.strip()]
        payload: dict[str, Any] = {}

        for part in parts:
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            payload[key.strip()] = value.strip().strip('"').strip("'")

        return payload or None
"""State models used by the deep research workflow."""

import operator
from dataclasses import dataclass, field
from typing import Any, List, Optional

from typing_extensions import Annotated

# 如果不用 dataclass，你可能要手写：
# class TodoItem:
#     def __init__(self, id, title, intent, query, status="pending", summary=None):
#         self.id = id
#         self.title = title
#         self.intent = intent
#         self.query = query
#         self.status = status
#         self.summary = summary
#
# 用了 @dataclass 后，你只需要写字段：
# @dataclass
# class TodoItem:
#     id: int
#     title: str
#     intent: str
#     query: str
#
# Python 会自动帮你生成类似的初始化方法。
# 所以你可以直接创建：
# task = TodoItem(
#     id=1,
#     title="背景梳理",
#     intent="收集主题的核心背景与最新动态",
#     query="自动化深度研究智能体 最新进展"
# )
@dataclass #帮你自动生成初始化函数 __init__() 等基础方法。
class TodoItem:
    """单个待办任务项。单个研究任务的数据结构
    在整个 Deep Research 项目里，planner.py 会把用户输入的研究主题拆成多个任务，每一个任务就用一个 TodoItem 来表示。
    一个 TodoItem = 一个子研究任务
    比如用户输入：自动化深度研究智能体

    planner 可能生成 3 个任务：
    任务1：背景梳理
    任务2：架构分析
    任务3：应用场景

    那么程序里就是：
    state.todo_items = [
        TodoItem(...),
        TodoItem(...),
        TodoItem(...),
    ]
    planner.py

    #TodoItem 贯穿整个流程。
    创建 TodoItem

    search.py
    根据 task.query 搜索，并写入 task.sources_summary / task.notices

    summarizer.py
    根据搜索 context 生成 task.summary

    reporter.py
    读取所有 task.summary 和 task.sources_summary 生成最终报告

    run_stream()
    使用 task.stream_token 给前端做流式展示
    """

    id: int
    title: str
    intent: str
    query: str
    status: str = field(default="pending")
    summary: Optional[str] = field(default=None)
    sources_summary: Optional[str] = field(default=None)
    notices: List[str] = field(default_factory=list)
    note_id: Optional[str] = field(default=None)
    note_path: Optional[str] = field(default=None)
    stream_token: Optional[str] = field(default=None)
    #field 是 dataclass 里用来设置字段默认值或默认生成方式的工具。
    #有 field(default=...) 的字段不是必填；没有默认值的字段才是必填。
    # id / title / intent / query是必填
    # 其他字段都有默认值，不是必填


@dataclass #@dataclass 是 Python 提供的一个装饰器，用来快速创建“只存数据的类”
class SummaryState:
    """Deep research workflow state. 保存的是一次深度研究任务从开始到结束的所有中间状态。

    深度研究流程里的“研究状态记录本”。
    这里的 SummaryState 就是这个共享文件夹里面更详细的“研究过程档案”。
    会记录：研究主题、任务列表、搜索结果、来源、总结、最终报告、笔记路径等信息
    如果不用 @dataclass，你可能要手写：

    class SummaryState:
        def __init__(self, research_topic=None, search_query=None, ...):
            self.research_topic = research_topic
            self.search_query = search_query
            ...

    用了 @dataclass 之后，Python 会自动帮你生成这些初始化代码。

    所以你可以直接写：

    state = SummaryState(research_topic="自动化深度研究智能体")

    然后它自动得到：

    state.research_topic
    state.todo_items
    state.web_research_results
    state.structured_report

    一句话：@dataclass 让这个类变成一个方便存储状态数据的对象。

    """

    research_topic: Optional[str] = field(default=None) #研究主题
    search_query: Optional[str] = field(default=None) #表示当前搜索查询
    web_research_results: Annotated[List[Any], operator.add] = field(default_factory=list) #所有任务的搜索上下文集合
    #这个保存每次搜索后整理出来的上下文内容在执行任务的时候，代码会把搜索结果整理成 context，
    # 然后追加到这里：state.web_research_results.append(context)


    sources_gathered: Annotated[List[Any], operator.add] = field(default_factory=list)#保存每个任务收集到的来源概览。
    research_loop_count: int = field(default=0) #表示已经执行了多少轮研究/搜索。初始值是0，每完成一个有效搜索任务后，会执行：加1
    running_summary: Optional[str] = field(default=None) #这个是“当前总结”或“兼容旧版的总结字段”。
    todo_items: Annotated[List[TodoItem], operator.add] = field(default_factory=list) #这是任务列表。
    structured_report: Optional[str] = field(default=None) #最终生成的结构化研究报告。它保存的是最终 Markdown 报告。
    report_note_id: Optional[str] = field(default=None)#如果这个项目启用了笔记工具，最终报告可能会被保存成一个笔记。这份字段保存最终报告的笔记id
    report_note_path: Optional[str] = field(default=None) #这个保存最终报告笔记在本地的路径。


@dataclass
class SummaryStateInput: #Deep Research 工作流的输入数据结构
    research_topic: Optional[str] = field(default=None)
    # research_topic是研究主题，可以是字符串，也可以是None。
    # 如果创建对象时不传，默认是None。


@dataclass
class SummaryStateOutput:#Deep Research 工作流的输出数据结构，研究流程最终返回给外部的结果。
    #比如 agent.run() 最后返回的就是它。它是最终给 API / 前端 / 调用方看的输出结构。
    running_summary: Optional[str] = field(default=None) #这个字段表示运行过程中的总结，或者兼容旧版本的总结字段。
    report_markdown: Optional[str] = field(default=None) #最终生成的 Markdown 格式研究报告
    todo_items: List[TodoItem] = field(default_factory=list) #这个字段保存所有子任务。返回任务列表。
    #所以最终输出里既有最终报告，也能看到每个任务的执行过程和结果。


# SummaryStateInput：输入结构，只保存 research_topic。
# SummaryState：流程内部状态，保存整个执行过程中的数据。
# SummaryStateOutput：输出结构，保存最终报告和任务列表。

# 也就是：
# SummaryStateInput
#     ↓
# SummaryState
#     ↓
# SummaryStateOutput
#
# 更具体：
# SummaryStateInput：
# 外部传进来什么？
#
# SummaryState：
# 流程中间怎么流转？
#
# SummaryStateOutput：
# 最后返回什么？
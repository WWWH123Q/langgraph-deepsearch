"""LangGraph orchestrator coordinating the deep research workflow.
DeepResearchAgent 是总调度员
PlanningService 是规划员
SummarizationService 是任务总结员
ReportingService 是报告撰写员
SearchService/dispatch_search 是搜索工具

“多模块/多角色协作的单个深度研究 Agent”，不完全是之前那种显式多智能体系统。
之前旅行助手里的多智能体更明显，比如：景点 Agent 天气 Agent 酒店 Agent 行程规划 Agent
而这个代码里虽然有规划、总结、报告三个角色，
但它们是作为 PlanningService、SummarizationService、ReportingService 这几个服务被 DeepResearchAgent 调度。
它更偏向：一个总 Agent + 多个服务模块

这个代码本身没有做单例化。每次调用 run_deep_research()，都会重新创建一个新的 DeepResearchAgent 对象

个代码是一个基于 LangGraph 的自动化深度研究流程编排器；它有规划、搜索、总结、报告生成几个阶段。
它可以理解为“多角色协作”，但不是很典型的多智能体系统；并且它没有单例化，每次运行都会新建一个 DeepResearchAgent。
"""

from __future__ import annotations

import logging
from typing import Any, Iterator, TypedDict

from langgraph.graph import END, START, StateGraph

from config import Configuration
from models import SummaryState, SummaryStateOutput, TodoItem
from services.llm import create_llm
from services.planner import PlanningService
from services.reporter import ReportingService
from services.search import dispatch_search, prepare_research_context
from services.summarizer import SummarizationService

logger = logging.getLogger(__name__)


class ResearchGraphState(TypedDict, total=False):
    """LangGraph shared state.
    total=False 的意思是：这个字典里的字段不是一开始就必须全部存在。
    它不是普通类，不是用来创建对象的。
    它是一个 TypedDict，意思是：带类型说明的字典结构。
    可以理解成这个图运行时会维护一个这样的字典：
    {
        "topic": "用户输入的研究主题",
        "summary_state": SummaryState(...),
        "report": "最终生成的研究报告"
    }
    """

    topic: str
    summary_state: SummaryState
    report: str


class DeepResearchAgent:
    """
    Deep Research Agent implemented with LangGraph.

    This version removes direct dependency on hello_agents.
    """

    def __init__(self, config: Configuration | None = None) -> None:  #构造函数，创建对象时候自动执行。
        # config 这个参数可以是 Configuration 类型 也可以是 None 默认值是None
        self.config = config or Configuration.from_env() #加载配置，如果外面传入了config就用传入的config,如果没传入config,那就用环境变量里面的读取配置
        self.llm = create_llm(self.config)  #创建一个 LLM 对象

        # 创建三个服务模块 在创建深度研究流程里的三个核心模块。都在这个文件夹下：\backend\src\services
        #这三行里都传入了：self.llm 和 self.config 因为它们都需要调用大模型，都需要知道当前的配置
        self.planner = PlanningService(self.llm, self.config)  #把用户输入的研究主题拆成多个研究任务
        self.summarizer = SummarizationService(self.llm, self.config)  #对每个研究任务的搜索结果进行总结，搜索完资料后，summarizer 会把搜索内容整理成任务总结。
        self.reporting = ReportingService(self.llm, self.config) #把所有任务总结整合成最终报告，就是最后生成你看到的完整 Markdown 报告。

        self._last_search_notices: list[str] = []  #保存搜索提示信息，创建一个空列表，用来保存最近一次搜索过程中的提示信息。
        self.graph = self._build_graph()
        #构建 LangGraph 流程图，它会调用类里面的：def _build_graph(self):然后创建 LangGraph 工作流。
        #但是注意：这里还没有开始执行研究。这一步只是把流程图搭建好。真正执行是在后面：self.graph.invoke({"topic":topic})

    # ------------------------------------------------------------------
    # LangGraph workflow
    # ------------------------------------------------------------------
    def _build_graph(self):
        """
        Build LangGraph workflow.

        START -> plan_tasks -> execute_tasks -> write_report -> END

        它创建了一个 LangGraph 工作流图，把 3 个节点函数注册进去，然后用 4 条边规定执行顺序。

        """
        graph = StateGraph(ResearchGraphState)
        #创建一个 LangGraph 工作流图，并规定这个图在运行过程中共享的数据结构叫ResearchGraphState
        # 也就是说，LangGraph每执行一个节点，都会传递一个“状态字典”进去；节点执行完后，再返回一部分新的状态，LangGraph
        # 把它合并进总状态里。你这份代码里，ResearchGraphState就是这个共享状态的类型说明。

        graph.add_node("plan_tasks", self._plan_tasks_node)
        graph.add_node("execute_tasks", self._execute_tasks_node)
        graph.add_node("write_report", self._write_report_node)

        graph.add_edge(START, "plan_tasks")
        graph.add_edge("plan_tasks", "execute_tasks")
        graph.add_edge("execute_tasks", "write_report")
        graph.add_edge("write_report", END)

        return graph.compile()

    def _plan_tasks_node(self, graph_state: ResearchGraphState) -> dict[str, Any]: #规划任务节点。
        """Plan TODO tasks from the research topic.
        从用户输入的研究主题 topic 出发，创建一个 SummaryState，
        然后让 planner 把主题拆成 TODO 任务列表，最后把这个状态返回给 LangGraph，交给下一个节点继续用

        简单总结：
        从 LangGraph 传进来的共享状态里拿到用户研究主题；
        用这个主题创建一个 SummaryState；
        调用 planner 把主题拆成任务列表；
        如果拆不出来，就创建一个默认任务；
        最后把带有任务列表的 SummaryState 返回给 LangGraph。
        """
        topic = graph_state["topic"]
        state = SummaryState(research_topic=topic) #创建研究状态对象，这一步是在创建一个新的 SummaryState。
        #拿到用户主题后，创建一份本次研究任务的状态记录本

        state.todo_items = self.planner.plan_todo_list(state) #调用 planner 规划任务：
        # 把当前研究状态交给/src/services/planner/的 PlanningService 让它根据 research_topic 生成 todo_items
        # 意思是把一个大研究主题，拆成多个可执行的小研究任务

        if not state.todo_items: #如果规划失败，就创建备用任务
            logger.info("No TODO items generated; falling back to single task") #没有生成 TODO 任务，现在退回到单任务模式
            state.todo_items = [self.planner.create_fallback_task(state)] #创建一个兜底任务

        return {"summary_state": state}  #返回新的共享状态
            #一开始 LangGraph 的状态是：
            # {
            #    "topic": "自动化深度研究智能体"
            # }
            #执行完这个节点后，状态会变成：
            # {
            #     "topic": "自动化深度研究智能体",
            #     "summary_state": SummaryState(
            #         research_topic="自动化深度研究智能体",
            #         todo_items=[...]
            #     )
            # }

    def _execute_tasks_node(self, graph_state: ResearchGraphState) -> dict[str, Any]:
        """执行任务节点
        Execute search and summarization for all tasks.
        _execute_task is a generator, so it must be consumed with a loop.

        拿到上一个节点规划好的 todo_items
                ↓
        逐个执行每个研究任务
                ↓
        每个任务内部完成：搜索资料 + 整理来源 + 生成任务总结
                ↓
        把更新后的 state 返回给下一个节点


        """
        state = graph_state["summary_state"] #取出上一个节点生成的 SummaryState
        #{"summary_state": state}
        # state.todo_items = [
        #     TodoItem(id=1, title="背景梳理", query="..."),
        #     TodoItem(id=2, title="核心架构", query="..."),
        #     TodoItem(id=3, title="工程实现", query="..."),
        # ]

        for task in state.todo_items: ##遍历所有 TODO 任务，对规划阶段生成的每一个任务，逐个执行，顺序执行
            for _ in self._execute_task(state, task, emit_stream=False): # emit_stream=False：现在是普通执行模式，不需要向前端实时发送中间事件。
                #我不需要它 yield 出来的中间事件；但我必须用 for 循环把这个任务真正跑完。
                pass
                # _execute_task()内部大概做什么？虽然这里还没展开_execute_task()，但你可以先知道它对每个任务会做这些事
                # 1.把task.status改成in_progress
                # 2.用task.query调用dispatch_search()搜索资料
                #3. 如果没有搜索结果，把任务标记为 skipped
                #4. 如果有搜索结果，整理 sources_summary 和 context
                # 5.把context加入state.web_research_results
                # 6.把 sources_summary 加入 state.sources_gathered
                # 7.调用 summarizer 生成任务总结
                # 8.把总结写入 task.summary
                # 9.把 task.status 改成 completed
                # 所以这个节点执行完后，state.todo_items 里的每个任务都会从原来的：
                # TodoItem(
                #         status="pending",
                #         summary=None,
                #         sources_summary=None
                #     )
                # 变成类似：
                # TodoItem(
                #     status="completed",
                #     summary="这个任务的总结...",
                #     sources_summary="这个任务找到的来源..."
                # )


        return {"summary_state": state}

    def _write_report_node(self, graph_state: ResearchGraphState) -> dict[str, Any]:
        """Generate final report.写最终报告节点。
        拿到已经完成搜索和总结的 summary_state
                ↓
        调用 reporting 生成最终研究报告
                ↓
        把报告保存回 state
                ↓
        把 state 和 report 返回给 LangGraph

        输入：state:
        state.research_topic = "自动化深度研究智能体"
        state.todo_items = [
            TodoItem(
                id=1,
                title="背景梳理",
                status="completed",
                summary="任务1总结...",
                sources_summary="来源1..."
            ),
            TodoItem(
                id=2,
                title="核心架构",
                status="completed",
                summary="任务2总结...",
                sources_summary="来源2..."
            ),
        ]

        """
        state = graph_state["summary_state"]

        report = self.reporting.generate_report(state)
        # 把整个SummaryState交给ReportingService
        # 让它根据所有任务总结、来源信息、研究主题生成一份最终Markdown报告

        #把最终报告存回 state :这两行是在把最终报告保存回 SummaryState 里。
        state.structured_report = report #把最终结构化报告保存到 structured_report 字段
        state.running_summary = report #把最终报告也保存到 running_summary 字段

        return { #返回回给 LangGraph
            "summary_state": state, #把更新后的 SummaryState 返回给 LangGraph
            "report": report, #把最终报告也单独放到 LangGraph 顶层状态里
        }
    #执行完这个函数后，执行完这个节点后，LangGraph 的共享状态大概会变成：
    #     #{
    #     "topic": "自动化深度研究智能体",
    #     "summary_state": SummaryState(...),
    #     "report": "最终生成的研究报告"
    # }
    #这样后面的 run() 就可以直接拿：report = result.get("report", "") 去返回给前端

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def run(self, topic: str) -> SummaryStateOutput:
        """Execute the research workflow and return the final report.
        外部只要调用agent.run("某个研究主题")就会启动完整研究流程，最后返回一个SummaryStateOutput对象。
        """
        result = self.graph.invoke({"topic": topic}) #执行整个图工作流 把用户输入的研究主题包装成一个初始状态字典：
        # invoke()执行完以后，会返回一个最终结果result，通常是一个字典。

        state = result.get("summary_state") #取出最终状态 .get（）更安全
        report = result.get("report", "") #这一句从结果里取出最终报告。

        if state is None: #异常兜底：如果没有生成状态
            return SummaryStateOutput(
                running_summary="研究流程执行失败：未生成状态。",
                report_markdown="研究流程执行失败：未生成状态。",
                todo_items=[],
            ) #注意它返回的仍然是 SummaryStateOutput，而不是直接抛异常。这样前端或者 API 层仍然能拿到统一格式的数据。
              # 即使失败，前端也不容易崩，因为返回结构还是稳定的

        return SummaryStateOutput( #返回正常结果
            running_summary=report,
            report_markdown=report,
            todo_items=state.todo_items,
        ) #接收一个研究主题 → 调用图工作流执行完整研究流程 → 从结果中取出状态和报告 → 包装成 SummaryStateOutput 返回给外部。

    def run_stream(self, topic: str) -> Iterator[dict[str, Any]]: #这个 run_stream() 是 流式执行版本的研究流程入口。
        #(self, topic: str) -> Iterator[dict[str, Any]] 这个函数接收一个研究主题 topic，然后返回一个迭代器。
        #这个迭代器每次产出一个字典事件： {"type": "...", "message": "..."}这个函数会连续吐出很多个 dict，每个 dict 是一个前端可识别的事件。
        """
        Execute the workflow yielding frontend-compatible events.
        This version uses a simple sequential stream.
        run()：等所有流程执行完，一次性返回最终报告
        run_stream()：边执行边 yield 事件，让前端实时看到进度

        """
        state = SummaryState(research_topic=topic) #初始化研究状态，创建一个研究状态对象

        yield {"type": "status", "message": "初始化研究流程"} #第一次通知前端：正在初始化。先向前端发送一个事件。前端可能会显示：初始化研究流程

        state.todo_items = self.planner.plan_todo_list(state) #规划todo任务，调用规划器，把用户的研究主题拆成多个任务。

        if not state.todo_items: #如果没有规划出任务，就创建兜底任务。如果规划器失败了，没有生成任何任务，那就手动创建一个默认任务。
            state.todo_items = [self.planner.create_fallback_task(state)]

        for index, task in enumerate(state.todo_items, start=1): #给每个任务设置 stream_token
            task.stream_token = f"task_{task.id}" #这里给每个任务设置一个流式标识。
            # 例如：task.id = 1
            #      task.stream_token = "task_1"

        yield { #发送任务列表给前端
            "type": "todo_list",
            "tasks": [self._serialize_task(task) for task in state.todo_items],
            "step": 0,
        } #self._serialize_task(task)：意思是把 TodoItem 对象转换成普通字典。
          # 因为前端不能直接理解 Python 对象，必须转成 JSON 友好的格式。

        for index, task in enumerate(state.todo_items, start=1): #这里开始循环执行每一个 TODO 任务。
            yield { #通知前端，当前任务开始执行
                "type": "task_status", #事件类型，这里是任务状态事件
                "task_id": task.id, #任务编号
                "status": "in_progress", #任务状态，in_progress表示任务正在执行
                "title": task.title, #任务标题
                "intent": task.intent, #任务目标
                "note_id": task.note_id, #任务id
                "note_path": task.note_path,#任务笔记路径
                "step": index, #当前是第几个步骤
                "stream_token": task.stream_token, #前端用来区分流式输出归属
            }

            #执行具体任务，并把中间事件继续发给前端，这是核心执行部分。
            for event in self._execute_task( #self._execute_task(...)
                    # 1. 根据任务 query 搜索资料
                    # 2. 整理搜索结果
                    # 3. 调用总结 agent 生成任务总结
                    # 4. 更新 task.summary、task.sources_summary 等字段
                    # 5. 如果是流式模式，就不断 yield 中间事件
                state,
                task,
                emit_stream=True, #开启流式模式
                step=index,
            ):
                event.setdefault("stream_token", task.stream_token)
                #如果这个事件里面还没有 stream_token，就给它补上当前任务的 stream_token。
                yield event

        report = self.reporting.generate_report(state) #执行完所以项目，调用报告生成器，它会基于 state.todo_items 里面的任务总结和来源信息，生成最终 Markdown 报告。
        state.structured_report = report #把报告保存在state里面，表示正式结构化报告。
        state.running_summary = report #更多是兼容旧字段，可以理解成历史遗留字段。

        yield { #把最终报告发送给前端
            "type": "final_report",
            "report": report,
            "note_id": state.report_note_id,
            "note_path": state.report_note_path,
            "step": len(state.todo_items) + 1, #意思是最终报告是所有任务之后的下一步
        }
        #例如：最终报告事件大概是：
        # {
        #     "type": "final_report",
        #     "report": "## 背景概览\n...",
        #     "note_id": "...",
        #     "note_path": "...",
        #     "step": 4
        # }

        yield {"type": "done"} #通知前端：全部完成 整个流式进程结束了，关闭流式连接
        # 用户输入topic
        # ↓
        # 创建SummaryState
        # ↓
        # yield status：初始化研究流程
        # ↓
        # 规划ODO任务
        # ↓
        # 如果任务为空，创建兜底任务
        # ↓
        # 给每个任务绑定stream_token
        # ↓
        # yield todo_list：把任务列表发给前端
        # ↓
        # 依次执行每个任务：
        # ↓
        # yield task_status：任务开始
        # ↓
        # _execute_task流式产出搜索、总结等事件
        # ↓
        # 所有任务完成
        # ↓
        # 生成最终报告
        # ↓
        # yield final_report：发送最终报告
        # ↓
        # yield done：流程结束

    # ------------------------------------------------------------------
    # Execution helpers
    # ------------------------------------------------------------------
    def _execute_task( #执行单个研究任务的函数。它不是执行整个 DeepResearch 流程，而是执行其中一个 TODO 任务。
    # 比如前面规划器生成了 3 个任务，那么 _execute_task() 每次只负责其中一个任务。
    # 它在 agent.py 中是 DeepResearchAgent 的任务执行辅助方法；它会调用 dispatch_search() 做检索，并调用总结服务生成任务总结
        self,
        state: SummaryState, #整个研究流程的总状态
        task: TodoItem, #当前要执行的单个任务
        *,
        emit_stream: bool,#是否流式输出事件
        step: int | None = None, #当前任务在前端流程里的第几步
    ) -> Iterator[dict[str, Any]]: #返回类型Iterator,说明这个函数里面有yield,是一个生成器函数，会逐步产出一些事件字典
        """Run search and summarization for a single task."""
        task.status = "in_progress" #先把状态改成正在执行

        search_result, notices, answer_text, backend = dispatch_search( #调用搜索函数，传进去的核心参数是：task.query，也就是规划器给这个任务生成的搜索关键词。
            task.query,
            self.config,
            state.research_loop_count,
        ) #会返回四个东西：
        # 1.search_result：搜索结果主体
        # 2.notices：搜索过程中的提示或警告
        # 3.answer_text：搜索后端可能直接给出的AI答案
        # 4.backend：实际使用的搜索后端名称
        #search_result = {
        #     "results": [
        #         {"title": "...", "url": "...", "content": "..."}
        #     ]
        # }
        #
        # notices = []
        # answer_text = "这里是搜索引擎直接生成的答案"
        # backend = "duckduckgo"

        #保存搜索提示信息，这两句是把搜索过程中的提示信息存起来。
        self._last_search_notices = notices
        task.notices = notices
        #如果有提示，并且是流式模式，就发给前端。如果搜索过程中有提示信息，而且当前是流式模式，就把这些提示作为事件发给前端。
        if notices and emit_stream:
            for notice in notices:
                if notice:
                    yield {
                        "type": "status",
                        "message": notice,
                        "task_id": task.id,
                        "step": step,
                    }

        #如果没有搜索结果，就跳过这个任务
        if not search_result or not search_result.get("results"):
            task.status = "skipped"

            #流式模式下通知前端：任务被跳过
            if emit_stream:
                yield {
                    "type": "task_status",
                    "task_id": task.id,
                    "status": "skipped",
                    "title": task.title,
                    "intent": task.intent,
                    "note_id": task.note_id,
                    "note_path": task.note_path,
                    "step": step,
                }

            return #跳过任务后直接结束任务，不要再继续总结

        sources_summary, context = prepare_research_context( #如果有搜索结果，就整理来源和上下文
            search_result, #是原始搜索结果
            answer_text,
            self.config,
        )   #这里把搜索结果转换成两种文本：
            # sources_summary：来源摘要，主要给前端和最终报告看。是“来源列表”
            # context：完整上下文，主要给总结 Agent 看。是“给大模型总结用的资料包”

        #把来源和上下文写回任务和全局状态
        task.sources_summary = sources_summary
        state.web_research_results.append(context)
        state.sources_gathered.append(sources_summary)
        state.research_loop_count += 1 #轮数加1

        if emit_stream: #如果是流式模式，先把来源发给前端
            yield {
                "type": "sources",
                "task_id": task.id,
                "latest_sources": sources_summary,
                "raw_context": context,
                "step": step,
                "backend": backend,
                "note_id": task.note_id,
                "note_path": task.note_path,
            }

            summary_stream, summary_getter = self.summarizer.stream_task_summary( #流式生成任务总结
                state,
                task,
                context,
            )

            #把总结片段一段段发给前端
            for chunk in summary_stream: #这里的 chunk 是大模型生成的一小段文本。
                if chunk:
                    yield {
                        "type": "task_summary_chunk",
                        "task_id": task.id,
                        "content": chunk,
                        "note_id": task.note_id,
                        "step": step,
                    }

            summary_text = summary_getter() #流式结束后，拿到完整总结

        else: #如果不是流式模式，就一次性生成总结.它会直接调用普通总结方法，等模型一次性生成完，再返回完整文本。
            #summarize_task() 内部会构造 prompt，调用 agent.run(prompt)，然后清理 <think> 和工具调用标记，最后返回总结文本。
            summary_text = self.summarizer.summarize_task(state, task, context)

        #保存总结，并把任务标记为完成
        task.summary = summary_text.strip() if summary_text else "暂无可用信息"
        task.status = "completed"

        if emit_stream: #流式模式下通知前端：任务完成
            yield {
                "type": "task_status",
                "task_id": task.id,
                "status": "completed",
                "summary": task.summary,
                "sources_summary": task.sources_summary,
                "note_id": task.note_id,
                "note_path": task.note_path,
                "step": step,
            }

            # 开始执行单个任务
            # ↓
            # task.status = in_progress
            # ↓
            # 根据task.query搜索资料
            # ↓
            # 保存搜索提示notices
            # ↓
            # 如果有提示，并且是流式模式：yield status事件
            # ↓
            # 判断有没有搜索结果
            # ↓
            # 没有结果：task.status = skipped yield skipped事件
            # return
            # ↓
            # 有结果：整理sources_summary和context
            # ↓
            # 保存到task和state
            # ↓
            # 如果是流式模式：yield sources事件
            # 流式生成总结yield task_summary_chunk获取完整总结
            # ↓
            # 如果不是流式模式：一次性生成总结
            # ↓
            # 保存 task.summary
            # ↓
            # task.status = completed
            # ↓
            # 如果是流式模式：yield completed事件
    def _serialize_task(self, task: TodoItem) -> dict[str, Any]:
        """把后端里的 TodoItem 任务对象，转换成前端能直接接收的字典。
        TodoItem 对象  →  普通 dict  →  可以转成 JSON 发给前端"""
        return {
            "id": task.id,
            "title": task.title,
            "intent": task.intent,
            "query": task.query,
            "status": task.status,
            "summary": task.summary,
            "sources_summary": task.sources_summary,
            "note_id": task.note_id,
            "note_path": task.note_path,
            "stream_token": task.stream_token,
        }




#-----------------------------------------------------------------------------------------------------
def run_deep_research(
    topic: str,
    config: Configuration | None = None,
) -> SummaryStateOutput:
    """Convenience function mirroring the class-based API."""
    agent = DeepResearchAgent(config=config)
    return agent.run(topic)

# 用户输入研究主题 topic
#         ↓
# plan_tasks：规划研究任务
#         ↓
# execute_tasks：逐个任务搜索 + 总结
#         ↓
# write_report：整合所有任务结果，生成最终报告
#         ↓
# 返回 SummaryStateOutput
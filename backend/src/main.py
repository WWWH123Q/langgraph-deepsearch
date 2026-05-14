"""FastAPI entrypoint exposing the DeepResearchAgent via HTTP.
前端请求发到哪里？
后端哪个函数接收？
接收后调用了谁？

前端请求发到 /research 或 /research/stream
↓
main.py 里的 run_research() 或 stream_research() 接收
↓
函数内部创建 DeepResearchAgent
↓
调用 agent.run() 或 agent.run_stream()
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, Iterator, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field

from config import Configuration, SearchAPI
from agent import DeepResearchAgent

# 添加控制台日志处理程序
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <4}</level> | <cyan>using_function:{function}</cyan> | <cyan>{file}:{line}</cyan> | <level>{message}</level>",
    colorize=True,
)


# 添加错误日志文件处理程序
logger.add(
    sink=sys.stderr,
    level="ERROR",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <4}</level> | <cyan>using_function:{function}</cyan> | <cyan>{file}:{line}</cyan> | <level>{message}</level>",
    colorize=True,
)


class ResearchRequest(BaseModel): #继承了Pydantic的BaseModel，帮你定义数据结构，并且自动做数据校验、类型转换。
    """Payload for triggering a research run.
    定义一个请求体模型
    它规定了：前端请求 /research 或 /research/stream 时，传给后端的 JSON 应该长什么样。
    不是直接把 JSON 自动转换成“普通字典”，而是先解析 JSON，再按照 ResearchRequest 这个 Pydantic 模型，
    自动转换成一个 ResearchRequest 对象。
    例如：前端传来{
      "topic": "自动化深度研究智能体",
      "search_api": "duckduckgo"
    }
    经过这个，转换成 ResearchRequest 对象，可以直接这么使用：
    payload.topic
    payload.search_api
    """

    topic: str = Field(..., description="Research topic supplied by the user")
    #前端必须传一个 topic 字段，而且它必须是字符串。

    # 前端可以选择性传一个search_api字段，用来指定这次研究使用哪个搜索后端；如果不传，就用环境变量里的默认配置
    search_api: SearchAPI | None = Field( # SearchAPI | None 表示可以是两种情况，SearchAPI类型或者 None
        #SearchAPI 是项目config.py里定义的枚举类型，里面规定了允许的搜索后端。
        # 前端可以选择性传搜索后端；如果传了，必须是 SearchAPI 枚举允许的值；如果不传，就默认用环境变量配置。
        default=None,
        description="Override the default search backend configured via env",
    )


class ResearchResponse(BaseModel):
    """HTTP response containing the generated report and structured tasks.
    这个 HTTP 响应包含生成好的研究报告和结构化任务列表
    接口返回体模型。后端 /research 接口最终返回给前端的数据应该长什么样。它和前面的 ResearchRequest 正好对应：
    ResearchRequest  ：前端传给后端的数据格式
    ResearchResponse ：后端返回给前端的数据格式
    """

    report_markdown: str = Field( #定义了第一个返回字段：是str,也就是字符串。它表示最终生成的研究报告，而且是 Markdown 格式。
        ..., description="Markdown-formatted research report including sections"
    )#... 表示这个是必填选项
    todo_items: list[dict[str, Any]] = Field(
    #todo_items 是一个列表，列表里的每一项都是一个字典；字典的 key 是字符串，value 可以是任意类型。
        default_factory=list, #默认值，空列表[]
        description="Structured TODO items with summaries and sources",
    )
    """
    比如一个研究主题是：自动化深度研究智能体
    
    Agent 可能先拆成几个 TODO：
    任务 1：背景梳理
    任务 2：技术路线
    任务 3：应用场景
    任务 4：风险挑战
    
    然后每个任务都会有自己的：   
    标题
    意图
    检索 query
    执行状态
    总结
    来源
    笔记 ID
    笔记路径
    
    这些最后都会放进 todo_items 返回给前端。
    """


def _mask_secret(value: Optional[str], visible: int = 4) -> str:
    """Mask sensitive tokens while keeping leading and trailing characters.
    把 API Key、token 这类敏感字符串打码后再打印，避免完整密钥出现在日志里。
    value: Optional[str] 表示被打码的字符串，Optional[str]意思是：这个值可以是字符串，也可以是None
    visible: int = 4 表示前后各保留几个字符，默认是4.默认会保留前 4 个字符和后 4 个字符，中间用 ... 代替
    """
    if not value: #没有值就返回”unset“
        return "unset"

    if len(value) <= visible * 2: #字符串太短，字符串长度小于 visible * 2 = 4*2=8 ，就不保留首尾，直接全部打成星号
        return "*" * len(value)

    return f"{value[:visible]}...{value[-visible:]}" #字符串足够长 比如：_mask_secret("sk-1234567890abcdef")
                                                    #就返回：sk-1...cdef。这样能能大概确认它是不是读到了正确的密钥，但又不会泄露完整内容。


def _build_config(payload: ResearchRequest) -> Configuration:
    #主要做的是：如果 payload.search_api 不为空，就把它放进 overrides，
    # 然后调用 Configuration.from_env(overrides=overrides) 生成最终配置。
    overrides: Dict[str, Any] = {} #声明并初始化一个字典。是类型注解，表示这个字典：key 是 str 类型；value 可以是任意类型

    if payload.search_api is not None: #如果前端传来了 search_api，就把它放进这个字典里
        overrides["search_api"] = payload.search_api

    return Configuration.from_env(overrides=overrides) #从环境变量读取配置，同时用 overrides 里的内容覆盖对应配置项


def create_app() -> FastAPI: #应用工厂模式，负责创建并配置整个 FastAPI 后端应用。
    #FastAPI后端函数入口，创建一个后端服务，把DeepRearchAgent包装成HTTP出口，
    #让前端可以通过接口启动深度研究任务
    app = FastAPI(title="HelloAgents Deep Researcher") #title 会显示在 Swagger 文档里，也就是你访问时看到的接口文档标题。

    #添加 CORS 中间件 解决前端跨域请求问题
    app.add_middleware( #FastAPI 应用对象自带的方法。用来给后端服务添加“中间件”中间件就是夹在 请求进入接口之前 和 响应返回前端之前 的一层处理逻辑。
        # 前端请求
        # ↓
        # 中间件
        # ↓
        # 真正的接口函数
        # ↓
        # 中间件
        # ↓
        # 返回给前端
        CORSMiddleware, #跨域处理中间件 前端页面能不能访问后端接口 的问题
        allow_origins=["*"], #允许所有来源访问后端。
        allow_credentials=True,#允许跨域请求携带身份凭证。
        allow_methods=["*"], #允许所有请求方法，比如 GET、POST、PUT、DELETE。
        allow_headers=["*"], #允许所有请求头。
    )

    @app.on_event("startup")
    def log_startup_configuration() -> None: #log_startup_configuratio:
        #在 FastAPI 后端启动时，自动读取当前配置，
        #并把大模型、搜索工具、循环次数等关键信息打印到日志里，方便你确认项目配置是否正确
        config = Configuration.from_env() #从config.py里面Configuration对象的读取配置。
        #从环境变量中读取项目配置，生成一个 Configuration 配置对象。

        #判断当前使用哪个大模型服务
        if config.llm_provider == "ollama":
            base_url = config.sanitized_ollama_url() #作用是整理 Ollama 地址。
        elif config.llm_provider == "lmstudio":
            base_url = config.lmstudio_base_url #lmstudio
        else:
            base_url = config.llm_base_url or "unset" #使用其他大模型，自定义服务模型

        # logger.info(  #打印配置日志 logger.info() 表示打印一条 info 级别的日志。
        #     #告诉你当前 DeepResearch 项目启动时加载到了哪些配置。
        #     "DeepResearch configuration loaded: provider=%s model=%s base_url=%s search_api=%s "
        #     "max_loops=%s fetch_full_page=%s tool_calling=%s strip_thinking=%s api_key=%s", # %s是占位符，后面的值会依次填进去
        #     config.llm_provider, #当前使用哪个大模型提供方
        #     config.resolved_model() or "unset", #表示当前使用哪个模型。 resolved_model() 会返回最终使用的模型名
        #     base_url, #表示大模型服务地址。
        #     (config.search_api.value if isinstance(config.search_api, SearchAPI) else config.search_api),
        #   #把搜索 API 配置转换成普通字符串，方便打印。
        #     #如果 config.search_api 是枚举类型，就取它的 .value；否则直接用它本身。
        #     config.max_web_research_loops,  #最大研究循环次数
        #     config.fetch_full_page, #表示搜索到网页后，是否抓取完整网页内容。 True：尽量读取完整页面内容
        #     config.use_tool_calling, #是否启动工具调用模式 它控制 Agent 调用工具的方式
        #     config.strip_thinking_tokens, #表示是否去掉模型输出里的 <think>...</think> 内容。 True 去掉推理<think>...</think>部分
        #     _mask_secret(config.llm_api_key), #隐藏 API Key
        # )
        # 后端启动时读取环境变量配置，判断当前使用的大模型服务地址，然后把模型、搜索
        # API、研究循环次数、是否抓取全文、是否隐藏思考过程、APIKey状态等信息打印到日志里，方便你检查项目配置是否正确。
        logger.info(
            f"DeepResearch configuration loaded: "
            f"provider={config.llm_provider} "
            f"model={config.resolved_model() or 'unset'} "
            f"base_url={base_url} "
            f"search_api={(config.search_api.value if hasattr(config.search_api, 'value') else config.search_api)} "
            f"max_loops={config.max_web_research_loops} "
            f"fetch_full_page={config.fetch_full_page} "
            f"tool_calling={config.use_tool_calling} "
            f"strip_thinking={config.strip_thinking_tokens} "
            f"api_key={_mask_secret(config.llm_api_key)}"
        )

    @app.get("/healthz") #健康检查接口
    def health_check() -> Dict[str, str]:
        return {"status": "ok"}
    # 注册一个GET接口 / healthz，当访问这个接口时，后端直接返回{"status": "ok"}，用来确认FastAPI服务已经正常启动并能响应请求。

    @app.post("/research", response_model=ResearchResponse) #普通版深度研究接口
    def run_research(payload: ResearchRequest) -> ResearchResponse:
    #当前端向 /research 发送一个研究主题时，后端创建 DeepResearchAgent，
    # 执行完整研究流程，最后一次性返回研究报告和任务列表。
            try:
                config = _build_config(payload)
                agent = DeepResearchAgent(config=config)
                result = agent.run(payload.topic)
            except ValueError as exc:
                logger.exception("Research configuration error")
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except Exception as exc:
                logger.exception("Research failed")
                raise HTTPException(status_code=500, detail=str(exc)) from exc

            todo_payload = [
                {
                    "id": item.id,
                    "title": item.title,
                    "intent": item.intent,
                    "query": item.query,
                    "status": item.status,
                    "summary": item.summary,
                    "sources_summary": item.sources_summary,
                    "note_id": item.note_id,
                    "note_path": item.note_path,
                }
                for item in result.todo_items
            ]

            return ResearchResponse(
                report_markdown=(result.report_markdown or result.running_summary or ""),
                todo_items=todo_payload,
            )


    @app.post("/research/stream")  #流式研究接口，让前端边等边看接口
    # / research等全部研究完成后，一次性返回结果
    # / research / stream研究过程中不断返回进度、任务状态、总结片段、最终报告
    # 前端提交一个研究主题后，后端不等全部研究完成，而是打开一个持续连接；Agent
    # 每产生一个进度事件，后端就立刻把这个事件推给前端。
    def stream_research(payload: ResearchRequest) -> StreamingResponse:
        """前端传入：
        {
          "topic": "自动化深度研究智能体",
          "search_api": "duckduckgo"
        }  后端就能通过payload.topic 、payload.search_api 来访问

        前端发送 POST /research/stream
           ↓
        FastAPI 匹配到 stream_research()
           ↓
        FastAPI 把 JSON 请求体转成 ResearchRequest
           ↓
        执行 _build_config(payload)
           ↓
        创建 DeepResearchAgent(config=config)
           ↓
        定义 event_iterator()
           ↓
        返回 StreamingResponse(event_iterator())
           ↓
        FastAPI 开始消费 event_iterator()
           ↓
        event_iterator 调用 agent.run_stream(payload.topic)
           ↓
        Agent 一边研究一边产生 event
           ↓
        event_iterator 把 event 转成 SSE 格式
           ↓
        yield "data: {...}\n\n"
           ↓
        前端收到一条事件，更新页面
           ↓
        继续下一条事件
           ↓
        直到收到 final_report / done
        """
        try: #根据请求构建配置
            config = _build_config(payload) #根据前端请求和环境变量，生成这次研究任务要使用的配置。
            agent = DeepResearchAgent(config=config)
        except ValueError as exc: #这里处理的是 配置阶段错误
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        def event_iterator() -> Iterator[str]: #一边执行研究，一边持续生成要发给前端的数据。
            #定义 event_iterator()：这是流式输出的核心。
            # 它是一个 生成器函数，因为它里面用了：yield. 普通函数是一次性return结果，生成器函数是：
            #yield 一段结果 yield 一段结果 yield 一段结果 yield 一段结果
            #注意： event_iterator()在这里只是被定义了，还没有真正执行。
            # 真正执行是在后面的StreamingResponse(event_iterator(), ...)开始消费它的时候。
            try:    #Agent的，普通接口用 run()，流式接口用 run_stream()。
                for event in agent.run_stream(payload.topic): #流式研究真正开始的地方。payload.topic是研究主题
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n" #把事件包装成 SSE 格式
                    #event 本来是 Python 字典。json.dumps()会把它转成JSON字符串，然后外面加上：data和\n\n。
                    # ensure_ascii=False 是为了中文正常显示
                    # event：{"type": "status", "message": "初始化研究流程"}
                    # --> 最终变成data: {"type": "status", "message": "初始化研究流程"}
                    #Agent 每产生一个事件，后端就把这个事件转成 data: {...}\n\n 的格式，然后推给前端。
            except Exception as exc:  # 处理研究过程中的异常，于是它会把错误包装成一个 SSE 事件，然后继续用yield返回前端。
                logger.exception("Streaming research failed")
                error_payload = {"type": "error", "detail": str(exc)}
                yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"

        return StreamingResponse( #返回一个流式响应，而不是普通 JSON 响应。
            # 意思是FastAPI 会不断从 event_iterator() 里取数据；每取到一段，就马上发给前端。
            event_iterator(),#把 event_iterator() 这个生成器交给 StreamingResponse，让 FastAPI 从里面一条一条取数据并发送给前端。
            media_type="text/event-stream", #这不是普通 JSON，而是 SSE 事件流。所以前端必须按照“流”的方式读取，而不是等全部响应结束后再一次性解析。
            headers={
                "Cache-Control": "no-cache", #不要缓存这个响应。
                "Connection": "keep-alive", #保持连接，不要立刻断开。普通接口是：请求 → 返回 → 连接结束。
                                            # 流式接口是：请求 → 保持连接 → 不断推送数据 → 完成后结束
            },
        )
            # StreamingResponse
            # ↓
            # 调用 / 消费event_iterator()
            # ↓
            # event_iterator里面调用agent.run_stream(payload.topic)
            # ↓
            # agent每产生一个event
            # ↓
            # event_iterator yield 一段SSE字符串
            # ↓
            # FastAPI发给前端


    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )

    # 前端发送请求
    # ↓
    # FastAPI接收请求
    # ↓
    # Pydantic校验请求数据
    # ↓
    # 根据环境变量 + 前端传参生成Configuration
    # ↓
    # 创建DeepResearchAgent
    # ↓
    # 调用agent.run()或agent.run_stream()
    # ↓
    # 返回报告 / 流式返回进度

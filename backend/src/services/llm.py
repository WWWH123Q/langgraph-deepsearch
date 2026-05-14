"""LLM helpers based on LangChain ChatOpenAI.

This module replaces HelloAgentsLLM.

统一创建和调用大模型

1. create_llm()
   根据配置创建一个 LangChain ChatOpenAI 大模型对象。

2. invoke_text()
   普通同步调用大模型，一次性拿到完整回复。

3. stream_text()
   流式调用大模型，一段一段拿到模型输出。
"""

from __future__ import annotations

from typing import Iterator

from langchain_core.messages import HumanMessage, SystemMessage #用户输入和系统提示词
from langchain_openai import ChatOpenAI

from config import Configuration


def create_llm(config: Configuration) -> ChatOpenAI: #用户接受一个配置对象，返回一个ChatOpenAI实例
    """
    Create a LangChain ChatOpenAI instance.

    Supports OpenAI-compatible providers:
    - ollama
    - lmstudio
    - custom providers such as DeepSeek
    """
    model_id = config.llm_model_id or config.local_llm #读取模型名称
    provider = (config.llm_provider or "").strip().lower() #读取模型provider，

    if not model_id: #如果没有模型名称，直接报错
        raise ValueError("未配置模型名称，请设置 LLM_MODEL_ID 或 LOCAL_LLM")

    base_url: str | None = None #模型服务地址
    api_key: str | None = None #模型服务密钥

    #根据 provider 分情况配置
    if provider == "ollama":
        base_url = config.sanitized_ollama_url()
        api_key = config.llm_api_key or "ollama"

    elif provider == "lmstudio":
        base_url = config.lmstudio_base_url
        api_key = config.llm_api_key or "lm-studio"

    else:
        base_url = config.llm_base_url
        api_key = config.llm_api_key

    return ChatOpenAI( #正式创建 LangChain 的聊天模型对象。
        model=model_id,
        base_url=base_url,
        api_key=api_key,
        temperature=0.0,
    )


def invoke_text(llm: ChatOpenAI, system_prompt: str, user_prompt: str) -> str: #同步调用模型，这个函数是普通调用大模型。
    """
    接收三个参数：创建的大模型对象、系统提示词、用户提示词
    Synchronous LLM invocation.
    Replaces ToolAwareSimpleAgent.run().
    """
    response = llm.invoke( #真正向大模型发送请求
        [
            SystemMessage(content=system_prompt), #告诉模型角色和规则
            HumanMessage(content=user_prompt),#告诉模型用户任务
        ]
    )

    content = response.content #取出模型回复任务
    if isinstance(content, str): #如果content是字符串，就直接返回。否则转换成字符串形式再返回
        return content

    return str(content)


def stream_text(
    llm: ChatOpenAI,
    system_prompt: str,
    user_prompt: str,
) -> Iterator[str]:   #流式调用大模型
    """

    """
    for chunk in llm.stream( #调用 llm.stream()，它会一块一块返回模型输出。
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
    ):
        content = getattr(chunk, "content", None) #取出 chunk 里的 content
        if isinstance(content, str) and content: #如果content是非空字符，就yield出去，只要拿到有效文本片段，就产出给上层。
            yield content


# DeepResearchAgent.__init__()
#         ↓
# create_llm(config)
#         ↓
# 得到 self.llm
#         ↓
# 传给 PlanningService / SummarizationService / ReportingService
#         ↓
# 这些服务内部调用 invoke_text() 或 stream_text()
#         ↓
# 真正请求大模型

# llm.py 负责模型创建和模型调用
# planner.py 负责怎么写规划 prompt
# summarizer.py 负责怎么写总结 prompt
# reporter.py 负责怎么写报告 prompt
# agent.py 负责调度整个流程
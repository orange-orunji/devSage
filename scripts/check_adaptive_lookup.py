"""离线验收知识库补查。运行 python scripts/check_adaptive_lookup.py。"""

import asyncio
import json
import os
from pathlib import Path
import sys
from unittest.mock import Mock, patch

import httpx
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

QUESTION = "极光服务的值班联系电话是多少？"
QUERY = "极光服务 值班电话 通讯录"
FACT = "极光服务的值班联系电话"


def passage(source, text, score=0.9):
    return Document(page_content=text, metadata={"source": source, "rerank_score": score})


OVERVIEW = passage("概览", "极光服务设有值班团队。")
CONTACT = passage("通讯录", "极光服务的值班电话是测试分机 0719。")
NOISE = passage("其他部门", "其他部门使用分机 5555。", 0.02)


async def verify(agent):
    agent.set_checkpointer(InMemorySaver())
    graph = agent.get_agent()
    config = {"configurable": {"thread_id": "offline-adaptive-check"}}

    async def case(name, question, initial, extra, review, queries, sources, web=False):
        requests = []
        outbound_tools = []
        final_prompts = []

        def retrieve(query):
            requests.append(query)
            # 模拟检索内部的 HyDE 模型，验证其文本不会随聊天 SSE 泄出。
            FakeListChatModel(responses=["internal-hyde-text"]).invoke(query)
            value = initial if len(requests) == 1 else extra
            if isinstance(value, Exception):
                raise value
            return value

        def review_http(client, request, **kwargs):
            body = json.loads(request.content)
            assert body["tools"][0]["function"]["name"] == "EvidenceCheck"
            material = body["messages"][-1]["content"]
            assert question in material and initial[0].page_content in material
            if isinstance(review, Exception):
                raise review
            missing, query = review
            call = {"id": "lookup-review", "type": "function", "function": {
                "name": "EvidenceCheck", "arguments": json.dumps({"missing_fact": missing, "query": query}),
            }}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
            return httpx.Response(200, request=request, json={
                "id": "review", "model": "offline", "choices": [
                    {"index": 0, "message": message, "finish_reason": "tool_calls"}],
            })

        async def answer_http(client, request, **kwargs):
            body = json.loads(request.content)
            final_prompts.append(body["messages"][0]["content"])
            outbound_tools.extend(t["function"]["name"] for t in body["tools"])
            chunk = {"id": "answer", "model": "offline", "object": "chat.completion.chunk",
                     "choices": [{"index": 0, "delta": {"role": "assistant", "content": "final-answer"},
                                  "finish_reason": "stop"}]}
            return httpx.Response(200, request=request, headers={"Content-Type": "text/event-stream"},
                                  content=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())

        with (
            patch.object(agent, "adaptive_retrieve", side_effect=retrieve),
            patch.object(agent, "search_web", return_value="离线网页材料") as search_web,
            patch.object(httpx.Client, "send", autospec=True, side_effect=review_http) as check,
            patch.object(httpx.AsyncClient, "send", autospec=True, side_effect=answer_http),
        ):
            tokens = []
            async for event in graph.astream_events({"messages": [("user", question)]}, config, version="v2"):
                if event["event"] == "on_chat_model_stream":
                    tokens.append(event["data"]["chunk"].content)
            state = (await graph.aget_state(config)).values

        assert requests == queries, (name, requests)
        assert check.call_count == int(review is not None), name
        assert search_web.call_count == int(web), name
        assert len(final_prompts) == 1 and "".join(tokens) == "final-answer", (name, tokens)
        context = state["retrieval_context"]
        assert [line for line in context.splitlines() if line.startswith("【来源:")] == [
            f"【来源: {source}】" for source in sources], (name, context)
        assert context in final_prompts[0] and NOISE.page_content not in final_prompts[0], name
        assert bool(state["lookup_note"]) == bool(sources), name
        assert ("search_knowledge_base" in outbound_tools) == (not sources), name
        assert "generate_report" in outbound_tools, name
        if isinstance(review, tuple) and review[0]:
            assert FACT in state["lookup_note"], name
            if "通讯录" in sources:
                assert "已针对" in state["lookup_note"] and CONTACT.page_content in final_prompts[0], name
            else:
                assert "未能证实" in state["lookup_note"], name
        if web:
            assert "离线网页材料" in final_prompts[0], name
        print(f"PASS {name}")

    await case("already supported", QUESTION, [CONTACT], [], ("", ""), [QUESTION], ["通讯录"])
    await case("one focused retry", QUESTION, [OVERVIEW], [OVERVIEW, CONTACT, NOISE],
               (FACT, QUERY), [QUESTION, QUERY], ["概览", "通讯录"])
    await case("no new evidence", QUESTION, [OVERVIEW], [NOISE, OVERVIEW],
               (FACT, QUERY), [QUESTION, QUERY], ["概览"])
    await case("same query", QUESTION, [OVERVIEW], [], (FACT, QUESTION[:-1]), [QUESTION], ["概览"])
    await case("review unavailable", QUESTION, [OVERVIEW], [], RuntimeError("offline failure"),
               [QUESTION], ["概览"])
    await case("retry unavailable", QUESTION, [OVERVIEW], RuntimeError("offline failure"),
               (FACT, QUERY), [QUESTION, QUERY], ["概览"])
    await case("web fallback", QUESTION, [NOISE], [], None, [QUESTION], [], web=True)
    await case("next turn skips retrieval", "谢谢", [], [], None, [], [])
    await verify_project_guide(agent, graph)


async def verify_project_guide(agent, graph):
    from langchain_core.messages import AIMessage, ToolMessage

    calls = []
    class ToolCallingModel:
        def __init__(self, name, arguments):
            self.name, self.arguments = name, arguments

        async def ainvoke(self, messages, config=None):
            calls.append(self.name)
            return AIMessage(content="", tool_calls=[{
                "name": self.name, "args": self.arguments, "id": f"call-{len(calls)}",
            }])

    class AnswerModel:
        async def ainvoke(self, messages):
            result = messages[-1]
            assert isinstance(result, ToolMessage), result
            return AIMessage(content="已根据工具结果回答")

    config = {"configurable": {"thread_id": "offline-project-guide"}}
    with (
        patch.object(agent, "_guide_models", {
            "code": ToolCallingModel("inspect_project_code", {"target": "app/services/project_guide.py::recommend_archive"}),
            "archive": ToolCallingModel("recommend_archive", {"filename": "sample.png"}),
        }),
        patch.object(agent, "_chat", AnswerModel()),
        patch.object(agent, "adaptive_retrieve", side_effect=AssertionError("unexpected retrieval")),
        patch.object(agent, "search_web", side_effect=AssertionError("unexpected web")),
    ):
        state = await graph.ainvoke({"messages": [("user", "recommend_archive 函数有什么作用？")]}, config)
        result = next(m for m in reversed(state["messages"]) if isinstance(m, ToolMessage))
        assert state["guide_intent"] == "code" and result.name == "inspect_project_code"
        assert "app/services/project_guide.py:" in result.content
        state = await graph.ainvoke({"messages": [("user", "sample.png 应该放在哪个目录？")]}, config)
        result = next(m for m in reversed(state["messages"]) if isinstance(m, ToolMessage))
        assert state["guide_intent"] == "archive" and result.name == "recommend_archive"
        assert "用途" in result.content
        agent._guide_models["archive"] = ToolCallingModel("recommend_archive", {
            "filename": "sample.png", "purpose": "课程运行截图",
        })
        state = await graph.ainvoke({"messages": [("user", "用于课程验收的运行截图")]}, config)
        result = next(m for m in reversed(state["messages"]) if isinstance(m, ToolMessage))
        assert state["guide_intent"] == "archive" and result.name == "recommend_archive"
        assert "course/screenshots" in result.content
        assert calls == ["inspect_project_code", "recommend_archive", "recommend_archive"]
        agent._guide_models["code"] = FakeListChatModel(responses=["未经工具核对的回答"])
        state = await graph.ainvoke({"messages": [("user", "app/services/hyde.py 有什么用？")]}, config)
        result = next(m for m in reversed(state["messages"]) if isinstance(m, ToolMessage))
        assert result.name == "inspect_project_code" and "app/services/hyde.py:1" in result.content
        assert all(m.content != "未经工具核对的回答" for m in state["messages"])
    print("PASS project guide tool round trips and follow-up")


if __name__ == "__main__":
    # 保留真实图、工具定义和模型协议，替换会加载模型权重、打开本地索引或联网的边界。
    settings = {"SILICON_API_KEY": "offline", "SILICON_BASE_URL": "https://offline.invalid/v1",
                "EMBEDDING_API_KEY": "offline", "SMTP_HOST": "offline.invalid",
                "SMTP_USER": "test", "SMTP_PASSWORD": "offline"}
    with (
        patch.dict(os.environ, settings),
        patch.dict(sys.modules, {"app.services.rerank": Mock()}),
        patch("redis.Redis"),
        patch("langchain_chroma.Chroma"),
    ):
        from app.agent import agent

        asyncio.run(verify(agent))

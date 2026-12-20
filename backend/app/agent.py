# The AI agent, built as a small LangGraph graph:
#
#   START -> llm --(wants a tool?)--> tools -> llm ...
#              \--(no)--> END
from typing import Annotated, TypedDict
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from app.llm import get_llm
from app.tools import TOOLS


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]  # new messages get appended


def run_agent(system: str, prompt: str, tool_names: list[str], max_steps: int = 5):
    """Returns (final_answer, tokens_used, log_lines)."""
    tools = [TOOLS[name] for name in tool_names]
    llm = get_llm()
    llm = llm.bind_tools(tools) if tools else llm

    def call_llm(state):
        return {"messages": [llm.invoke(state["messages"])]}

    allowed = {t.name: t for t in tools}  # the AI may only use tools this node listed

    def call_tools(state):
        results = []
        for call in state["messages"][-1].tool_calls:
            if call["name"] not in allowed:
                result = f"Error: tool '{call['name']}' is not allowed here"
            else:
                try:
                    result = allowed[call["name"]].invoke(call["args"])
                except Exception as e:
                    result = f"Error: {e}"
            results.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
        return {"messages": results}

    def next_step(state):
        return "tools" if state["messages"][-1].tool_calls else END

    graph = StateGraph(AgentState)
    graph.add_node("llm", call_llm)
    graph.add_node("tools", call_tools)
    graph.set_entry_point("llm")
    graph.add_conditional_edges("llm", next_step, {"tools": "tools", END: END})
    graph.add_edge("tools", "llm")
    app = graph.compile()

    start = [SystemMessage(content=system), HumanMessage(content=prompt)]
    result = app.invoke({"messages": start}, {"recursion_limit": max_steps * 2 + 1})

    # collect logs + tokens from the message history
    logs, tokens = [], 0
    for m in result["messages"][2:]:
        if m.type == "ai":
            tokens += (m.usage_metadata or {}).get("total_tokens", 0)
            for call in m.tool_calls:
                logs.append(f"LLM called tool {call['name']} with {call['args']}")
        elif m.type == "tool":
            logs.append(f"Tool result: {m.content[:200]}")
    answer = result["messages"][-1].content
    if isinstance(answer, list):  # Gemini returns a list of blocks: [{"type": "text", "text": ...}]
        answer = "".join(b["text"] if isinstance(b, dict) else str(b) for b in answer if not isinstance(b, dict) or "text" in b)
    return answer, tokens, logs

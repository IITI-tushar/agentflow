# Picks the LLM. With an API key -> a real (free) provider. Without -> a fake one.
import json
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from app import config

HIGH_WORDS = ["urgent", "down", "outage", "critical", "crash"]


class MockLLM:
    """Fake LLM so the whole app works offline and for free.
    Step 1: call the first tool it was given. Step 2: write a final answer."""

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        question = next(m.content for m in messages if m.type == "human")
        used_tool = any(m.type == "tool" for m in messages)
        tools = getattr(self, "tools", [])

        if tools and not used_tool:
            tool = tools[0]
            arg_name = next(iter(tool.args))
            # for read_document pick a *.txt word from the question
            files = [w for w in question.split() if w.endswith(".txt")]
            value = files[0] if (tool.name == "read_document" and files) else question
            call = {"name": tool.name, "args": {arg_name: value}, "id": "call_1"}
            return self._reply("", question, [call])

        tool_text = next((m.content for m in messages if m.type == "tool"), "")
        high = any(w in question.lower() for w in HIGH_WORDS)
        answer = json.dumps({"priority": "HIGH" if high else "LOW",
                             "reason": f"[MOCK LLM] Tool said: {tool_text[:150]}"})
        return self._reply(answer, question, [])

    def _reply(self, text, question, tool_calls):
        tokens = len(question.split()) + len(text.split())  # fake token count
        usage = {"input_tokens": len(question.split()), "output_tokens": len(text.split()),
                 "total_tokens": tokens}
        return AIMessage(content=text, tool_calls=tool_calls, usage_metadata=usage)


def get_llm():
    if config.LLM_API_KEY and "googleapis" in config.LLM_BASE_URL:
        # Gemini 3 needs "thought signatures" sent back with tool calls.
        # Google's own client does that; the OpenAI-style client drops them (400 error).
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=config.LLM_MODEL, google_api_key=config.LLM_API_KEY,
                                      temperature=0, timeout=60, max_retries=3)
    if config.LLM_API_KEY:
        return ChatOpenAI(model=config.LLM_MODEL, base_url=config.LLM_BASE_URL,
                          api_key=config.LLM_API_KEY, temperature=0,
                          timeout=60, max_retries=3)  # never hang forever; retry 503/429
    return MockLLM()

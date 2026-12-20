# What each node type does. Every handler gets:
#   config  - the node's settings (already filled with {{templates}})
#   log     - function to write a log line
#   attempt - 1 for the first try, 2 for the first retry, ...
# and returns a dict (the node's output).
import re
import httpx
from app import config as settings
from app.agent import run_agent
from app.errors import NoRetry
from app.schemas import parse_answer
from app.security import check_url


def render(value, context):
    """Replace {{node_id.field}} or {{input.field}} with real values."""
    if isinstance(value, dict):
        return {k: render(v, context) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, context) for v in value]
    if not isinstance(value, str):
        return value

    def replace(match):
        current = context
        for part in match.group(1).strip().split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return match.group(0)  # leave it unchanged if not found
        return str(current)

    return re.sub(r"\{\{(.+?)\}\}", replace, value)


def run_trigger(config, context, log, attempt):
    return dict(context["input"])  # the trigger just passes the input along


def run_condition(config, context, log, attempt):
    left, right = str(config["left"]), str(config["right"])
    op = config.get("operator", "equals")
    if op == "equals":
        result = left == right
    elif op == "not_equals":
        result = left != right
    elif op == "contains":
        result = right.lower() in left.lower()
    elif op == "gt":
        result = float(left) > float(right)
    elif op == "lt":
        result = float(left) < float(right)
    else:
        raise ValueError(f"unknown operator {op}")
    log(f"Condition: '{left[:60]}' {op} '{right}' -> {result}")
    return {"result": result}


def run_agent_node(config, context, log, attempt):
    answer, tokens, lines = run_agent(
        system=config.get("system", "You are a helpful assistant."),
        prompt=config["prompt"],
        tool_names=config.get("tools", []),
    )
    for line in lines:
        log(line)
    result = {"output": answer, "tokens": tokens}
    if config.get("schema"):  # the AI must answer in JSON, e.g. {"priority": ...}
        parsed = parse_answer(config["schema"], answer)  # bad JSON -> error -> retry
        log(f"Parsed answer: {parsed}")
        result.update(parsed)
    return result


def run_action(config, context, log, attempt):
    # demo helper: fail on purpose for the first N attempts (to show retries)
    if attempt <= config.get("fail_first_n", 0):
        raise RuntimeError(f"Simulated failure on attempt {attempt}")

    kind = config.get("kind", "log")
    if kind == "log":
        log(config.get("message", ""))
        return {"message": config.get("message", "")}
    if kind == "http_post":
        url = config["url"]
        if url.startswith("/"):
            url = settings.SELF_URL + url
        check_url(url)
        response = httpx.post(url, json=config.get("body", {}), timeout=10)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError:
            if response.status_code < 500:  # 4xx = our request is wrong, retrying will not help
                raise NoRetry(f"POST {url} -> {response.status_code}")
            raise
        log(f"POST {url} -> {response.status_code}")
        return {"status_code": response.status_code, "response": response.text[:500]}
    raise ValueError(f"unknown action kind {kind}")


# 'approval' is not here: the engine handles it (pause + resume)
HANDLERS = {
    "trigger": run_trigger,
    "condition": run_condition,
    "agent": run_agent_node,
    "action": run_action,
}
NODE_TYPES = set(HANDLERS) | {"approval"}

# The AI must answer in JSON. We check the JSON here instead of searching free text.
import json
from typing import Literal
from pydantic import BaseModel


class Triage(BaseModel):
    priority: Literal["HIGH", "LOW"]
    reason: str


SCHEMAS = {"triage": Triage}


def parse_answer(schema_name: str, answer: str) -> dict:
    """Turn the AI's answer text into a checked dict. Raises ValueError if it is not valid."""
    text = answer.strip()
    start, end = text.find("{"), text.rfind("}")  # skip ```json fences and extra words
    if start == -1 or end == -1:
        raise ValueError(f"answer is not JSON: {text[:100]}")
    try:
        data = json.loads(text[start:end + 1])
        return SCHEMAS[schema_name](**data).model_dump()
    except Exception as e:
        raise ValueError(f"answer does not match schema '{schema_name}': {e}")

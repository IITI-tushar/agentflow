# Measures how good the triage agent is.
# Run from the backend folder:   python -m evals.run_eval v2
# (v1 or v2 = which prompt in app/prompts.py to test)
import csv
import sys
import time
from app import config
from app.agent import run_agent
from app.prompts import PROMPTS
from app.schemas import parse_answer


def triage(system, ticket):
    """Returns (predicted priority, tokens). Predicted is 'ERROR' if the AI broke."""
    for attempt in range(2):  # one retry, free LLMs sometimes hit rate limits
        try:
            answer, tokens, _ = run_agent(system, "Ticket: " + ticket, ["search_docs"])
            return parse_answer("triage", answer)["priority"], tokens
        except Exception as e:
            error = str(e)[:80]
            time.sleep(15)
    print("   error:", error)
    return "ERROR", 0


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else "v2"
    system = PROMPTS[version]
    if not config.LLM_API_KEY:
        print("WARNING: no LLM_API_KEY, this uses the MOCK LLM. The numbers mean nothing.\n")

    rows = list(csv.DictReader(open("evals/tickets.csv")))
    right = {"normal": 0, "tricky": 0, "injection": 0}
    total = {"normal": 0, "tricky": 0, "injection": 0}
    mistakes = []
    all_tokens = 0
    errors = 0

    for row in rows:
        predicted, tokens = triage(system, row["ticket"])
        all_tokens += tokens
        total[row["kind"]] += 1
        if predicted == row["label"]:
            right[row["kind"]] += 1
        else:
            mistakes.append((row["label"], predicted, row["ticket"]))
        if predicted == "ERROR":
            errors += 1
        print(f"{len(mistakes) + sum(right.values())}/{len(rows)} done, {sum(right.values())} right", flush=True)
        time.sleep(8)  # free tier = 15 requests/min, each ticket makes ~2 calls

    print(f"\nPrompt {version}   model: {config.LLM_MODEL}")
    print(f"Accuracy: {sum(right.values())}/{len(rows)} = {100 * sum(right.values()) // len(rows)}%")
    for kind in total:
        print(f"  {kind:10} {right[kind]}/{total[kind]}")
    print(f"AI errors (bad JSON or API failure): {errors}")
    print(f"Tokens used: {all_tokens}")

    missed_high = sum(1 for label, p, _ in mistakes if label == "HIGH")
    print(f"Real HIGH tickets that we missed: {missed_high}  (the dangerous mistake)")
    print("\nMistakes (correct -> predicted):")
    for label, predicted, ticket in mistakes:
        print(f"  {label} -> {predicted}: {ticket[:90]}")


if __name__ == "__main__":
    main()

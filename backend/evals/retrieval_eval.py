# Measures search: does the right document show up in the top results?
# Run from the backend folder:   python -m evals.retrieval_eval
import csv
from app.retrieval import search_embeddings, search_keywords


def score(search_function, rows):
    top1 = 0
    top3 = 0
    for row in rows:
        files = [filename for _, filename, _ in search_function(row["question"], k=3)]
        if files[:1] == [row["expected_file"]]:
            top1 += 1
        if row["expected_file"] in files:
            top3 += 1
    return top1, top3


def main():
    rows = list(csv.DictReader(open("evals/questions.csv")))
    n = len(rows)
    for name, function in [("keywords", search_keywords), ("embeddings", search_embeddings)]:
        top1, top3 = score(function, rows)
        print(f"{name:11} right file first: {top1}/{n}   right file in top 3: {top3}/{n}")


if __name__ == "__main__":
    main()

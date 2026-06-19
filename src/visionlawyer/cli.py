"""Інтерактивний чат у терміналі для відлагодження якості RAG.

Запуск:  python -m visionlawyer.cli
"""
from __future__ import annotations

from . import config
from .rag import answer
from .store import get_collection


def main() -> None:
    print("VisionLawyer — юридичний асистент за кодексами України.")
    print("Введіть питання (порожній рядок або 'exit' — вихід).\n")
    client = config.get_client()
    collection = get_collection()
    if collection.count() == 0:
        print("Індекс порожній. Спочатку виконайте: python -m visionlawyer.ingest")
        return
    while True:
        try:
            q = input("Питання> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q or q.lower() in ("exit", "quit", "вихід"):
            break
        res = answer(q, client=client, collection=collection)
        print("\n" + res["answer"])
        if res["sources"]:
            print("\nДжерела: " + "; ".join(res["sources"]))
        print("\n" + "-" * 70 + "\n")


if __name__ == "__main__":
    main()

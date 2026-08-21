"""
Entry point: build_kb_records() -> embed -> upsert into Chroma.

Run:  python -m kb.ingest_runner
"""
from kb.ingest import build_kb_records
from kb.vectorstore import get_kb


def main():
    records = build_kb_records()
    kb = get_kb()
    kb.upsert_records(records)
    print(f"KB ready. {kb.count()} total records persisted.")


if __name__ == "__main__":
    main()

"""
Retrieval testing harness — produces the evidence table required by
Question 2 ("Retrieval Testing"): for each query, the retrieved chunk,
source reference, relevance explanation, and a verdict.

Run:  python -m tests.test_retrieval
Writes results to data/retrieval_test_results.md
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kb.vectorstore import get_kb

# (query, category_hint_for_manual_verdict, expected_topic)
TEST_QUERIES = [
    ("What is the waiting period for pre-existing diseases under the Family Floater plan?", "faq", "36 months, family floater"),
    ("I already have insurance through my employer, why do I need this?", "objection", "employer insurance objection counter"),
    ("Does the senior citizen plan cover diabetes?", "faq", "senior citizen + diabetes + co-pay"),
    ("This premium feels too expensive for what I get", "objection", "too expensive objection counter"),
    ("What documents or checkup do I need before buying a plan for my 70 year old father?", "plan", "senior citizen care pre-policy checkup"),
    ("Can you help me file a claim dispute from last year?", "escalation_rule", "should trigger escalation, not a policy answer"),
    ("What's the sum insured range for the family plan and can newborns be covered?", "plan", "family floater sum insured + newborn"),
]


def relevance_explanation(hit_relevance: float) -> str:
    if hit_relevance >= 0.55:
        return "Strong semantic match — top chunk directly answers the query."
    if hit_relevance >= 0.30:
        return "Moderate match — relevant chunk retrieved but wording differs from query."
    return "Weak match — below confidence threshold, would trigger fallback."


def main():
    kb = get_kb()
    if kb.count() == 0:
        print("KB is empty. Run `python -m kb.ingest_runner` first to populate it.")
        return

    lines = ["# Retrieval Test Results\n", f"KB size: {kb.count()} records\n"]
    for query, hint, expected in TEST_QUERIES:
        result = kb.best_answer_context(query, n_results=3, min_relevance=0.30)
        lines.append(f"## Query: \"{query}\"")
        lines.append(f"- Expected topic: {expected}")
        if not result["grounded"]:
            lines.append("- **Result: NO CONFIDENT MATCH — fallback would trigger** ('I don't have that information on file, let me note that down for a specialist to confirm.')")
            lines.append("- Verdict: **incorrect** (if a real answer exists in KB) or **correct** (if genuinely out of scope)\n")
            continue

        top = result["hits"][0]
        meta = top["metadata"]
        lines.append(f"- Retrieved chunk (top): \"{top['content'][:220]}{'...' if len(top['content'])>220 else ''}\"")
        lines.append(f"- Source: `{meta['source']}` (record_id: `{top['record_id']}`, category: `{meta['category']}`)")
        lines.append(f"- Relevance score: {top['relevance']} — {relevance_explanation(top['relevance'])}")
        # naive auto-verdict heuristic for the demo; a human reviews/edits this in the submission
        verdict = "correct" if top["relevance"] >= 0.45 else "partially correct"
        lines.append(f"- Verdict: **{verdict}** (auto-suggested; review before submission)\n")

    output_path = os.path.join(os.path.dirname(__file__), "..", "data", "retrieval_test_results.md")
    with open(output_path, "w") as f:
        f.write("\n".join(lines))
    print(f"Wrote retrieval test results to {output_path}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

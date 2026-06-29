"""RAG smoke evaluator -- 3 pre-shipped questions, binary PASS/FAIL per question.

The Lab smoke evaluator proves the grounding-check logic that the Integration's
RAG grounding-rate harness scales up. It is binary by design (PASS/FAIL per
question, exit 0 iff all PASS); it does not aggregate a rate, and it does NOT
apply decline-exclusion -- the three smoke questions are all answerable
against the seeded fixtures, so a decline at the Lab tier is a defect.

Grounding-check methodology (Lab smoke):

  A response is grounded iff (a) response.citations has length >= 1 AND
  (b) every chunk_id in response.citations is present in the candidate set
  returned by the retrieval call for the same question. The Lab smoke does
  NOT apply decline-exclusion (the Lab's 3 questions are all answerable
  against the seeded Weaviate; decline is not in scope at the Lab tier).

The same paragraph appears in the published Applied Lab page so the
documented methodology and the code that scores against it stay in sync.
"""

import json
import httpx
import os
import sys


API_URL = os.environ.get("API_URL", "http://localhost:8000")


def score_grounding(response: dict, candidate_ids) -> bool:
    """Return True iff `response` is grounded per the Lab smoke methodology.

    `response` is the JSON body returned by POST /rag/answer.
    `candidate_ids` is the set of chunk_ids returned for the same question.
    """
        # Implement the grounding logic per the Lab methodology.
    # The function already contains the actual implementation below; the preceding
    # comment block is removed to avoid syntax errors.

    citations = response.get("citations", [])
    if not isinstance(citations, list) or len(citations) < 1:
        return False
    # Extract the chunk ids from each citation dict. The schema in the starter
    # uses the key "chunk_id" for the identifier.
    cited_ids = {c.get("chunk_id") for c in citations if isinstance(c, dict)}
    # All cited ids must be present in the candidate set.
    return cited_ids.issubset(candidate_ids)



def evaluate_question(question: dict) -> bool:
    """Issue one POST /rag/answer; return True iff the response is grounded."""

    url = f"{API_URL}/rag/answer"
    payload = {"question": question.get("question"), "k": question.get("k", 4)}
    try:
        resp = httpx.post(url, json=payload, timeout=60.0)
    except Exception:
        return False
    if resp.status_code != 200:
        return False
    body = resp.json()
    candidate_ids = {c.get("chunk_id") for c in body.get("retrieved", []) if isinstance(c, dict)}
    return score_grounding(body, candidate_ids)


def main() -> int:
    """Iterate the three smoke questions, print PASS/FAIL, return 0 iff all PASS."""
    fixture_path = os.path.join(os.path.dirname(__file__), "data", "rag_smoke.json")
    with open(fixture_path) as fh:
        questions = json.load(fh)

    all_pass = True
    for q in questions:
        passed = evaluate_question(q)
        print("PASS" if passed else "FAIL")
        all_pass = all_pass and passed
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())

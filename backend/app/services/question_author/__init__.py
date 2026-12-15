"""Question author agent with organizational RAG (Spec 11, extra beyond the MVP behind AI_QUESTION_AGENT_ENABLED).

ingest -> chunk -> BM25 retrieve -> generate -> validate -> critique -> (regenerate once) -> HR approves.
Suggestions never enter the question bank or an exam without HR approval.
"""

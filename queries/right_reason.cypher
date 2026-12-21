// real model-written bugs: how often each reviewer said BUG, and whether it named the actual defect
MATCH (v:Reviewer)-[r:REVIEWED {prompt: 'neutral', verdict: 'BUG'}]->(s:Sample)
WHERE s.adjudication IN ['claude_bug', 'gemini_bug'] AND NOT r.run_id STARTS WITH 'personas'
RETURN v.name AS reviewer, count(*) AS said_bug,
       sum(CASE WHEN r.right_reason = 'right' THEN 1 ELSE 0 END) AS right_reason,
       sum(CASE WHEN r.right_reason = 'partial' THEN 1 ELSE 0 END) AS partial,
       sum(CASE WHEN r.right_reason = 'wrong' THEN 1 ELSE 0 END) AS wrong
ORDER BY right_reason DESC, reviewer

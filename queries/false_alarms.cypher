// False-alarm rate per reviewer on correct samples, neutral prompt (the table in docs/graph.md).
MATCH (v:Reviewer)-[r:REVIEWED {prompt: 'neutral'}]->(s:Sample {is_buggy: false})
RETURN v.name AS reviewer, count(*) AS n,
       round(100.0 * sum(CASE WHEN r.verdict = 'BUG' THEN 1 ELSE 0 END) / count(*), 1) AS false_alarm_pct
ORDER BY false_alarm_pct DESC

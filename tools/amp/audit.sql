-- The audit report, as SQL over the store created by tools/amp/schema.sql.
-- Run: psql "$MEKO_AMP_DSN" -f tools/amp/audit.sql

-- headline_by_condition
SELECT condition,
       COUNT(*) AS decisions,
       SUM(matches_audit) AS right,
       ROUND(100.0 * SUM(matches_audit) / COUNT(*), 1) AS pct_right,
       ROUND(AVG(total_tokens), 0) AS mean_tokens,
       MIN(total_tokens) AS min_tokens,
       MAX(total_tokens) AS max_tokens
FROM decisions
GROUP BY condition
ORDER BY condition;

-- wrong_decisions
SELECT d.run_id, d.case_id, d.condition, d.final, d.audit_says
FROM decisions d
WHERE d.matches_audit = 0
ORDER BY d.condition, d.case_id;

-- rules_that_decide
SELECT r.rule_id, COUNT(*) AS decisions_citing
FROM rules_cited r
GROUP BY r.rule_id
ORDER BY decisions_citing DESC, r.rule_id;

-- cost_by_agent
SELECT s.agent, COUNT(*) AS steps, ROUND(AVG(s.tokens_in + s.tokens_out), 0) AS mean_tokens
FROM steps s
GROUP BY s.agent
ORDER BY mean_tokens DESC;

-- retrieval_mix
SELECT r.source, COUNT(*) AS items, COUNT(DISTINCT r.run_id) AS runs
FROM retrievals r
GROUP BY r.source
ORDER BY items DESC;

-- one_decision
SELECT d.run_id, d.request, d.final, d.audit_says, d.matches_audit, d.total_tokens,
       d.receipt_hash, s.step_no, s.agent, s.query, s.tokens_in, s.tokens_out
FROM decisions d
JOIN steps s ON s.run_id = d.run_id
WHERE d.run_id = :run_id
ORDER BY s.step_no;


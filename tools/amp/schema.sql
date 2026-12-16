-- Structured audit store for Hindsight Agents, in the datapack's Postgres (Meko AMP).
--
-- Portable on purpose: every column is TEXT, INTEGER or NUMERIC, so the same file creates the
-- schema on Postgres (YugabyteDB YSQL in Meko AMP) and on SQLite, which is how the queries are
-- tested without a server. No sequences, no timestamps with time zones, no extensions.
--
-- The trace file stays the record of record. This database is the queryable projection of it:
-- the audit report is a SQL query over these tables, not a Python walk over JSON.

CREATE TABLE IF NOT EXISTS decisions (
    run_id        TEXT PRIMARY KEY,
    case_id       TEXT,
    condition     TEXT NOT NULL,
    request       TEXT NOT NULL,
    final         TEXT,
    audit_says    TEXT,
    matches_audit INTEGER NOT NULL,
    total_tokens  INTEGER,
    llm_calls     INTEGER,
    receipt_hash  TEXT NOT NULL,
    recorded_at   TEXT
);

CREATE TABLE IF NOT EXISTS steps (
    run_id     TEXT NOT NULL,
    step_no    INTEGER NOT NULL,
    agent      TEXT NOT NULL,
    query      TEXT,
    tokens_in  INTEGER,
    tokens_out INTEGER,
    model      TEXT,
    PRIMARY KEY (run_id, step_no)
);

CREATE TABLE IF NOT EXISTS retrievals (
    run_id  TEXT NOT NULL,
    step_no INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    source  TEXT,
    item_id TEXT,
    score   NUMERIC,
    excerpt TEXT,
    PRIMARY KEY (run_id, step_no, ordinal)
);

CREATE TABLE IF NOT EXISTS rules_cited (
    run_id  TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    PRIMARY KEY (run_id, rule_id)
);

CREATE INDEX IF NOT EXISTS decisions_condition ON decisions (condition);
CREATE INDEX IF NOT EXISTS decisions_verdict ON decisions (matches_audit);
CREATE INDEX IF NOT EXISTS steps_agent ON steps (agent);
CREATE INDEX IF NOT EXISTS rules_cited_rule ON rules_cited (rule_id);

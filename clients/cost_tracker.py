"""
CostTracker — rastreamento local de execuções e custos por post (Marcato).

SQLite em data/executions.db.
"""
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

PRICING_USD_PER_MTOK = {
    "anthropic/claude-sonnet-4-5":    {"prompt": 3.00,  "completion": 15.00},
    "anthropic/claude-opus-4":        {"prompt": 15.00, "completion": 75.00},
    "anthropic/claude-haiku-4-5":     {"prompt": 1.00,  "completion": 5.00},
    "openai/gpt-4o":                  {"prompt": 2.50,  "completion": 10.00},
    "openai/gpt-4o-mini":             {"prompt": 0.15,  "completion": 0.60},
    "google/gemini-2.0-flash-001":    {"prompt": 0.10,  "completion": 0.40},
    "default":                        {"prompt": 3.00,  "completion": 15.00},
}


def _price(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    p = PRICING_USD_PER_MTOK.get(model) or PRICING_USD_PER_MTOK["default"]
    return (prompt_tokens * p["prompt"] + completion_tokens * p["completion"]) / 1_000_000


class CostTracker:
    def __init__(self, db_path: str = "data/executions.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _conn(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self):
        with self._conn() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS executions (
                    id              TEXT PRIMARY KEY,
                    tema            TEXT NOT NULL,
                    contexto        TEXT,
                    inicio          TEXT NOT NULL,
                    fim             TEXT,
                    status          TEXT DEFAULT 'running',
                    tokens_prompt   INTEGER DEFAULT 0,
                    tokens_completion INTEGER DEFAULT 0,
                    custo_usd       REAL DEFAULT 0,
                    url_saida       TEXT,
                    erro            TEXT
                );
                CREATE TABLE IF NOT EXISTS llm_calls (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id          TEXT NOT NULL,
                    agent           TEXT NOT NULL,
                    model           TEXT,
                    ts              TEXT NOT NULL,
                    prompt_tokens   INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    custo_usd       REAL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_llm_calls_run ON llm_calls(run_id);
                CREATE INDEX IF NOT EXISTS idx_execs_inicio ON executions(inicio);
            """)

    def start_run(self, tema: str, contexto: str = "", run_id: Optional[str] = None) -> str:
        run_id = run_id or uuid.uuid4().hex[:16]
        with self._conn() as c:
            c.execute(
                "INSERT INTO executions (id, tema, contexto, inicio) VALUES (?,?,?,?)",
                (run_id, tema, contexto, datetime.utcnow().isoformat()),
            )
        return run_id

    def log_llm_call(self, run_id, agent, prompt_tokens, completion_tokens, model="default"):
        custo = _price(model, prompt_tokens, completion_tokens)
        with self._conn() as c:
            c.execute(
                """INSERT INTO llm_calls
                   (run_id, agent, model, ts, prompt_tokens, completion_tokens, custo_usd)
                   VALUES (?,?,?,?,?,?,?)""",
                (run_id, agent, model, datetime.utcnow().isoformat(),
                 prompt_tokens, completion_tokens, custo),
            )
            c.execute(
                """UPDATE executions SET
                        tokens_prompt    = tokens_prompt + ?,
                        tokens_completion = tokens_completion + ?,
                        custo_usd        = custo_usd + ?
                   WHERE id = ?""",
                (prompt_tokens, completion_tokens, custo, run_id),
            )

    def finish_run(self, run_id, status="ok", url_saida="", erro=""):
        with self._conn() as c:
            c.execute(
                "UPDATE executions SET fim=?, status=?, url_saida=?, erro=? WHERE id=?",
                (datetime.utcnow().isoformat(), status, url_saida, erro, run_id),
            )

    def get_run(self, run_id):
        with self._conn() as c:
            row = c.execute("SELECT * FROM executions WHERE id=?", (run_id,)).fetchone()
            return dict(row) if row else None

    def stats(self, days: int = 30) -> dict:
        with self._conn() as c:
            totals = c.execute(f"""
                SELECT COUNT(*) AS total_runs,
                       SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) AS ok_runs,
                       SUM(CASE WHEN status='error' THEN 1 ELSE 0 END) AS error_runs,
                       SUM(CASE WHEN status='running' THEN 1 ELSE 0 END) AS running_runs,
                       COALESCE(SUM(tokens_prompt), 0) AS total_prompt_tokens,
                       COALESCE(SUM(tokens_completion), 0) AS total_completion_tokens,
                       COALESCE(SUM(custo_usd), 0) AS total_custo_usd
                FROM executions WHERE inicio >= datetime('now', '-{int(days)} days')
            """).fetchone()
            by_agent = c.execute(f"""
                SELECT agent, COUNT(*) AS chamadas,
                       SUM(prompt_tokens) AS prompt, SUM(completion_tokens) AS completion,
                       SUM(custo_usd) AS custo_usd
                FROM llm_calls WHERE ts >= datetime('now', '-{int(days)} days')
                GROUP BY agent ORDER BY custo_usd DESC
            """).fetchall()
            recent = c.execute("""
                SELECT id, tema, status, inicio, fim, custo_usd, url_saida
                FROM executions ORDER BY inicio DESC LIMIT 10
            """).fetchall()
        return {
            "periodo_dias": days,
            "total_runs": totals["total_runs"] or 0,
            "ok_runs": totals["ok_runs"] or 0,
            "error_runs": totals["error_runs"] or 0,
            "running_runs": totals["running_runs"] or 0,
            "total_prompt_tokens": totals["total_prompt_tokens"] or 0,
            "total_completion_tokens": totals["total_completion_tokens"] or 0,
            "total_custo_usd": round(totals["total_custo_usd"] or 0.0, 4),
            "por_agente": [dict(r) for r in by_agent],
            "runs_recentes": [dict(r) for r in recent],
        }

    def list_runs(self, limit: int = 50, status=None) -> list[dict]:
        sql = "SELECT * FROM executions"
        args: tuple = ()
        if status:
            sql += " WHERE status=?"
            args = (status,)
        sql += " ORDER BY inicio DESC LIMIT ?"
        args = args + (limit,)
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

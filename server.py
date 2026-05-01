"""
Gaggia Blog Swarm — HTTP API (FastAPI).

Gera posts em Markdown (sem publicação automática). Drafts ficam em output/.
"""
import os
import threading
import uuid
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from config import Config
from agents.base import BaseAgent
from agents.calendar_planner import CalendarPlannerAgent
from agents.orchestrator import OrchestratorAgent
from agents.topic_planner import TopicPlannerAgent
from clients.cost_tracker import CostTracker

CLIENT_NAME = "Gaggia"
API_KEY     = os.getenv("BLOG_AGENT_API_KEY", "")
SHEETS_TAB  = os.getenv("GOOGLE_SHEETS_TAB", CLIENT_NAME)

app = FastAPI(title=f"{CLIENT_NAME} Blog Swarm API", version="1.0.0")
tracker = CostTracker()

_TASKS: dict[str, dict] = {}
_TASKS_LOCK = threading.Lock()


def require_api_key(x_api_key: Optional[str] = Header(None, alias="X-API-Key")):
    if not API_KEY:
        return
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


class RunRequest(BaseModel):
    tema: str = Field(..., description="Tema do artigo")
    contexto: str = ""


class CalendarRequest(BaseModel):
    n_posts: int = 8
    mes: Optional[str] = None
    exportar_sheets: bool = True


def _parse_mes(s):
    if not s:
        return None, None
    try:
        ano, mes = s.split("-")
        return int(ano), int(mes)
    except Exception:
        raise HTTPException(status_code=400, detail="mes deve ser YYYY-MM")


def _set_task(task_id, **patch):
    with _TASKS_LOCK:
        _TASKS.setdefault(task_id, {}).update(patch)


def _execute_run(task_id: str, req: RunRequest):
    run_id = tracker.start_run(tema=req.tema, contexto=req.contexto, run_id=task_id)
    BaseAgent.set_run_id(run_id)
    _set_task(task_id, status="running", started_at=datetime.utcnow().isoformat())

    try:
        result = OrchestratorAgent().run(tema=req.tema, contexto_extra=req.contexto)
        url_saida = str(result) if result else ""
        tracker.finish_run(task_id, status="ok", url_saida=url_saida)
        _set_task(task_id, status="done",
                  finished_at=datetime.utcnow().isoformat(),
                  result={"output_file": url_saida}, url=url_saida)
    except Exception as exc:
        tracker.finish_run(task_id, status="error", erro=str(exc)[:500])
        _set_task(task_id, status="error",
                  finished_at=datetime.utcnow().isoformat(), error=str(exc))
    finally:
        BaseAgent.set_run_id(None)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "client": CLIENT_NAME,
        "time":   datetime.utcnow().isoformat(),
        "model":  Config.OPENROUTER_MODEL,
        "llm_configured":    bool(Config.OPENROUTER_API_KEY),
        "tavily_configured": bool(Config.TAVILY_API_KEY),
        "sheets_configured": bool(os.getenv("GOOGLE_SHEETS_ID")),
    }


@app.post("/run", dependencies=[Depends(require_api_key)])
def run_pipeline(req: RunRequest):
    if not req.tema.strip():
        raise HTTPException(status_code=400, detail="tema obrigatório")
    task_id = uuid.uuid4().hex[:16]
    _set_task(task_id, status="queued", tema=req.tema,
              created_at=datetime.utcnow().isoformat())
    threading.Thread(target=_execute_run, args=(task_id, req), daemon=True).start()
    return {"task_id": task_id, "status": "queued"}


@app.get("/run/{task_id}", dependencies=[Depends(require_api_key)])
def run_status(task_id: str):
    with _TASKS_LOCK:
        mem = dict(_TASKS.get(task_id, {}))
    persisted = tracker.get_run(task_id) or {}
    if not mem and not persisted:
        raise HTTPException(status_code=404, detail="task_id não encontrado")
    return {"task_id": task_id, "memory": mem, "persisted": persisted}


@app.post("/calendar/generate", dependencies=[Depends(require_api_key)])
def generate_calendar(req: CalendarRequest):
    ano, mes = _parse_mes(req.mes)
    result = CalendarPlannerAgent().gerar(n_posts=req.n_posts, ano=ano, mes=mes)
    exportados = 0
    if req.exportar_sheets:
        try:
            from clients.sheets_client import SheetsClient
            client = SheetsClient()
            if client.enabled:
                exportados = client.exportar_calendario(result.get("posts", []), aba=SHEETS_TAB)
        except Exception as exc:
            result["sheets_error"] = str(exc)
    result["exportados_para_sheets"] = exportados
    return result


@app.get("/calendar/pending", dependencies=[Depends(require_api_key)])
def calendar_pending():
    return {"pending": TopicPlannerAgent().pendentes()}


@app.get("/queue", dependencies=[Depends(require_api_key)])
def queue_state():
    p = TopicPlannerAgent()
    return {"summary": p.status(), "pending": p.pendentes()}


@app.get("/stats", dependencies=[Depends(require_api_key)])
def stats(days: int = 30):
    return {"client": CLIENT_NAME, "window": f"{days}d", **tracker.stats(days=days)}


@app.get("/")
def root():
    return {"service": f"{CLIENT_NAME} Blog Swarm API", "docs": "/docs", "health": "/health"}

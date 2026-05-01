import json
from openai import OpenAI
from config import Config


class BaseAgent:
    """Agente base que conecta ao OpenRouter."""

    role: str = "assistant"
    system_prompt: str = ""

    _current_run_id: str | None = None
    _tracker = None

    def __init__(self):
        self.client = OpenAI(
            api_key=Config.OPENROUTER_API_KEY,
            base_url=Config.OPENROUTER_BASE_URL,
            default_headers={
                "HTTP-Referer": Config.COMPANY_SITE_URL,
                "X-Title": Config.SWARM_NAME,
            }
        )
        self.model = Config.OPENROUTER_MODEL

    # ── Tracking (opt-in) ─────────────────────────────────────

    @classmethod
    def set_run_id(cls, run_id: str | None):
        cls._current_run_id = run_id

    @classmethod
    def _get_tracker(cls):
        if cls._tracker is None:
            try:
                from clients.cost_tracker import CostTracker
                cls._tracker = CostTracker()
            except Exception:
                cls._tracker = False
        return cls._tracker or None

    def _track_usage(self, response):
        run_id = type(self)._current_run_id
        if not run_id:
            return
        tracker = self._get_tracker()
        if not tracker:
            return
        usage = getattr(response, "usage", None)
        if not usage:
            return
        try:
            tracker.log_llm_call(
                run_id=run_id,
                agent=self.__class__.__name__,
                model=self.model,
                prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
                completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            )
        except Exception:
            pass

    def log(self, msg: str):
        print(f"  [{self.__class__.__name__}] {msg}")

    def call(self, user_prompt: str, temperature: float = 0.7) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        self._track_usage(response)
        
        if not response or not getattr(response, "choices", None) or len(response.choices) == 0:
            self.log("Erro: resposta da API nao contem 'choices'.")
            return ""
            
        return response.choices[0].message.content or ""

    def call_json(self, system: str, user_prompt: str, temperature: float = 0.7) -> dict:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_prompt},
            ],
        )
        self._track_usage(response)
        
        if not response or not getattr(response, "choices", None) or len(response.choices) == 0:
            self.log("Erro: resposta da API nao contem 'choices'.")
            return {"raw_response": str(response), "error": "Resposta vazia ou invalida da API"}
            
        raw = (response.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"raw_response": raw, "error": "Falha ao parsear JSON"}

    def call_with_context(self, messages: list[dict], temperature: float = 0.7) -> str:
        full_messages = [{"role": "system", "content": self.system_prompt}] + messages
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            messages=full_messages,
        )
        self._track_usage(response)
        
        if not response or not getattr(response, "choices", None) or len(response.choices) == 0:
            self.log("Erro: resposta da API nao contem 'choices'.")
            return ""
            
        return response.choices[0].message.content or ""

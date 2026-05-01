"""
TopicPlannerAgent — Gerencia a fila de temas do blog Gaggia Shop Brasil.

Lê/escreve data/topics_queue.csv e pode gerar novos temas via LLM.
"""
import csv
from datetime import datetime
from pathlib import Path

from .base import BaseAgent
from config import Config

QUEUE_FILE = Path(__file__).parent.parent / "data" / "topics_queue.csv"
QUEUE_COLS = ["tema", "contexto", "status", "data_prevista", "criado_em", "processado_em", "url_saida"]

_GENERATOR_SYSTEM = """
Você é um estrategista de conteúdo especializado no blog da Gaggia Shop Brasil
(gaggiashop.com.br), loja especializada em máquinas de espresso de alto padrão da marca italiana Gaggia.

Público: baristas profissionais, proprietários de cafeterias, entusiastas de alto nível.
Não é um público iniciante. Sem conteúdo DIY ou "faça em casa".

O blog publica artigos sobre:
- Técnicas avançadas de extração de espresso
- Comparativos e guias de compra de equipamentos premium
- Manutenção profissional de máquinas de espresso
- Cultura do café specialty e tradição italiana
- Performance e precisão técnica

Gere ideias de artigos que:
- Falem com baristas que já dominam o básico
- Tenham intenção de busca clara (técnico, comparativo ou guia de compra premium)
- Variem entre técnica, cultura e equipamento
- Posicionem a Gaggia como referência em espresso profissional no Brasil

REGRAS CRÍTICAS DE TÍTULO:
- NUNCA use o padrão "[frase]: [frase]" — dois-pontos separando duas ideias é um vício de linguagem fraco e artificial
- Títulos devem ser frases corridas, completas e naturais — como alguém realmente digitaria no Google
- PROIBIDO: "Gaggia Classic GT: vale a pena para baristas?"
- PROIBIDO: "Pressão de extração: o que você precisa saber"
- CORRETO: "Por que a Gaggia Classic GT virou referência entre baristas profissionais"
- CORRETO: "Como a pressão de extração afeta o sabor do espresso e o que ajustar"

RETORNE JSON:
{
  "temas": [
    {"tema": "Título — frase corrida, sem dois-pontos separando ideias", "contexto": "Angulo, publico e ponto diferencial"},
    ...
  ]
}
"""

_GENERATOR_USER = """
Temas já existentes na fila (não repita):
{existentes}

Gere exatamente {n} novos temas variados para o blog Gaggia Shop Brasil.
Distribua entre: técnicas de preparo, manutenção, guias de compra, cultura do café e acessórios.
"""


class TopicPlannerAgent(BaseAgent):
    """
    Gerencia a fila de temas (CSV) e pode gerar novos temas via LLM.

    Workflow típico:
        planner = TopicPlannerAgent()
        item = planner.proximo()
        if item:
            orchestrator.run(item["tema"], item.get("contexto",""))
            planner.marcar_feito(item["tema"], output_path)
        else:
            planner.gerar_temas(10)
    """

    system_prompt = _GENERATOR_SYSTEM

    def __init__(self):
        super().__init__()
        QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
        self._garantir_arquivo()

    # ── I/O do CSV ────────────────────────────────────────────

    def _garantir_arquivo(self):
        if not QUEUE_FILE.exists():
            with open(QUEUE_FILE, "w", encoding="utf-8", newline="") as f:
                csv.DictWriter(f, fieldnames=QUEUE_COLS).writeheader()
            self.log(f"Fila criada: {QUEUE_FILE}")

    def _ler(self) -> list[dict]:
        with open(QUEUE_FILE, "r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            for col in QUEUE_COLS:
                if col not in row:
                    row[col] = ""
        return rows

    def _salvar(self, rows: list[dict]):
        with open(QUEUE_FILE, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=QUEUE_COLS)
            w.writeheader()
            w.writerows(rows)

    # ── Consultas ────────────────────────────────────────────

    def proximo(self) -> dict | None:
        for row in self._ler():
            if row.get("status", "pending") == "pending":
                return row
        return None

    def pendentes(self) -> list[dict]:
        return [r for r in self._ler() if r.get("status", "pending") == "pending"]

    def listar(self) -> list[dict]:
        """Retorna todas as linhas com índice 1-based para exibição."""
        return [{"idx": i + 1, **row} for i, row in enumerate(self._ler())]

    def remover(self, idx: int) -> dict | None:
        """Remove uma linha pelo índice 1-based. Retorna a linha removida ou None."""
        rows = self._ler()
        if 1 <= idx <= len(rows):
            removed = rows.pop(idx - 1)
            self._salvar(rows)
            self.log(f"Removido [{idx}]: '{removed['tema']}'")
            return removed
        return None

    def status(self) -> dict:
        rows = self._ler()
        counts: dict[str, int] = {}
        for row in rows:
            s = row.get("status", "pending")
            counts[s] = counts.get(s, 0) + 1
        return {
            "total":   len(rows),
            "pending": counts.get("pending", 0),
            "done":    counts.get("done",    0),
            "error":   counts.get("error",   0),
            "arquivo": str(QUEUE_FILE),
        }

    # ── Mutações ─────────────────────────────────────────────

    def adicionar(self, tema: str, contexto: str = ""):
        self.adicionar_com_data(tema=tema, contexto=contexto)

    def adicionar_com_data(self, tema: str, contexto: str = "", data_prevista: str = ""):
        rows = self._ler()
        rows.append({
            "tema":          tema,
            "contexto":      contexto,
            "status":        "pending",
            "data_prevista": data_prevista,
            "criado_em":     datetime.now().strftime("%Y-%m-%d"),
            "processado_em": "",
            "url_saida":     "",
        })
        self._salvar(rows)
        data_str = f" [{data_prevista}]" if data_prevista else ""
        self.log(f"Adicionado{data_str}: '{tema}'")

    def marcar_feito(self, tema: str, url_saida: str = ""):
        self._atualizar_status(tema, "done", url_saida)

    def marcar_erro(self, tema: str, mensagem: str = ""):
        self._atualizar_status(tema, "error", mensagem[:120])

    def _atualizar_status(self, tema: str, status: str, extra: str = ""):
        rows = self._ler()
        for row in rows:
            if row["tema"] == tema and row.get("status", "pending") == "pending":
                row["status"]        = status
                row["processado_em"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                row["url_saida"]     = extra
                break
        self._salvar(rows)

    # ── Geração automática de temas ──────────────────────────

    def gerar_temas(self, n: int = 10) -> list[dict]:
        self.log(f"Gerando {n} novos temas com LLM...")
        existentes = self._ler()
        existentes_str = "\n".join(f"- {r['tema']}" for r in existentes) or "Nenhum ainda."
        user_msg = _GENERATOR_USER.format(existentes=existentes_str, n=n)
        resultado = self.call_json(_GENERATOR_SYSTEM, user_msg, temperature=0.9)
        temas = resultado.get("temas", [])
        for item in temas:
            self.adicionar(item.get("tema", "").strip(), item.get("contexto", "").strip())
        self.log(f"{len(temas)} temas gerados e adicionados a fila.")
        return temas

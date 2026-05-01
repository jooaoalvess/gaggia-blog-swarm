"""
CalendarPlannerAgent — Gera o calendário editorial mensal para o blog Gaggia Shop Brasil.

Fluxo:
  1. pytrends  → tendências de busca reais (Brasil) para o nicho — opcional
  2. Tavily    → contexto sazonal, datas comemorativas, novidades do setor
  3. LLM       → gera N artigos distribuídos em dias úteis do mês
  4. Fila      → adiciona cada artigo ao topics_queue.csv com data_prevista
  5. Markdown  → salva output/calendario_YYYY-MM.md como referência
"""
import datetime as dt
from calendar import monthrange
from pathlib import Path

from .base import BaseAgent
from .topic_planner import TopicPlannerAgent
from clients.sheets_client import SheetsClient
from config import Config

# ── pytrends (opcional) ───────────────────────────────────────
try:
    from pytrends.request import TrendReq as _TrendReq
    _PYTRENDS_OK = True
except ImportError:
    _PYTRENDS_OK = False

# ── Tavily (opcional) ─────────────────────────────────────────
try:
    from tavily import TavilyClient as _TavilyClient
    _TAVILY_OK = bool(Config.TAVILY_API_KEY)
except ImportError:
    _TAVILY_OK = False

MESES_PT = {
    1: "janeiro", 2: "fevereiro", 3: "março",    4: "abril",
    5: "maio",    6: "junho",     7: "julho",     8: "agosto",
    9: "setembro",10: "outubro",  11: "novembro", 12: "dezembro",
}

TREND_KEYWORDS = [
    "maquina de espresso",
    "gaggia classic",
    "cafe espresso em casa",
    "maquina de cafe italiana",
]

_SYSTEM = """
Você é um estrategista de conteúdo especializado no blog da Gaggia Shop Brasil
(gaggiashop.com.br), loja de máquinas de espresso italiana Gaggia.

Público: baristas profissionais, proprietários de cafeterias, entusiastas de alto nível
e compradores de equipamentos premium. Não é um público iniciante.

Crie um calendário editorial para o mês indicado. Cada artigo deve:
- Ter intenção de busca clara (técnico, comparativo, guia de compra ou cultura do café)
- Ser relevante para o momento (sazonalidade, datas comemorativas, tendências)
- Cobrir diferentes categorias: extração, manutenção, equipamentos, cultura do espresso
- Evitar artigos já existentes na fila
- Evitar conteúdo DIY, tutoriais para iniciantes ou abordagem "faça em casa"

REGRAS CRÍTICAS DE TÍTULO:
- NUNCA use o padrão "[frase]: [frase]" — dois-pontos separando duas ideias é um vício de linguagem fraco e artificial
- Títulos devem ser frases corridas, completas e naturais — como alguém realmente digitaria no Google
- PROIBIDO: "Gaggia no primeiro apartamento: como montar um canto de café do zero"
- PROIBIDO: "Como calibrar a moagem para espresso: o que muda e como acertar"
- CORRETO: "Como montar um canto de café profissional sem errar na escolha do equipamento"
- CORRETO: "O que realmente muda na extração quando você calibra a moagem corretamente"

RETORNE JSON:
{
  "mes": "mes e ano por extenso",
  "resumo_oportunidades": "2-3 frases sobre o cenario editorial do mes",
  "posts": [
    {
      "data_prevista": "YYYY-MM-DD",
      "tema": "Título do artigo — frase corrida, sem dois-pontos separando ideias",
      "contexto": "Angulo, publico-alvo e intencao de busca",
      "justificativa": "Por que este tema neste momento"
    }
  ]
}
"""

_USER = """
MES ALVO: {mes_nome} de {ano}
ARTIGOS A GERAR: {n_posts}
PRIMEIRO DIA UTIL DISPONIVEL: {primeiro_dia}

## Tendencias de busca — Google Trends (Brasil, ultimos 90 dias)
{trends}

## Contexto sazonal (Tavily)
{tavily}

## Temas ja existentes na fila (nao repita):
{existentes}

Gere exatamente {n_posts} artigos distribuidos em dias uteis (segunda a sexta) do mes.
Comece a partir do dia {primeiro_dia}. Varie entre tecnicas, manutencao, cultura e compras.
"""


class CalendarPlannerAgent(BaseAgent):
    """Gera calendário editorial mensal para o blog Gaggia Shop Brasil."""

    system_prompt = _SYSTEM

    def __init__(self):
        super().__init__()
        self.planner = TopicPlannerAgent()
        if _TAVILY_OK:
            self._tavily = _TavilyClient(api_key=Config.TAVILY_API_KEY)

    def _trends(self) -> str:
        if not _PYTRENDS_OK:
            return "pytrends nao instalado — execute: pip install pytrends"
        try:
            self.log("Google Trends: coletando dados...")
            pt = _TrendReq(hl="pt-BR", tz=180)
            pt.build_payload(TREND_KEYWORDS, timeframe="today 3-m", geo="BR")
            interesse = pt.interest_over_time()
            linhas = []
            if not interesse.empty:
                for kw in TREND_KEYWORDS:
                    if kw in interesse.columns:
                        media = int(interesse[kw].mean())
                        pico  = int(interesse[kw].max())
                        linhas.append(f"- '{kw}': media {media}/100, pico {pico}/100")
            related = pt.related_queries()
            em_alta = []
            for kw in TREND_KEYWORDS[:2]:
                df = (related.get(kw) or {}).get("rising")
                if df is not None and not df.empty:
                    em_alta += df.head(4)["query"].tolist()
            resultado = "\n".join(linhas) if linhas else "Sem dados disponíveis."
            if em_alta:
                resultado += "\n\nBuscas em alta:\n" + "\n".join(f"- {q}" for q in em_alta[:6])
            self.log(f"Trends coletados.")
            return resultado
        except Exception as e:
            self.log(f"pytrends falhou ({type(e).__name__}) — continuando sem trends.")
            return f"Google Trends indisponivel: {e}"

    def _tavily_contexto(self, mes_nome: str, ano: int) -> str:
        if not _TAVILY_OK:
            return "Tavily nao configurado."
        self.log("Tavily: pesquisando contexto sazonal...")
        queries = [
            f"tendencias cafe espresso {mes_nome} {ano} brasil",
            f"datas comemorativas {mes_nome} {ano} brasil presente cafe",
            f"novidades maquinas cafe espresso {mes_nome} {ano}",
        ]
        partes = []
        for q in queries:
            try:
                resp = self._tavily.search(query=q, search_depth="basic", max_results=3, include_answer=True)
                if resp.get("answer"):
                    partes.append(f"Pergunta: {q}\nResposta: {resp['answer']}")
                for r in (resp.get("results") or [])[:2]:
                    snippet = (r.get("content") or "")[:300]
                    if snippet:
                        partes.append(f"Fonte: {r.get('url','')}\n{snippet}")
            except Exception as e:
                self.log(f"Tavily query falhou: {e}")
        return "\n\n---\n\n".join(partes) or "Sem contexto sazonal disponivel."

    def _dias_uteis(self, ano: int, mes: int, n: int, a_partir_dia: int = 1) -> list[str]:
        datas, dia = [], a_partir_dia
        total = monthrange(ano, mes)[1]
        while len(datas) < n and dia <= total:
            d = dt.date(ano, mes, dia)
            if d.weekday() < 5:
                datas.append(d.strftime("%Y-%m-%d"))
            dia += 1
        return datas

    def _proximo_mes(self) -> tuple[int, int]:
        hoje = dt.date.today()
        return (hoje.year + 1, 1) if hoje.month == 12 else (hoje.year, hoje.month + 1)

    def gerar(self, n_posts: int = 8, ano: int | None = None, mes: int | None = None) -> dict:
        if ano is None or mes is None:
            ano, mes = self._proximo_mes()

        mes_nome = MESES_PT[mes]
        self.log(f"Calendário: {mes_nome}/{ano} — {n_posts} artigos")

        trends_txt = self._trends()
        tavily_txt = self._tavily_contexto(mes_nome, ano)

        existentes = self.planner._ler()
        existentes_str = "\n".join(f"- {r['tema']}" for r in existentes) or "Nenhum ainda."

        primeiro = self._dias_uteis(ano, mes, 1, a_partir_dia=1)
        primeiro_dia = int(primeiro[0].split("-")[2]) if primeiro else 1

        user_msg = _USER.format(
            mes_nome=mes_nome, ano=ano, n_posts=n_posts, primeiro_dia=primeiro_dia,
            trends=trends_txt, tavily=tavily_txt[:4000], existentes=existentes_str,
        )

        self.log("LLM: gerando calendário...")
        resultado = self.call_json(_SYSTEM, user_msg, temperature=0.8)
        posts = resultado.get("posts", [])

        for post in posts:
            self.planner.adicionar_com_data(
                tema=post.get("tema", "").strip(),
                contexto=post.get("contexto", "").strip(),
                data_prevista=post.get("data_prevista", ""),
            )

        arquivo = self._salvar_md(resultado, ano, mes, mes_nome)
        self.log(f"{len(posts)} artigos adicionados. Calendario salvo: {arquivo}")

        # ── Exporta para Google Sheets (aba Calendário Editorial) ──
        try:
            sheets = SheetsClient()
            if sheets.enabled:
                n = sheets.exportar_calendario(posts)
                self.log(f"Sheets: {n} item(ns) adicionado(s) ao Calendário Editorial.")
        except Exception as exc:
            self.log(f"Sheets (calendário): {exc}")

        return {"posts": posts, "arquivo": str(arquivo), "resumo": resultado.get("resumo_oportunidades", "")}

    def _salvar_md(self, resultado: dict, ano: int, mes: int, mes_nome: str) -> Path:
        output_dir = Path(Config.OUTPUT_DIR)
        output_dir.mkdir(parents=True, exist_ok=True)
        arquivo = output_dir / f"calendario_{ano}-{mes:02d}.md"
        posts = resultado.get("posts", [])
        agora = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
        linhas = [
            f"# Calendário Editorial — {mes_nome.title()} de {ano}",
            f"> Gerado em {agora} | {len(posts)} artigos",
            "", "## Oportunidades do mês",
            resultado.get("resumo_oportunidades", ""),
            "", "## Visão geral", "",
            "| Data | Tema | Contexto |", "|------|------|----------|",
        ]
        for p in posts:
            tema = p.get("tema", "").replace("|", "/")
            ctx  = (p.get("contexto") or "")[:80].replace("|", "/")
            linhas.append(f"| {p.get('data_prevista','')} | {tema} | {ctx} |")
        linhas += ["", "## Detalhes por artigo", ""]
        for i, p in enumerate(posts, 1):
            linhas += [
                f"### {i}. {p.get('tema', '')}",
                f"- **Data:** {p.get('data_prevista', '')}",
                f"- **Contexto:** {p.get('contexto', '')}",
                f"- **Justificativa:** {p.get('justificativa', '')}",
                "",
            ]
        arquivo.write_text("\n".join(linhas), encoding="utf-8")
        return arquivo

import json
from .base import BaseAgent
from templates.prompts import SEO_RESEARCHER_PROMPT


class SEOResearcherAgent(BaseAgent):
    """Agente de pesquisa SEO — analisa o tema e gera a estratégia completa."""

    role = "seo_researcher"
    system_prompt = SEO_RESEARCHER_PROMPT

    def research(self, tema: str, contexto_extra: str = "") -> dict:
        """Recebe um tema e retorna a pesquisa SEO estruturada."""
        prompt = f"""
Tema do artigo: {tema}

{f"Contexto adicional do usuário: {contexto_extra}" if contexto_extra else ""}

Faça a pesquisa SEO completa para este tema e retorne o JSON conforme
as instruções do seu papel. Lembre-se:
- Keyword foco realista e alcançável
- Title tag ≤60 chars, diferente do H1
- Meta description ≤155 chars com CTA
- 4 a 6 seções H2 com subtópicos H3
- 4 perguntas FAQ reais (People Also Ask)
- Slug limpo e curto

Retorne APENAS o JSON, sem explicações adicionais.
"""
        response = self.call(prompt, temperature=0.5)

        # Tenta parsear o JSON, limpando possíveis code fences
        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return {"raw_response": response, "error": "Falha ao parsear JSON do SEO Researcher"}

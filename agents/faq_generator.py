import json
from .base import BaseAgent
from templates.prompts import FAQ_GENERATOR_PROMPT


class FAQGeneratorAgent(BaseAgent):
    """Agente de FAQs — gera perguntas frequentes otimizadas para Featured Snippets."""

    role = "faq_generator"
    system_prompt = FAQ_GENERATOR_PROMPT

    def generate_faqs(self, seo_research: dict, article: str) -> str:
        """Gera o bloco de FAQs em Markdown."""
        perguntas_sugeridas = seo_research.get("perguntas_faq", [])
        keyword = seo_research.get("keyword_foco", "")

        prompt = f"""
## Keyword foco: {keyword}

## Perguntas sugeridas pelo pesquisador SEO:
{chr(10).join(f"- {p}" for p in perguntas_sugeridas)}

## Resumo do artigo (para contexto):
{article[:2000]}

Gere o bloco de FAQs (4-5 perguntas) em Markdown. Você pode usar as perguntas
sugeridas como base, mas ajuste ou substitua se encontrar perguntas melhores.

Regras:
- Cada pergunta como H3
- Respostas diretas, máximo 60 palavras cada
- Inclua a keyword foco em pelo menos 2 respostas
- Otimize para voice search e Featured Snippets
- Comece cada resposta respondendo diretamente (sem "Sim,", "Na verdade,", etc.)

Retorne APENAS o Markdown das FAQs.
"""
        return self.call(prompt, temperature=0.6)

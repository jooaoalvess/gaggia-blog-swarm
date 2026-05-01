import json
from .base import BaseAgent
from templates.prompts import SEO_REVIEWER_PROMPT


class SEOReviewerAgent(BaseAgent):
    """Agente revisor SEO — audita o artigo final contra o checklist de qualidade."""

    role = "seo_reviewer"
    system_prompt = SEO_REVIEWER_PROMPT

    def review(self, article: str, seo_research: dict, faqs: str) -> dict:
        """Recebe o artigo completo + FAQs e retorna a auditoria."""
        prompt = f"""
## Pesquisa SEO de referência

```json
{json.dumps(seo_research, ensure_ascii=False, indent=2)}
```

## Artigo completo para revisão

{article}

## Bloco de FAQs

{faqs}

Faça a auditoria COMPLETA deste artigo contra o checklist definido no seu prompt.
Verifique CADA item do checklist e atribua scores.

Retorne APENAS o JSON conforme o formato especificado no seu papel.
"""
        response = self.call(prompt, temperature=0.3)

        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return {"error": "Falha ao parsear JSON do SEO Reviewer", "raw": response}

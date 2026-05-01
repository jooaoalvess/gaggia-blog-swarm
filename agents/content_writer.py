import json

from .base import BaseAgent
from templates.prompts import CONTENT_WRITER_PROMPT


class ContentWriterAgent(BaseAgent):
    """Agente redator que escreve o artigo completo."""

    role = "content_writer"
    system_prompt = CONTENT_WRITER_PROMPT

    def write_article(self, seo_research: dict) -> str:
        """Recebe a pesquisa SEO e escreve o artigo completo."""
        prompt = f"""
## Pesquisa SEO recebida do pesquisador

```json
{json.dumps(seo_research, ensure_ascii=False, indent=2)}
```

Agora escreva o artigo COMPLETO seguindo as regras do seu prompt. Use:
- H1: {seo_research.get("h1_titulo", "")}
- Secoes: {json.dumps(seo_research.get("secoes_sugeridas", []), ensure_ascii=False)}
- Keyword foco: {seo_research.get("keyword_foco", "")}
- Persona: {seo_research.get("persona_alvo", "")}
- Intencao de busca: {seo_research.get("intencao_busca", "")}
- Links internos sugeridos: {json.dumps(seo_research.get("internal_links_sugeridos", []), ensure_ascii=False)}
- Produtos sugeridos: {json.dumps(seo_research.get("produtos_sugeridos", []), ensure_ascii=False)}

Lembre-se:
- Introducao sem heading (100-200 palavras), com keyword no 1o paragrafo.
- Cada secao H2 com pelo menos 1 H3.
- Usar EXATAMENTE 2 marcadores [IMAGEM: descricao detalhada].
- Inserir 2 a 4 links internos reais em Markdown para URLs da Gaggia.
- Paragrafos de no maximo 4 linhas.
- Conclusao + CTA natural.
- O artigo deve ser CURTO, com no MAXIMO 1.500 CARACTERES (letras) no total. Seja conciso.
- Nao recomendar nem linkar moedores de cafe.

Nao inclua as FAQs neste texto.
Retorne apenas o artigo em Markdown limpo.
"""
        return self.call(prompt, temperature=0.7)

    def revise_article(self, article: str, review_feedback: dict) -> str:
        """Recebe o artigo e o feedback do revisor para correcoes."""
        problemas = review_feedback.get("problemas_criticos", [])
        sugestoes = review_feedback.get("sugestoes_melhoria", [])

        prompt = f"""
## Artigo atual

{article}

## Problemas criticos a corrigir
{chr(10).join(f"- {p}" for p in problemas)}

## Sugestoes de melhoria
{chr(10).join(f"- {s}" for s in sugestoes)}

Corrija TODOS os problemas criticos.
Mantenha as regras da Gaggia:
- Sem moedores de cafe
- 2 a 4 links internos contextuais
- Tom tecnico, acessivel e apaixonado por cafe

Retorne o artigo completo revisado em Markdown.
"""
        return self.call(prompt, temperature=0.5)

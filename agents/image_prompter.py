import json
from config import Config
from .base import BaseAgent
from templates.prompts import IMAGE_PROMPTER_PROMPT


class ImagePrompterAgent(BaseAgent):
    """Agente de prompts de imagem — gera prompts detalhados para ferramenta de imagem."""

    role = "image_prompter"
    system_prompt = IMAGE_PROMPTER_PROMPT

    def generate_prompts(self, article: str, keyword_foco: str) -> list[dict]:
        """Recebe o artigo e gera prompts de imagem para cada marcador [IMAGEM: ...]."""
        prompt = f"""
## Artigo completo

{article}

## Keyword foco: {keyword_foco}

Analise o artigo acima e gere prompts de imagem para:
1. A HERO IMAGE (imagem destaque, 1200x630px) — obrigatória
2. Cada marcador [IMAGEM: ...] encontrado no artigo

Para cada imagem, crie um prompt ULTRA DETALHADO (80-150 palavras) para a
ferramenta {Config.IMAGE_TOOL_NAME} gerar imagens realistas e profissionais.

Seja específico sobre:
- Composição e enquadramento
- Iluminação e cores
- Elementos visuais presentes
- Estilo (fotografia realista, flat design, UI mockup, etc.)
- Resolução e aspecto

Inclua alt text SEO com a keyword foco ou LSI para cada imagem.

Retorne APENAS o JSON conforme o formato especificado no seu papel.
"""
        response = self.call(prompt, temperature=0.7)

        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return [{"error": "Falha ao parsear JSON do Image Prompter", "raw": response}]

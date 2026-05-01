import json
import logging
import re
from datetime import datetime
from pathlib import Path

import markdown
import requests

from config import Config
from .base import BaseAgent

logger = logging.getLogger(__name__)

class ShopifyPublisherAgent(BaseAgent):
    """Agente responsável por publicar o artigo finalizado na Shopify."""

    def __init__(self):
        super().__init__()
        self.shop_url = Config.SHOPIFY_SHOP_URL
        self.access_token = Config.SHOPIFY_ACCESS_TOKEN
        self.blog_id = Config.SHOPIFY_BLOG_ID

    def _clean_content_for_shopify(self, text: str) -> str:
        """
        Remove marcadores de imagem e blocos de metadados SEO do conteúdo.
        """
        # Remove marcadores de imagem como [IMAGEM: descricao detalhada] e variações
        text = re.sub(r'\[IMAGEM:[^\]]+\]\n?', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\*\*\[IMAGEM:[^\]]+\]\*\*\n?', '', text, flags=re.IGNORECASE)
        
        # Remove bloco de metadados SEO (se o LLM tiver gerado no artigo)
        seo_markers = [
            "### SEO METADATA", "### SEO Metadata", "##### SEO METADATA",
            "## Metadados SEO", "### Metadados", "## SEO", "### SEO",
            "##### SEO"
        ]
        for marker in seo_markers:
            if marker in text:
                text = text.split(marker)[0]
        
        # Remove frontmatter (se houver)
        text = re.sub(r'^---\n.*?\n---\n', '', text, flags=re.DOTALL)
        
        return text.strip()

    def publish(self, article_md: str, faqs_md: str, seo_research: dict) -> dict:
        """
        Publica o artigo no blog da Shopify.
        """
        if not self.access_token or self.access_token == "SEU_ACCESS_TOKEN":
            return {"error": "Token da Shopify não configurado ou inválido."}

        # Limpar metadados e marcadores de imagens antes de publicar
        article_md = self._clean_content_for_shopify(article_md)

        # Compilar o conteúdo completo (Artigo + FAQs + CTA)
        full_md = f"{article_md}\n\n---\n\n## Perguntas Frequentes (FAQ)\n\n{faqs_md}\n\n---\n\n> **{Config.DEFAULT_CTA_TITLE}**\n>\n> {Config.DEFAULT_CTA_SUPPORT}\n>\n> **[{Config.DEFAULT_CTA_TEXT} ->]({Config.DEFAULT_CTA_URL})**\n"
        
        # Converter Markdown para HTML
        try:
            html_content = markdown.markdown(full_md, extensions=['tables', 'fenced_code'])
        except Exception as e:
            logger.error(f"Erro ao converter markdown para HTML: {e}")
            return {"error": f"Erro na conversão do conteúdo: {e}"}

        # Obter dados do SEO e artigo
        title = seo_research.get("h1_titulo", "Novo Artigo")
        author = Config.DEFAULT_AUTHOR
        keyword_foco = seo_research.get("keyword_foco", "")
        keywords_lsi = seo_research.get("keywords_lsi", [])
        
        # Construir as tags
        tags_list = [keyword_foco] + [kw for kw in keywords_lsi if isinstance(kw, str)]
        tags = ", ".join(list(dict.fromkeys([t.strip() for t in tags_list if t.strip()]))[:5])

        published_at = datetime.now().astimezone().replace(microsecond=0).isoformat()

        url = f"{self.shop_url.rstrip('/')}/admin/api/2025-01/blogs/{self.blog_id}/articles.json"
        
        headers = {
            "X-Shopify-Access-Token": self.access_token,
            "Content-Type": "application/json"
        }

        payload = {
            "article": {
                "title": title,
                "body_html": html_content,
                "author": author,
                "tags": tags,
                "published_at": published_at,
                "template_suffix": "article"
            }
        }

        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            handle = data.get("article", {}).get("handle", "")
            return {
                "status": "success",
                "article_id": data.get("article", {}).get("id"),
                "handle": handle,
                "url": f"{Config.COMPANY_BLOG_URL}/{handle}" if handle else ""
            }
        except requests.exceptions.RequestException as e:
            logger.error(f"Erro ao publicar na Shopify: {e}")
            error_msg = str(e)
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Detalhes: {e.response.text}"
            return {"error": error_msg}

    def publish_from_file(self, file_path: str) -> dict:
        """
        Lê um arquivo FINAL.md aprovado, publica na Shopify e atualiza o status no arquivo.

        O arquivo deve ter `status: aprovado` no frontmatter YAML.
        Após publicar com sucesso, o status é atualizado para `status: publicado`.
        """
        path = Path(file_path)
        if not path.exists():
            return {"error": f"Arquivo não encontrado: {file_path}"}

        raw = path.read_text(encoding="utf-8")

        # Extrair frontmatter
        fm_match = re.match(r"^---\n(.*?)\n---\n", raw, re.DOTALL)
        if not fm_match:
            return {"error": "Frontmatter YAML não encontrado no arquivo."}

        fm_text = fm_match.group(1)
        body = raw[fm_match.end():]

        # Parsear campos do frontmatter (formato simples key: value)
        fm: dict = {}
        for line in fm_text.splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                fm[k.strip()] = v.strip().strip('"')

        # Extrair H1 do corpo (primeira linha que começa com "# ")
        h1_titulo = ""
        for line in body.splitlines():
            if line.startswith("# "):
                h1_titulo = line[2:].strip()
                break

        # Separar artigo e FAQs pelo marcador "## Perguntas Frequentes"
        faq_marker = "## Perguntas Frequentes"
        if faq_marker in body:
            article_md, _, faqs_and_rest = body.partition(faq_marker)
            # Separar FAQs do CTA e rodapé (termina no próximo ---)
            faq_parts = faqs_and_rest.split("\n---\n")
            faqs_md = faq_parts[0].strip()
        else:
            article_md = body
            faqs_md = ""

        # Reconstruir seo_research mínimo a partir do frontmatter
        try:
            keywords_lsi = json.loads(fm.get("keywords_lsi", "[]"))
        except json.JSONDecodeError:
            keywords_lsi = []

        seo_research = {
            "h1_titulo":       h1_titulo or fm.get("title_tag", "Artigo Gaggia"),
            "keyword_foco":    fm.get("keyword_foco", ""),
            "keywords_lsi":    keywords_lsi,
            "slug":            fm.get("slug", ""),
            "meta_description": fm.get("meta_description", ""),
        }

        # Publicar
        result = self.publish(article_md.strip(), faqs_md, seo_research)

        # Atualizar status no arquivo
        if result.get("status") == "success":
            publicado_em = datetime.now().strftime("%Y-%m-%d %H:%M")
            shopify_url = result.get("url", "")
            new_fm = fm_text.replace("status: aprovado", "status: publicado")
            new_fm += f"\npublicado_em: \"{publicado_em}\"\nshopify_url: \"{shopify_url}\""
            new_raw = f"---\n{new_fm}\n---\n{body}"
            path.write_text(new_raw, encoding="utf-8")

        return result

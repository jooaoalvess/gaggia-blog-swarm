import json
import os
import re
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from config import Config
from clients.sheets_client import SheetsClient
from clients.drive_client import DriveClient
from .content_writer import ContentWriterAgent
from .faq_generator import FAQGeneratorAgent
from .image_prompter import ImagePrompterAgent
from .seo_researcher import SEOResearcherAgent
from .seo_reviewer import SEOReviewerAgent

console = Console()


class OrchestratorAgent:
    """Orquestrador do swarm de conteudo."""

    MAX_REVISION_ROUNDS = 2

    def __init__(self):
        self.seo_researcher = SEOResearcherAgent()
        self.content_writer = ContentWriterAgent()
        self.image_prompter = ImagePrompterAgent()
        self.faq_generator = FAQGeneratorAgent()
        self.seo_reviewer = SEOReviewerAgent()

    @staticmethod
    def _score_color(score: object) -> str:
        try:
            value = float(score)
        except (TypeError, ValueError):
            return "yellow"
        if value >= 80:
            return "green"
        if value >= 60:
            return "yellow"
        return "red"

    @staticmethod
    def _count_markdown_links(content: str) -> int:
        return len(re.findall(r"\[[^\]]+\]\((https?://[^\s)]+)\)", content))

    @staticmethod
    def _build_tags(keyword_foco: str, keywords_lsi: list[str]) -> str:
        candidates = [keyword_foco] + keywords_lsi
        clean_tags = [item.strip() for item in candidates if isinstance(item, str) and item.strip()]
        unique_tags = list(dict.fromkeys(clean_tags))
        return ", ".join(unique_tags[:3])

    def run(self, tema: str, contexto_extra: str = "") -> str:
        """Executa o pipeline completo de criacao de um post."""

        console.print(
            Panel(
                f"[bold cyan]{Config.SWARM_NAME}[/bold cyan]\n"
                f"Empresa: [white]{Config.COMPANY_NAME}[/white]\n"
                f"Tema: [yellow]{tema}[/yellow]",
                title="Iniciando Pipeline",
                border_style="cyan",
            )
        )

        console.print("\n[bold blue]1) Pesquisa SEO...[/bold blue]")
        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
            task = progress.add_task("SEO Researcher analisando tema...", total=None)
            seo_research = self.seo_researcher.research(tema, contexto_extra)
            progress.update(task, completed=True)

        if "error" in seo_research:
            console.print(f"[red]Erro no SEO Researcher: {seo_research.get('error')}[/red]")
            console.print("[dim]Resposta bruta salva no output.[/dim]")
        else:
            console.print(f"  Keyword foco: [green]{seo_research.get('keyword_foco', 'N/A')}[/green]")
            console.print(f"  H1: [green]{seo_research.get('h1_titulo', 'N/A')}[/green]")
            console.print(f"  Secoes: [green]{len(seo_research.get('secoes_sugeridas', []))}[/green]")

        console.print("\n[bold blue]2) Redacao do conteudo...[/bold blue]")
        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
            task = progress.add_task("Content Writer escrevendo artigo...", total=None)
            article = self.content_writer.write_article(seo_research)
            progress.update(task, completed=True)

        console.print(f"  Artigo gerado: [green]{len(article.split())} palavras[/green]")

        console.print("\n[bold blue]3) Geracao de FAQs...[/bold blue]")
        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
            task = progress.add_task("FAQ Generator criando perguntas...", total=None)
            faqs = self.faq_generator.generate_faqs(seo_research, article)
            progress.update(task, completed=True)

        console.print(f"  FAQs geradas: [green]{faqs.count('###')} perguntas[/green]")

        console.print("\n[bold blue]4) Revisao SEO...[/bold blue]")
        for revision_round in range(self.MAX_REVISION_ROUNDS + 1):
            with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
                task = progress.add_task(
                    f"SEO Reviewer auditando (rodada {revision_round + 1})...",
                    total=None,
                )
                review = self.seo_reviewer.review(article, seo_research, faqs)
                progress.update(task, completed=True)

            veredicto = review.get("veredicto", "DESCONHECIDO")
            score = review.get("score_geral", "N/A")
            score_color = self._score_color(score)
            veredicto_color = "green" if veredicto == "APROVADO" else "yellow"
            console.print(f"  Score: [{score_color}]{score}/100[/]")
            console.print(f"  Veredicto: [{veredicto_color}]{veredicto}[/]")

            if veredicto == "APROVADO" or revision_round == self.MAX_REVISION_ROUNDS:
                if veredicto != "APROVADO" and revision_round == self.MAX_REVISION_ROUNDS:
                    console.print("[yellow]  Maximo de revisoes atingido. Prosseguindo com o artigo atual.[/yellow]")
                break

            console.print(f"\n[bold yellow]  Solicitando correcoes (rodada {revision_round + 2})...[/bold yellow]")
            problemas = review.get("problemas_criticos", [])
            for problema in problemas:
                console.print(f"    [red]- {problema}[/red]")

            with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
                task = progress.add_task("Content Writer revisando artigo...", total=None)
                article = self.content_writer.revise_article(article, review)
                progress.update(task, completed=True)

        console.print("\n[bold blue]5) Geracao de prompts de imagem...[/bold blue]")
        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as progress:
            task = progress.add_task("Image Prompter criando prompts...", total=None)
            image_prompts = self.image_prompter.generate_prompts(
                article,
                seo_research.get("keyword_foco", ""),
            )
            progress.update(task, completed=True)

        n_images = len(image_prompts) if isinstance(image_prompts, list) else 0
        console.print(f"  Prompts de imagem gerados: [green]{n_images}[/green]")

        console.print("\n[bold blue]6) Compilando pacote final (3 arquivos)...[/bold blue]")
        paths = self._save_all_outputs(tema, seo_research, article, faqs, image_prompts, review)

        console.print(
            Panel(
                "[bold green]Post gerado e aguardando aprovacao![/bold green]\n\n"
                f"[bold]Arquivo para revisar:[/bold]\n[cyan]{paths['final']}[/cyan]\n\n"
                f"Prompts de imagem: [dim]{paths['images']}[/dim]\n"
                f"Processo completo: [dim]{paths['full']}[/dim]\n\n"
                "[yellow]Para publicar na Shopify:[/yellow]\n"
                "  1. Abra o arquivo FINAL.md e revise o conteudo\n"
                "  2. Altere  [bold]status: pendente_aprovacao[/bold]  para  [bold]status: aprovado[/bold]\n"
                "  3. Execute  [bold]python main.py --publicar-aprovados[/bold]",
                title="Aguardando Aprovacao",
                border_style="yellow",
            )
        )

        return paths["final"]

    def _save_all_outputs(
        self,
        tema: str,
        seo_research: dict,
        article: str,
        faqs: str,
        image_prompts: list[dict],
        review: dict,
    ) -> dict[str, str]:
        """Salva 3 arquivos separados e retorna os caminhos."""
        os.makedirs(Config.OUTPUT_DIR, exist_ok=True)

        slug = seo_research.get("slug", "/blog/artigo").split("/")[-1]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{timestamp}_{slug}"

        run_dir = os.path.join(Config.OUTPUT_DIR, base)
        os.makedirs(run_dir, exist_ok=True)

        author = Config.DEFAULT_AUTHOR
        author_role = Config.DEFAULT_AUTHOR_ROLE
        author_bio = Config.DEFAULT_AUTHOR_BIO
        date = datetime.now().strftime("%d/%m/%Y")
        word_count = len(article.split()) + len(faqs.split())
        keyword_foco = seo_research.get("keyword_foco", "")
        keywords_lsi = seo_research.get("keywords_lsi", [])
        category = seo_research.get("cluster_pilar", "Cafe Espresso")
        title_tag = seo_research.get("title_tag", "")
        meta_description = seo_research.get("meta_description", "")
        slug_path = seo_research.get("slug", "")
        slug_clean = slug_path.split("/")[-1] if slug_path else ""
        secondary_keywords = [kw for kw in keywords_lsi if isinstance(kw, str)][:3]
        links_in_post = self._count_markdown_links(article) + self._count_markdown_links(faqs)
        tags = self._build_tags(keyword_foco, secondary_keywords)

        paths: dict[str, str] = {}

        final_content = f"""---
status: pendente_aprovacao
title_tag: "{title_tag}"
meta_description: "{meta_description}"
keyword_foco: "{keyword_foco}"
keywords_lsi: {json.dumps(keywords_lsi, ensure_ascii=False)}
slug: "{slug_path}"
categoria: "{category}"
empresa: "{Config.COMPANY_NAME}"
site_empresa: "{Config.COMPANY_SITE_URL}"
autor: "{author}"
data_publicacao: "{date}"
tempo_leitura: "{max(word_count // 200, 5)} min"
---

# {seo_research.get('h1_titulo', 'Titulo do Artigo')}

{article}

---

## Perguntas Frequentes (FAQ)

{faqs}

---

> **{Config.DEFAULT_CTA_TITLE}**
>
> {Config.DEFAULT_CTA_SUPPORT}
>
> **[{Config.DEFAULT_CTA_TEXT} ->]({Config.DEFAULT_CTA_URL})**

---

**{author}** - {author_role}

{author_bio}

---

##### SEO METADATA
###### Title: {title_tag}
###### Slug: {slug_clean}
###### Meta Description: {meta_description}
###### tags: {tags}
###### category: {category}
###### Links: {links_in_post}
###### Primary Keyword: {keyword_foco}
###### Secondary Keywords: {", ".join(secondary_keywords)}
"""
        path_final = os.path.join(run_dir, f"{base}_FINAL.md")
        with open(path_final, "w", encoding="utf-8") as file:
            file.write(final_content)
        paths["final"] = path_final

        image_doc = f"""# Prompts de Imagem - {seo_research.get('h1_titulo', 'Artigo')}

> Gerado pelo {Config.SWARM_NAME} em {date}
> Use estes prompts na ferramenta **{Config.IMAGE_TOOL_NAME}** para criar as imagens do artigo.
> Cada prompt foi escrito para gerar imagens realistas e profissionais.

---

"""
        if isinstance(image_prompts, list):
            for i, image_item in enumerate(image_prompts, 1):
                image_doc += f"""## Imagem {i} - {image_item.get('id', f'img_{i}')}

- **Tipo:** {image_item.get('tipo', 'N/A')}
- **Posicao no artigo:** {image_item.get('posicao_no_artigo', 'N/A')}
- **Dimensoes:** {image_item.get('dimensoes', 'N/A')}
- **Formato:** {image_item.get('formato', 'WebP')}
- **Alt text (SEO):** {image_item.get('alt_text', 'N/A')}

### Prompt de imagem

```
{image_item.get('prompt', '')}
```

---

"""

        image_doc += f"""## JSON Completo (uso programatico)

```json
{json.dumps(image_prompts, ensure_ascii=False, indent=2)}
```
"""
        path_images = os.path.join(run_dir, f"{base}_IMAGENS.md")
        with open(path_images, "w", encoding="utf-8") as file:
            file.write(image_doc)
        paths["images"] = path_images

        full_doc = f"""---
# DOCUMENTO INTERNO - PROCESSO COMPLETO
# NAO PUBLICAR - Apenas para referencia interna
---

# Processo Completo - {seo_research.get('h1_titulo', 'Artigo')}

Gerado em {date} pelo {Config.SWARM_NAME} para {Config.COMPANY_NAME}

---

## Pesquisa SEO

```json
{json.dumps(seo_research, ensure_ascii=False, indent=2)}
```

---

## Relatorio de Revisao SEO

- **Score Geral:** {review.get('score_geral', 'N/A')}/100
- **Veredicto:** {review.get('veredicto', 'N/A')}

```json
{json.dumps(review, ensure_ascii=False, indent=2)}
```

---

## Prompts de Imagem

```json
{json.dumps(image_prompts, ensure_ascii=False, indent=2)}
```
"""
        path_full = os.path.join(run_dir, f"{base}_PROCESSO.md")
        with open(path_full, "w", encoding="utf-8") as file:
            file.write(full_doc)
        paths["full"] = path_full

        # ── Cria Google Doc para revisão ──────────────────────
        drive_url = ""
        try:
            drive = DriveClient()
            if drive.enabled:
                titulo_doc = title_tag or tema
                drive_url = drive.criar_doc(titulo=titulo_doc, conteudo=final_content)
                console.print(f"  [dim]Drive: doc criado para revisão.[/dim]")
        except Exception as exc:
            console.print(f"  [yellow]Drive: {exc}[/yellow]")

        # ── Registra na planilha (aba Posts) ──────────────────
        try:
            sheets = SheetsClient()
            if sheets.enabled:
                sheets.registrar_post(
                    tema=tema,
                    url_publicada=drive_url,
                    titulo=title_tag,
                    slug=slug_clean,
                    meta_description=meta_description,
                    keyword_principal=keyword_foco,
                    categoria=category,
                    status="pendente_aprovacao",
                    autor=author,
                    qtd_links=links_in_post,
                    observacoes=f"Arquivo: {os.path.basename(path_final)}",
                )
                console.print("  [dim]Sheets: post registrado na aba Posts.[/dim]")
        except Exception as exc:
            console.print(f"  [yellow]Sheets (Posts): {exc}[/yellow]")

        return paths

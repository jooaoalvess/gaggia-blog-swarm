#!/usr/bin/env python3
"""
Gaggia Blog Swarm - Gerador de posts com swarm de agentes IA.

Uso:
    python main.py "Tema do artigo"
    python main.py "Tema do artigo" --contexto "Informacoes extras"
    python main.py --interativo
    python main.py --fila                   # processa o próximo tema da fila
    python main.py --fila-tudo              # processa todos os temas pendentes
    python main.py --gerar-temas 10         # gera 10 novos temas via LLM
    python main.py --listar-fila            # lista todos os temas com ID, data e status
    python main.py --remover 3              # remove o tema de ID 3 da fila
    python main.py --status-fila            # exibe o resumo de contagens da fila
    python main.py --gerar-calendario       # calendário do próximo mês (8 artigos)
    python main.py --gerar-calendario --mes 2025-07 --posts 12
    python main.py --publicar-aprovados     # publica na Shopify todos os posts aprovados
"""

import argparse
import os
import sys
from datetime import datetime
from glob import glob
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agents import OrchestratorAgent
from agents.topic_planner    import TopicPlannerAgent
from agents.calendar_planner import CalendarPlannerAgent
from agents.shopify_publisher import ShopifyPublisherAgent
from clients.sheets_client import SheetsClient
from config import Config

console = Console()


def validate_config() -> None:
    if not Config.OPENROUTER_API_KEY or Config.OPENROUTER_API_KEY.startswith("sk-or-v1-xxx"):
        console.print(
            Panel(
                "[red bold]API Key nao configurada![/red bold]\n\n"
                "1. Copie [cyan].env.example[/cyan] para [cyan].env[/cyan]\n"
                "2. Defina [cyan]OPENROUTER_API_KEY[/cyan]\n"
                "3. (Opcional) Ajuste [cyan]OPENROUTER_MODEL[/cyan]",
                title="Erro de Configuracao",
                border_style="red",
            )
        )
        sys.exit(1)


def interactive_mode() -> tuple[str, str]:
    console.print(
        Panel(
            f"[bold cyan]{Config.SWARM_NAME}[/bold cyan]\n"
            f"[dim]{Config.COMPANY_NAME} | {Config.COMPANY_TAGLINE}[/dim]",
            border_style="cyan",
        )
    )
    console.print("\n[bold]Modelo:[/bold]", Config.OPENROUTER_MODEL)
    console.print("[bold]Output:[/bold]", Config.OUTPUT_DIR)
    console.print()
    tema = console.input("[bold yellow]Tema do artigo:[/bold yellow] ").strip()
    if not tema:
        console.print("[red]Tema nao pode ser vazio.[/red]")
        sys.exit(1)
    contexto = console.input("[bold yellow]Contexto extra (Enter para pular):[/bold yellow] ").strip()
    return tema, contexto


def run_single(tema: str, contexto: str = "") -> str:
    orchestrator = OrchestratorAgent()
    return orchestrator.run(tema, contexto)


def run_fila(apenas_um: bool = False):
    planner = TopicPlannerAgent()
    pendentes = planner.pendentes()
    if not pendentes:
        console.print("\n[yellow]Fila vazia — nenhum tema pendente.[/yellow]")
        console.print("[dim]Use --gerar-temas N para gerar novos temas automaticamente.[/dim]\n")
        return

    fila = [pendentes[0]] if apenas_um else pendentes
    console.print(f"\n[bold]Fila:[/bold] {len(fila)} tema(s) a processar\n")

    resultados = []
    for i, item in enumerate(fila, 1):
        tema     = item["tema"]
        contexto = item.get("contexto", "")
        console.print(f"\n[bold cyan]--- [{i}/{len(fila)}] {tema} ---[/bold cyan]")
        if contexto:
            console.print(f"[dim]  Contexto: {contexto}[/dim]")
        try:
            orchestrator = OrchestratorAgent()
            output_path = orchestrator.run(tema, contexto)
            planner.marcar_feito(tema, output_path)
            resultados.append({"tema": tema, "status": "ok", "path": output_path})
        except Exception as e:
            console.print(f"[red]Erro: {e}[/red]")
            planner.marcar_erro(tema, str(e))
            resultados.append({"tema": tema, "status": "erro", "error": str(e)})

    ok = sum(1 for r in resultados if r["status"] == "ok")
    console.print(f"\n[bold]--- Resumo da fila ---[/bold]")
    console.print(f"  Sucesso: {ok}/{len(resultados)}")
    console.print(f"  Erros:   {len(resultados) - ok}/{len(resultados)}")


def run_gerar_temas(n: int):
    planner = TopicPlannerAgent()
    temas = planner.gerar_temas(n)
    console.print(f"\n[bold]{len(temas)} temas adicionados a fila:[/bold]")
    for item in temas:
        console.print(f"  [cyan]+[/cyan] {item.get('tema', '')}")
        if item.get("contexto"):
            console.print(f"    [dim]{item['contexto']}[/dim]")


def run_listar_fila():
    planner = TopicPlannerAgent()
    itens = planner.listar()
    if not itens:
        console.print("\n[yellow]Fila vazia.[/yellow]\n")
        return

    STATUS_CORES = {"pending": "yellow", "done": "green", "error": "red"}

    table = Table(title=f"Fila de Temas — {Config.SWARM_NAME}", border_style="cyan", show_lines=True)
    table.add_column("ID",   style="bold", justify="right", width=4)
    table.add_column("Status",             width=10)
    table.add_column("Data prevista",      width=14)
    table.add_column("Tema")
    table.add_column("Contexto",           style="dim")

    for item in itens:
        status = item.get("status", "pending")
        cor = STATUS_CORES.get(status, "white")
        table.add_row(
            str(item["idx"]),
            f"[{cor}]{status}[/]",
            item.get("data_prevista", ""),
            item.get("tema", ""),
            item.get("contexto", "")[:60],
        )

    console.print()
    console.print(table)
    console.print(f"\n[dim]Total: {len(itens)} itens | Use --remover <ID> para excluir[/dim]\n")


def run_remover_fila(idx: int):
    planner = TopicPlannerAgent()
    removed = planner.remover(idx)
    if removed:
        console.print(f"\n[green]Removido ID {idx}:[/green] {removed['tema']}\n")
    else:
        console.print(f"\n[red]ID {idx} não encontrado na fila.[/red]\n")


def run_publicar_aprovados():
    output_dir = Path(Config.OUTPUT_DIR)
    if not output_dir.exists():
        console.print(f"\n[yellow]Pasta de output não encontrada: {output_dir}[/yellow]\n")
        return

    # Busca todos os FINAL.md dentro das subpastas de output
    candidatos = sorted(output_dir.glob("**/*_FINAL.md"))
    aprovados = []
    for path in candidatos:
        raw = path.read_text(encoding="utf-8")
        if "status: aprovado" in raw:
            aprovados.append(path)

    if not aprovados:
        console.print(
            "\n[yellow]Nenhum post com [bold]status: aprovado[/bold] encontrado.[/yellow]\n"
            "[dim]Edite o arquivo FINAL.md e altere  status: pendente_aprovacao  para  status: aprovado[/dim]\n"
        )
        return

    console.print(f"\n[bold]{len(aprovados)} post(s) aprovado(s) para publicar:[/bold]")
    for p in aprovados:
        console.print(f"  [cyan]{p}[/cyan]")

    publisher = ShopifyPublisherAgent()
    resultados = []
    for path in aprovados:
        console.print(f"\n[bold blue]Publicando:[/bold blue] {path.name}")
        result = publisher.publish_from_file(str(path))
        if result.get("status") == "success":
            url = result.get("url", "")
            console.print(f"  [green]Publicado![/green] URL: {url}")
            resultados.append({"arquivo": path.name, "status": "ok", "url": url})
            # Atualiza planilha: status -> publicado + URL
            try:
                sheets = SheetsClient()
                if sheets.enabled:
                    slug = path.name.split("_FINAL")[0].split("_", 2)[-1]
                    sheets.atualizar_status_post(
                        slug=slug,
                        status="publicado",
                        data_publicacao=datetime.now().strftime("%Y-%m-%d"),
                        observacoes=url,
                    )
            except Exception as exc:
                console.print(f"  [yellow]Sheets: {exc}[/yellow]")
        else:
            console.print(f"  [red]Erro:[/red] {result.get('error')}")
            resultados.append({"arquivo": path.name, "status": "erro", "erro": result.get("error", "")})

    ok = sum(1 for r in resultados if r["status"] == "ok")
    console.print(f"\n[bold]── Resumo ──[/bold]")
    console.print(f"  Publicados: {ok}/{len(resultados)}")
    if len(resultados) - ok:
        console.print(f"  Com erro:   {len(resultados) - ok}/{len(resultados)}")
    console.print()


def run_status_fila():
    planner = TopicPlannerAgent()
    st = planner.status()

    table = Table(title=f"Fila de Temas — {Config.SWARM_NAME}", border_style="cyan")
    table.add_column("Status",     style="bold")
    table.add_column("Quantidade", justify="right")
    table.add_row("Pendentes",  str(st["pending"]))
    table.add_row("Concluidos", str(st["done"]))
    table.add_row("Com erro",   str(st["error"]))
    table.add_row("[dim]Total[/dim]", f"[dim]{st['total']}[/dim]")

    console.print()
    console.print(table)
    console.print(f"\n[dim]Arquivo: {st['arquivo']}[/dim]\n")

    if st["pending"] > 0:
        pendentes = planner.pendentes()
        console.print(f"[bold]Proximos temas:[/bold]")
        for item in pendentes[:5]:
            console.print(f"  • {item['tema']}")
        if len(pendentes) > 5:
            console.print(f"  [dim]... e mais {len(pendentes) - 5}[/dim]")


def run_exportar_fila():
    planner = TopicPlannerAgent()
    itens = planner.listar()
    if not itens:
        console.print("\n[yellow]Fila vazia. Nada para exportar.[/yellow]\n")
        return
    
    try:
        sheets = SheetsClient()
        if not sheets.enabled:
            console.print("\n[red]Google Sheets não configurado no .env.[/red]\n")
            return
            
        console.print(f"\n[bold]Exportando {len(itens)} temas para a planilha...[/bold]")
        adicionados = sheets.exportar_calendario(itens)
        console.print(f"[green]Sucesso! {adicionados} novos temas adicionados ao Calendário Editorial.[/green]\n")
    except Exception as e:
        console.print(f"\n[red]Erro ao exportar para a planilha: {e}[/red]\n")


def run_gerar_calendario(mes_str: str | None, n_posts: int):
    ano, mes = None, None
    if mes_str:
        try:
            partes = mes_str.split("-")
            ano, mes = int(partes[0]), int(partes[1])
        except (ValueError, IndexError):
            console.print(f"[red]Formato inválido para --mes. Use YYYY-MM (ex: 2025-07)[/red]")
            sys.exit(1)

    cal = CalendarPlannerAgent()
    resultado = cal.gerar(n_posts=n_posts, ano=ano, mes=mes)

    posts = resultado.get("posts", [])
    console.print(f"\n[bold]{len(posts)} artigos adicionados à fila:[/bold]")
    for p in posts:
        console.print(f"  [cyan]{p.get('data_prevista','')}[/cyan]  {p.get('tema','')}")

    console.print(f"\n[dim]Resumo: {resultado.get('resumo', '')}[/dim]")
    console.print(f"\n[bold]Calendário salvo em:[/bold] {resultado.get('arquivo', '')}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gaggia Blog Swarm - Gerador de posts com agentes IA",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python main.py "Como extrair espresso perfeito em casa"
  python main.py "Automatica ou manual" --contexto "foco em iniciantes"
  python main.py --interativo
  python main.py --fila                         # processa o próximo tema da fila
  python main.py --fila-tudo                    # processa todos os temas pendentes
  python main.py --gerar-temas 10               # gera 10 novos temas via LLM
  python main.py --status-fila                  # exibe o estado da fila
  python main.py --gerar-calendario             # calendário do próximo mês (8 artigos)
  python main.py --gerar-calendario --mes 2025-07 --posts 12
  python main.py --exportar-fila                # exporta a fila de temas atual para o Google Sheets
        """,
    )
    parser.add_argument("tema",               nargs="?", help="Tema do artigo a ser criado")
    parser.add_argument("--contexto",         "-c", default="", help="Contexto adicional para o artigo")
    parser.add_argument("--interativo",       "-i", action="store_true", help="Modo interativo")
    parser.add_argument("--fila",             action="store_true", help="Processa o próximo tema pendente da fila")
    parser.add_argument("--fila-tudo",        action="store_true", help="Processa todos os temas pendentes da fila")
    parser.add_argument("--gerar-temas",      metavar="N", type=int, help="Gera N novos temas via LLM e adiciona à fila")
    parser.add_argument("--listar-fila",      action="store_true", help="Lista todos os temas com ID, data e status")
    parser.add_argument("--remover",          metavar="ID", type=int, help="Remove o tema de ID informado da fila")
    parser.add_argument("--status-fila",      action="store_true", help="Exibe o resumo de contagens da fila")
    parser.add_argument("--publicar-aprovados", action="store_true", help="Publica na Shopify todos os posts com status: aprovado")
    parser.add_argument("--gerar-calendario", action="store_true", help="Gera calendário editorial mensal")
    parser.add_argument("--mes",              metavar="YYYY-MM", default=None, help="Mês alvo do calendário (padrão: próximo mês)")
    parser.add_argument("--posts",            metavar="N", type=int, default=8, help="Número de artigos no calendário (padrão: 8)")
    parser.add_argument("--exportar-fila",    action="store_true", help="Exporta a fila de temas atual para o Google Sheets")

    args = parser.parse_args()
    validate_config()

    if args.gerar_calendario:
        run_gerar_calendario(args.mes, args.posts)
    elif args.exportar_fila:
        run_exportar_fila()
    elif args.publicar_aprovados:
        run_publicar_aprovados()
    elif args.listar_fila:
        run_listar_fila()
    elif args.remover:
        run_remover_fila(args.remover)
    elif args.status_fila:
        run_status_fila()
    elif args.gerar_temas:
        run_gerar_temas(args.gerar_temas)
    elif args.fila_tudo:
        run_fila(apenas_um=False)
    elif args.fila:
        run_fila(apenas_um=True)
    elif args.interativo or not args.tema:
        tema, contexto = interactive_mode()
        run_single(tema, contexto)
    else:
        run_single(args.tema, args.contexto)


if __name__ == "__main__":
    main()

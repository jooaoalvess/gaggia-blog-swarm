"""
Teste de integrações — Gaggia Blog Swarm
Testa: Config, Google Sheets, Google Drive

Uso:
    python -X utf8 test_integrations.py
"""
import os
import sys
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

PASSOU = "[bold green]PASSOU[/bold green]"
FALHOU = "[bold red]FALHOU[/bold red]"
PULADO = "[bold yellow]PULADO[/bold yellow]"


def teste_config():
    console.print("\n[bold blue]1. Configuração (.env)[/bold blue]")
    try:
        from config import Config

        # Vars do SheetsClient são lidas diretamente via os.getenv (não estão no Config)
        sheets_id    = os.getenv("GOOGLE_SHEETS_ID", "")
        sheets_creds = os.getenv("GOOGLE_SHEETS_CREDENTIALS", "")
        drive_folder = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")

        sheets_id_ok    = bool(sheets_id and "PREENCHER" not in sheets_id)
        sheets_creds_ok = bool(sheets_creds and os.path.exists(sheets_creds))
        drive_ok        = bool(drive_folder and "PREENCHER" not in drive_folder)

        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Variável", style="dim")
        table.add_column("Valor")
        table.add_column("Status")

        table.add_row("OPENROUTER_MODEL", Config.OPENROUTER_MODEL or "—",
                      PASSOU if Config.OPENROUTER_MODEL else FALHOU)
        table.add_row("OPENROUTER_API_KEY", "***" + (Config.OPENROUTER_API_KEY or "")[-6:],
                      PASSOU if Config.OPENROUTER_API_KEY and "xxx" not in Config.OPENROUTER_API_KEY else FALHOU)
        table.add_row("GOOGLE_SHEETS_ID", sheets_id[:20] + "..." if sheets_id else "—",
                      PASSOU if sheets_id_ok else FALHOU)
        table.add_row("GOOGLE_SHEETS_CREDENTIALS", sheets_creds or "—",
                      PASSOU if sheets_creds_ok else FALHOU)
        table.add_row("GOOGLE_DRIVE_FOLDER_ID", drive_folder[:20] + "..." if drive_folder else "—",
                      PASSOU if drive_ok else PULADO)
        table.add_row("SHOPIFY_ACCESS_TOKEN", "***" + os.getenv("SHOPIFY_ACCESS_TOKEN", "")[-4:],
                      PASSOU if os.getenv("SHOPIFY_ACCESS_TOKEN") else PULADO)

        console.print(table)
        erros = [
            not (Config.OPENROUTER_API_KEY and "xxx" not in Config.OPENROUTER_API_KEY),
            not sheets_id_ok,
            not sheets_creds_ok,
        ]
        return not any(erros)
    except Exception as e:
        console.print(f"  {FALHOU}: {e}")
        return False


def teste_sheets():
    console.print("\n[bold blue]2. Google Sheets[/bold blue]")
    try:
        from clients.sheets_client import SheetsClient
        sheets = SheetsClient()

        if not sheets.enabled:
            console.print(f"  {PULADO}: GOOGLE_SHEETS_ID ou credenciais não configuradas")
            return None

        console.print("  Conectando à planilha...")
        ws = sheets._worksheet_posts()
        console.print(f"  Aba 'Posts' acessada: {PASSOU}")

        ws_cal = sheets._worksheet_calendario()
        console.print(f"  Aba 'Calendário Editorial' acessada: {PASSOU}")

        # Escreve linha de teste
        console.print("  Escrevendo linha de teste...")
        ok = sheets.registrar_post(
            tema="[TESTE] Post de verificação",
            url_publicada="https://exemplo.com/teste",
            titulo="[TESTE] Título de verificação",
            slug="teste-verificacao",
            meta_description="Post gerado automaticamente pelo test_integrations.py",
            keyword_principal="teste integração",
            categoria="Teste",
            status="pendente_aprovacao",
            autor="test_integrations.py",
            qtd_links=0,
            observacoes=f"Apagar — gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        )
        console.print(f"  Linha de teste inserida na aba Posts: {PASSOU if ok else FALHOU}")
        console.print(f"  [dim]Lembre de apagar a linha de teste na planilha.[/dim]")
        return True

    except Exception as e:
        console.print(f"  {FALHOU}: {e}")
        return False


def _service_account_email() -> str:
    """Extrai o client_email do JSON de credenciais."""
    try:
        import json
        creds_path = os.getenv("GOOGLE_SHEETS_CREDENTIALS", "")
        if creds_path and os.path.exists(creds_path):
            with open(creds_path, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("client_email", "")
    except Exception:
        pass
    return ""


def teste_drive():
    console.print("\n[bold blue]3. Google Drive (criar Doc)[/bold blue]")
    drive_folder = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")

    if not drive_folder or "PREENCHER" in drive_folder:
        console.print(f"  {PULADO}: GOOGLE_DRIVE_FOLDER_ID não configurada no .env")
        return None

    try:
        from clients.drive_client import DriveClient
        drive = DriveClient()

        if not drive.enabled:
            console.print(f"  {PULADO}: DriveClient não habilitado (verifique credenciais e FOLDER_ID)")
            return None

        console.print(f"  Folder ID em uso: [cyan]{drive_folder}[/cyan]")

        # Verifica se consegue ler a pasta antes de criar
        try:
            drive._connect()
            meta = drive._drive.files().get(fileId=drive_folder, fields="id,name,mimeType").execute()
            console.print(f"  Pasta encontrada: '[green]{meta.get('name')}[/green]' ({meta.get('mimeType')})")
            if "folder" not in meta.get("mimeType", ""):
                console.print(f"  [yellow]AVISO: o ID não aponta para uma pasta — mimeType é {meta.get('mimeType')}[/yellow]")
        except Exception as e2:
            console.print(f"  Não foi possível ler a pasta: {e2}")

        console.print("  Criando documento de teste no Drive...")
        conteudo = f"""# Documento de Teste — Gaggia Blog Swarm

Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}

Este documento foi criado automaticamente pelo script test_integrations.py para verificar
a integração com o Google Drive.

**Pode ser apagado com segurança.**
"""
        url = drive.criar_doc(
            titulo=f"[TESTE] Gaggia Blog Swarm — {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            conteudo=conteudo,
        )
        console.print(f"  Documento criado: {PASSOU}")
        console.print(f"  URL: [cyan]{url}[/cyan]")
        console.print(f"  [dim]Lembre de apagar o doc de teste no Drive.[/dim]")
        return True

    except Exception as e:
        import traceback
        console.print(f"  {FALHOU}: {e}")
        console.print(f"\n  [dim]--- Traceback completo ---[/dim]")
        console.print(f"  [dim]{traceback.format_exc()}[/dim]")
        return False


def teste_openrouter():
    console.print("\n[bold blue]4. OpenRouter (LLM — chamada real)[/bold blue]")
    try:
        from config import Config
        import openai

        client = openai.OpenAI(
            api_key=Config.OPENROUTER_API_KEY,
            base_url=Config.OPENROUTER_BASE_URL,
        )
        console.print(f"  Enviando mensagem de teste para {Config.OPENROUTER_MODEL}...")
        resp = client.chat.completions.create(
            model=Config.OPENROUTER_MODEL,
            messages=[{"role": "user", "content": "Responda apenas com a palavra: OK"}],
            max_tokens=50,
            temperature=0.1,
        )
        choice = resp.choices[0].message
        # Alguns modelos (DeepSeek R1, etc.) retornam content=None e usam reasoning_content
        resposta = choice.content or getattr(choice, "reasoning_content", None) or ""
        resposta = resposta.strip() if resposta else ""
        if resposta:
            console.print(f"  Resposta recebida: '[green]{resposta[:80]}[/green]' — {PASSOU}")
            return True
        else:
            console.print(f"  {FALHOU}: resposta vazia (content=None, sem reasoning_content)")
            console.print(f"  [dim]Choices raw: {resp.choices[0]}[/dim]")
            return False
    except Exception as e:
        console.print(f"  {FALHOU}: {e}")
        return False


def main():
    console.print(Panel(
        "[bold cyan]Gaggia Blog Swarm — Teste de Integrações[/bold cyan]\n"
        "[dim]Verifica Config, Sheets, Drive e OpenRouter[/dim]",
        border_style="cyan",
    ))

    resultados = {
        "Config":      teste_config(),
        "Sheets":      teste_sheets(),
        "Drive":       teste_drive(),
        "OpenRouter":  teste_openrouter(),
    }

    console.print("\n[bold]--- Resumo ---[/bold]")
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Teste")
    table.add_column("Resultado")

    for nome, resultado in resultados.items():
        if resultado is True:
            status = PASSOU
        elif resultado is False:
            status = FALHOU
        else:
            status = PULADO
        table.add_row(nome, status)

    console.print(table)

    falhas = [k for k, v in resultados.items() if v is False]
    if falhas:
        console.print(f"\n[red]Corrija os itens com FALHOU antes de rodar o pipeline.[/red]")
        sys.exit(1)
    else:
        console.print(f"\n[green]Tudo OK — pode rodar o pipeline normalmente.[/green]")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()

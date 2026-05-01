"""
Limpa arquivos do Drive da service account para liberar cota.

Uso:
    python -X utf8 limpar_drive_service_account.py          # lista os arquivos
    python -X utf8 limpar_drive_service_account.py --deletar # deleta tudo
"""
import os
import sys
import json
from dotenv import load_dotenv

load_dotenv()


def conectar():
    from googleapiclient.discovery import build
    from google.oauth2.service_account import Credentials

    creds_path = os.getenv("GOOGLE_SHEETS_CREDENTIALS", "")
    scopes = ["https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_file(creds_path, scopes=scopes)
    return build("drive", "v3", credentials=creds)


def listar_arquivos(drive, incluir_lixeira=False):
    arquivos = []
    page_token = None
    q = "'me' in owners" if not incluir_lixeira else "'me' in owners and trashed=true"
    while True:
        resp = drive.files().list(
            q=q,
            fields="nextPageToken, files(id, name, mimeType, size, trashed)",
            pageSize=100,
            pageToken=page_token,
        ).execute()
        arquivos.extend(resp.get("files", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return arquivos


def formatar_tamanho(bytes_str):
    try:
        b = int(bytes_str)
        for unit in ["B", "KB", "MB", "GB"]:
            if b < 1024:
                return f"{b:.1f} {unit}"
            b /= 1024
        return f"{b:.1f} TB"
    except (TypeError, ValueError):
        return "—"


def main():
    deletar = "--deletar" in sys.argv

    print("Conectando ao Drive da service account...")
    drive = conectar()

    # ── Arquivos normais ──────────────────────────────────────
    print("Listando arquivos ativos...\n")
    arquivos = listar_arquivos(drive, incluir_lixeira=False)

    if arquivos:
        total_bytes = 0
        print(f"{'Tamanho':>10}  Nome")
        print("-" * 70)
        for f in arquivos:
            tamanho = f.get("size", "0")
            total_bytes += int(tamanho) if tamanho else 0
            print(f"{formatar_tamanho(tamanho):>10}  {f['name'][:60]}")
        print("-" * 70)
        print(f"Total: {len(arquivos)} arquivo(s) — {formatar_tamanho(str(total_bytes))}\n")
    else:
        print("  Nenhum arquivo ativo.\n")

    # ── Lixeira ───────────────────────────────────────────────
    print("Listando lixeira...\n")
    lixeira = listar_arquivos(drive, incluir_lixeira=True)

    if lixeira:
        total_lixo = 0
        print(f"{'Tamanho':>10}  Nome")
        print("-" * 70)
        for f in lixeira:
            tamanho = f.get("size", "0")
            total_lixo += int(tamanho) if tamanho else 0
            print(f"{formatar_tamanho(tamanho):>10}  {f['name'][:60]}")
        print("-" * 70)
        print(f"Lixeira: {len(lixeira)} arquivo(s) — {formatar_tamanho(str(total_lixo))}\n")
        print(">>> Esses arquivos contam contra a cota mesmo na lixeira! <<<\n")
    else:
        print("  Lixeira vazia.\n")

    if not arquivos and not lixeira:
        print("Drive completamente vazio.")
        print("Se a cota ainda está cheia, pode ser quota do projeto no Google Cloud")
        print("ou demora do Google em atualizar o índice após deleções recentes.")
        return

    if not deletar:
        print("Para deletar tudo (ativos + lixeira) e liberar espaço:")
        print("  python -X utf8 limpar_drive_service_account.py --deletar")
        return

    todos = arquivos + [f for f in lixeira if f not in arquivos]
    print(f"Deletando {len(todos)} arquivo(s)...")
    erros = 0
    for f in todos:
        try:
            drive.files().delete(fileId=f["id"]).execute()
            print(f"  Deletado: {f['name'][:60]}")
        except Exception as e:
            print(f"  ERRO: {f['name'][:40]}: {e}")
            erros += 1

    # Esvazia lixeira também
    try:
        drive.files().emptyTrash().execute()
        print("  Lixeira esvaziada.")
    except Exception as e:
        print(f"  ERRO ao esvaziar lixeira: {e}")

    print(f"\nConcluído. {len(todos) - erros} deletado(s), {erros} erro(s).")
    if erros == 0:
        print("Drive limpo! Rode o test_integrations.py novamente.")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()

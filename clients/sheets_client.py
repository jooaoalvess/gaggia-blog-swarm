"""
SheetsClient — integra calendário editorial e posts com Google Sheets.

Abas:
  - "Calendário Editorial": controle da fila mensal de posts
  - "Posts": registro de posts publicados com metadados completos

Requer:
  - GOOGLE_SHEETS_CREDENTIALS: caminho para o JSON do service account
  - GOOGLE_SHEETS_ID: ID da planilha (encontrado na URL do Google Sheets)
  - Planilha compartilhada como Editor com o client_email do service account
"""
import json
import os
from datetime import datetime
from typing import Optional

# ── Cabeçalhos ────────────────────────────────────────────────

CALENDAR_HEADERS = [
    "data_prevista", "tema", "contexto", "referências", "status", "notas"
]

# Coluna A (ID) é automática — não escrevemos nela.
# Estrutura real da planilha a partir da coluna B:
POST_HEADERS = [
    "Temas", "URL", "Título do Post", "URL Slug", "Meta Description",
    "Keyword Principal", "Categoria", "Status", "Data Criação",
    "Data Publicação", "Autor", "Qtd Links", "Observações",
]

STATUS_VALIDOS = {
    "pendente", "aprovado", "reprovado", "em_producao", "publicado", "erro"
}

ABA_CALENDARIO = "Calendário Editorial"
ABA_POSTS      = "Posts"


class SheetsClient:
    """Wrapper sobre gspread com suporte a duas abas: Calendário e Posts."""

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        credentials_json: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ):
        self.credentials_path = credentials_path or os.getenv("GOOGLE_SHEETS_CREDENTIALS", "")
        self.credentials_json = credentials_json or os.getenv("GOOGLE_SHEETS_CREDENTIALS_JSON", "")
        self.spreadsheet_id   = spreadsheet_id   or os.getenv("GOOGLE_SHEETS_ID", "")
        self._gc = None
        self._sh = None

    # ── Infra ─────────────────────────────────────────────────

    @property
    def enabled(self) -> bool:
        return bool(self.spreadsheet_id and (self.credentials_path or self.credentials_json))

    def _connect(self):
        if self._sh is not None:
            return self._sh
        if not self.enabled:
            raise RuntimeError(
                "SheetsClient não configurado. Defina GOOGLE_SHEETS_ID e "
                "GOOGLE_SHEETS_CREDENTIALS no .env."
            )
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]
        if self.credentials_json:
            info = json.loads(self.credentials_json)
            creds = Credentials.from_service_account_info(info, scopes=scopes)
        else:
            creds = Credentials.from_service_account_file(self.credentials_path, scopes=scopes)

        self._gc = gspread.authorize(creds)
        self._sh = self._gc.open_by_key(self.spreadsheet_id)
        return self._sh

    def _worksheet_calendario(self):
        """Retorna (criando se necessário) a aba Calendário Editorial."""
        sh = self._connect()
        try:
            ws = sh.worksheet(ABA_CALENDARIO)
        except Exception:
            ws = sh.add_worksheet(title=ABA_CALENDARIO, rows=500, cols=len(CALENDAR_HEADERS))
            ws.append_row(CALENDAR_HEADERS, value_input_option="USER_ENTERED")
            return ws
        first = ws.row_values(1)
        if [h.strip().lower() for h in first] != [h.lower() for h in CALENDAR_HEADERS]:
            ws.insert_row(CALENDAR_HEADERS, index=1, value_input_option="USER_ENTERED")
        return ws

    def _worksheet_posts(self):
        """Retorna (criando se necessário) a aba Posts."""
        sh = self._connect()
        try:
            ws = sh.worksheet(ABA_POSTS)
        except Exception:
            # Cria com colunas suficientes (A=auto + POST_HEADERS)
            ws = sh.add_worksheet(title=ABA_POSTS, rows=1000, cols=len(POST_HEADERS) + 1)
            # Cabeçalho começa na coluna B (A é ID automático)
            ws.update("B1", [POST_HEADERS], value_input_option="USER_ENTERED")
        return ws

    # ── Calendário Editorial ──────────────────────────────────

    def exportar_calendario(self, posts: list[dict], aba: str = ABA_CALENDARIO) -> int:
        """Insere posts na aba Calendário com status 'pendente'. Evita duplicatas."""
        ws = self._worksheet_calendario()
        existentes = {r.get("tema", "").strip() for r in ws.get_all_records()}
        novos = []
        for p in posts:
            tema = (p.get("tema") or p.get("receita") or "").strip()
            if not tema or tema in existentes:
                continue
            novos.append([
                p.get("data_prevista", ""),
                tema,
                p.get("contexto", ""),
                p.get("justificativa", ""),   # usado como referência inicial
                "pendente",
                "",
            ])
        if novos:
            ws.append_rows(novos, value_input_option="USER_ENTERED")
        return len(novos)

    def ler_aprovados(self) -> list[dict]:
        """Retorna todos os itens com status 'aprovado' do Calendário Editorial."""
        ws = self._worksheet_calendario()
        rows = ws.get_all_records()
        return [
            {
                "linha":         idx + 2,
                "data_prevista": r.get("data_prevista", ""),
                "tema":          r.get("tema", ""),
                "contexto":      r.get("contexto", ""),
                "referencias":   r.get("referências", ""),
                "status":        r.get("status", ""),
                "notas":         r.get("notas", ""),
            }
            for idx, r in enumerate(rows)
            if str(r.get("status", "")).strip().lower() == "aprovado"
        ]

    def atualizar_status_calendario(
        self,
        tema: str,
        status: str,
        notas: str = "",
    ) -> bool:
        """Atualiza o status de um item no Calendário Editorial."""
        if status not in STATUS_VALIDOS:
            raise ValueError(f"Status inválido: {status}. Use: {sorted(STATUS_VALIDOS)}")
        ws = self._worksheet_calendario()
        rows = ws.get_all_records()
        col_status = CALENDAR_HEADERS.index("status") + 1
        col_notas  = CALENDAR_HEADERS.index("notas") + 1
        for idx, r in enumerate(rows):
            if (r.get("tema") or "").strip() == tema.strip():
                linha = idx + 2
                ws.update_cell(linha, col_status, status)
                if notas:
                    ws.update_cell(linha, col_notas, notas)
                return True
        return False

    def marcar_em_producao(self, tema: str) -> bool:
        return self.atualizar_status_calendario(tema, "em_producao")

    def marcar_erro_calendario(self, tema: str, erro: str) -> bool:
        return self.atualizar_status_calendario(tema, "erro", notas=erro[:200])

    # ── Aba Posts ─────────────────────────────────────────────

    def registrar_post(
        self,
        tema: str = "",
        url_publicada: str = "",
        titulo: str = "",
        slug: str = "",
        meta_description: str = "",
        keyword_principal: str = "",
        categoria: str = "",
        status: str = "publicado",
        data_publicacao: str = "",
        autor: str = "",
        qtd_links: int = 0,
        observacoes: str = "",
    ) -> bool:
        """
        Insere uma linha na aba Posts a partir da coluna B.
        Coluna A (ID) é automática — não é tocada.
        Ordem: Temas | URL | Título do Post | URL Slug | Meta Description |
               Keyword Principal | Categoria | Status | Data Criação |
               Data Publicação | Autor | Qtd Links | Observações
        """
        ws = self._worksheet_posts()
        data_criacao = datetime.now().strftime("%Y-%m-%d")
        linha = [
            tema,
            url_publicada,
            titulo,
            slug,
            meta_description,
            keyword_principal,
            categoria,
            status,
            data_criacao,
            data_publicacao or data_criacao,
            autor,
            str(qtd_links),
            observacoes,
        ]
        # Coluna A vazia → ID automático da planilha cuida disso
        ws.append_row([""] + linha, value_input_option="USER_ENTERED")
        return True

    def atualizar_status_post(
        self,
        slug: str,
        status: str,
        data_publicacao: str = "",
        observacoes: str = "",
    ) -> bool:
        """Atualiza status de um post na aba Posts buscando pelo slug."""
        if status not in STATUS_VALIDOS:
            raise ValueError(f"Status inválido: {status}.")
        ws = self._worksheet_posts()
        # Cabeçalho está na linha 1 a partir de B, dados a partir da linha 2
        all_values = ws.get_all_values()
        if len(all_values) < 2:
            return False
        # Encontra índice da coluna "URL Slug" (coluna B = índice 1 nas listas)
        header_row = all_values[0]
        try:
            slug_col = header_row.index("URL Slug")   # posição na lista (0-based)
            status_col = header_row.index("Status")
        except ValueError:
            return False
        for i, row in enumerate(all_values[1:], start=2):
            if len(row) > slug_col and row[slug_col].strip() == slug.strip():
                ws.update_cell(i, status_col + 1, status)
                if data_publicacao:
                    try:
                        pub_col = header_row.index("Data Publicação")
                        ws.update_cell(i, pub_col + 1, data_publicacao)
                    except ValueError:
                        pass
                if observacoes:
                    try:
                        obs_col = header_row.index("Observações")
                        ws.update_cell(i, obs_col + 1, observacoes)
                    except ValueError:
                        pass
                return True
        return False

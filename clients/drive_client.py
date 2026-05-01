"""
DriveClient — cria Google Docs no Drive para revisão editorial de posts.

Requer:
  - GOOGLE_SHEETS_CREDENTIALS: caminho para o JSON do service account
    (o mesmo usado pelo SheetsClient)
  - GOOGLE_DRIVE_FOLDER_ID: ID da pasta no Drive onde os Docs serão criados

Dependências:
  pip install google-api-python-client google-auth

Nota técnica:
  Service accounts não podem criar arquivos diretamente em pastas do "Meu Drive"
  pessoal de outro usuário usando o campo `parents` no create. A solução é criar
  o doc sem parent (vai para o Drive da service account) e depois mover para a
  pasta de destino via addParents — operação que funciona com permissão Editor.
"""
import json
import os
from typing import Optional


class DriveClient:
    """Cria Google Docs no Drive para revisão de posts antes da publicação."""

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        credentials_json: Optional[str] = None,
        folder_id: Optional[str] = None,
    ):
        self.credentials_path = credentials_path or os.getenv("GOOGLE_SHEETS_CREDENTIALS", "")
        self.credentials_json = credentials_json or os.getenv("GOOGLE_SHEETS_CREDENTIALS_JSON", "")
        self.folder_id = folder_id or os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")
        self._drive = None
        self._docs = None

    @property
    def enabled(self) -> bool:
        return bool(self.folder_id and (self.credentials_path or self.credentials_json))

    def _connect(self):
        if self._drive is not None:
            return
        try:
            from googleapiclient.discovery import build
        except ImportError:
            raise RuntimeError(
                "google-api-python-client não instalado. Execute: "
                "pip install google-api-python-client"
            )
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/documents",
        ]
        if self.credentials_json:
            info = json.loads(self.credentials_json)
            creds = Credentials.from_service_account_info(info, scopes=scopes)
        else:
            creds = Credentials.from_service_account_file(self.credentials_path, scopes=scopes)

        self._drive = build("drive", "v3", credentials=creds)
        self._docs = build("docs", "v1", credentials=creds)

    def criar_doc(self, titulo: str, conteudo: str) -> str:
        """
        Cria um Google Doc na pasta configurada e insere o conteúdo do post.
        Retorna a URL de edição do documento.

        Estratégia de dois passos para contornar limitação de service accounts
        em pastas pessoais do Google Drive:
          1. Cria o doc sem parent (Drive da service account)
          2. Move para a pasta de destino via addParents
        """
        self._connect()

        import logging
        log = logging.getLogger("DriveClient")

        # 1. Cria o Doc sem parent
        log.debug("Passo 1: criando doc sem parent...")
        print("  [Drive] Passo 1: criando doc sem parent...")
        doc = self._drive.files().create(
            body={
                "name": titulo,
                "mimeType": "application/vnd.google-apps.document",
            },
            fields="id",
        ).execute()
        doc_id = doc.get("id")
        print(f"  [Drive] Doc criado: {doc_id}")

        # 2. Move para a pasta de destino
        print(f"  [Drive] Passo 2: movendo para pasta {self.folder_id}...")
        self._drive.files().update(
            fileId=doc_id,
            addParents=self.folder_id,
            removeParents="root",
            fields="id,parents",
        ).execute()
        print("  [Drive] Movido com sucesso.")

        # 3. Insere o conteúdo via Docs API
        print("  [Drive] Passo 3: inserindo conteúdo...")
        self._docs.documents().batchUpdate(
            documentId=doc_id,
            body={
                "requests": [
                    {
                        "insertText": {
                            "location": {"index": 1},
                            "text": conteudo[:1_000_000],
                        }
                    }
                ]
            },
        ).execute()
        print("  [Drive] Conteúdo inserido.")

        return f"https://docs.google.com/document/d/{doc_id}/edit"

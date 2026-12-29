"""Registro de middlewares FastAPI.

Centraliza a configuração de middlewares para manter create_app() limpo.
Adicione novos middlewares aqui: autenticação, rate limiting, request ID, etc.
A ordem de registro importa: middlewares são executados de baixo para cima
(o último registrado é o primeiro a processar a requisição).
"""

from collections.abc import Sequence

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from restaurant_hub.shared.infrastructure.http.credential_no_store import (
    CredentialNoStoreMiddleware,
)


def register_middlewares(app: FastAPI, *, cors_allowed_origins: Sequence[str]) -> None:
    """Registra todos os middlewares na aplicação FastAPI.

    Configuração atual:
    - CORS: só as origens de `CORS_ALLOWED_ORIGINS` (issue #329, ADR 0.0.0033).
      Sem `allow_credentials`: o token viaja no cabeçalho `Authorization`, que não
      depende dele; quem passar a usar cookie precisa ligá-lo. `Retry-After` é exposto
      porque a SPA de outra origem precisa lê-lo no 429 para dizer quanto esperar.
    - Sem cache para resposta com credencial: `Cache-Control: no-store` e
      `Pragma: no-cache` em toda rota cujo schema de resposta marca um campo como
      credencial (`credential_no_store.py`, issue #61). A ordem em relação ao CORS
      não importa: os dois só acrescentam cabeçalhos, e nenhum lê os do outro.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Retry-After"],
    )
    app.add_middleware(CredentialNoStoreMiddleware)

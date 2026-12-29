"""Adapter HTTP de entrada do BC hub, na forma dos outros BCs.

Pydantic só em `schemas.py`; o mapa exceção → status em `error_handlers.py`; validação de
identificador e provedores em `dependencies.py`; a rota em `router.py`. Nada aqui decide acesso:
quem autoriza é o use case, pelo port `AccessGuard`.
"""

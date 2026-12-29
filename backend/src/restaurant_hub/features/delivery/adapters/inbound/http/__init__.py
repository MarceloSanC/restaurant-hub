"""Adapter HTTP de entrada do BC delivery, na forma dos outros BCs.

Pydantic só em `schemas.py`; o mapa exceção → status em `error_handlers.py`; validação de
identificador e provedores em `dependencies.py`; as rotas da equipe em `router.py`, e as do
entregador, sem login, em `courier_router.py`. Nada aqui decide acesso: a rota da equipe autoriza
pelo port `AccessGuard`, e o use case autoriza de novo; a do entregador só o use case resolve.
"""

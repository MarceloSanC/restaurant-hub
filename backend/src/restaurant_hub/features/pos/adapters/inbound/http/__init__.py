"""Adapter HTTP de entrada do BC pos, na forma dos outros BCs.

Pydantic só em `schemas.py`; o mapa exceção → status em `error_handlers.py`; validação de
identificador, provedores e a leitura do corpo em `dependencies.py`; as rotas em `router.py`. Nada
aqui decide acesso: a rota autoriza pelo port `AccessGuard`, e o use case autoriza de novo.
"""

"""Adapter HTTP de entrada do BC inventory, na forma dos de staff e de scheduling.

Pydantic só em `schemas.py`; o mapa exceção → status em `error_handlers.py`; validação de
identificador e provedores em `dependencies.py`; as rotas em `router.py`. Nada aqui decide
acesso: a rota autoriza pelo port `AccessGuard`, e o use case autoriza de novo.
"""

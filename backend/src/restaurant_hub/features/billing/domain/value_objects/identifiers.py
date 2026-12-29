"""Identificador tipado do BC billing, próprio do BC.

`TenantId` nomeia o restaurante, que é de identity: o valor atravessa a fronteira como texto
opaco e cada BC tipa o seu (contrato `bc-independence`). A assinatura não tem id próprio: é uma
por restaurante.
"""

from typing import NewType

TenantId = NewType("TenantId", str)

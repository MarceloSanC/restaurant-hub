"""Identificadores do BC hub — todos de outros BCs, strings opacas aqui (ADR 3.3.0002)."""

from typing import NewType

TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)
EmployeeId = NewType("EmployeeId", str)

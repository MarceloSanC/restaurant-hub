"""Identificadores tipados do BC timeclock.

`NewType` sobre `str`, próprios do BC: ids de staff, identity e scheduling atravessam a
fronteira como texto opaco, e cada BC tipa os seus (contrato `bc-independence`).
`PersonRef` é o código opaco da pessoa no relógio, **nunca** o CPF (ADR 7.1.0001 §Decision 6).
"""

from typing import NewType

TenantId = NewType("TenantId", str)
UnitId = NewType("UnitId", str)
EmployeeId = NewType("EmployeeId", str)
JobFunctionId = NewType("JobFunctionId", str)
AssignmentId = NewType("AssignmentId", str)
ClockSourceId = NewType("ClockSourceId", str)
PersonRef = NewType("PersonRef", str)

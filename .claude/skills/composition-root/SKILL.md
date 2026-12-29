---
name: composition-root
description: Where to inject dependencies, avoid global singletons, keep wiring centralized. Load on Stages that add wiring (composition root, DI, use case factories).
metadata:
  status: draft
  applies_when:
    camada_alvo: [shared/infrastructure]
    fase: [any]
---

# Composition Root

## Principle

**One single place** instantiates concrete implementations and wires
ports to adapters. In this repo it is split by bounded context
(ADR 0.0.0042, `docs/LAYOUT.md` §6): `composition/<module>.py` holds every
`PostgresUserRepository(...)` and `Argon2PasswordHasher()` of that module,
and `composition_root.py` calls the modules in an explicit order.

The rest of the code receives instances via constructor (manual DI) or
`Depends()` (FastAPI).

## Why

- Swapping an implementation (Postgres → in-memory for tests) changes 1 file.
- No `import` of an adapter inside a use case or domain.
- Lifecycle and configuration are visible in one place.

## Structure

```
src/restaurant_hub/
├── composition_root.py    # assembly point: order, facades passed between modules
├── composition/
│   ├── common.py          # settings, engine, clock, ids, e-mail: wired once
│   └── <module>.py        # only file that imports features.<module>.adapters
└── features/<module>/
```

```python
# composition/catalog.py
def wire_catalog(
    common: Common, identity: IdentityFacades, *, pos_catalog: PosProductFacade
) -> CatalogModule:
    products = PostgresProductRepository(common.engine)
    ...

# composition_root.py
pos = wire_pos(common, shared)
catalog = wire_catalog(common, shared, pos_catalog=pos.products)
```

## New module

1. `composition/<module>.py`: the `<Module>Dependencies` container (use cases
   and the guard, never a repository), `wire_<module>`, `wire_<module>_http`
   and, for a scheduled job, `wire_<module>_command`.
2. `composition_root.py`: the field in `ApplicationDependencies`, the call in
   `wire_dependencies` (after the modules it reads) and the line in
   `build_http_wiring`, at the end of the blocks.

## DO

- One wiring file per BC; what a BC reads from another arrives as a
  parameter, as the owner's `application/facade.py` (ADR 0.0.0034), built
  by the owner over the same repositories its routes use.
- Simple functions: receive `Common` and the facades, return the
  container.
- Reach use cases in a route through its `_get_*` provider, bound in
  `wire_<module>_http`.

## DON'T

- Don't import an adapter inside a use case or router, nor the adapters of
  one BC in the wiring file of another (`check_layout.py` rule 6 and the
  `adapters-wired-by-composition` contract fail it).
- Don't use a global singleton Session or repository.
- Don't create a "magic" container (DI framework with auto-wiring) —
  manual DI in Python is simple and explicit.
- Don't make the composition root conditional inside a use case ("if
  prod, use X; if dev, use Y") — that's the composition root's
  responsibility.

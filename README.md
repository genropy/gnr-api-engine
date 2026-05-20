# gnr-api-engine

Application-level facade for introspection and JSON-safe read access
to a GenroPy database. Designed for consumption by HTTP/RPC endpoints,
CLI tools and external integrations.

```python
from gnr.api_engine import ApiEngine

engine = ApiEngine('my_instance')          # or ApiEngine(my_app)
engine.package_names()                      # ['adm', 'invc', 'sys']
engine.table_names()                        # full list
engine.table_names('invc')                  # filtered by package
engine.table_schema('invc.invoice')         # relation tree
engine.table_columns('invc.invoice')        # flat per-column typing
engine.openapi_schema('invc.invoice')       # OpenAPI schema (read+write)
engine.run_query('invc.invoice',
                 columns='$id,$total',
                 where='$total > :t',
                 sqlparams={'t': 100},
                 limit=10)                  # JSON-safe envelope
```

## Surface

- **Enumeration**: `package_names`, `table_names(target=None)`
- **Relation-tree schema**: `table_schema(target, depth, relations_only)`
- **Per-column typing**: `table_columns(target)` — `dtype`,
  `python_type`, `openapi_type`, `openapi_format`, `nullable`,
  `pkey`, `fkey`, `size`, etc.
- **OpenAPI schema synthesis**: `openapi_schema(target, readonly)` —
  opt-in via `openapi=True` on table/package, opt-out per column via
  `openapi=False`, read-only per column via `openapi='R'`. System
  columns (`__` prefix) are never writable; `pycolumn` never appears.
- **Query execution**: `run_query(table, ...)` — JSON-safe envelope
  `{rows, rowcount, truncated, elapsed_ms, error}`, configurable
  safety cap `max_rows`.

Targets across the introspection methods are uniformly polymorphic:
`None` (entire db), package name, table fullname, or list of either.
Output is always wrapped as `{table_fullname: ...}`.

## Installation

```bash
pip install -e .
```

### A note on the `gnr` namespace

This package places its module at `gnr.api_engine` (PEP 420 namespace
layout under `src/gnr/`). The dependency `genropy` ships `gnr` as a
**regular** package (with its own `gnr/__init__.py`), which means
Python's import machinery does not automatically merge the two
locations. The practical consequences:

- `import gnr.api_engine` succeeds when our subpackage's parent
  directory has been added to `gnr.__path__` after gnrpy is loaded.
  The test suite does this bridging explicitly (see `tests/conftest.py`).
- At runtime, the recommended approach is to install the wheel into
  the same site-packages as `genropy` so the subpackage lives
  physically next to gnrpy's `gnr/`, or to perform the same
  `gnr.__path__` bridging in your application bootstrap.

## Tests

The test suite uses the `test_invoice` project that ships with the
genropy source tree. Point the suite at a genropy checkout via:

```bash
GENRO_REPO=/path/to/genropy pytest
```

Alternatively place this package next to a sibling `genro` directory
(the suite auto-discovers `../genro`).

## License

LGPL-2.1-or-later (same license as genropy).

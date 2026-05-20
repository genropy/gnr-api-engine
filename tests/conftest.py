"""Shared fixtures for gnr.api_engine tests.

Builds a populated SQLite copy of the ``test_invoice`` project that
ships with the genropy repository. Because this package lives outside
the genropy source tree, the conftest must:

1. Locate a genropy checkout on disk.
2. Bridge our ``src/gnr/api_engine`` subpackage into gnrpy's regular
   ``gnr`` package by extending ``gnr.__path__``. This is required
   because gnrpy ships ``gnr/__init__.py`` (regular package) — when
   it is imported first, ``gnr.__file__`` resolves to gnrpy's source
   tree (gnrpy code depends on this) and ``gnr.__path__`` lists only
   gnrpy's directory. We append our directory after gnrpy is loaded
   so ``import gnr.api_engine`` succeeds without breaking gnrpy's
   ``getGenroRoot()``.

Resolution order for the genropy checkout:

1. ``GENRO_REPO`` env var — absolute path to a genropy checkout.
2. ``../genro`` — sibling checkout next to this package's root.

If neither resolves to a directory containing
``projects/test_invoice/data/export``, every test in this directory is
skipped with a clear reason.

The CSV-import block mirrors ``gnrpy/tests/sql/conftest.py`` from
genropy; it is intentionally duplicated to keep the package
dependency-free at test discovery time.
"""

import csv
import os
import shutil
import sys
import tempfile

import pytest


def _locate_genro_repo():
    """Return the path to a genropy checkout, or None if not found."""
    env = os.environ.get('GENRO_REPO')
    if env and os.path.isdir(env):
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    sibling = os.path.abspath(os.path.join(here, '..', '..', 'genro'))
    if os.path.isdir(sibling):
        return sibling
    return None


GENRO_REPO = _locate_genro_repo()


def _csv_dir():
    if GENRO_REPO is None:
        return None
    return os.path.join(
        GENRO_REPO, 'projects', 'test_invoice', 'data', 'export')


_CSV_DIR = _csv_dir()
_REPO_OK = GENRO_REPO is not None and os.path.isdir(_CSV_DIR or '')


def _bridge_subpackage_into_gnrpy():
    """Make ``gnr.api_engine`` reachable through gnrpy's regular
    ``gnr`` package.

    Importing ``gnr`` (gnrpy) first establishes ``gnr.__file__`` and
    ``gnr.__path__`` correctly for gnrpy's runtime helpers. Appending
    our subpackage's parent to that path lets ``import gnr.api_engine``
    find this package's ``gnr/api_engine/`` directory without disturbing
    gnrpy's own resolution.
    """
    import gnr  # gnrpy
    our_gnr_dir = os.path.abspath(os.path.join(
        os.path.dirname(__file__), '..', 'src', 'gnr'))
    if our_gnr_dir not in list(gnr.__path__):
        gnr.__path__.append(our_gnr_dir)


if not _REPO_OK:
    collect_ignore_glob = ['test_*.py']

    def pytest_collection_modifyitems(config, items):
        skip = pytest.mark.skip(
            reason='genropy repo not found — set GENRO_REPO to a checkout '
                   'containing projects/test_invoice/data/export, or place '
                   'this package next to a sibling "genro" directory.')
        for item in items:
            item.add_marker(skip)
else:
    # Make gnrpy's `core.common.BaseGnrTest` importable. The class lives
    # at <genro>/gnrpy/tests/core/common.py and is loaded by sibling
    # tests as `from core.common import BaseGnrTest` (gnrpy/tests/ on
    # sys.path).
    _gnrpy_tests_root = os.path.join(GENRO_REPO, 'gnrpy', 'tests')
    if _gnrpy_tests_root not in sys.path:
        sys.path.insert(0, _gnrpy_tests_root)
    _bridge_subpackage_into_gnrpy()


@pytest.fixture(scope="module", autouse=True)
def sqlite_temp_dir():
    tmpdir = tempfile.mkdtemp()
    try:
        yield tmpdir
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def setup_module(module):
    from core.common import BaseGnrTest
    BaseGnrTest.setup_class()


def teardown_module(module):
    from core.common import BaseGnrTest
    BaseGnrTest.teardown_class()


# Tables in FK-safe import order.
# 'user' belongs to the 'adm' package (schema adm on PG, prefix adm_ on SQLite).
IMPORT_TABLES = [
    ('invc', 'region'),
    ('invc', 'state'),
    ('invc', 'customer_type'),
    ('invc', 'vat_type'),
    ('invc', 'payment_type'),
    ('invc', 'postcode'),
    ('invc', 'product_type'),
    ('invc', 'product'),
    ('invc', 'customer'),
    ('invc', 'staff_role'),
    ('adm', 'user'),
    ('invc', 'staff'),
    ('invc', 'discount_tier'),
    ('invc', 'price_year'),
    ('invc', 'price_year_note'),
    ('invc', 'invoice'),
    ('invc', 'invoice_row'),
    ('invc', 'invoice_note'),
]

SKIP_COLUMNS = {'pkey'}


def _import_csv_data(db):
    """Import all CSV files into the database using raw SQL."""
    impl = db.implementation
    conn = db.adapter.connection()
    cur = conn.cursor()

    for pkg, table in IMPORT_TABLES:
        fpath = os.path.join(_CSV_DIR, '%s.csv' % table)
        if not os.path.isfile(fpath):
            continue

        if impl == 'sqlite':
            tname = '%s_%s' % (pkg, table)
        else:
            tname = '%s.%s_%s' % (pkg, pkg, table)

        with open(fpath, 'r', newline='') as f:
            reader = csv.DictReader(f)
            columns = [c for c in reader.fieldnames if c not in SKIP_COLUMNS]
            cols_str = ','.join(columns)

            if impl == 'sqlite':
                placeholders = ','.join([':%s' % c for c in columns])
            else:
                placeholders = ','.join(['%%(%s)s' % c for c in columns])

            sql = 'INSERT INTO %s (%s) VALUES (%s)' % (
                tname, cols_str, placeholders)
            batch = []
            for row in reader:
                record = {c: (None if row[c] == '' else row[c]) for c in columns}
                batch.append(record)
                if len(batch) >= 1000:
                    cur.executemany(sql, batch)
                    batch = []
            if batch:
                cur.executemany(sql, batch)

    conn.commit()
    cur.close()


@pytest.fixture(scope='module')
def db_sqlite(sqlite_temp_dir):
    from gnr.app.gnrapp import GnrApp
    app = GnrApp('test_invoice', db_attrs=dict(
        implementation='sqlite',
        dbname=os.path.join(sqlite_temp_dir, 'testing'),
    ))
    app.db.model.check(applyChanges=True)
    _import_csv_data(app.db)
    return app.db

"""Read-only access to the warehouse. Three independent layers: SQL validation, a read-only
connection, and DuckDB with external access disabled and configuration locked."""
import os, threading
import duckdb, sqlglot, yaml
from sqlglot import exp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEM = yaml.safe_load(open(os.path.join(ROOT, "semantic/metrics.yml")))
ALLOWED = set(SEM["tables_exposed"])
WAREHOUSE = os.environ.get("WAREHOUSE", os.path.join(ROOT, "warehouse.duckdb"))
_con = duckdb.connect(WAREHOUSE, read_only=True, config={"enable_external_access": False, "memory_limit": os.environ.get("DUCKDB_MEMORY", "300MB"), "threads": 2})
_con.execute("SET lock_configuration = true")
_lock = threading.Lock()

class UnsafeSQL(ValueError):
    pass

def validate(sql):
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except Exception as e:
        raise UnsafeSQL(f"Could not parse SQL: {e}")
    if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.Union)):
        raise UnsafeSQL("Only a single SELECT statement is allowed.")
    tree = statements[0]
    banned = (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command, exp.Into)
    if any(isinstance(n, banned) for n in tree.walk()):
        raise UnsafeSQL("Write or command statements are not allowed.")
    ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        if not t.name or t.db or t.catalog or (t.name not in ALLOWED and t.name not in ctes):
            raise UnsafeSQL(f"Table not allowed: {t.sql()}")
    for fn in tree.find_all(exp.Anonymous):
        name = str(fn.this).lower()
        if name.startswith(("read_", "pragma_", "duckdb_")) or name in {"glob", "getenv", "sniff_csv", "query", "query_table"}:
            raise UnsafeSQL(f"Function not allowed: {name}")
    return sql

def query(sql, params=None, limit=200, timeout=15):
    """Run a validated SELECT. Returns (columns, rows)."""
    validate(sql)
    with _lock:
        cur = _con.cursor()
        timer = threading.Timer(timeout, cur.interrupt); timer.start()
        try:
            cur.execute(sql, params or [])
            cols = [d[0] for d in cur.description]
            return cols, cur.fetchmany(limit)
        finally:
            timer.cancel(); cur.close()

def records(sql, params=None, limit=1000):
    cols, rows = query(sql, params, limit)
    return [dict(zip(cols, r)) for r in rows]

"""Database access. Each app role has its own MySQL account and connection pool."""
import os
from contextlib import contextmanager
from datetime import date, datetime

from mysql.connector import pooling

_pools = {}

MESSAGES = {
    1062: "This entry already exists.",
    1451: "This entry is used elsewhere, so it cannot be deleted.",
    1452: "The selected item no longer exists.",
    3819: "One of the values is outside the allowed range.",
    1048: "A required value is missing.",
    1264: "One of the values is outside the allowed range.",
    1265: "One of the values is not in the allowed list.",
    1406: "One of the values is too long.",
}


class InputError(ValueError):
    """A form value the user can correct."""


def local_offset():
    """This computer's UTC offset, so curdate() in MySQL and today's date agree."""
    offset = datetime.now().astimezone().strftime("%z")
    return f"{offset[:3]}:{offset[3:]}"


@contextmanager
def connection(role):
    if role not in _pools:
        _pools[role] = pooling.MySQLConnectionPool(
            pool_name=f"satrack_{role}", pool_size=5, pool_reset_session=True, use_pure=True,
            host=os.environ["DB_HOST"], port=int(os.environ["DB_PORT"]), database="satrack",
            user=f"app_{role}", password=os.environ[f"APP_{role.upper()}_PASSWORD"],
            charset="utf8mb4", collation="utf8mb4_0900_ai_ci", time_zone=local_offset())
    conn = _pools[role].get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(role, sql, params=()):
    with connection(role) as conn, conn.cursor(dictionary=True, prepared=True) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def row(role, sql, params=()):
    found = rows(role, sql, params)
    return found[0] if found else None


def execute(role, sql, params=()):
    with connection(role) as conn, conn.cursor(prepared=True) as cur:
        cur.execute(sql, params)
        return cur.rowcount


def call(role, procedure, *args):
    """Call a stored procedure and return its arguments, OUT values included."""
    with connection(role) as conn, conn.cursor() as cur:
        return cur.callproc(procedure, args)


def friendly_message(error):
    if error.sqlstate == "45000":
        return error.msg
    return MESSAGES.get(error.errno)


# Form values ---------------------------------------------------------------

def text(form, name, label, required=True, limit=100):
    value = (form.get(name) or "").strip()
    if required and not value:
        raise InputError(f"{label} is required.")
    if len(value) > limit:
        raise InputError(f"{label} is too long.")
    return value or None


def number(form, name, label, low, high, required=True, step=1):
    value = (form.get(name) or "").strip()
    if not value and not required:
        return None
    try:
        result = int(value)
    except ValueError:
        raise InputError(f"{label} must be a whole number.") from None
    if not low <= result <= high or result % step:
        extra = f" in steps of {step}" if step > 1 else ""
        raise InputError(f"{label} must be from {low} to {high}{extra}.")
    return result


def day(form, name, label, required=True, future=False):
    value = (form.get(name) or "").strip()
    if not value and not required:
        return None
    try:
        result = date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{label} must be a date.") from None
    if not future and result > date.today():
        raise InputError(f"{label} cannot be in the future.")
    return result


def like(value):
    """Prefix pattern for LIKE, with the wildcard characters escaped."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"

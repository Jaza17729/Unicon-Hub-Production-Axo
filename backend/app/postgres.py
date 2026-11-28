"""Read adapters for the supplied proposal. No DDL, migrations or unsafe writes.

Full runtime remains gated: proposal cannot preserve current write contracts.
"""
from contextlib import contextmanager

from .catalog import adapt
from .auth import Identity
from .classrooms import Classroom, ClassroomMembership


class StorageUnavailable(RuntimeError):
    pass


class SchemaNotReady(RuntimeError):
    pass


WRITE_BLOCKERS = (
    "external identity mapping and permissions", "historical diagnostics and request replay",
    "practice sessions and ordered hint receipts", "per-user attempt uniqueness and original responses",
    "unique user/exercise rewards", "conceptual attempts and replay", "expiring revocable invitations",
    "assignment idempotency and versioned evidence",
)


class PostgresPool:
    def __init__(self, url, *, min_size=1, max_size=4, timeout=5):
        if not url: raise ValueError("Database connection is not configured")
        try:
            from psycopg_pool import ConnectionPool
            from psycopg.rows import dict_row
        except ImportError:
            raise StorageUnavailable("Install the declared PostgreSQL dependencies manually") from None
        self._pool = None
        try:
            self._pool = ConnectionPool(conninfo=url, min_size=min_size, max_size=max_size,
                timeout=timeout, open=False, kwargs={"row_factory": dict_row, "connect_timeout": 5,
                    "options": "-c statement_timeout=5000 -c lock_timeout=2000"})
            self._pool.open(wait=True, timeout=timeout)
        except Exception:
            if self._pool: self._pool.close()
            raise StorageUnavailable("PostgreSQL connection unavailable") from None

    @contextmanager
    def transaction(self, *, readonly=True):
        try:
            with self._pool.connection() as connection:
                with connection.transaction():
                    if readonly: connection.execute("SET TRANSACTION READ ONLY")
                    yield connection
        except (SchemaNotReady, ValueError):
            raise
        except Exception:
            # Never expose connection URLs, parameters or raw SQL errors.
            raise StorageUnavailable("PostgreSQL operation failed; transaction rolled back") from None

    def ready(self):
        try:
            with self.transaction() as connection:
                connection.execute("SELECT 1 AS ready").fetchone()
            return True
        except StorageUnavailable:
            return False

    def close(self):
        self._pool.close()

    def __enter__(self): return self
    def __exit__(self, *args): self.close()


class PostgresCatalogReader:
    """Read subset of Repository: not a practice repository."""
    def __init__(self, pool): self.pool = pool

    def exercises(self):
        with self.pool.transaction() as connection:
            rows = connection.execute("""SELECT id,skill_id,subject,difficulty,type,prompt,passage,
                evidence_paragraphs,options,answer_key,hints,explanation,source,tags
                FROM axo_exercises ORDER BY id""").fetchall()
        result = []
        for row in rows:
            item = {k:v for k,v in row.items() if v is not None}
            result.append(adapt(item))
        return tuple(result)


class PostgresUserReader:
    """Internal user lookup only; does NOT guess an external-sub mapping."""
    def __init__(self, pool): self.pool = pool

    def get(self, internal_id):
        with self.pool.transaction() as connection:
            return connection.execute("""SELECT user_id,role,display_name,institutional_alias,
                active_mascot,is_synthetic_demo FROM axo_users WHERE user_id=%s""", (internal_id,)).fetchone()


class PostgresClassroomReader:
    """Read subset of ClassroomRepository; invitation/mutation API is not supplied."""
    def __init__(self, pool): self.pool = pool

    @staticmethod
    def classroom(row):
        return Classroom(row["classroom_id"], row["teacher_user_id"], row["name"], "",
                         row["created_at"], row["student_capacity"])

    def list(self, identity: Identity):
        with self.pool.transaction() as connection:
            if identity.role == "teacher":
                rows = connection.execute("SELECT * FROM axo_classrooms WHERE teacher_user_id=%s ORDER BY classroom_id", (identity.internal_id,)).fetchall()
            elif identity.role == "student":
                rows = connection.execute("""SELECT c.* FROM axo_classrooms c JOIN axo_classroom_members m
                    ON m.classroom_id=c.classroom_id WHERE m.student_id=%s ORDER BY c.classroom_id""", (identity.internal_id,)).fetchall()
            else: return ()
        return tuple(self.classroom(row) for row in rows)

    def get(self, identity, classroom_id):
        return next((c for c in self.list(identity) if c.id == classroom_id), None)

    def students(self, owner_id, classroom_id):
        with self.pool.transaction() as connection:
            owned = connection.execute("SELECT classroom_id FROM axo_classrooms WHERE classroom_id=%s AND teacher_user_id=%s", (classroom_id,owner_id)).fetchone()
            if not owned: raise ValueError("Classroom not authorized")
            rows = connection.execute("SELECT classroom_id,student_id,joined_at FROM axo_classroom_members WHERE classroom_id=%s ORDER BY student_id", (classroom_id,)).fetchall()
        return tuple(ClassroomMembership(r["classroom_id"],r["student_id"],r["joined_at"]) for r in rows)


def require_complete_runtime():
    raise SchemaNotReady("PostgreSQL write contracts are not approved/available: " + "; ".join(WRITE_BLOCKERS))

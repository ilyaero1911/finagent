"""One-shot bootstrap. Only this process receives the database admin credential."""

import os

import psycopg
from psycopg import sql

with psycopg.connect(connect_timeout=8) as db:
    for role in ["reader", "writer"]:
        if not db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)
        ).fetchone():
            db.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
        db.execute(
            sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                sql.Identifier(role),
                sql.Literal(os.environ[role.upper() + "_PASSWORD"]),
            )
        )
    db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    db.execute("GRANT USAGE ON SCHEMA public TO reader,writer")
    db.execute("GRANT CREATE ON SCHEMA public TO writer")
    db.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE writer IN SCHEMA public GRANT SELECT ON TABLES TO reader"
    )
    db.execute("ALTER TABLE IF EXISTS statements OWNER TO writer")
    db.execute("ALTER VIEW IF EXISTS growth OWNER TO writer")
    db.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader")

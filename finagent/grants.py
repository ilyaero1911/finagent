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

from minio import Minio, MinioAdmin
from minio.credentials import StaticProvider

root = os.environ["MINIO_PASSWORD"]
client = Minio("objects:9000", access_key="finagent", secret_key=root)
if not client.bucket_exists("filings"):
    client.make_bucket("filings")
admin = MinioAdmin(
    endpoint="objects:9000", credentials=StaticProvider("finagent", root)
)
for name in ["reader", "writer"]:
    user = "finagent-" + name
    actions = ["s3:GetObject"]
    if name == "writer":
        actions += [
            "s3:PutObject",
            "s3:AbortMultipartUpload",
            "s3:ListMultipartUploadParts",
        ]
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            dict(
                Effect="Allow",
                Action=["s3:GetBucketLocation", "s3:ListBucket"],
                Resource=["arn:aws:s3:::filings"],
            ),
            dict(Effect="Allow", Action=actions, Resource=["arn:aws:s3:::filings/*"]),
        ],
    }
    admin.policy_add(user, policy=policy)
    admin.user_add(user, os.environ["S3_" + name.upper()])
    admin.policy_set(user, user=user)

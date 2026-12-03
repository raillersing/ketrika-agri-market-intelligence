"""Shared bounded request quota storage (R7.01)."""

from alembic import op

revision = "0030_shared_request_quota"
down_revision = "0029_collection_checkpoint"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE auth.request_quota (
            client_digest char(64) PRIMARY KEY,
            accepted_at double precision[] NOT NULL,
            last_accepted double precision NOT NULL,
            CHECK (cardinality(accepted_at) BETWEEN 1 AND 60)
        );
        CREATE INDEX request_quota_expiry ON auth.request_quota (last_accepted);
        REVOKE ALL ON auth.request_quota FROM PUBLIC, copilot_ro, ketrika_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON auth.request_quota TO ketrika_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE auth.request_quota")

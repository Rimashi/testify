"""persist whether a test uses student author quotas

Revision ID: 0003_test_author_quota_mode
Revises: 0002_yandex_account_link
"""

from alembic import op
import sqlalchemy as sa


revision = "0003_test_author_quota_mode"
down_revision = "0002_yandex_account_link"
branch_labels = None
depends_on = None


def _columns(bind):
    return {c["name"] for c in sa.inspect(bind).get_columns("tests")}


def upgrade() -> None:
    bind = op.get_bind()
    # 0001 creates tables from the current SQLAlchemy metadata, so a brand-new
    # database may already contain this column. Existing databases from v2.5 do
    # not. Keep the migration safe for both cases.
    if "uses_author_quota" not in _columns(bind):
        op.add_column(
            "tests",
            sa.Column(
                "uses_author_quota",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        )

    # Best-effort legacy backfill: teacher-flow tests had no TestAuthor rows.
    # Ambiguous old tests that already have author rows stay in student mode;
    # scripts/set_test_mode.py can explicitly convert an unpublished one.
    op.execute(
        sa.text(
            """
            UPDATE tests
               SET uses_author_quota = FALSE
             WHERE NOT EXISTS (
                   SELECT 1
                     FROM test_authors ta
                    WHERE ta.test_id = tests.id
             )
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    if "uses_author_quota" in _columns(bind):
        op.drop_column("tests", "uses_author_quota")

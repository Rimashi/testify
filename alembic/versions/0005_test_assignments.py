"""Independent group assignments; existing tests remain source materials."""
from alembic import op
import sqlalchemy as sa

revision = "0005_test_assignments"
down_revision = "0004_server_side_sessions"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "source_test_id" not in {c["name"] for c in sa.inspect(bind).get_columns("tests")}:
        # SQLite can append a nullable REFERENCES column without rebuilding tables.
        # PostgreSQL receives the named FK through normal Alembic DDL.
        if bind.dialect.name == "sqlite":
            op.execute(sa.text("ALTER TABLE tests ADD COLUMN source_test_id INTEGER REFERENCES tests(id) ON DELETE RESTRICT"))
        else:
            op.add_column("tests", sa.Column("source_test_id", sa.Integer(), sa.ForeignKey("tests.id", name="fk_tests_source_test_id", ondelete="RESTRICT"), nullable=True))
    if "ix_tests_source_test_id" not in {i["name"] for i in sa.inspect(bind).get_indexes("tests")}:
        op.create_index("ix_tests_source_test_id", "tests", ["source_test_id"])


def downgrade():
    with op.batch_alter_table("tests") as batch:
        batch.drop_index("ix_tests_source_test_id")
        batch.drop_column("source_test_id")

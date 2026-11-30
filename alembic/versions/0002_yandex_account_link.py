"""link Yandex account by immutable user id

Revision ID: 0002_yandex_account_link
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_yandex_account_link"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns(bind):
    return {c["name"] for c in sa.inspect(bind).get_columns("yandex_credentials")}


def _indexes(bind):
    inspector = sa.inspect(bind)
    names = {i["name"] for i in inspector.get_indexes("yandex_credentials")}
    names.update(c["name"] for c in inspector.get_unique_constraints("yandex_credentials") if c.get("name"))
    return names


def upgrade():
    bind = op.get_bind()
    if "yandex_uid" not in _columns(bind):
        op.add_column(
            "yandex_credentials",
            sa.Column("yandex_uid", sa.String(length=64), nullable=True),
        )
    if "ix_yandex_credentials_yandex_uid" not in _indexes(bind):
        op.create_index(
            "ix_yandex_credentials_yandex_uid",
            "yandex_credentials",
            ["yandex_uid"],
            unique=True,
        )


def downgrade():
    bind = op.get_bind()
    if "ix_yandex_credentials_yandex_uid" in _indexes(bind):
        op.drop_index("ix_yandex_credentials_yandex_uid", table_name="yandex_credentials")
    if "yandex_uid" in _columns(bind):
        op.drop_column("yandex_credentials", "yandex_uid")

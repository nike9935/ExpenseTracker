"""Store one-time password reset digests."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_password_resets"
down_revision = "0002_schema_updates"
branch_labels = None
depends_on = None

def upgrade():
    if "password_resets" not in inspect(op.get_bind()).get_table_names():
        op.create_table(
            "password_resets",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_password_resets_user_id", "password_resets", ["user_id"])

def downgrade():
    if "password_resets" in inspect(op.get_bind()).get_table_names():
        op.drop_index("ix_password_resets_user_id", table_name="password_resets")
        op.drop_table("password_resets")

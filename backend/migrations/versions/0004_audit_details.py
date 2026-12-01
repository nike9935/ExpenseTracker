"""Keep filter context with sensitive administrator reads."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_audit_details"
down_revision = "0003_password_resets"
branch_labels = None
depends_on = None

def upgrade():
    if "details" not in {column["name"] for column in inspect(op.get_bind()).get_columns("audit_logs")}:
        op.add_column("audit_logs", sa.Column("details", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))

def downgrade():
    if "details" in {column["name"] for column in inspect(op.get_bind()).get_columns("audit_logs")}:
        op.drop_column("audit_logs", "details")

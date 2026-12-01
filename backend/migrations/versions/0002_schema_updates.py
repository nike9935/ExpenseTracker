"""Upgrade older local database files to the current schema."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
revision="0002_schema_updates"
down_revision="0001_initial"
branch_labels=None
depends_on=None
def _columns(table):return {c["name"] for c in inspect(op.get_bind()).get_columns(table)}
def _tables():return set(inspect(op.get_bind()).get_table_names())
def upgrade():
    tables=_tables()
    if "users" in tables:
        cols=_columns("users")
        if "role" not in cols:op.add_column("users",sa.Column("role",sa.String(),nullable=False,server_default="user"))
        if "last_login_at" not in cols:op.add_column("users",sa.Column("last_login_at",sa.DateTime(),nullable=True))
    if "accounts" in tables and "opening_balance" not in _columns("accounts"):
        op.add_column("accounts",sa.Column("opening_balance",sa.Numeric(14,2),nullable=False,server_default="0.00"))
    if "transactions" in tables:
        cols=_columns("transactions")
        if "to_account_id" not in cols:op.add_column("transactions",sa.Column("to_account_id",sa.String(),sa.ForeignKey("accounts.id"),nullable=True))
        if "client_id" not in cols:op.add_column("transactions",sa.Column("client_id",sa.String(),nullable=True))
        constraints={c.get("name") for c in inspect(op.get_bind()).get_unique_constraints("transactions")}
        if "uq_transaction_user_client" not in constraints:
            with op.batch_alter_table("transactions") as batch:batch.create_unique_constraint("uq_transaction_user_client",["user_id","client_id"])
def downgrade():
    if "transactions" in _tables():
        with op.batch_alter_table("transactions") as batch:
            batch.drop_constraint("uq_transaction_user_client",type_="unique")
            batch.drop_column("client_id");batch.drop_column("to_account_id")
    if "accounts" in _tables() and "opening_balance" in _columns("accounts"):op.drop_column("accounts","opening_balance")
    if "users" in _tables():
        if "last_login_at" in _columns("users"):op.drop_column("users","last_login_at")
        if "role" in _columns("users"):op.drop_column("users","role")

"""Save each manually refreshed read-only portfolio snapshot."""
from alembic import op
import sqlalchemy as sa

revision = "0004_portfolio"
down_revision = "0003_nifty50"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("portfolio_snapshots", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False), sa.Column("source", sa.String(32), nullable=False), sa.Column("holdings", sa.JSON(), nullable=False), sa.Column("positions", sa.JSON(), nullable=False))


def downgrade():
    op.drop_table("portfolio_snapshots")

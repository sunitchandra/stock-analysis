"""Associate existing and future universe snapshots with their index."""
from alembic import op
import sqlalchemy as sa

revision = "0005_indices"
down_revision = "0004_portfolio"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("universe_snapshots", sa.Column("index_code", sa.String(40), nullable=False, server_default="nifty50"))
    op.create_index("ix_universe_snapshots_index_code_id", "universe_snapshots", ["index_code", "id"])


def downgrade():
    op.drop_index("ix_universe_snapshots_index_code_id", table_name="universe_snapshots")
    op.drop_column("universe_snapshots", "index_code")

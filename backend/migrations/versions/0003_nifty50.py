"""Store sourced current index snapshots and provisional instrument mappings."""
from alembic import op
import sqlalchemy as sa

revision = "0003_nifty50"
down_revision = "0002_instruments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("universe_snapshots", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("source_url", sa.String(500), nullable=False), sa.Column("content_sha256", sa.String(64), nullable=False), sa.Column("instrument_snapshot_id", sa.Integer(), sa.ForeignKey("instrument_snapshots.id"), nullable=True))
    op.create_table("universe_members", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("snapshot_id", sa.Integer(), sa.ForeignKey("universe_snapshots.id"), nullable=False), sa.Column("symbol", sa.String(80), nullable=False), sa.Column("isin", sa.String(12), nullable=False), sa.Column("name", sa.String(255), nullable=False), sa.Column("industry", sa.String(255), nullable=False), sa.Column("series", sa.String(20), nullable=False), sa.Column("instrument_id", sa.Integer(), sa.ForeignKey("instruments.id"), nullable=True), sa.UniqueConstraint("snapshot_id", "symbol"), sa.UniqueConstraint("snapshot_id", "isin"))
    op.create_index("ix_universe_members_snapshot_id", "universe_members", ["snapshot_id"])


def downgrade():
    op.drop_index("ix_universe_members_snapshot_id", table_name="universe_members")
    op.drop_table("universe_members")
    op.drop_table("universe_snapshots")

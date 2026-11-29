"""Store versioned daily instrument snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0002_instruments"
down_revision = "0001_settings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("instrument_snapshots", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("source", sa.String(32), nullable=False), sa.Column("record_count", sa.Integer(), nullable=False))
    op.create_table("instruments", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("snapshot_id", sa.Integer(), sa.ForeignKey("instrument_snapshots.id"), nullable=False), sa.Column("exchange", sa.String(8), nullable=False), sa.Column("symbol", sa.String(80), nullable=False), sa.Column("name", sa.String(255), nullable=False), sa.Column("instrument_token", sa.BigInteger(), nullable=False), sa.Column("exchange_token", sa.String(40), nullable=False), sa.Column("tick_size", sa.Numeric(16, 6), nullable=False), sa.Column("lot_size", sa.Integer(), nullable=False), sa.UniqueConstraint("snapshot_id", "exchange", "symbol"))
    op.create_index("ix_instruments_snapshot_id", "instruments", ["snapshot_id"])


def downgrade():
    op.drop_index("ix_instruments_snapshot_id", table_name="instruments")
    op.drop_table("instruments")
    op.drop_table("instrument_snapshots")

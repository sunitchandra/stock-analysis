"""Append-only daily source retrieval runs and their candle versions."""
from alembic import op
import sqlalchemy as sa

revision = "0006_history"
down_revision = "0005_indices"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("history_runs", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("universe_member_id", sa.Integer(), sa.ForeignKey("universe_members.id"), nullable=False), sa.Column("symbol", sa.String(80), nullable=False), sa.Column("isin", sa.String(12), nullable=False), sa.Column("instrument_token", sa.BigInteger(), nullable=False), sa.Column("interval", sa.String(16), nullable=False), sa.Column("requested_from", sa.Date(), nullable=False), sa.Column("requested_to", sa.Date(), nullable=False), sa.Column("source", sa.String(32), nullable=False), sa.Column("adjustment_basis", sa.String(80), nullable=False), sa.Column("status", sa.String(24), nullable=False), sa.Column("error", sa.String(500)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("completed_at", sa.DateTime(timezone=True)), sa.Column("candle_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("ix_history_runs_isin_interval_id", "history_runs", ["isin", "interval", "id"])
    op.create_table("historical_prices", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("run_id", sa.Integer(), sa.ForeignKey("history_runs.id"), nullable=False), sa.Column("candle_date", sa.Date(), nullable=False), sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=False), sa.Column("open", sa.Numeric(24, 8), nullable=False), sa.Column("high", sa.Numeric(24, 8), nullable=False), sa.Column("low", sa.Numeric(24, 8), nullable=False), sa.Column("close", sa.Numeric(24, 8), nullable=False), sa.Column("volume", sa.BigInteger(), nullable=False), sa.UniqueConstraint("run_id", "candle_date"))
    op.create_index("ix_historical_prices_run_id", "historical_prices", ["run_id"])


def downgrade():
    op.drop_index("ix_historical_prices_run_id", table_name="historical_prices")
    op.drop_table("historical_prices")
    op.drop_index("ix_history_runs_isin_interval_id", table_name="history_runs")
    op.drop_table("history_runs")

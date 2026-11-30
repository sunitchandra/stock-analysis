"""Store versioned benchmark daily history."""
from alembic import op
import sqlalchemy as sa

revision = '0009_benchmark'
down_revision = '0008_funds'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('benchmark_runs', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('symbol', sa.String(80), nullable=False), sa.Column('instrument_token', sa.BigInteger(), nullable=False), sa.Column('requested_from', sa.Date(), nullable=False), sa.Column('requested_to', sa.Date(), nullable=False), sa.Column('source', sa.String(32), nullable=False), sa.Column('status', sa.String(24), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column('completed_at', sa.DateTime(timezone=True)), sa.Column('candle_count', sa.Integer(), nullable=False, server_default='0'), sa.Column('error', sa.String(500)))
    op.create_table('benchmark_prices', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('run_id', sa.Integer(), sa.ForeignKey('benchmark_runs.id'), nullable=False), sa.Column('candle_date', sa.Date(), nullable=False), sa.Column('source_timestamp', sa.DateTime(timezone=True), nullable=False), sa.Column('open', sa.Numeric(24,8), nullable=False), sa.Column('high', sa.Numeric(24,8), nullable=False), sa.Column('low', sa.Numeric(24,8), nullable=False), sa.Column('close', sa.Numeric(24,8), nullable=False), sa.Column('volume', sa.BigInteger(), nullable=False), sa.UniqueConstraint('run_id', 'candle_date'))
    op.create_index('ix_benchmark_prices_run_id', 'benchmark_prices', ['run_id'])


def downgrade():
    op.drop_index('ix_benchmark_prices_run_id', table_name='benchmark_prices')
    op.drop_table('benchmark_prices')
    op.drop_table('benchmark_runs')

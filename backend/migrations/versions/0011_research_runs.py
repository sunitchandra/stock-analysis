"""Append-only snapshots of research preview results."""
from alembic import op
import sqlalchemy as sa

revision = '0011_research_runs'
down_revision = '0010_calendar'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('research_runs', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column('index_code', sa.String(40), nullable=False), sa.Column('snapshot_id', sa.Integer(), sa.ForeignKey('universe_snapshots.id'), nullable=False), sa.Column('strategy_version', sa.String(80), nullable=False), sa.Column('stock_count', sa.Integer(), nullable=False), sa.Column('result', sa.JSON(), nullable=False))
    op.create_index('ix_research_runs_index_code', 'research_runs', ['index_code'])


def downgrade():
    op.drop_index('ix_research_runs_index_code', table_name='research_runs')
    op.drop_table('research_runs')

"""Save explicit, source-referenced exchange calendar snapshots."""
from alembic import op
import sqlalchemy as sa

revision = '0010_calendar'
down_revision = '0009_benchmark'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('calendar_imports', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('exchange', sa.String(8), nullable=False), sa.Column('source_reference', sa.String(500), nullable=False), sa.Column('sha256', sa.String(64), nullable=False), sa.Column('start_date', sa.Date(), nullable=False), sa.Column('end_date', sa.Date(), nullable=False), sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_table('calendar_days', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('import_id', sa.Integer(), sa.ForeignKey('calendar_imports.id'), nullable=False), sa.Column('session_date', sa.Date(), nullable=False), sa.Column('session_type', sa.String(16), nullable=False), sa.UniqueConstraint('import_id', 'session_date'))
    op.create_index('ix_calendar_days_import_id', 'calendar_days', ['import_id'])


def downgrade():
    op.drop_index('ix_calendar_days_import_id', table_name='calendar_days')
    op.drop_table('calendar_days')
    op.drop_table('calendar_imports')

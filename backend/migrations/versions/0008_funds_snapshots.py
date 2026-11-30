"""Store manually refreshed, read-only broker funds snapshots."""
from alembic import op
import sqlalchemy as sa

revision = '0008_funds'
down_revision = '0007_reference'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('funds_snapshots', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('retrieved_at', sa.DateTime(timezone=True), nullable=False), sa.Column('source', sa.String(32), nullable=False), sa.Column('figures', sa.JSON(), nullable=False))


def downgrade():
    op.drop_table('funds_snapshots')

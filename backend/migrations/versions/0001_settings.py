"""Create append-only trading capital settings versions."""
from alembic import op
import sqlalchemy as sa

revision = "0001_settings"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("settings_versions", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("trading_capital", sa.Numeric(14, 2), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
                    sa.CheckConstraint("trading_capital > 0", name="positive_trading_capital"))


def downgrade():
    op.drop_table("settings_versions")

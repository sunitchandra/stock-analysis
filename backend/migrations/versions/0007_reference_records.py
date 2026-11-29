"""Add auditable user-supplied security, symbol and corporate-action records."""
from alembic import op
import sqlalchemy as sa

revision = "0007_reference"
down_revision = "0006_history"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("reference_imports", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("kind", sa.String(32), nullable=False), sa.Column("source_url", sa.String(500), nullable=False), sa.Column("sha256", sa.String(64), nullable=False), sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("row_count", sa.Integer(), nullable=False))
    op.create_table("security_reference", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("import_id", sa.Integer(), sa.ForeignKey("reference_imports.id"), nullable=False), sa.Column("symbol", sa.String(80), nullable=False), sa.Column("isin", sa.String(12), nullable=False), sa.Column("series", sa.String(20), nullable=False), sa.Column("name", sa.String(255), nullable=False))
    op.create_index("ix_security_reference_import_id", "security_reference", ["import_id"])
    op.create_table("symbol_changes", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("import_id", sa.Integer(), sa.ForeignKey("reference_imports.id"), nullable=False), sa.Column("old_symbol", sa.String(80), nullable=False), sa.Column("new_symbol", sa.String(80), nullable=False), sa.Column("name", sa.String(255), nullable=False), sa.Column("effective_date", sa.Date(), nullable=False))
    op.create_index("ix_symbol_changes_import_id", "symbol_changes", ["import_id"])
    op.create_table("corporate_actions", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("import_id", sa.Integer(), sa.ForeignKey("reference_imports.id"), nullable=False), sa.Column("symbol", sa.String(80), nullable=False), sa.Column("name", sa.String(255), nullable=False), sa.Column("series", sa.String(20), nullable=False), sa.Column("purpose", sa.String(1000), nullable=False), sa.Column("ex_date", sa.Date(), nullable=False), sa.Column("record_date", sa.Date(), nullable=True))
    op.create_index("ix_corporate_actions_import_id", "corporate_actions", ["import_id"])


def downgrade():
    for name in ("corporate_actions", "symbol_changes", "security_reference"):
        op.drop_index(f"ix_{name}_import_id", table_name=name)
        op.drop_table(name)
    op.drop_table("reference_imports")

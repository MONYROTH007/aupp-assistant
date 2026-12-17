"""add faq document type

documents.document_type is a VARCHAR with a CHECK constraint (native_enum=False),
so a new value means replacing the constraint. Autogenerate doesn't see CHECK
changes, so this one is written by hand. Existing rows are unchanged.

Downgrade fails if any 'faq' document exists: delete those first.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17 14:12:14.275325

"""
from typing import Sequence, Union

from alembic import op


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint('document_type', 'documents', type_='check')
    op.create_check_constraint('document_type', 'documents', "document_type IN ('webpage', 'pdf', 'faq')")


def downgrade() -> None:
    op.drop_constraint('document_type', 'documents', type_='check')
    op.create_check_constraint('document_type', 'documents', "document_type IN ('webpage', 'pdf')")

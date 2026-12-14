"""store chunk embeddings

Each chunk keeps a copy of its vector and the embedding model's name, so an
index wiped by a free-tier restart (Render) can be refilled from Postgres
without calling the embedding API.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11 17:01:16.392774

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('document_chunks', sa.Column('embedding', postgresql.ARRAY(sa.REAL()), nullable=True))
    op.add_column('document_chunks', sa.Column('embedding_model', sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column('document_chunks', 'embedding_model')
    op.drop_column('document_chunks', 'embedding')

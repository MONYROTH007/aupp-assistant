"""mark replies made without the LLM

chat_messages.intent marks replies made from fixed text (small talk, questions
about the assistant itself), so analytics can count them. NULL for ordinary
answers and for questions, so existing rows need no update.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16 15:09:31.287335

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('chat_messages', sa.Column('intent', sa.Enum('greeting', 'thanks', 'goodbye', 'about_assistant', name='message_intent', native_enum=False, create_constraint=True, length=20), nullable=True))


def downgrade() -> None:
    op.drop_column('chat_messages', 'intent')

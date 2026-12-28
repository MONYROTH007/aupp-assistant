"""add everyday intent

chat_messages.intent is a VARCHAR with a CHECK constraint (native_enum=False),
so a new value means replacing the constraint. Autogenerate doesn't see CHECK
changes, so this one is written by hand. Existing rows are unchanged, and the
older code keeps working after it: run it before deploying the new code.

Downgrade sets 'everyday' replies back to NULL.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-28 14:00:00

"""
from typing import Sequence, Union

from alembic import op


revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint('message_intent', 'chat_messages', type_='check')
    op.create_check_constraint(
        'message_intent', 'chat_messages',
        "intent IN ('greeting', 'thanks', 'goodbye', 'about_assistant', 'everyday')",
    )


def downgrade() -> None:
    op.execute("UPDATE chat_messages SET intent = NULL WHERE intent = 'everyday'")
    op.drop_constraint('message_intent', 'chat_messages', type_='check')
    op.create_check_constraint(
        'message_intent', 'chat_messages',
        "intent IN ('greeting', 'thanks', 'goodbye', 'about_assistant')",
    )

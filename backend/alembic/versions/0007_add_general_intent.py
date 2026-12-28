"""add general intent

Marks labelled general answers (services/general.py) in chat_messages.intent.
Written by hand, like 0006: a new value means replacing the CHECK constraint.
Existing rows are unchanged, and the older code keeps working after it: run it
before deploying the new code.

Downgrade sets 'general' replies back to NULL.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28 14:30:00

"""
from typing import Sequence, Union

from alembic import op


revision: str = '0007'
down_revision: Union[str, None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint('message_intent', 'chat_messages', type_='check')
    op.create_check_constraint(
        'message_intent', 'chat_messages',
        "intent IN ('greeting', 'thanks', 'goodbye', 'about_assistant', 'everyday', 'general')",
    )


def downgrade() -> None:
    op.execute("UPDATE chat_messages SET intent = NULL WHERE intent = 'general'")
    op.drop_constraint('message_intent', 'chat_messages', type_='check')
    op.create_check_constraint(
        'message_intent', 'chat_messages',
        "intent IN ('greeting', 'thanks', 'goodbye', 'about_assistant', 'everyday')",
    )

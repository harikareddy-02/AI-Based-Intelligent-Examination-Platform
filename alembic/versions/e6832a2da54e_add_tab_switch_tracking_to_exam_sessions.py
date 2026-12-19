
"""add tab switch tracking to exam sessions

Revision ID: e6832a2da54e
Revises: 17c016895349
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e6832a2da54e'
down_revision: Union[str, Sequence[str], None] = '17c016895349'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'exam_sessions',
        sa.Column(
            'tab_switch_count',
            sa.Integer(),
            nullable=False,
            server_default='0'
        )
    )

    op.add_column(
        'exam_sessions',
        sa.Column(
            'termination_reason',
            sa.String(length=255),
            nullable=True
        )
    )


def downgrade() -> None:
    op.drop_column('exam_sessions', 'termination_reason')
    op.drop_column('exam_sessions', 'tab_switch_count')

"""add manual answer evaluation fields

Revision ID: 1b642e7773f8
Revises: 03d57b3c110a
Create Date: 2026-11-14 14:19:00.714098

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1b642e7773f8'
down_revision: Union[str, Sequence[str], None] = '03d57b3c110a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.add_column(
        'answers',
        sa.Column('marks_awarded', sa.Float(), nullable=True)
    )
    op.add_column(
        'answers',
        sa.Column('feedback', sa.Text(), nullable=True)
    )
    op.add_column(
        'answers',
        sa.Column('evaluated_by', sa.Integer(), nullable=True)
    )
    op.add_column(
        'answers',
        sa.Column('evaluated_at', sa.DateTime(timezone=True), nullable=True)
    )

    op.create_foreign_key(
        'fk_answers_evaluated_by_users',
        'answers',
        'users',
        ['evaluated_by'],
        ['id']
    )


def downgrade() -> None:
    op.drop_constraint(
        'fk_answers_evaluated_by_users',
        'answers',
        type_='foreignkey'
    )

    op.drop_column('answers', 'evaluated_at')
    op.drop_column('answers', 'evaluated_by')
    op.drop_column('answers', 'feedback')
    op.drop_column('answers', 'marks_awarded')



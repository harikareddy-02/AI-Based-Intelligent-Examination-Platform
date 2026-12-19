
"""update question bank fields and enum

Revision ID: da937a064dc2
Revises: b188a3f60b09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'da937a064dc2'
down_revision: Union[str, Sequence[str], None] = 'b188a3f60b09'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


question_type_enum = postgresql.ENUM(
    'MCQ',
    'multi_select',
    'short_answer',
    'long_answer',
    'image_upload',
    name='question_type_enum'
)


def upgrade() -> None:
    # Create PostgreSQL ENUM type
    question_type_enum.create(op.get_bind(), checkfirst=True)

    # Add new question fields
    op.add_column(
        'question_bank',
        sa.Column('subject_tags', sa.JSON(), nullable=True)
    )

    op.add_column(
        'question_bank',
        sa.Column('max_marks', sa.Integer(), nullable=True)
    )

    op.add_column(
        'question_bank',
        sa.Column('expected_answer', sa.Text(), nullable=True)
    )

    op.add_column(
        'question_bank',
        sa.Column('model_answer', sa.Text(), nullable=True)
    )

    op.add_column(
        'question_bank',
        sa.Column('negative_marks', sa.Float(), nullable=True)
    )

    # Convert existing lowercase MCQ values
    op.execute(
        "UPDATE question_bank "
        "SET question_type = 'MCQ' "
        "WHERE question_type = 'mcq'"
    )

    # Convert VARCHAR column into PostgreSQL ENUM
    op.alter_column(
        'question_bank',
        'question_type',
        existing_type=sa.VARCHAR(length=30),
        type_=question_type_enum,
        postgresql_using='question_type::text::question_type_enum',
        existing_nullable=False
    )


def downgrade() -> None:
    # Convert ENUM back to VARCHAR
    op.alter_column(
        'question_bank',
        'question_type',
        existing_type=question_type_enum,
        type_=sa.VARCHAR(length=30),
        postgresql_using='question_type::text',
        existing_nullable=False
    )

    # Remove new columns
    op.drop_column('question_bank', 'negative_marks')
    op.drop_column('question_bank', 'model_answer')
    op.drop_column('question_bank', 'expected_answer')
    op.drop_column('question_bank', 'max_marks')
    op.drop_column('question_bank', 'subject_tags')

    # Remove PostgreSQL ENUM type
    question_type_enum.drop(op.get_bind(), checkfirst=True)

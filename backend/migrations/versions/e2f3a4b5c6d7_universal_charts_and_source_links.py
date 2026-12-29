"""universal charts, database metadata and source links

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-29 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e2f3a4b5c6d7'
down_revision: Union[str, None] = 'd1e2f3a4b5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('songs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('discogs_release_id', sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column('discogs_url', sa.String(length=300), nullable=True))
    with op.batch_alter_table('chart_entries', schema=None) as batch_op:
        batch_op.add_column(sa.Column('chart_date', sa.String(length=32), nullable=True))
    op.create_table(
        'database_meta',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('chart_name', sa.String(length=300), nullable=True),
        sa.Column('chart_source', sa.String(length=64), nullable=True),
        sa.Column('source_url', sa.Text(), nullable=True),
        sa.Column('chart_date', sa.String(length=32), nullable=True),
        sa.Column('rank_type', sa.String(length=32), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('id = 1', name='ck_database_meta_single_row'),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('database_meta')
    with op.batch_alter_table('chart_entries', schema=None) as batch_op:
        batch_op.drop_column('chart_date')
    with op.batch_alter_table('songs', schema=None) as batch_op:
        batch_op.drop_column('discogs_url')
        batch_op.drop_column('discogs_release_id')

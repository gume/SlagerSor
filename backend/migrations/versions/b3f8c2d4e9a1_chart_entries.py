"""chart entries

Revision ID: b3f8c2d4e9a1
Revises: 44aff3d9b8f6
Create Date: 2026-12-26 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b3f8c2d4e9a1'
down_revision: Union[str, None] = '44aff3d9b8f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'chart_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('song_id', sa.Integer(), nullable=False),
        sa.Column('chart_source', sa.String(length=48), nullable=False),
        sa.Column('chart_name', sa.String(length=300), nullable=False),
        sa.Column('chart_year', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(length=160), nullable=True),
        sa.Column('rank', sa.Integer(), nullable=True),
        sa.Column('placement_label', sa.String(length=64), nullable=True),
        sa.Column('weeks_on_chart', sa.Integer(), nullable=True),
        sa.Column('peak_rank', sa.Integer(), nullable=True),
        sa.Column('source_url', sa.Text(), nullable=True),
        sa.Column('external_key', sa.String(length=400), nullable=False),
        sa.Column('raw', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['song_id'], ['songs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('chart_source', 'external_key', name='uq_chart_entry_source_key'),
    )
    with op.batch_alter_table('chart_entries', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_chart_entries_chart_source'), ['chart_source'], unique=False)
        batch_op.create_index(batch_op.f('ix_chart_entries_chart_year'), ['chart_year'], unique=False)
        batch_op.create_index(batch_op.f('ix_chart_entries_song_id'), ['song_id'], unique=False)
        batch_op.create_index('ix_chart_entries_year_source', ['chart_year', 'chart_source'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('chart_entries', schema=None) as batch_op:
        batch_op.drop_index('ix_chart_entries_year_source')
        batch_op.drop_index(batch_op.f('ix_chart_entries_song_id'))
        batch_op.drop_index(batch_op.f('ix_chart_entries_chart_year'))
        batch_op.drop_index(batch_op.f('ix_chart_entries_chart_source'))
    op.drop_table('chart_entries')

"""song clips

Revision ID: c7d9e1f3a5b7
Revises: b3f8c2d4e9a1
Create Date: 2026-12-26 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c7d9e1f3a5b7'
down_revision: Union[str, None] = 'b3f8c2d4e9a1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'song_clips',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('song_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('provider', sa.String(length=24), nullable=False),
        sa.Column('video_id', sa.String(length=32), nullable=True),
        sa.Column('video_title', sa.String(length=300), nullable=True),
        sa.Column('start_s', sa.Float(), nullable=True),
        sa.Column('length_s', sa.Float(), nullable=True),
        sa.Column('path', sa.String(length=500), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('detail', sa.JSON(), nullable=True),
        sa.Column('requested_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['song_id'], ['songs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('song_id', 'provider', name='uq_song_clip_provider'),
    )
    with op.batch_alter_table('song_clips', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_song_clips_song_id'), ['song_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_song_clips_status'), ['status'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('song_clips', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_song_clips_status'))
        batch_op.drop_index(batch_op.f('ix_song_clips_song_id'))
    op.drop_table('song_clips')

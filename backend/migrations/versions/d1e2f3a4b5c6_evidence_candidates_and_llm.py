"""evidence candidates and LLM settings

Revision ID: d1e2f3a4b5c6
Revises: c7d9e1f3a5b7
Create Date: 2026-12-26 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, None] = 'c7d9e1f3a5b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('year_evidence', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.String(length=16), nullable=False, server_default='year'))
        batch_op.add_column(sa.Column('status', sa.String(length=16), nullable=False, server_default='active'))
    with op.batch_alter_table('song_clips', schema=None) as batch_op:
        batch_add_cols = [
            ('discogs_release_id', sa.String(length=32)),
            ('discogs_url', sa.String(length=300)),
            ('llm_model', sa.String(length=80)),
            ('llm_confidence', sa.Float()),
        ]
        for name, type_ in batch_add_cols:
            batch_op.add_column(sa.Column(name, type_, nullable=True))
        batch_op.alter_column('provider', existing_type=sa.String(length=24), type_=sa.String(length=32))


def downgrade() -> None:
    with op.batch_alter_table('song_clips', schema=None) as batch_op:
        batch_op.drop_column('llm_confidence')
        batch_op.drop_column('llm_model')
        batch_op.drop_column('discogs_url')
        batch_op.drop_column('discogs_release_id')
        batch_op.alter_column('provider', existing_type=sa.String(length=32), type_=sa.String(length=24))
    with op.batch_alter_table('year_evidence', schema=None) as batch_op:
        batch_op.drop_column('status')
        batch_op.drop_column('kind')

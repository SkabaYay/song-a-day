"""Add Song matching key and refuse blank titles and artists

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24

"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    # No Songs have been saved yet, so there are no keys to fill in. If there
    # were any, Postgres would refuse this column rather than lose data.
    op.add_column('songs', sa.Column('matching_key', sa.String(), nullable=False))
    op.create_unique_constraint(op.f('uq_songs_matching_key'), 'songs', ['matching_key'])
    op.create_check_constraint(op.f('ck_songs_title_not_blank'), 'songs', r"title ~ '\S'")
    op.create_check_constraint(op.f('ck_songs_artist_not_blank'), 'songs', r"artist ~ '\S'")


def downgrade():
    op.drop_constraint(op.f('ck_songs_artist_not_blank'), 'songs', type_='check')
    op.drop_constraint(op.f('ck_songs_title_not_blank'), 'songs', type_='check')
    op.drop_constraint(op.f('uq_songs_matching_key'), 'songs', type_='unique')
    op.drop_column('songs', 'matching_key')

"""add email OTP registration tables (pending_registrations, auth_rate_events)

Revision ID: 9b3e5c1d7a20
Revises: 41b84a20d888
Create Date: 2026-12-22 20:30:00.000000

Only ADDS two new tables. No existing table or record is changed. Existing users keep their current
is_email_verified value (legacy accounts are NOT marked verified).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9b3e5c1d7a20'
down_revision: Union[str, Sequence[str], None] = '41b84a20d888'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Creates the sign-up challenge table and the abuse-limit event table with their indexes and checks.
def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('pending_registrations',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('challenge_id', sa.String(length=64), nullable=False),
    sa.Column('full_name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('campus_id', sa.UUID(), nullable=False),
    sa.Column('otp_digest', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('failed_attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('send_count', sa.Integer(), server_default='1', nullable=False),
    sa.Column('last_sent_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('failed_attempts >= 0', name='ck_pending_registrations_failed_attempts'),
    sa.CheckConstraint('send_count >= 1', name='ck_pending_registrations_send_count'),
    sa.CheckConstraint('char_length(otp_digest) = 64', name='ck_pending_registrations_otp_digest'),
    sa.CheckConstraint('email = lower(email)', name='ck_pending_registrations_email_lower'),
    sa.CheckConstraint('expires_at > created_at', name='ck_pending_registrations_expiry'),
    sa.ForeignKeyConstraint(['campus_id'], ['campuses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('challenge_id')
    )
    op.create_index('ix_pending_registrations_email', 'pending_registrations', ['email'], unique=False)
    op.create_index('ix_pending_registrations_created_at', 'pending_registrations', ['created_at'], unique=False)

    op.create_table('auth_rate_events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('action', sa.String(length=20), nullable=False),
    sa.Column('key_digest', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('otp_send', 'otp_verify_fail')", name='ck_auth_rate_events_action'),
    sa.CheckConstraint('char_length(key_digest) = 64', name='ck_auth_rate_events_key_digest'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_auth_rate_events_lookup', 'auth_rate_events', ['action', 'key_digest', 'created_at'], unique=False)
    op.create_index('ix_auth_rate_events_created_at', 'auth_rate_events', ['created_at'], unique=False)


# Removes ONLY the two tables this migration added.
def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_auth_rate_events_created_at', table_name='auth_rate_events')
    op.drop_index('ix_auth_rate_events_lookup', table_name='auth_rate_events')
    op.drop_table('auth_rate_events')
    op.drop_index('ix_pending_registrations_created_at', table_name='pending_registrations')
    op.drop_index('ix_pending_registrations_email', table_name='pending_registrations')
    op.drop_table('pending_registrations')

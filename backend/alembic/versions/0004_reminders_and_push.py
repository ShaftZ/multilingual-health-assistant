"""reminders and push"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('push_subscriptions',
    sa.Column('endpoint_hash', sa.LargeBinary(), nullable=False),
    sa.Column('subscription_enc', sa.LargeBinary(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_push_subscriptions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_push_subscriptions')),
    sa.UniqueConstraint('endpoint_hash', name=op.f('uq_push_subscriptions_endpoint_hash'))
    )
    op.create_index(op.f('ix_push_subscriptions_user_id'), 'push_subscriptions', ['user_id'], unique=False)
    op.create_table('medication_reminders',
    sa.Column('medication_id', sa.Uuid(), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('acted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'taken', 'skipped')", name=op.f('ck_medication_reminders_status')),
    sa.ForeignKeyConstraint(['medication_id'], ['medications.id'], name=op.f('fk_medication_reminders_medication_id_medications'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_medication_reminders_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_medication_reminders')),
    sa.UniqueConstraint('medication_id', 'due_at', name='uq_medication_reminders_medication_id')
    )
    op.create_index('ix_medication_reminders_unsent', 'medication_reminders', ['due_at'], unique=False, postgresql_where=sa.text("status = 'pending' AND processed_at IS NULL"))
    op.create_index(op.f('ix_medication_reminders_user_id'), 'medication_reminders', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_medication_reminders_user_id'), table_name='medication_reminders')
    op.drop_index('ix_medication_reminders_unsent', table_name='medication_reminders', postgresql_where=sa.text("status = 'pending' AND processed_at IS NULL"))
    op.drop_table('medication_reminders')
    op.drop_index(op.f('ix_push_subscriptions_user_id'), table_name='push_subscriptions')
    op.drop_table('push_subscriptions')

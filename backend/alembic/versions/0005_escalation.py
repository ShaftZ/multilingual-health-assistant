"""escalation"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('emergency_alerts', sa.Column('kind', sa.String(length=24), server_default='manual', nullable=False))
    op.add_column('emergency_alerts', sa.Column('payload_enc', sa.LargeBinary(), nullable=True))
    op.add_column('medication_reminders', sa.Column('second_sent_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('medication_reminders', sa.Column('missed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('medication_reminders', 'missed_at')
    op.drop_column('medication_reminders', 'second_sent_at')
    op.drop_column('emergency_alerts', 'payload_enc')
    op.drop_column('emergency_alerts', 'kind')

"""neon_postgres_optimizations

Revision ID: 3a8c1f9d2e4b
Revises: 2e31edb6d815
Create Date: 2026-11-02 22:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3a8c1f9d2e4b"
down_revision: Union[str, Sequence[str], None] = "2e31edb6d815"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Unique constraint for ON CONFLICT upserts
    with op.batch_alter_table("observations", schema=None) as batch_op:
        batch_op.create_unique_constraint(
            "uq_obs_indicator_date_status",
            ["indicator_id", "observation_date", "status"],
        )

    # 2. Optimized Covering Index for Chart Queries (PostgreSQL INCLUDE clause)
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_observations_chart_covering
        ON observations (indicator_id, observation_date)
        INCLUDE (value, yoy_change, is_provisional, is_revised)
        WHERE status = 'ACTIVE';
        """
    )

    # 3. Automatic PostgreSQL trigger for DataRevision tracking
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_log_observation_revision_fn()
        RETURNS TRIGGER AS $$
        BEGIN
            IF OLD.value IS DISTINCT FROM NEW.value THEN
                INSERT INTO data_revisions (
                    indicator_id,
                    observation_id,
                    raw_file_id,
                    observation_date,
                    previous_value,
                    new_value,
                    difference,
                    percentage_change,
                    revision_reason,
                    revision_timestamp,
                    created_at,
                    updated_at
                ) VALUES (
                    OLD.indicator_id,
                    OLD.id,
                    NEW.raw_file_id,
                    OLD.observation_date,
                    OLD.value,
                    NEW.value,
                    NEW.value - OLD.value,
                    CASE WHEN OLD.value <> 0 THEN ((NEW.value - OLD.value) / OLD.value) * 100.0 ELSE NULL END,
                    'Automatic database trigger audit',
                    NOW(),
                    NOW(),
                    NOW()
                );
                NEW.is_revised := TRUE;
                NEW.revision_number := OLD.revision_number + 1;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        DROP TRIGGER IF EXISTS trg_log_observation_revision ON observations;
        CREATE TRIGGER trg_log_observation_revision
        BEFORE UPDATE ON observations
        FOR EACH ROW
        EXECUTE FUNCTION trg_log_observation_revision_fn();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_log_observation_revision ON observations;")
    op.execute("DROP FUNCTION IF EXISTS trg_log_observation_revision_fn();")
    op.execute("DROP INDEX IF EXISTS idx_observations_chart_covering;")
    with op.batch_alter_table("observations", schema=None) as batch_op:
        batch_op.drop_constraint("uq_obs_indicator_date_status", type_="unique")

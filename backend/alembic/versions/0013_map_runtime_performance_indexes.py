"""Add indexes for map runtime lookups.

Revision ID: 0013_map_perf_indexes
Revises: 0012_run_occurrence_identity
Create Date: 2026-05-22 10:00:00.000000
"""

from alembic import op


revision = "0013_map_perf_indexes"
down_revision = "0012_run_occurrence_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_schedules_zone_active ON schedules (zone_id, active)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_watering_runs_zone_status_created "
        "ON watering_runs (zone_id, status, created_at)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_watering_runs_zone_created ON watering_runs (zone_id, created_at)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_weather_decisions_run_checked "
        "ON weather_decisions (watering_run_id, checked_at)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_zone_map_shapes_map_id ON zone_map_shapes (garden_map_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_zone_map_shapes_zone_id ON zone_map_shapes (zone_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_zone_map_shapes_zone_id")
    op.execute("DROP INDEX IF EXISTS ix_zone_map_shapes_map_id")
    op.execute("DROP INDEX IF EXISTS ix_weather_decisions_run_checked")
    op.execute("DROP INDEX IF EXISTS ix_watering_runs_zone_created")
    op.execute("DROP INDEX IF EXISTS ix_watering_runs_zone_status_created")
    op.execute("DROP INDEX IF EXISTS ix_schedules_zone_active")

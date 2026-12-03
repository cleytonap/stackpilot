#!/usr/bin/env python
"""
seed_quota.py — Quota Seeding Script for QA and Integration Testing

Sets the daily/monthly query usage of a workspace directly in the database.
Used to position quota state precisely before running evals or manual QA.

Usage:
    # Set workspace 1 to 49 of 50 queries used today
    python evals/seed_quota.py --workspace-id 1 --used-today 49

    # Set workspace 1 to the exact limit (blocked)
    python evals/seed_quota.py --workspace-id 1 --used-today 50

    # Reset quota (simulate midnight reset)
    python evals/seed_quota.py --workspace-id 1 --used-today 0

    # Also override workspace timezone (for timezone reset tests)
    python evals/seed_quota.py --workspace-id 1 --used-today 49 --timezone "America/New_York"

    # Also override daily limit in ai_config (for cheap eval setup)
    python evals/seed_quota.py --workspace-id 1 --used-today 2 --daily-limit 3
"""

import sys
import os
import argparse
from datetime import datetime

# Add backend root to path so app imports work when run from repo root or backend/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.db.session import SessionLocal
from app.models.subscription import Subscription


def parse_args():
    parser = argparse.ArgumentParser(
        description="Seed workspace quota state for QA and integration testing."
    )
    parser.add_argument(
        "--workspace-id",
        type=int,
        required=True,
        help="ID of the workspace whose quota will be seeded.",
    )
    parser.add_argument(
        "--used-today",
        type=int,
        required=True,
        help="Number of queries to set as used today (queries_used_today).",
    )
    parser.add_argument(
        "--used-month",
        type=int,
        default=None,
        help="Number of queries to set as used this month (queries_used_this_month). "
             "Defaults to the same value as --used-today if not specified.",
    )
    parser.add_argument(
        "--timezone",
        type=str,
        default=None,
        help="Override workspace.timezone (e.g. 'America/New_York'). "
             "Useful for testing timezone-aware reset behaviour.",
    )
    parser.add_argument(
        "--daily-limit",
        type=int,
        default=None,
        help="Override the daily query limit on ai_config for the workspace. "
             "Useful for cheap eval setups (e.g. limit=3 so seed=2 is near edge).",
    )
    return parser.parse_args()


def seed_quota(
    workspace_id: int,
    used_today: int,
    used_month: int | None = None,
    timezone: str | None = None,
    daily_limit: int | None = None,
) -> None:
    if used_month is None:
        used_month = used_today

    db = SessionLocal()
    try:
        # --- Subscription ---
        subscription = (
            db.query(Subscription)
            .filter(Subscription.workspace_id == workspace_id)
            .first()
        )
        if subscription is None:
            print(
                f"[ERROR] No subscription found for workspace_id={workspace_id}. "
                "Make sure the workspace exists and has a subscription record."
            )
            sys.exit(1)

        old_today = subscription.queries_used_today
        old_month = subscription.queries_used_this_month

        subscription.queries_used_today = used_today
        subscription.queries_used_this_month = used_month
        # Set last_query_date to now so the daily reset logic doesn't fire immediately
        subscription.last_query_date = datetime.utcnow()

        print(
            f"[subscription] workspace_id={workspace_id} | "
            f"queries_used_today: {old_today} → {used_today} | "
            f"queries_used_this_month: {old_month} → {used_month}"
        )

        # --- Workspace timezone (optional) ---
        if timezone is not None:
            from app.models.workspace import Workspace  # lazy import

            workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
            if workspace is None:
                print(f"[ERROR] Workspace id={workspace_id} not found.")
                sys.exit(1)
            old_tz = getattr(workspace, "timezone", None)
            workspace.timezone = timezone
            print(f"[workspace]    timezone: {old_tz!r} → {timezone!r}")

        # --- AI config daily limit (optional) ---
        if daily_limit is not None:
            _patch_daily_limit(db, workspace_id, daily_limit)

        db.commit()
        print("[OK] Quota seeded successfully.")

    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Failed to seed quota: {exc}")
        raise
    finally:
        db.close()


def _patch_daily_limit(db, workspace_id: int, daily_limit: int) -> None:
    """Override the daily query limit on the workspace's ai_config, if the model exists."""
    try:
        from app.models.ai_config import AIConfig  # lazy import — model may evolve

        ai_config = (
            db.query(AIConfig)
            .filter(AIConfig.workspace_id == workspace_id)
            .first()
        )
        if ai_config is None:
            print(
                f"[WARN] No AIConfig found for workspace_id={workspace_id}. "
                "Skipping --daily-limit override."
            )
            return

        # Support both attribute names used across different schema versions
        attr = None
        for candidate in ("daily_actions_limit", "queries_per_day", "daily_limit"):
            if hasattr(ai_config, candidate):
                attr = candidate
                break

        if attr is None:
            print(
                "[WARN] AIConfig has no known daily-limit attribute. "
                "Skipping --daily-limit override."
            )
            return

        old_limit = getattr(ai_config, attr)
        setattr(ai_config, attr, daily_limit)
        print(f"[ai_config]    {attr}: {old_limit} → {daily_limit}")

    except ImportError:
        print("[WARN] Could not import AIConfig model. Skipping --daily-limit override.")


if __name__ == "__main__":
    args = parse_args()
    seed_quota(
        workspace_id=args.workspace_id,
        used_today=args.used_today,
        used_month=args.used_month,
        timezone=args.timezone,
        daily_limit=args.daily_limit,
    )

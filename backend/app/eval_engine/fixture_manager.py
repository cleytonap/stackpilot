"""
FixtureManager — Ephemeral user provisioning for test suites.

Creates a temporary user with the exact state required by a test suite's
prerequisites. After the run, the user is torn down (hard delete with CASCADE).

Uses a handler pattern for extensibility: each prerequisite type
(credentials, subscription, etc.) is handled by a dedicated method.

Usage:
    from app.eval_engine.fixture_manager import FixtureManager
    from app.eval_engine.prerequisite_checker import PrerequisiteChecker

    manager = FixtureManager()
    check_result = PrerequisiteChecker.validate(manifest, mode="sandbox")
    context = manager.setup(manifest, check_result)
    try:
        # ... run tests with context.user ...
    finally:
        manager.teardown(context)
"""

import atexit
import logging
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.encryption import encryption_service
from app.db.session import SessionLocal
from app.models.api_credential import APICredential
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.models.subscription import Subscription, PlanType
from app.eval_engine.prerequisite_checker import CheckResult
from app.eval_engine.suite_manifest import SuiteManifest

logger = logging.getLogger(__name__)

# Domain used for ephemeral test users — makes cleanup queries trivial
TEST_USER_DOMAIN = "stackpilot.test"

# Max age for stale ephemeral users (cleanup safety net)
STALE_THRESHOLD_HOURS = 1


@dataclass
class FixtureContext:
    """
    Immutable context returned by FixtureManager.setup().

    Contains all resources provisioned for the test run.
    """

    user: User
    workspace: Workspace
    db: Session
    run_id: str = ""
    is_ephemeral: bool = True
    created_credentials: List[str] = field(default_factory=list)

    def __repr__(self) -> str:
        return (
            f"<FixtureContext user={self.user.email} "
            f"workspace={self.workspace.slug} "
            f"credentials={self.created_credentials}>"
        )


class FixtureManager:
    """
    Manages ephemeral user lifecycles for eval test runs.

    Each call to setup() creates a new isolated user+workspace.
    teardown() hard-deletes everything via CASCADE.
    cleanup_stale() removes orphans from crashed runs.
    """

    def __init__(self, db: Optional[Session] = None):
        """
        Args:
            db: SQLAlchemy session. If None, creates a new one.
        """
        self._owns_db = db is None
        self.db = db or SessionLocal()

    def setup_existing_user(self, email: str) -> FixtureContext:
        """
        Create a FixtureContext from an existing user in the database.

        No ephemeral resources are created — the user and workspace
        already exist and will NOT be deleted on teardown.

        Args:
            email: Email of the existing user.

        Returns:
            FixtureContext with is_ephemeral=False.

        Raises:
            ValueError: If user not found or has no workspace.
        """
        user = self.db.query(User).filter(User.email == email).first()
        if not user:
            raise ValueError(f"User not found: {email}")

        workspace = user.get_primary_workspace()
        if not workspace:
            raise ValueError(f"User {email} has no workspace")

        # Get existing credentials to report in context
        existing_creds = (
            self.db.query(APICredential.provider)
            .filter(APICredential.workspace_id == workspace.id)
            .all()
        )
        created_credentials = [c[0] for c in existing_creds]

        run_id = uuid.uuid4().hex[:12]

        context = FixtureContext(
            user=user,
            workspace=workspace,
            db=self.db,
            run_id=run_id,
            is_ephemeral=False,
            created_credentials=created_credentials,
        )

        logger.info(f"[FixtureManager] Using existing user: {context}")
        return context

    def setup(
        self,
        manifest: SuiteManifest,
        check_result: CheckResult,
    ) -> FixtureContext:
        """
        Provision an ephemeral user matching the suite's prerequisites.

        Args:
            manifest: Parsed suite manifest with prerequisites.
            check_result: Validated prerequisite check (contains resolved API keys).

        Returns:
            FixtureContext with user, workspace, and metadata.
        """
        run_id = uuid.uuid4().hex[:12]
        email = f"eval_{run_id}@{TEST_USER_DOMAIN}"

        logger.info(f"[FixtureManager] Setting up ephemeral user: {email}")

        # 1. Create user
        user = User(
            email=email,
            full_name=f"Eval Run {run_id}",
            hashed_password=secrets.token_urlsafe(32),
            is_active=True,
            email_verified=True,
        )
        self.db.add(user)
        self.db.flush()  # get user.id

        # 2. Create workspace
        workspace = self._create_workspace(user, run_id)

        # 3. Handle credentials prerequisite
        created_providers = self._setup_credentials(
            user, workspace, manifest.credentials, check_result.resolved_keys
        )

        self.db.commit()
        self.db.refresh(user)
        self.db.refresh(workspace)

        context = FixtureContext(
            user=user,
            workspace=workspace,
            db=self.db,
            run_id=run_id,
            created_credentials=created_providers,
        )

        logger.info(f"[FixtureManager] Setup complete: {context}")

        # Register atexit handler as safety net
        atexit.register(self._atexit_teardown, context)

        return context

    def teardown(self, context: FixtureContext) -> None:
        """
        Hard-delete the ephemeral user and all associated data.

        CASCADE on foreign keys handles credentials, workspace members, etc.
        Skips deletion for non-ephemeral users (existing users).

        Args:
            context: FixtureContext returned by setup() or setup_existing_user().
        """
        if not context.is_ephemeral:
            logger.info(
                f"[FixtureManager] Skipping teardown for existing user: "
                f"{context.user.email}"
            )
            return

        try:
            email = context.user.email

            # Delete workspace first (CASCADE handles members, credentials, etc.)
            self.db.delete(context.workspace)
            self.db.flush()

            # Delete user (CASCADE handles remaining relationships)
            self.db.delete(context.user)
            self.db.commit()

            logger.info(f"[FixtureManager] Teardown complete: {email}")

        except Exception as e:
            logger.error(f"[FixtureManager] Teardown error: {e}")
            self.db.rollback()
        finally:
            # Unregister atexit handler (no longer needed)
            try:
                atexit.unregister(self._atexit_teardown)
            except Exception:
                pass

    def cleanup_stale(self) -> int:
        """
        Delete ephemeral users older than STALE_THRESHOLD_HOURS.

        Called at runner startup as a safety net for crashed runs.

        Returns:
            Number of stale users deleted.
        """
        threshold = datetime.utcnow() - timedelta(hours=STALE_THRESHOLD_HOURS)

        stale_users = (
            self.db.query(User)
            .filter(
                User.email.like(f"%@{TEST_USER_DOMAIN}"),
                User.created_at < threshold,
            )
            .all()
        )

        if not stale_users:
            return 0

        count = len(stale_users)
        for user in stale_users:
            logger.warning(
                f"[FixtureManager] Cleaning stale user: {user.email} "
                f"(created: {user.created_at})"
            )
            # Delete associated workspaces first
            workspaces = (
                self.db.query(Workspace)
                .join(WorkspaceMember)
                .filter(WorkspaceMember.user_id == user.id)
                .all()
            )
            for ws in workspaces:
                self.db.delete(ws)

            self.db.delete(user)

        self.db.commit()
        logger.info(f"[FixtureManager] Cleaned {count} stale user(s)")
        return count

    def close(self) -> None:
        """Close the DB session if we own it."""
        if self._owns_db:
            self.db.close()

    # ── Handlers ──────────────────────────────────────────────────────────

    def _create_workspace(self, user: User, run_id: str) -> Workspace:
        """Create a workspace for the ephemeral user."""
        slug = f"eval-{run_id}"

        workspace = Workspace(
            name=f"Eval Workspace {run_id}",
            slug=slug,
            is_active=True,
            invite_token=Workspace.generate_invite_token(),
        )
        self.db.add(workspace)
        self.db.flush()  # get workspace.id

        # Add user as owner
        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=WorkspaceRole.OWNER.value,
            joined_at=datetime.utcnow(),
        )
        self.db.add(member)

        # Create FREE subscription
        subscription = Subscription(
            workspace_id=workspace.id,
            plan_type=PlanType.FREE.value,
            is_active=True,
            current_period_start=datetime.utcnow(),
        )
        self.db.add(subscription)

        # Set as user's current workspace
        user.current_workspace_id = workspace.id

        self.db.flush()
        return workspace

    def _setup_credentials(
        self,
        user: User,
        workspace: Workspace,
        providers: List[str],
        resolved_keys: dict,
    ) -> List[str]:
        """
        Credential handler: creates APICredential rows for required providers.

        Args:
            user: The ephemeral user.
            workspace: The user's workspace.
            providers: List of provider names from the manifest.
            resolved_keys: Dict of provider -> API key (from PrerequisiteChecker).

        Returns:
            List of provider names that were provisioned.
        """
        created = []

        for provider in providers:
            api_key = resolved_keys.get(provider)
            if not api_key:
                # In mock mode, use a dummy token
                api_key = f"dummy_token_{provider}"

            credential = APICredential(
                user_id=user.id,
                workspace_id=workspace.id,
                provider=provider,
                nickname=f"Eval {provider}",
                encrypted_token=encryption_service.encrypt(api_key),
                is_active=True,
            )
            self.db.add(credential)
            created.append(provider)

        if created:
            logger.info(
                f"[FixtureManager] Provisioned credentials: {', '.join(created)}"
            )

        return created

    # ── Internal ──────────────────────────────────────────────────────────

    def _atexit_teardown(self, context: FixtureContext) -> None:
        """Safety net: teardown on process exit if not already done."""
        try:
            if context.user and context.db:
                logger.warning(
                    f"[FixtureManager] atexit teardown triggered for {context.user.email}"
                )
                self.teardown(context)
        except Exception as e:
            logger.error(f"[FixtureManager] atexit teardown failed: {e}")

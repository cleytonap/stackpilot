#!/usr/bin/env python3
"""
seed_asaas_advanced.py — One-time setup for the asaas_advanced eval suite.

Creates a rich, realistic dataset in Asaas Sandbox and registers a fixed
test user in the local database. Designed to be idempotent: safe to run
multiple times without duplicating data.

Usage:
    # Pass API key as env var (recommended)
    ASAAS_ADVANCED_KEY="$key" python evals/seed_asaas_advanced.py

    # Or as CLI arg
    python evals/seed_asaas_advanced.py --api-key "$key"

    # Only refresh credential in local DB (skip Asaas population)
    ASAAS_ADVANCED_KEY="$key" python evals/seed_asaas_advanced.py --update-credentials

    # Dry run: show what would be created without actually doing it
    python evals/seed_asaas_advanced.py --dry-run

After running, execute the suite with:
    python run_evals.py --file evals/suites/asaas_advanced.jsonl
"""

import sys
import os
import argparse
import time
import logging
from datetime import datetime, timedelta
from typing import Optional

import httpx

# Add backend root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────

ASAAS_SANDBOX_URL = "https://api-sandbox.asaas.com/v3"
TEST_USER_EMAIL = "eval-asaas-advanced@stackpilot.internal"
TEST_USER_NAME = "Eval Asaas Advanced"
PROVIDER_NAME = "asaas_sandbox"
EVAL_PREFIX = "EVAL_ADVANCED"

# Rate limiting: stay safely under Asaas Sandbox limit (100 RPM).
# At 300ms per request, 280 total requests = ~90s, well under 100 RPM.
REQUEST_DELAY_MS = 300  # ms between every request (GET and POST)


# ── Client Data ────────────────────────────────────────────────────────────────

def _days_ago(n: int) -> str:
    return (datetime.now() - timedelta(days=n)).strftime("%Y-%m-%d")

def _days_from_now(n: int) -> str:
    return (datetime.now() + timedelta(days=n)).strftime("%Y-%m-%d")


# 20 synthetic test clients across 6 behavioral profiles (all IDs/emails/phones are dummy placeholders)
CLIENTS = [
    # ── EVAL_PONTUAL (5) — Always pays on time, steady volume
    {
        "extRef": f"{EVAL_PREFIX}_PONTUAL_001",
        "name": "Distribuidora Norte Ltda",
        "cpfCnpj": "00000000000101",
        "email": "financeiro@distribuidoranorte.example.com",
        "phone": "11987650001",
        "profile": "PONTUAL",
    },
    {
        "extRef": f"{EVAL_PREFIX}_PONTUAL_002",
        "name": "Tech Solutions ME",
        "cpfCnpj": "00000000000102",
        "email": "contato@techsolutions.example.com",
        "phone": "11987650002",
        "profile": "PONTUAL",
    },
    {
        "extRef": f"{EVAL_PREFIX}_PONTUAL_003",
        "name": "Mariana Fernandes",
        "cpfCnpj": "00000000003",
        "email": "mariana.fernandes@example.com",
        "phone": "21987650003",
        "profile": "PONTUAL",
    },
    {
        "extRef": f"{EVAL_PREFIX}_PONTUAL_004",
        "name": "Agropecuária São João Eireli",
        "cpfCnpj": "00000000000104",
        "email": "agropecuaria.saojoao@example.com",
        "phone": "19987650004",
        "profile": "PONTUAL",
    },
    {
        "extRef": f"{EVAL_PREFIX}_PONTUAL_005",
        "name": "Carlos Eduardo Lima",
        "cpfCnpj": "00000000005",
        "email": "carlos.lima@example.com",
        "phone": "31987650005",
        "profile": "PONTUAL",
    },
    # ── EVAL_ATRASO_LEVE (4) — Pays 5-10 days after due date
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_LEVE_001",
        "name": "Studio Digital Criativo",
        "cpfCnpj": "00000000000106",
        "email": "studio@digitalcriativo.example.com",
        "phone": "11987650006",
        "profile": "ATRASO_LEVE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_LEVE_002",
        "name": "Fernanda Costa",
        "cpfCnpj": "00000000007",
        "email": "fernanda.costa@example.com",
        "phone": "21987650007",
        "profile": "ATRASO_LEVE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_LEVE_003",
        "name": "Construtos e Reformas ME",
        "cpfCnpj": "00000000000108",
        "email": "comercial@construtos.example.com",
        "phone": "19987650008",
        "profile": "ATRASO_LEVE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_LEVE_004",
        "name": "Pedro Alves Consultoria",
        "cpfCnpj": "00000000009",
        "email": "pedro.alves@example.com",
        "phone": "11987650009",
        "profile": "ATRASO_LEVE",
    },
    # ── EVAL_ATRASO_GRAVE (3) — Pays 20-40 days late, chronic
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_GRAVE_001",
        "name": "Lacerda Transportes Eireli",
        "cpfCnpj": "00000000000110",
        "email": "financeiro@lacerdatransportes.example.com",
        "phone": "11987650010",
        "profile": "ATRASO_GRAVE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_GRAVE_002",
        "name": "Grupo Comércio Unido SA",
        "cpfCnpj": "00000000000111",
        "email": "contas@grupocomerciounido.example.com",
        "phone": "21987650011",
        "profile": "ATRASO_GRAVE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_ATRASO_GRAVE_003",
        "name": "Roberto Nascimento",
        "cpfCnpj": "00000000012",
        "email": "roberto.nascimento@example.com",
        "phone": "31987650012",
        "profile": "ATRASO_GRAVE",
    },
    # ── EVAL_INADIMPLENTE (3) — Has open OVERDUE charges, no payment
    {
        "extRef": f"{EVAL_PREFIX}_INADIMPLENTE_001",
        "name": "Solar Engenharia Ltda",
        "cpfCnpj": "00000000000113",
        "email": "contato@solarengenharia.example.com",
        "phone": "11987650013",
        "profile": "INADIMPLENTE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_INADIMPLENTE_002",
        "name": "Gráfica Impressão Rápida ME",
        "cpfCnpj": "00000000000114",
        "email": "graficaimpressao@example.com",
        "phone": "51987650014",
        "profile": "INADIMPLENTE",
    },
    {
        "extRef": f"{EVAL_PREFIX}_INADIMPLENTE_003",
        "name": "Juliana Ramos",
        "cpfCnpj": "00000000015",
        "email": "juliana.ramos@example.com",
        "phone": "41987650015",
        "profile": "INADIMPLENTE",
    },
    # ── EVAL_CHURN (3) — High volume historically, dropped >60% recently
    {
        "extRef": f"{EVAL_PREFIX}_CHURN_001",
        "name": "Mega Varejo Atacadista Ltda",
        "cpfCnpj": "00000000000116",
        "email": "financeiro@megavarejo.example.com",
        "phone": "11987650016",
        "profile": "CHURN",
    },
    {
        "extRef": f"{EVAL_PREFIX}_CHURN_002",
        "name": "Oficina Mecânica Top Eireli",
        "cpfCnpj": "00000000017",
        "email": "oficina.top@example.com",
        "phone": "31987650017",
        "profile": "CHURN",
    },
    {
        "extRef": f"{EVAL_PREFIX}_CHURN_003",
        "name": "André Souza",
        "cpfCnpj": "00000000018",
        "email": "andre.souza@example.com",
        "phone": "21987650018",
        "profile": "CHURN",
    },
    # ── EVAL_NOVO (2) — Recent clients, short history
    {
        "extRef": f"{EVAL_PREFIX}_NOVO_001",
        "name": "Startup Innova Dev",
        "cpfCnpj": "00000000019",
        "email": "contato@innovadev.example.com",
        "phone": "11987650019",
        "profile": "NOVO",
    },
    {
        "extRef": f"{EVAL_PREFIX}_NOVO_002",
        "name": "Lucia Pereira",
        "cpfCnpj": "00000000020",
        "email": "lucia.pereira@example.com",
        "phone": "11987650020",
        "profile": "NOVO",
    },
]


def build_payment_specs(client_id: str, ext_ref: str, profile: str) -> list[dict]:
    """Build payment specifications for a client based on their behavioral profile, using only future dates."""
    specs = []

    if profile == "PONTUAL":
        # Simulate 6 months of paid-on-time history as future payments that will be paid on time
        for i in range(6, 0, -1):
            due = _days_from_now(i * 30)  # Future date
            specs.append({
                "extRef": f"{ext_ref}_PMT_{i:02d}",
                "customer": client_id,
                "billingType": "BOLETO",
                "value": round(1500 + (i * 100), 2),
                "dueDate": due,
                "description": f"Mensalidade serviços #{7 - i:02d} (futura)",
            })
        # 2 additional future (PENDING)
        for i in range(1, 3):
            specs.append({
                "extRef": f"{ext_ref}_PMT_FUTURE_{i:02d}",
                "customer": client_id,
                "billingType": "PIX",
                "value": 1800.00,
                "dueDate": _days_from_now(i * 15),
                "description": f"Serviço agendado #{i:02d}",
            })

    elif profile == "ATRASO_LEVE":
        # Simulate 5 months of paid history (they pay 7-10 days late) as future payments
        for i in range(5, 0, -1):
            due = _days_from_now(i * 30 + 7)  # Due in future, implies it will be paid late
            specs.append({
                "extRef": f"{ext_ref}_PMT_{i:02d}",
                "customer": client_id,
                "billingType": "BOLETO",
                "value": round(900 + (i * 50), 2),
                "dueDate": due,
                "description": f"Contrato mensal ref {i:02d} (futura, atraso leve)",
            })
        # 1 currently overdue (simulated as a future payment that will be late)
        specs.append({
            "extRef": f"{ext_ref}_PMT_OVERDUE",
            "customer": client_id,
            "billingType": "BOLETO",
            "value": 950.00,
            "dueDate": _days_from_now(8),  # Due in 8 days, implies it will be late
            "description": "Mensalidade futura com atraso leve esperado",
        })
        # 1 upcoming
        specs.append({
            "extRef": f"{ext_ref}_PMT_FUTURE",
            "customer": client_id,
            "billingType": "PIX",
            "value": 950.00,
            "dueDate": _days_from_now(22),
            "description": "Próxima mensalidade",
        })

    elif profile == "ATRASO_GRAVE":
        # Simulate 4 months of paid history (late by 25-35 days) as future payments
        for i in range(4, 0, -1):
            due = _days_from_now(i * 30 + 30)  # Due in future, implies chronic late
            specs.append({
                "extRef": f"{ext_ref}_PMT_{i:02d}",
                "customer": client_id,
                "billingType": "BOLETO",
                "value": round(2000 + (i * 200), 2),
                "dueDate": due,
                "description": f"Parcela #{i:02d} — histórico atraso (futura)",
            })
        # 2 currently overdue (simulated as future payments that will be very late)
        specs.append({
            "extRef": f"{ext_ref}_PMT_OVERDUE_30",
            "customer": client_id,
            "billingType": "BOLETO",
            "value": 2200.00,
            "dueDate": _days_from_now(35),  # Due in 35 days, implies very late
            "description": "Parcela futura com atraso grave esperado (35d)",
        })
        specs.append({
            "extRef": f"{ext_ref}_PMT_OVERDUE_60",
            "customer": client_id,
            "billingType": "BOLETO",
            "value": 2000.00,
            "dueDate": _days_from_now(65),  # Due in 65 days, implies very late
            "description": "Parcela futura com atraso grave esperado (65d)",
        })

    elif profile == "INADIMPLENTE":
        # Few charges, very close due dates, descriptions signal collection attempts
        # Simulates a customer who has essentially stopped paying
        for i, days in enumerate([3, 10, 17], start=1):
            specs.append({
                "extRef": f"{ext_ref}_PMT_{i:02d}",
                "customer": client_id,
                "billingType": "BOLETO",
                "value": 1300.00,
                "dueDate": _days_from_now(days),
                "description": f"Cobrança em aberto — 2ª tentativa contato #{i:02d}",
            })

    elif profile == "CHURN":
        # Very few, very low-value future payments
        # Simulates a client who used to buy a lot but volume has collapsed
        for i, (v, d) in enumerate([(400, 12), (350, 40)], start=1):
            specs.append({
                "extRef": f"{ext_ref}_PMT_LOW_{i:02d}",
                "customer": client_id,
                "billingType": "PIX",
                "value": v,
                "dueDate": _days_from_now(d),
                "description": f"Serviço avulso — volume muito reduzido #{i:02d}",
            })

    elif profile == "NOVO":
        # Only 2 upcoming charges — brand new client
        specs.append({
            "extRef": f"{ext_ref}_PMT_FIRST",
            "customer": client_id,
            "billingType": "PIX",
            "value": 750.00,
            "dueDate": _days_from_now(7),
            "description": "Primeira mensalidade — cliente novo",
        })
        specs.append({
            "extRef": f"{ext_ref}_PMT_UPCOMING",
            "customer": client_id,
            "billingType": "PIX",
            "value": 750.00,
            "dueDate": _days_from_now(37),
            "description": "Segunda mensalidade — cliente novo",
        })

    return specs


# ── Asaas API helpers ─────────────────────────────────────────────────────────

class AsaasClient:
    """Minimal Asaas API client for seeding purposes."""

    def __init__(self, api_key: str, dry_run: bool = False):
        self.headers = {"access_token": api_key, "Content-Type": "application/json"}
        self.base_url = ASAAS_SANDBOX_URL
        self.dry_run = dry_run

    def _get(self, path: str, params: dict = None) -> dict:
        time.sleep(REQUEST_DELAY_MS / 1000)  # rate limiting
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}{path}", headers=self.headers, params=params or {})
            r.raise_for_status()
            return r.json()

    def _post(self, path: str, body: dict) -> dict:
        if self.dry_run:
            logger.info(f"[DRY-RUN] POST {path} body={body}")
            return {"id": f"dry_{hash(str(body)) % 10000}", **body}
        time.sleep(REQUEST_DELAY_MS / 1000)
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{self.base_url}{path}", headers=self.headers, json=body)
            try:
                r.raise_for_status()
            except httpx.HTTPStatusError as e:
                logger.error(f"POST {path} failed: {r.status_code} - {r.text}")
                raise
            return r.json()

    def find_by_external_ref(self, path: str, ext_ref: str) -> Optional[dict]:
        """Search for an object by externalReference. Returns None if not found."""
        try:
            result = self._get(path, {"externalReference": ext_ref})
            items = result.get("data", [])
            return items[0] if items else None
        except httpx.HTTPStatusError:
            return None

    def get_or_create_customer(self, client_spec: dict) -> tuple[str, bool]:
        """
        Find a customer by externalReference or create it.
        Returns (customer_id, created: bool).
        """
        ext_ref = client_spec["extRef"]
        existing = self.find_by_external_ref("/customers", ext_ref)
        if existing:
            logger.info(f"  [SKIP] Customer exists: {client_spec['name']} ({existing['id']})")
            return existing["id"], False

        body = {
            "name": client_spec["name"],
            "cpfCnpj": client_spec["cpfCnpj"],
            "email": client_spec["email"],
            "phone": client_spec["phone"],
            "externalReference": ext_ref,
            "notificationDisabled": True,  # Don't send real emails during tests
        }
        created = self._post("/customers", body)
        logger.info(f"  [CREATED] Customer: {client_spec['name']} ({created['id']})")
        return created["id"], True

    def get_or_create_payment(self, payment_spec: dict) -> tuple[str, bool]:
        """
        Find a payment by externalReference or create it.
        Returns (payment_id, created: bool).
        """
        ext_ref = payment_spec["extRef"]
        existing = self.find_by_external_ref("/payments", ext_ref)
        if existing:
            logger.info(f"  [SKIP] Payment exists: {ext_ref} ({existing['id']})")
            return existing["id"], False

        body = {
            "customer": payment_spec["customer"],
            "billingType": payment_spec["billingType"],
            "value": payment_spec["value"],
            "dueDate": payment_spec["dueDate"],
            "description": payment_spec.get("description", ""),
            "externalReference": ext_ref,
        }
        created = self._post("/payments", body)
        logger.info(f"  [CREATED] Payment: {ext_ref} R${payment_spec['value']} due {payment_spec['dueDate']} ({created['id']})")
        return created["id"], True


# ── Asaas Population ──────────────────────────────────────────────────────────

def populate_asaas(api_key: str, dry_run: bool = False) -> dict:
    """
    Populate Asaas Sandbox with realistic, varied test data.
    Idempotent: skips resources that already exist.

    Returns summary stats.
    """
    logger.info("=" * 60)
    logger.info("STEP 1: Populating Asaas Sandbox")
    logger.info("=" * 60)

    client = AsaasClient(api_key, dry_run=dry_run)
    stats = {"customers_created": 0, "customers_skipped": 0, "payments_created": 0, "payments_skipped": 0}

    for client_spec in CLIENTS:
        logger.info(f"\n→ {client_spec['profile']}: {client_spec['name']}")

        # Create or find customer
        customer_id, created = client.get_or_create_customer(client_spec)
        if created:
            stats["customers_created"] += 1
        else:
            stats["customers_skipped"] += 1

        # Build and create payments for this client
        payment_specs = build_payment_specs(customer_id, client_spec["extRef"], client_spec["profile"])
        for pspec in payment_specs:
            _, p_created = client.get_or_create_payment(pspec)
            if p_created:
                stats["payments_created"] += 1
            else:
                stats["payments_skipped"] += 1

    logger.info(f"\n✓ Customers: {stats['customers_created']} created, {stats['customers_skipped']} skipped")
    logger.info(f"✓ Payments: {stats['payments_created']} created, {stats['payments_skipped']} skipped")
    return stats


# ── Local DB User Registration ────────────────────────────────────────────────

def register_local_user(api_key: str, dry_run: bool = False) -> None:
    """
    Register (or update credentials of) the fixed eval user in the local database.
    """
    logger.info("\n" + "=" * 60)
    logger.info("STEP 2: Registering local DB user")
    logger.info("=" * 60)

    if dry_run:
        logger.info(f"[DRY-RUN] Would create/update user: {TEST_USER_EMAIL}")
        logger.info(f"[DRY-RUN] Would set {PROVIDER_NAME} credential in DB")
        return

    # Import here to avoid issues if running without DB configured
    from dotenv import load_dotenv
    load_dotenv()

    from app.db.session import SessionLocal
    from app.models.user import User
    from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
    from app.models.subscription import Subscription, PlanType
    from app.models.api_credential import APICredential
    from app.core.encryption import encryption_service
    import secrets

    db = SessionLocal()
    try:
        # ── Find or create user ──
        user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()
        if user:
            logger.info(f"[SKIP] User already exists: {TEST_USER_EMAIL} (id={user.id})")
        else:
            user = User(
                email=TEST_USER_EMAIL,
                full_name=TEST_USER_NAME,
                hashed_password=secrets.token_urlsafe(32),
                is_active=True,
                email_verified=True,
            )
            db.add(user)
            db.flush()
            logger.info(f"[CREATED] User: {TEST_USER_EMAIL} (id={user.id})")

        # ── Find or create workspace ──
        workspace = user.get_primary_workspace() if user.id else None

        if not workspace:
            workspace = Workspace(
                name="Eval Asaas Advanced",
                slug="eval-asaas-advanced",
                is_active=True,
                invite_token=Workspace.generate_invite_token(),
            )
            db.add(workspace)
            db.flush()

            member = WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user.id,
                role=WorkspaceRole.OWNER.value,
                joined_at=datetime.utcnow(),
            )
            db.add(member)

            subscription = Subscription(
                workspace_id=workspace.id,
                plan_type=PlanType.FREE.value,
                is_active=True,
                current_period_start=datetime.utcnow(),
            )
            db.add(subscription)

            user.current_workspace_id = workspace.id
            db.flush()
            logger.info(f"[CREATED] Workspace: {workspace.slug} (id={workspace.id})")
        else:
            logger.info(f"[SKIP] Workspace already exists: {workspace.slug} (id={workspace.id})")

        # ── Find or update credential ──
        existing_cred = (
            db.query(APICredential)
            .filter(
                APICredential.workspace_id == workspace.id,
                APICredential.provider == PROVIDER_NAME,
            )
            .first()
        )

        encrypted_key = encryption_service.encrypt(api_key)

        if existing_cred:
            existing_cred.encrypted_token = encrypted_key
            existing_cred.is_active = True
            logger.info(f"[UPDATED] Credential for provider '{PROVIDER_NAME}' — key refreshed")
        else:
            cred = APICredential(
                user_id=user.id,
                workspace_id=workspace.id,
                provider=PROVIDER_NAME,
                nickname="Asaas Sandbox — Eval Advanced",
                encrypted_token=encrypted_key,
                is_active=True,
            )
            db.add(cred)
            logger.info(f"[CREATED] Credential for provider '{PROVIDER_NAME}'")

        db.commit()
        logger.info(f"\n✓ User '{TEST_USER_EMAIL}' ready in local DB")
        logger.info(f"  Run evals with: python run_evals.py --file evals/suites/asaas_advanced.jsonl")

    except Exception as e:
        db.rollback()
        logger.error(f"[ERROR] Failed to register user: {e}")
        raise
    finally:
        db.close()


# ── CLI ────────────────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(
        description="One-time setup for the asaas_advanced eval suite."
    )
    parser.add_argument(
        "--api-key",
        help="Asaas Sandbox API key. Also read from ASAAS_ADVANCED_KEY env var.",
    )
    parser.add_argument(
        "--update-credentials",
        action="store_true",
        help="Only update the local DB credential — skip Asaas population.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be created without actually doing it.",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Resolve API key: CLI arg > env var
    api_key = args.api_key or os.getenv("ASAAS_ADVANCED_KEY")
    if not api_key:
        logger.error(
            "API key not provided. Use --api-key or set ASAAS_ADVANCED_KEY env var."
        )
        sys.exit(1)

    if args.dry_run:
        logger.info("⚠️  DRY RUN mode — no actual changes will be made\n")

    if not args.update_credentials:
        populate_asaas(api_key, dry_run=args.dry_run)

    register_local_user(api_key, dry_run=args.dry_run)

    logger.info("\n✅  Setup complete!")


if __name__ == "__main__":
    main()

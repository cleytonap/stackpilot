#!/usr/bin/env python3
"""
seed_mercadopago_advanced.py - one-time setup for mercadopago_advanced evals.

Goals:
1) Populate Mercado Pago Sandbox with realistic payment volume (idempotent).
2) Register/update a fixed local eval user and credential in local DB.

Usage:
    MERCADOPAGO_ADVANCED_KEY="$token" python evals/seed_mercadopago_advanced.py
    python evals/seed_mercadopago_advanced.py --api-key "$token"
    python evals/seed_mercadopago_advanced.py --update-credentials
    python evals/seed_mercadopago_advanced.py --dry-run
"""

import argparse
import logging
import os
import secrets
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import httpx

# Add backend root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

BASE_URL = "https://api.mercadopago.com"
TEST_USER_EMAIL = "eval-mercadopago-advanced@stackpilot.internal"
TEST_USER_NAME = "Eval MercadoPago Advanced"
PROVIDER_NAME = "mercadopago_sandbox"
EVAL_PREFIX_BASE = "EVAL_MP_ADV"
WORKSPACE_TZ = ZoneInfo("America/Sao_Paulo")

DEFAULT_WINDOW_DAYS = 120
DEFAULT_MIN_APPROVED = 40

DEFAULT_TARGET_APPROVED = 180
DEFAULT_TARGET_IN_PROCESS = 12
DEFAULT_TARGET_REJECTED = 12
DEFAULT_TARGET_PIX_PENDING = 8

REQUEST_DELAY_MS = 180

# Known MP test cards used in sandbox flows.
CARD_VARIANTS = [
    {"payment_method_id": "visa", "card_number": "0000000000000000"},
    {"payment_method_id": "master", "card_number": "0000000000000000"},
]

# Special cardholder names to control test outcomes.
CARDHOLDER_APPROVED = "APRO"
CARDHOLDER_IN_PROCESS = "CONT"
CARDHOLDER_REJECTED_ROTATION = ["OTHE", "CALL", "FUND", "SECU"]


def _format_mp_datetime(dt: datetime) -> str:
    dt_utc = dt.astimezone(timezone.utc)
    return dt_utc.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _time_window(days: int) -> Dict[str, str]:
    now_utc = datetime.now(timezone.utc)
    begin = (now_utc - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = now_utc.replace(hour=23, minute=59, second=59, microsecond=0)
    return {
        "begin_date": _format_mp_datetime(begin),
        "end_date": _format_mp_datetime(end),
    }


def _month_window(now: Optional[datetime] = None) -> Dict[str, str]:
    local_now = (now or datetime.now(WORKSPACE_TZ)).astimezone(WORKSPACE_TZ)
    month_begin = local_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_end = local_now.replace(hour=23, minute=59, second=59, microsecond=0)
    return {
        "begin_date": _format_mp_datetime(month_begin),
        "end_date": _format_mp_datetime(month_end),
    }


def _batch_prefix(now: Optional[datetime] = None) -> str:
    local_now = (now or datetime.now(WORKSPACE_TZ)).astimezone(WORKSPACE_TZ)
    return f"{EVAL_PREFIX_BASE}_{local_now.strftime('%Y%m')}"


def _format_brl(value: float) -> str:
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _build_specs(
    batch_prefix: str,
    target_approved: int,
    target_in_process: int,
    target_rejected: int,
    target_pix_pending: int,
) -> List[Dict[str, Any]]:
    specs: List[Dict[str, Any]] = []

    # Approved card payments (mix visa/master).
    for i in range(1, target_approved + 1):
        card_variant = CARD_VARIANTS[(i - 1) % len(CARD_VARIANTS)]
        amount = round(35 + ((i * 17) % 1400) + (i % 3) * 0.37, 2)
        specs.append(
            {
                "kind": "card",
                "external_reference": f"{batch_prefix}_APPROVED_{i:03d}",
                "description": f"{batch_prefix} Approved card payment #{i:03d}",
                "amount": amount,
                "payment_method_id": card_variant["payment_method_id"],
                "card_number": card_variant["card_number"],
                "cardholder_name": CARDHOLDER_APPROVED,
                "expected_status": "approved",
            }
        )

    # In-process card payments.
    for i in range(1, target_in_process + 1):
        card_variant = CARD_VARIANTS[(i - 1) % len(CARD_VARIANTS)]
        amount = round(45 + ((i * 23) % 900) + 0.19, 2)
        specs.append(
            {
                "kind": "card",
                "external_reference": f"{batch_prefix}_IN_PROCESS_{i:03d}",
                "description": f"{batch_prefix} In-process card payment #{i:03d}",
                "amount": amount,
                "payment_method_id": card_variant["payment_method_id"],
                "card_number": card_variant["card_number"],
                "cardholder_name": CARDHOLDER_IN_PROCESS,
                "expected_status": "in_process",
            }
        )

    # Rejected card payments (rotate rejection reasons).
    for i in range(1, target_rejected + 1):
        card_variant = CARD_VARIANTS[(i - 1) % len(CARD_VARIANTS)]
        holder = CARDHOLDER_REJECTED_ROTATION[(i - 1) % len(CARDHOLDER_REJECTED_ROTATION)]
        amount = round(55 + ((i * 29) % 1100) + 0.73, 2)
        specs.append(
            {
                "kind": "card",
                "external_reference": f"{batch_prefix}_REJECTED_{i:03d}",
                "description": f"{batch_prefix} Rejected card payment #{i:03d}",
                "amount": amount,
                "payment_method_id": card_variant["payment_method_id"],
                "card_number": card_variant["card_number"],
                "cardholder_name": holder,
                "expected_status": "rejected",
            }
        )

    # PIX pending payments.
    for i in range(1, target_pix_pending + 1):
        amount = round(25 + ((i * 31) % 700) + 0.11, 2)
        specs.append(
            {
                "kind": "pix",
                "external_reference": f"{batch_prefix}_PIX_PENDING_{i:03d}",
                "description": f"{batch_prefix} Pix pending payment #{i:03d}",
                "amount": amount,
                "expected_status": "pending",
            }
        )

    return specs


class MercadoPagoClient:
    def __init__(self, access_token: str, dry_run: bool = False, request_delay_ms: int = REQUEST_DELAY_MS):
        self.access_token = access_token
        self.dry_run = dry_run
        self.request_delay_ms = request_delay_ms
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    def _sleep(self) -> None:
        if self.request_delay_ms > 0:
            time.sleep(self.request_delay_ms / 1000)

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self._sleep()
        with httpx.Client(timeout=35.0) as client:
            response = client.get(f"{BASE_URL}{path}", headers=self.headers, params=params or {})
            response.raise_for_status()
            return response.json()

    def _post(
        self,
        path: str,
        body: Dict[str, Any],
        idempotency_key: Optional[str] = None,
        allow_error: bool = False,
    ) -> Dict[str, Any]:
        self._sleep()
        headers = dict(self.headers)
        if idempotency_key:
            headers["X-Idempotency-Key"] = idempotency_key
        with httpx.Client(timeout=35.0) as client:
            response = client.post(f"{BASE_URL}{path}", headers=headers, json=body)
            if not allow_error:
                response.raise_for_status()
            try:
                payload = response.json()
            except Exception:
                payload = {"raw": response.text}
            payload["_status_code"] = response.status_code
            return payload

    def validate_token(self) -> Dict[str, Any]:
        if self.dry_run:
            logger.info("[DRY-RUN] Would validate Mercado Pago token via /users/me")
            return {}

        data = self._get("/users/me")
        logger.info(
            "Token validado para conta id=%s email=%s site_id=%s",
            data.get("id"),
            data.get("email"),
            data.get("site_id"),
        )
        return data

    def count_payments(self, status: str, days: int) -> int:
        if self.dry_run:
            logger.info("[DRY-RUN] Would count payments status=%s in last %s days", status, days)
            return 0

        window = _time_window(days)
        return self.count_payments_in_range(
            status=status,
            begin_date=window["begin_date"],
            end_date=window["end_date"],
        )

    def count_payments_in_range(self, status: str, begin_date: str, end_date: str) -> int:
        if self.dry_run:
            return 0

        params: Dict[str, Any] = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "status": status,
            "limit": 1,
            "offset": 0,
            "begin_date": begin_date,
            "end_date": end_date,
        }
        data = self._get("/v1/payments/search", params=params)
        return int((data.get("paging") or {}).get("total", 0))

    def sample_methods(self, days: int, limit: int = 100) -> Dict[str, int]:
        if self.dry_run:
            logger.info("[DRY-RUN] Would fetch payment method sample for last %s days", days)
            return {}

        window = _time_window(days)
        params: Dict[str, Any] = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "status": "approved",
            "limit": limit,
            "offset": 0,
            "begin_date": window["begin_date"],
            "end_date": window["end_date"],
        }
        data = self._get("/v1/payments/search", params=params)
        counts: Dict[str, int] = {}
        for p in data.get("results", []):
            method = p.get("payment_method_id") or "unknown"
            counts[method] = counts.get(method, 0) + 1
        return counts

    def search_payments(
        self,
        begin_date: str,
        end_date: str,
        status: Optional[str] = None,
        limit: int = 100,
        max_pages: int = 60,
    ) -> List[Dict[str, Any]]:
        if self.dry_run:
            return []

        params_base: Dict[str, Any] = {
            "sort": "date_created",
            "criteria": "desc",
            "range": "date_created",
            "limit": limit,
            "offset": 0,
            "begin_date": begin_date,
            "end_date": end_date,
        }
        if status:
            params_base["status"] = status

        all_results: List[Dict[str, Any]] = []
        offset = 0
        for _ in range(max_pages):
            params = dict(params_base)
            params["offset"] = offset
            data = self._get("/v1/payments/search", params=params)
            page_results = data.get("results") or []
            total = int((data.get("paging") or {}).get("total", 0))
            all_results.extend(page_results)
            if not page_results or len(all_results) >= total:
                break
            offset += limit
        return all_results

    def search_current_month_payments(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        window = _month_window()
        return self.search_payments(
            begin_date=window["begin_date"],
            end_date=window["end_date"],
            status=status,
            limit=100,
            max_pages=80,
        )

    def get_payment_by_external_reference(self, external_reference: str) -> Optional[Dict[str, Any]]:
        if self.dry_run:
            return None

        for window in (_month_window(), _time_window(365), _time_window(120)):
            params: Dict[str, Any] = {
                "sort": "date_created",
                "criteria": "desc",
                "range": "date_created",
                "external_reference": external_reference,
                "limit": 1,
                "offset": 0,
                "begin_date": window["begin_date"],
                "end_date": window["end_date"],
            }
            try:
                data = self._get("/v1/payments/search", params=params)
                results = data.get("results") or []
                if results:
                    return results[0]
            except httpx.HTTPStatusError:
                continue
        return None

    def payment_exists(self, external_reference: str) -> bool:
        return self.get_payment_by_external_reference(external_reference) is not None

    def create_card_token(
        self,
        card_number: str,
        cardholder_name: str,
        payer_doc_type: str,
        payer_doc_number: str,
    ) -> str:
        payload = {
            "cardNumber": card_number,
            "expirationMonth": "11",
            "expirationYear": "2030",
            "securityCode": "123",
            "cardholder": {
                "name": cardholder_name,
                "identification": {
                    "type": payer_doc_type,
                    "number": payer_doc_number,
                },
            },
        }
        data = self._post("/v1/card_tokens", payload, allow_error=False)
        token_id = data.get("id")
        if not token_id:
            raise RuntimeError(f"Could not create card token for {cardholder_name}: {data}")
        return token_id

    def create_payment_from_spec(
        self,
        spec: Dict[str, Any],
        payer_email: str,
        payer_doc_type: str,
        payer_doc_number: str,
    ) -> Dict[str, Any]:
        if spec["kind"] == "card":
            token_id = self.create_card_token(
                card_number=spec["card_number"],
                cardholder_name=spec["cardholder_name"],
                payer_doc_type=payer_doc_type,
                payer_doc_number=payer_doc_number,
            )
            payload: Dict[str, Any] = {
                "transaction_amount": spec["amount"],
                "token": token_id,
                "description": spec["description"],
                "installments": 1,
                "payment_method_id": spec["payment_method_id"],
                "external_reference": spec["external_reference"],
                "payer": {
                    "email": payer_email,
                    "identification": {
                        "type": payer_doc_type,
                        "number": payer_doc_number,
                    },
                },
            }
        elif spec["kind"] == "pix":
            payload = {
                "transaction_amount": spec["amount"],
                "description": spec["description"],
                "payment_method_id": "pix",
                "external_reference": spec["external_reference"],
                "payer": {
                    "email": payer_email,
                    "first_name": "Eval",
                    "last_name": "Pix",
                    "identification": {
                        "type": payer_doc_type,
                        "number": payer_doc_number,
                    },
                },
            }
        else:
            raise ValueError(f"Unknown spec kind: {spec['kind']}")

        return self._post(
            "/v1/payments",
            payload,
            idempotency_key=uuid.uuid4().hex,
            allow_error=True,
        )


def log_dataset_summary(client: MercadoPagoClient, window_days: int) -> Dict[str, int]:
    approved_total = client.count_payments("approved", window_days)
    pending_total = client.count_payments("pending", window_days)
    in_process_total = client.count_payments("in_process", window_days)
    rejected_total = client.count_payments("rejected", window_days)
    methods = client.sample_methods(window_days)

    logger.info("Dataset summary (%s days):", window_days)
    logger.info("  approved=%s", approved_total)
    logger.info("  pending=%s", pending_total)
    logger.info("  in_process=%s", in_process_total)
    logger.info("  rejected=%s", rejected_total)
    logger.info("  methods=%s", ", ".join(sorted(methods.keys())) if methods else "(none)")

    return {
        "approved": approved_total,
        "pending": pending_total,
        "in_process": in_process_total,
        "rejected": rejected_total,
    }


def _build_batch_index(payments: List[Dict[str, Any]], batch_prefix: str) -> Dict[str, Dict[str, Any]]:
    batch_map: Dict[str, Dict[str, Any]] = {}
    for payment in payments:
        ext_ref = payment.get("external_reference")
        if isinstance(ext_ref, str) and ext_ref.startswith(batch_prefix):
            batch_map[ext_ref] = payment
    return batch_map


def _expected_metrics_from_specs(specs: List[Dict[str, Any]]) -> Dict[str, Any]:
    approved_specs = [s for s in specs if s["expected_status"] == "approved"]
    approved_gross = round(sum(float(s["amount"]) for s in approved_specs), 2)
    return {
        "approved_count": len(approved_specs),
        "approved_gross": approved_gross,
        "min_pages_expected": max(1, (len(approved_specs) + 99) // 100),
    }


def _validate_batch_specs(
    specs: List[Dict[str, Any]],
    batch_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    missing_refs: List[str] = []
    status_mismatches: List[str] = []
    approved_gross_real = 0.0
    approved_count_real = 0

    for spec in specs:
        ext_ref = spec["external_reference"]
        payment = batch_map.get(ext_ref)
        if not payment:
            missing_refs.append(ext_ref)
            continue

        actual_status = payment.get("status")
        expected_status = spec["expected_status"]
        if actual_status != expected_status:
            status_mismatches.append(f"{ext_ref} expected={expected_status} actual={actual_status}")
            continue

        if actual_status == "approved":
            approved_count_real += 1
            approved_gross_real += float(payment.get("transaction_amount") or 0.0)

    return {
        "missing_refs": missing_refs,
        "status_mismatches": status_mismatches,
        "approved_count_real": approved_count_real,
        "approved_gross_real": round(approved_gross_real, 2),
    }


def ensure_realistic_dataset(
    client: MercadoPagoClient,
    batch_prefix: str,
    payer_email: str,
    payer_doc_type: str,
    payer_doc_number: str,
    window_days: int,
    min_approved: int,
    target_approved: int,
    target_in_process: int,
    target_rejected: int,
    target_pix_pending: int,
    force_populate: bool,
    allow_low_volume: bool,
    allow_mixed_month_data: bool,
) -> None:
    logger.info("\n%s", "=" * 60)
    logger.info("STEP 1: Validating/populating Mercado Pago Sandbox dataset")
    logger.info("%s", "=" * 60)
    effective_target_approved = max(target_approved, min_approved)
    specs = _build_specs(
        batch_prefix=batch_prefix,
        target_approved=effective_target_approved,
        target_in_process=target_in_process,
        target_rejected=target_rejected,
        target_pix_pending=target_pix_pending,
    )
    expected_metrics = _expected_metrics_from_specs(specs)

    logger.info(
        "Batch atual: %s | approved alvo=%s | faturamento esperado=%s",
        batch_prefix,
        expected_metrics["approved_count"],
        _format_brl(expected_metrics["approved_gross"]),
    )

    before = log_dataset_summary(client, window_days)

    should_populate = force_populate or before["approved"] < min_approved
    month_batch_map: Dict[str, Dict[str, Any]] = {}
    missing_specs: List[Dict[str, Any]] = specs

    if not client.dry_run:
        month_payments = client.search_current_month_payments()
        month_batch_map = _build_batch_index(month_payments, batch_prefix)
        missing_specs = [s for s in specs if s["external_reference"] not in month_batch_map]
        if missing_specs:
            should_populate = True
            logger.info(
                "Batch incompleto no mês atual: faltando %s/%s pagamentos do lote.",
                len(missing_specs),
                len(specs),
            )

    logger.info(
        "Populate iniciado (specs=%s, target_approved=%s, target_in_process=%s, target_rejected=%s, target_pix_pending=%s)",
        len(specs),
        effective_target_approved,
        target_in_process,
        target_rejected,
        target_pix_pending,
    )

    created = 0
    skipped = 0
    failed = 0

    if should_populate:
        for idx, spec in enumerate(specs, start=1):
            ext_ref = spec["external_reference"]
            if ext_ref in month_batch_map:
                skipped += 1
                if idx % 20 == 0:
                    logger.info(
                        "Progress %s/%s (created=%s skipped=%s failed=%s)",
                        idx, len(specs), created, skipped, failed
                    )
                continue

            if client.dry_run:
                logger.info("[DRY-RUN] Would create %s (%s)", ext_ref, spec["kind"])
                created += 1
                continue

            result = client.create_payment_from_spec(
                spec=spec,
                payer_email=payer_email,
                payer_doc_type=payer_doc_type,
                payer_doc_number=payer_doc_number,
            )
            status_code = result.get("_status_code", 0)
            status = result.get("status")

            if status_code in (200, 201):
                created += 1
            else:
                failed += 1
                logger.warning(
                    "Falha ao criar %s (http=%s, status=%s, message=%s, cause=%s)",
                    ext_ref,
                    status_code,
                    status,
                    result.get("message"),
                    result.get("cause"),
                )

            if idx % 20 == 0:
                logger.info(
                    "Progress %s/%s (created=%s skipped=%s failed=%s)",
                    idx, len(specs), created, skipped, failed
                )

        logger.info("Populate finalizado: created=%s skipped=%s failed=%s", created, skipped, failed)
    else:
        logger.info(
            "Volume e lote mensal ja suficientes. Pulando populate (batch=%s, specs faltantes=%s).",
            batch_prefix,
            len(missing_specs),
        )

    after = log_dataset_summary(client, window_days)
    if after["approved"] < min_approved and not allow_low_volume and not client.dry_run:
        raise RuntimeError(
            f"Dataset insuficiente apos populate: approved={after['approved']}, "
            f"minimo esperado={min_approved}. Rode com --allow-low-volume para prosseguir mesmo assim."
        )

    if client.dry_run:
        logger.info(
            "[DRY-RUN] Expected monthly gross for assertions: %.2f (R$ %s)",
            expected_metrics["approved_gross"],
            _format_brl(expected_metrics["approved_gross"]),
        )
        return

    month_window = _month_window()
    current_month_payments = client.search_current_month_payments()
    current_batch_map = _build_batch_index(current_month_payments, batch_prefix)
    validation = _validate_batch_specs(specs, current_batch_map)

    if validation["missing_refs"]:
        raise RuntimeError(
            f"Lote mensal incompleto ({batch_prefix}): "
            f"{len(validation['missing_refs'])} referencias ausentes."
        )

    if validation["status_mismatches"]:
        preview = ", ".join(validation["status_mismatches"][:3])
        raise RuntimeError(
            f"Lote mensal inconsistente ({batch_prefix}): "
            f"{len(validation['status_mismatches'])} status divergentes. Ex.: {preview}"
        )

    expected_gross = expected_metrics["approved_gross"]
    real_gross = validation["approved_gross_real"]
    if abs(real_gross - expected_gross) > 0.01:
        raise RuntimeError(
            f"Faturamento aprovado divergente no lote {batch_prefix}: "
            f"esperado={expected_gross:.2f}, real={real_gross:.2f}"
        )

    approved_month_total = client.count_payments_in_range(
        status="approved",
        begin_date=month_window["begin_date"],
        end_date=month_window["end_date"],
    )
    if approved_month_total != expected_metrics["approved_count"]:
        msg = (
            f"Mes atual contem approved={approved_month_total}, mas o lote {batch_prefix} "
            f"espera exatamente {expected_metrics['approved_count']} para assertivas exatas."
        )
        if allow_mixed_month_data:
            logger.warning("%s (permitido por --allow-mixed-month-data)", msg)
        else:
            raise RuntimeError(
                msg
                + " Use conta sandbox dedicada ou rode com --allow-mixed-month-data."
            )

    logger.info(
        "Batch validado: approved=%s, gross=%.2f (R$ %s), pages_expected=%s",
        validation["approved_count_real"],
        real_gross,
        _format_brl(real_gross),
        expected_metrics["min_pages_expected"],
    )


def register_local_user(api_key: str, dry_run: bool = False) -> None:
    logger.info("\n%s", "=" * 60)
    logger.info("STEP 2: Registering local DB user")
    logger.info("%s", "=" * 60)

    if dry_run:
        logger.info("[DRY-RUN] Would create/update user: %s", TEST_USER_EMAIL)
        logger.info("[DRY-RUN] Would set provider credential: %s", PROVIDER_NAME)
        return

    from dotenv import load_dotenv

    load_dotenv()

    from app.core.encryption import encryption_service
    from app.db.session import SessionLocal
    from app.models.api_credential import APICredential
    from app.models.subscription import PlanType, Subscription
    from app.models.user import User
    from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()
        if user:
            logger.info("[SKIP] User already exists: %s (id=%s)", TEST_USER_EMAIL, user.id)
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
            logger.info("[CREATED] User: %s (id=%s)", TEST_USER_EMAIL, user.id)

        workspace = user.get_primary_workspace() if user.id else None
        if not workspace:
            workspace = Workspace(
                name="Eval MercadoPago Advanced",
                slug="eval-mercadopago-advanced",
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
            logger.info("[CREATED] Workspace: %s (id=%s)", workspace.slug, workspace.id)
        else:
            logger.info("[SKIP] Workspace already exists: %s (id=%s)", workspace.slug, workspace.id)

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
            existing_cred.nickname = "Mercado Pago Sandbox - Eval Advanced"
            logger.info("[UPDATED] Credential for provider '%s' refreshed", PROVIDER_NAME)
        else:
            cred = APICredential(
                user_id=user.id,
                workspace_id=workspace.id,
                provider=PROVIDER_NAME,
                nickname="Mercado Pago Sandbox - Eval Advanced",
                encrypted_token=encrypted_key,
                is_active=True,
            )
            db.add(cred)
            logger.info("[CREATED] Credential for provider '%s'", PROVIDER_NAME)

        db.commit()
        logger.info("User ready: %s", TEST_USER_EMAIL)
        logger.info("Run evals with: python run_evals.py --file evals/suites/mercadopago_advanced.jsonl")

    except Exception as exc:
        db.rollback()
        logger.error("Failed to register user: %s", exc)
        raise
    finally:
        db.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Setup for mercadopago_advanced eval suite.")
    parser.add_argument(
        "--api-key",
        help="Mercado Pago Sandbox access token. Also read from MERCADOPAGO_ADVANCED_KEY.",
    )
    parser.add_argument(
        "--update-credentials",
        action="store_true",
        help="Only update local DB credential. Skip dataset validation/population.",
    )
    parser.add_argument(
        "--window-days",
        type=int,
        default=DEFAULT_WINDOW_DAYS,
        help="Window in days used to validate payment volume.",
    )
    parser.add_argument(
        "--min-approved",
        type=int,
        default=DEFAULT_MIN_APPROVED,
        help="Minimum approved payments expected in the selected window.",
    )
    parser.add_argument(
        "--target-approved",
        type=int,
        default=DEFAULT_TARGET_APPROVED,
        help="Target quantity of approved card payments to seed (idempotent, keep >=101 to test pagination).",
    )
    parser.add_argument(
        "--target-in-process",
        type=int,
        default=DEFAULT_TARGET_IN_PROCESS,
        help="Target quantity of in_process card payments to seed.",
    )
    parser.add_argument(
        "--target-rejected",
        type=int,
        default=DEFAULT_TARGET_REJECTED,
        help="Target quantity of rejected card payments to seed.",
    )
    parser.add_argument(
        "--target-pix-pending",
        type=int,
        default=DEFAULT_TARGET_PIX_PENDING,
        help="Target quantity of pending PIX payments to seed.",
    )
    parser.add_argument(
        "--force-populate",
        action="store_true",
        help="Populate dataset even if min volume is already reached.",
    )
    parser.add_argument(
        "--allow-low-volume",
        action="store_true",
        help="Do not fail when approved volume is below --min-approved.",
    )
    parser.add_argument(
        "--allow-mixed-month-data",
        action="store_true",
        help="Allow additional non-eval approved payments in current month (breaks exact-value assertions).",
    )
    parser.add_argument(
        "--payer-doc-type",
        default="CPF",
        help="Document type sent in payment payer identification (default: CPF).",
    )
    parser.add_argument(
        "--payer-doc-number",
        default="12345678909",
        help="Document number sent in payment payer identification.",
    )
    parser.add_argument(
        "--request-delay-ms",
        type=int,
        default=REQUEST_DELAY_MS,
        help="Delay in milliseconds between API requests.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned actions without external/local writes.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    api_key = args.api_key or os.getenv("MERCADOPAGO_ADVANCED_KEY")
    if not api_key:
        logger.error("API key not provided. Use --api-key or MERCADOPAGO_ADVANCED_KEY.")
        sys.exit(1)

    try:
        if not args.update_credentials:
            batch_prefix = _batch_prefix()
            client = MercadoPagoClient(
                access_token=api_key,
                dry_run=args.dry_run,
                request_delay_ms=args.request_delay_ms,
            )
            me = client.validate_token()
            payer_email = me.get("email") if isinstance(me, dict) else None
            if not payer_email and not args.dry_run:
                raise RuntimeError("Nao foi possivel obter payer email em /users/me.")
            if not payer_email:
                payer_email = "dry_run@example.com"

            ensure_realistic_dataset(
                client=client,
                batch_prefix=batch_prefix,
                payer_email=payer_email,
                payer_doc_type=args.payer_doc_type,
                payer_doc_number=args.payer_doc_number,
                window_days=args.window_days,
                min_approved=args.min_approved,
                target_approved=args.target_approved,
                target_in_process=args.target_in_process,
                target_rejected=args.target_rejected,
                target_pix_pending=args.target_pix_pending,
                force_populate=args.force_populate,
                allow_low_volume=args.allow_low_volume,
                allow_mixed_month_data=args.allow_mixed_month_data,
            )

        register_local_user(api_key, dry_run=args.dry_run)
        logger.info("\nSetup complete.")
    except Exception as exc:
        logger.error("Setup failed: %s", exc)
        sys.exit(2)


if __name__ == "__main__":
    main()

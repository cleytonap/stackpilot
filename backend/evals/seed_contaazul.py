#!/usr/bin/env python3
"""
seed_contaazul.py — Seed setup for the contaazul_advanced and contaazul_only eval suites.

Creates a deterministic, realistic dataset in a **fresh** Conta Azul account
and registers a fixed eval user with OAuth credentials in the local database.

Dataset (prefix = EVAL_CA_YYYYMM):
  ┌──────────────┬───────┬──────────────────────────┐
  │ Entity       │ Count │ Idempotency key           │
  ├──────────────┼───────┼──────────────────────────┤
  │ Customers    │ 10    │ exact name match           │
  │ Sales        │ 120   │ count-based (≥120 → skip)  │
  │ Receivables  │ 110   │ observacao/signature match  │
  │ Payables     │ 55    │ observacao/signature match  │
  └──────────────┴───────┴──────────────────────────┘

Eval dataset contract (intentional manual + automatic mix):
  - Manual receivables created by ensure_receivables: 110
    - 30 due in previous month + 80 due in current month
  - Automatic receivables created by approved sales: 80
    - each APROVADO sale creates one receivable in the current month
  - Effective receivables visible in current month window: 160
    - expected total = 545.297,40

Usage:
    # 1. Obtain a fresh token using the token script:
    python evals/contaazul_get_token.py

    # 2. Run the seed script passing the token returned by the token script:
    CONTAAZUL_CREDENTIAL='{"access_token":"...","refresh_token":"...","expires_at":"..."}' \
        python evals/seed_contaazul.py

    # 3. Now you can run the evals:
    python run_evals.py --file evals/suites/contaazul_advanced.jsonl
    python run_evals.py --file evals/suites/contaazul_only.jsonl

    # --- Token Expiration ---
    # After a while (typically 60 min), the token will expire. 
    # To continue running evals without recreating the whole dataset:
    # 1. Run `contaazul_get_token.py` again to get a fresh token.
    # 2. Update the credentials in the local database (skips dataset population):
    CONTAAZUL_CREDENTIAL='...' python evals/seed_contaazul.py --update-credentials
    # 3. Run the evals again.

    # --- Additional Commands ---
    # Print expected assertion values as JSON (for updating the eval JSONL):
    python evals/seed_contaazul.py --show-expected

    # Dry run (no external or local writes):
    python evals/seed_contaazul.py --dry-run

After seeding:
    python run_evals.py --file evals/suites/contaazul_advanced.jsonl
    python run_evals.py --file evals/suites/contaazul_only.jsonl
"""

import argparse
import base64
import json
import logging
import os
import re
import secrets
import sys
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Set

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

BASE_URL = "https://api-v2.contaazul.com"
TOKEN_URL = "https://auth.contaazul.com/oauth2/token"

TEST_USER_EMAIL = "eval-contaazul@stackpilot.internal"
TEST_USER_NAME = "Eval ContaAzul"
PROVIDER_NAME = "contaazul"
EVAL_PREFIX_BASE = "EVAL_CA"

REQUEST_DELAY_MS = 200  # ~5 req/s — safely under CA limit of 10 req/s (600 RPM)

# Target record counts (used for idempotency checks and expected value computation)
N_SALES = 120
N_RECEIVABLES = 110
N_PAYABLES = 55

# ── Data catalogs ──────────────────────────────────────────────────────────────

CUSTOMERS: List[Dict[str, str]] = [
    {"name": "João Carlos Silva",               "email": "joao.carlos.silva@example.com",           "personType": "Física"},
    {"name": "Maria Fernanda Santos",           "email": "mfsantos@example.com",                    "personType": "Física"},
    {"name": "Construtora Horizonte Ltda",      "email": "financeiro@construtorahorizonte.example.com","personType": "Jurídica"},
    {"name": "Pedro Henrique Oliveira",         "email": "pedro.oliveira@example.com",              "personType": "Física"},
    {"name": "Clínica Bem Estar S.A.",          "email": "contato@clinicabemestar.example.com",    "personType": "Jurídica"},
    {"name": "Ana Paula Rodrigues",             "email": "ana.rodrigues@example.com",               "personType": "Física"},
    {"name": "Carlos Eduardo Lima",             "email": "carlos.lima@example.com",               "personType": "Física"},
    {"name": "Loja Mais Ativa ME",              "email": "compras@lojamaisativa.example.com",      "personType": "Jurídica"},
    {"name": "Fernanda Cristina Souza",         "email": "fernanda.souza@example.com",              "personType": "Física"},
    {"name": "Tech Solutions Informática Ltda", "email": "financeiro@techsolutions.example.com",   "personType": "Jurídica"},
]

SALE_SERVICES: List[str] = [
    "Consultoria de TI",
    "Desenvolvimento de software sob medida",
    "Suporte técnico mensal",
    "Manutenção de sistemas legados",
    "Implantação de ERP",
    "Análise e diagnóstico de infraestrutura",
    "Treinamento de equipe em tecnologia",
    "Instalação e configuração de rede",
    "Segurança da informação e pentest",
    "Backup e recuperação de dados",
    "Migração para nuvem",
    "Desenvolvimento de aplicativo mobile",
    "Automação de processos (RPA)",
]

RECEIVABLE_DESCS: List[str] = [
    "Mensalidade de suporte técnico",
    "Parcela de projeto de desenvolvimento",
    "Honorários de consultoria",
    "Serviços de integração de sistemas",
    "Licença anual de software",
    "Contrato de manutenção preventiva",
    "Implementação de módulo ERP",
    "Treinamento corporativo",
    "Suporte on-site dedicado",
    "Análise de segurança e relatório",
    "Migração de dados",
    "Desenvolvimento de relatórios BI",
]

PAYABLE_DESCS: List[str] = [
    "Aluguel de escritório",
    "Conta de energia elétrica",
    "Internet e telefonia corporativa",
    "Fornecedor de hardware e periféricos",
    "Licenças de ferramentas de desenvolvimento",
    "Folha de pagamento — CLT",
    "Contrato de prestadores de serviço (PJ)",
    "Material de escritório e consumíveis",
    "Serviços contábeis mensais",
    "Hospedagem em nuvem (AWS/GCP)",
    "Marketing digital e SEO",
    "Seguro empresarial",
    "Benefícios de funcionários (vale-refeição)",
    "Curso e capacitação da equipe",
]

# ── Amount formulae ────────────────────────────────────────────────────────────
# Three tiers per entity simulate a realistic mix of small, medium, and large
# service contracts. Arithmetic progressions allow exact pre-computation.
#
# Sales (N=120)
#   small   i= 1-40   350.00 + (i-1)*47.37    sum =  50 948.60
#   medium  i=41-90  1500.00 + (i-41)*92.00   sum = 187 700.00
#   large   i=91-120 5800.00 + (i-91)*330.00  sum = 317 550.00
#   TOTAL                                           556 198.60   avg = 4 634.99
#
# Receivables (N=110)
#   low     i= 1-50   300.00 + (i-1)*28.50    sum =  49 912.50
#   mid     i=51-90   800.00 + (i-51)*65.00   sum =  82 700.00
#   high    i=91-110 2000.00 + (i-91)*150.00  sum =  68 500.00
#   manual TOTAL                                    201 112.50
#   current-month slice (i=31..110)                179 715.00
#
# Payables (N=55)
#   low     i= 1-25   250.00 + (i-1)*38.00    sum =  17 650.00
#   mid     i=26-45  1200.00 + (i-26)*120.00  sum =  46 800.00
#   high    i=46-55  3500.00 + (i-46)*280.00  sum =  47 600.00
#   TOTAL                                           112 050.00
#
# Automatic receivables from sales:
#   sales APROVADO (i % 3 != 0): 80 sales
#   auto receivables total                         365 582.40
# Effective receivables in current month window:
#   80 manual (current month) + 80 automatic       160 records
#   effective total                                545 297.40


def _sale_amount(i: int) -> float:
    if i <= 40:
        return round(350.00 + (i - 1) * 47.37, 2)
    elif i <= 90:
        return round(1500.00 + (i - 41) * 92.00, 2)
    return round(5800.00 + (i - 91) * 330.00, 2)


def _receivable_amount(i: int) -> float:
    if i <= 50:
        return round(300.00 + (i - 1) * 28.50, 2)
    elif i <= 90:
        return round(800.00 + (i - 51) * 65.00, 2)
    return round(2000.00 + (i - 91) * 150.00, 2)


def _payable_amount(i: int) -> float:
    if i <= 25:
        return round(250.00 + (i - 1) * 38.00, 2)
    elif i <= 45:
        return round(1200.00 + (i - 26) * 120.00, 2)
    return round(3500.00 + (i - 46) * 280.00, 2)


def _is_sale_approved(i: int) -> bool:
    return (i % 3) != 0


# ── Expected values ────────────────────────────────────────────────────────────

def compute_expected_values() -> Dict[str, Any]:
    """Compute all expected assertion values from the amount formulae.

    Use --show-expected to print these as JSON for updating the eval JSONL.
    """
    customer_names = [c["name"] for c in CUSTOMERS]
    sales_customer_totals: Dict[str, float] = {n: 0.0 for n in customer_names}
    approved_customer_totals: Dict[str, float] = {n: 0.0 for n in customer_names}
    manual_curr_customer_totals: Dict[str, float] = {n: 0.0 for n in customer_names}

    gross = 0.0
    approved_total = 0.0
    approved_count = 0
    for i in range(1, N_SALES + 1):
        customer_name = customer_names[(i - 1) % len(customer_names)]
        value = _sale_amount(i)
        gross += value
        sales_customer_totals[customer_name] += value
        if _is_sale_approved(i):
            approved_count += 1
            approved_total += value
            approved_customer_totals[customer_name] += value

    manual_total_all = 0.0
    manual_total_curr = 0.0
    manual_curr_count = 0
    for i in range(1, N_RECEIVABLES + 1):
        customer_name = customer_names[(i - 1) % len(customer_names)]
        value = _receivable_amount(i)
        manual_total_all += value
        if i >= 31:
            manual_curr_count += 1
            manual_total_curr += value
            manual_curr_customer_totals[customer_name] += value

    effective_total_curr = approved_total + manual_total_curr
    effective_count_curr = approved_count + manual_curr_count
    effective_customer_totals = {
        k: round(approved_customer_totals[k] + manual_curr_customer_totals[k], 2)
        for k in customer_names
    }

    sales_customer_totals = {k: round(v, 2) for k, v in sales_customer_totals.items()}
    approved_customer_totals = {k: round(v, 2) for k, v in approved_customer_totals.items()}
    manual_curr_customer_totals = {k: round(v, 2) for k, v in manual_curr_customer_totals.items()}
    gross = round(gross, 2)
    approved_total = round(approved_total, 2)
    manual_total_all = round(manual_total_all, 2)
    manual_total_curr = round(manual_total_curr, 2)
    effective_total_curr = round(effective_total_curr, 2)
    avg_ticket = round(gross / N_SALES, 2)
    top_customer = max(sales_customer_totals, key=lambda k: sales_customer_totals[k])

    return {
        "sales": {
            "count": N_SALES,
            "gross_total": gross,
            "average_ticket": avg_ticket,
            "top_sale_amount": _sale_amount(N_SALES),
            "top_sale_customer": customer_names[(N_SALES - 1) % len(customer_names)],
            "top_customer_name": top_customer,
            "top_customer_total": sales_customer_totals[top_customer],
            "customer_totals": sales_customer_totals,
            "approved_count": approved_count,
            "approved_total": approved_total,
            "approved_customer_totals": approved_customer_totals,
            "pages_fetched": 2,
        },
        "receivables": {
            "manual_seed_count_all_periods": N_RECEIVABLES,
            "manual_seed_total_all_periods": manual_total_all,
            "manual_seed_count_current_month": manual_curr_count,
            "manual_seed_total_current_month": manual_total_curr,
            "auto_from_sales_count_current_month": approved_count,
            "auto_from_sales_total_current_month": approved_total,
            "effective_count_current_month": effective_count_curr,
            "effective_total_current_month": effective_total_curr,
            "effective_customer_totals_current_month": effective_customer_totals,
            "status_mix_depends_on_run_day": True,
            "pages_fetched": 2,
        },
        "payables": {
            "count": N_PAYABLES,
            "total": round(sum(_payable_amount(i) for i in range(1, N_PAYABLES + 1)), 2),
            "pages_fetched": 1,
        },
    }


def _format_brl(value: float) -> str:
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def log_expected_metrics() -> None:
    ev = compute_expected_values()
    s, r, p = ev["sales"], ev["receivables"], ev["payables"]
    logger.info("Expected eval metrics:")
    logger.info("  sales.gross_total     = %.2f  (R$ %s)", s["gross_total"], _format_brl(s["gross_total"]))
    logger.info("  sales.average_ticket  = %.2f  (R$ %s)", s["average_ticket"], _format_brl(s["average_ticket"]))
    logger.info("  sales.top_sale        = %.2f  (customer: %s)", s["top_sale_amount"], s["top_sale_customer"])
    logger.info("  sales.top_customer    = %s  (total R$ %s)", s["top_customer_name"], _format_brl(s["top_customer_total"]))
    logger.info(
        "  receivables.manual    = %.2f  (R$ %s)  count=%d",
        r["manual_seed_total_all_periods"],
        _format_brl(r["manual_seed_total_all_periods"]),
        r["manual_seed_count_all_periods"],
    )
    logger.info(
        "  receivables.effective = %.2f  (R$ %s)  count=%d  [manual+automatic, current month]",
        r["effective_total_current_month"],
        _format_brl(r["effective_total_current_month"]),
        r["effective_count_current_month"],
    )
    logger.info(
        "  receivables.auto      = %.2f  (R$ %s)  count=%d  [from APROVADO sales]",
        r["auto_from_sales_total_current_month"],
        _format_brl(r["auto_from_sales_total_current_month"]),
        r["auto_from_sales_count_current_month"],
    )
    logger.info("  receivables.status_mix= depends on run day (do not hardcode in eval)")
    logger.info("  payables.total        = %.2f  (R$ %s)  pages=%d", p["total"], _format_brl(p["total"]), p["pages_fetched"])


# ── Helpers ────────────────────────────────────────────────────────────────────

def _batch_prefix(now: Optional[date] = None) -> str:
    d = now or date.today()
    return f"{EVAL_PREFIX_BASE}_{d.strftime('%Y%m')}"


def _month_window(now: Optional[date] = None) -> Dict[str, str]:
    d = now or date.today()
    first = d.replace(day=1)
    last = date(d.year + (d.month // 12), (d.month % 12) + 1, 1) - timedelta(days=1)
    return {"start": first.isoformat(), "end": last.isoformat()}


# ── Token helpers ──────────────────────────────────────────────────────────────

def _parse_credential(raw: str) -> Dict[str, Any]:
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return {"access_token": raw}


def _is_expired(token_data: Dict[str, Any], buffer_seconds: int = 300) -> bool:
    expires_at = token_data.get("expires_at")
    if not expires_at:
        return False
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        return datetime.now(expiry.tzinfo) > expiry - timedelta(seconds=buffer_seconds)
    except Exception:
        return False


def _refresh_token(refresh_token: str, client_id: str, client_secret: str) -> Optional[Dict[str, Any]]:
    credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                TOKEN_URL,
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            )
            if response.status_code != 200:
                logger.warning("Token refresh failed (http=%s): %s", response.status_code, response.text[:200])
                return None
            data = response.json()
            if "access_token" not in data:
                return None
            expires_in = int(data.get("expires_in", 3600))
            data["expires_at"] = (datetime.now() + timedelta(seconds=expires_in - 300)).isoformat()
            return data
    except Exception as exc:
        logger.warning("Token refresh exception: %s", exc)
        return None


# ── CA API client ──────────────────────────────────────────────────────────────

class ContaAzulClient:
    def __init__(self, token_data: Dict[str, Any], dry_run: bool = False):
        self.token_data = token_data
        self.dry_run = dry_run
        self._auth_headers = {
            "Authorization": f"Bearer {token_data['access_token']}",
            "Accept": "application/json",
        }
        self._write_headers = {**self._auth_headers, "Content-Type": "application/json"}

    def _sleep(self) -> None:
        time.sleep(REQUEST_DELAY_MS / 1000)

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        self._sleep()
        with httpx.Client(timeout=35.0) as client:
            response = client.get(f"{BASE_URL}{path}", headers=self._auth_headers, params=params or {})
            if not response.is_success:
                logger.error("GET %s %s → %s | %s", path, params, response.status_code, response.text[:300])
            response.raise_for_status()
            return response.json()

    def _post(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        self._sleep()
        with httpx.Client(timeout=35.0) as client:
            response = client.post(f"{BASE_URL}{path}", headers=self._write_headers, json=body)
            if not response.is_success:
                logger.error("POST %s → %s | %s", path, response.status_code, response.text[:300])
            response.raise_for_status()
            return response.json() if response.text else {}

    def _extract_items(self, data: Any) -> List[Dict[str, Any]]:
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict)]
        if isinstance(data, dict):
            for key in ("items", "itens", "content", "pessoas", "data", "results", "contas_financeiras"):
                if key in data and isinstance(data[key], list):
                    return [d for d in data[key] if isinstance(d, dict)]
        return []

    def _wait_until_count(
        self,
        label: str,
        fetch_count_fn,
        expected_min: int,
        timeout_seconds: int = 90,
        poll_seconds: float = 2.0,
    ) -> int:
        """Wait until a listing reflects at least expected_min records.

        Financial creation endpoints can return 202/protocol and take a short time
        to become visible in search endpoints.
        """
        deadline = time.time() + timeout_seconds
        last_count = -1

        while time.time() < deadline:
            try:
                count = int(fetch_count_fn())
            except Exception as exc:
                logger.warning("Count check failed for %s: %s", label, exc)
                count = -1

            if count >= expected_min:
                logger.info("%s visibility reached: %d/%d", label, count, expected_min)
                return count

            if count != last_count:
                logger.info(
                    "Waiting %s visibility: %d/%d (timeout in %.0fs)",
                    label,
                    max(count, 0),
                    expected_min,
                    max(0.0, deadline - time.time()),
                )
                last_count = count

            time.sleep(poll_seconds)

        logger.warning("%s visibility timeout: %d/%d", label, max(last_count, 0), expected_min)
        return max(last_count, 0)

    @staticmethod
    def _to_float(value: Any) -> Optional[float]:
        if isinstance(value, (int, float)):
            return float(value)
        if not isinstance(value, str):
            return None
        raw = value.strip().replace("R$", "").replace(" ", "")
        if not raw:
            return None
        if "," in raw and "." in raw:
            # Handle both 1.234,56 and 1,234.56
            if raw.rfind(",") > raw.rfind("."):
                raw = raw.replace(".", "").replace(",", ".")
            else:
                raw = raw.replace(",", "")
        else:
            raw = raw.replace(",", ".")
        try:
            return float(raw)
        except ValueError:
            return None

    @staticmethod
    def _marker_candidates(item: Dict[str, Any]) -> List[str]:
        candidates: List[str] = []
        for key in (
            "observacao", "observacoes", "obs", "nota",
            "descricao", "description", "historico", "memo",
        ):
            v = item.get(key)
            if isinstance(v, str) and v.strip():
                candidates.append(v.strip())
        parcela = item.get("parcela")
        if isinstance(parcela, dict):
            for key in ("observacao", "observacoes", "descricao", "nota"):
                v = parcela.get(key)
                if isinstance(v, str) and v.strip():
                    candidates.append(v.strip())
        return candidates

    @staticmethod
    def _party_name(item: Dict[str, Any]) -> str:
        for key in ("cliente", "fornecedor", "contato", "pessoa"):
            v = item.get(key)
            if isinstance(v, dict):
                name = v.get("nome") or v.get("name") or v.get("razao_social")
                if isinstance(name, str) and name.strip():
                    return name.strip()
        for key in ("cliente_nome", "fornecedor_nome", "nome", "name"):
            v = item.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""

    @classmethod
    def _item_signatures(cls, item: Dict[str, Any]) -> List[str]:
        due_date = (
            item.get("data_vencimento")
            or item.get("due_date")
            or item.get("vencimento")
        )
        if not isinstance(due_date, str) or not due_date:
            return []
        due_date = due_date[:10]
        amount = None
        for key in ("valor", "total", "nao_pago", "amount", "value"):
            amount = cls._to_float(item.get(key))
            if amount is not None:
                break
        if amount is None:
            return []
        signatures = [f"{due_date}|{amount:.2f}|"]
        party = cls._party_name(item)
        if party:
            signatures.insert(0, f"{due_date}|{amount:.2f}|{party.lower()}")
        return signatures

    def _expected_receivable_signatures(self, month_start: str) -> Dict[str, Set[str]]:
        curr: Set[str] = set()
        prev: Set[str] = set()
        curr_month_date = date.fromisoformat(month_start)
        prev_month_date = curr_month_date - timedelta(days=1)
        customer_names = [c["name"] for c in CUSTOMERS]

        for i in range(1, N_RECEIVABLES + 1):
            due_day = ((i - 1) % 28) + 1
            amount = _receivable_amount(i)
            customer_name = customer_names[(i - 1) % len(customer_names)].lower()
            if i <= 30:
                due_date = prev_month_date.replace(day=due_day).isoformat()
                prev.add(f"{due_date}|{amount:.2f}|{customer_name}")
                prev.add(f"{due_date}|{amount:.2f}|")
            else:
                due_date = curr_month_date.replace(day=due_day).isoformat()
                curr.add(f"{due_date}|{amount:.2f}|{customer_name}")
                curr.add(f"{due_date}|{amount:.2f}|")
        return {"curr": curr, "prev": prev}

    def _expected_payable_signatures(self, month_start: str) -> Set[str]:
        out: Set[str] = set()
        month_date = date.fromisoformat(month_start)
        customer_names = [c["name"] for c in CUSTOMERS]
        for i in range(1, N_PAYABLES + 1):
            due_day = ((i - 1) % 28) + 1
            due_date = month_date.replace(day=due_day).isoformat()
            amount = _payable_amount(i)
            customer_name = customer_names[(i - 1) % len(customer_names)].lower()
            out.add(f"{due_date}|{amount:.2f}|{customer_name}")
            out.add(f"{due_date}|{amount:.2f}|")
        return out

    # ── Validation ─────────────────────────────────────────────────────────────

    def validate_token(self) -> None:
        if self.dry_run:
            logger.info("[DRY-RUN] Would validate CA token via /v1/categorias")
            return
        self._get("/v1/categorias", params={"pagina": 1, "tamanho_pagina": 1})
        logger.info("Token validated. CA account accessible.")

    # ── Product ─────────────────────────────────────────────────────────────────

    def ensure_product(self, batch_prefix: str) -> str:
        """Return the ID of the monthly seed product, creating it if needed.

        Uses a stable name per month so re-runs find the same product.
        Stock is set high enough (99 million) that it never depletes in practice.
        """
        name = f"Serviço de TI — Eval Seed {batch_prefix[-6:]}"
        if self.dry_run:
            return "dry-product-id"

        # Search for existing product by name
        for page in range(1, 100):
            data = self._get("/v1/produtos", params={"pagina": page, "tamanho_pagina": 100})
            items = self._extract_items(data)
            for p in items:
                if (p.get("nome") or p.get("name") or "") == name:
                    pid = str(p.get("id", ""))
                    logger.info("[SKIP] Product: %s (id=%s)", name, pid)
                    return pid
            if len(items) < 100:
                break

        # Create
        data = self._post("/v1/produtos", {
            "nome": name,
            "status": "ATIVO",
            "formato": "SIMPLES",
            "estoque": {
                "estoque_minimo": 0,
                "estoque_maximo": 99_999_999,
                "estoque_disponivel": 99_999_999,
                "valor_venda": 100.0,
            },
        })
        pid = str(data.get("id", ""))
        logger.info("[CREATED] Product: %s (id=%s)", name, pid)
        return pid

    # ── Customers ──────────────────────────────────────────────────────────────

    def find_customer_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        try:
            data = self._get("/v1/pessoas", params={"nomes": name, "tamanho_pagina": 10, "pagina": 1})
        except httpx.HTTPStatusError:
            return None
        for p in self._extract_items(data):
            p_name = p.get("name") or p.get("nomeContato") or p.get("nome") or ""
            if p_name == name:
                return p
        return None

    def ensure_customers(self) -> Dict[str, str]:
        """Return {name: id} for all CUSTOMERS, creating any that don't exist."""
        result: Dict[str, str] = {}
        for customer in CUSTOMERS:
            name = customer["name"]
            if self.dry_run:
                result[name] = f"dry-{name[:8].replace(' ', '-')}"
                continue
            existing = self.find_customer_by_name(name)
            if existing:
                cid = str(existing.get("id", ""))
                logger.info("[SKIP] Customer: %s (id=%s)", name, cid)
                result[name] = cid
            else:
                body: Dict[str, Any] = {
                    "nome": name,
                    "tipo_pessoa": customer.get("personType", "Física"),
                    "perfis": [{"tipo_perfil": "Cliente"}],
                }
                if customer.get("email"):
                    body["email"] = customer["email"]
                data = self._post("/v1/pessoas", body)
                cid = str(data.get("id", f"err-{name}"))
                logger.info("[CREATED] Customer: %s (id=%s)", name, cid)
                result[name] = cid
        return result

    # ── Financial references ────────────────────────────────────────────────────

    def resolve_financial_references(self, contact_id: str) -> Dict[str, str]:
        """Resolve mandatory references for financial events (account + categories)."""
        if self.dry_run:
            return {
                "conta_financeira": "dry-account-id",
                "categoria_receita": "dry-receita-id",
                "categoria_despesa": "dry-despesa-id",
                "contato": contact_id or "dry-contact-id",
            }

        # Financial account
        account_id = ""
        for page in range(1, 10):
            data = self._get("/v1/conta-financeira", params={
                "pagina": page, "tamanho_pagina": 100,
                "apenas_ativo": False, "esconde_conta_digital": False, "mostrar_caixinha": True,
            })
            items = self._extract_items(data)
            if items:
                account_id = str(items[0].get("id", ""))
            if account_id or len(items) < 100:
                break

        if not account_id:
            raise RuntimeError(
                "No financial account found in Conta Azul. "
                "Create at least one account (Financeiro > Contas financeiras) and retry."
            )

        # Categories
        def _list_categories(tipo: str) -> List[Dict[str, Any]]:
            cats: List[Dict[str, Any]] = []
            for page in range(1, 10):
                data = self._get("/v1/categorias", params={
                    "pagina": page, "tamanho_pagina": 100,
                    "tipo": tipo, "permite_apenas_filhos": True,
                })
                items = self._extract_items(data)
                cats.extend(items)
                if len(items) < 100:
                    break
            return cats

        receita_cats = _list_categories("RECEITA")
        despesa_cats = _list_categories("DESPESA")
        if not receita_cats or not despesa_cats:
            raise RuntimeError("Could not resolve RECEITA/DESPESA categories in Conta Azul.")

        return {
            "conta_financeira": account_id,
            "categoria_receita": str(receita_cats[0].get("id", "")),
            "categoria_despesa": str(despesa_cats[0].get("id", "")),
            "contato": contact_id,
        }

    # ── Sales ───────────────────────────────────────────────────────────────────

    def _count_month_sales(self, month_start: str, month_end: str) -> int:
        """Count total sales in the month window (for idempotency check)."""
        total = 0
        for page in range(1, 100):
            try:
                data = self._get("/v1/venda/busca", params={
                    "data_inicio": month_start, "data_fim": month_end,
                    "pagina": page, "tamanho_pagina": 100,
                })
            except httpx.HTTPStatusError as exc:
                logger.warning("_count_month_sales page=%d error: %s", page, exc)
                break
            items = self._extract_items(data)
            total += len(items)
            if len(items) < 100:
                break
        return total

    @staticmethod
    def _extract_next_numero(exc: httpx.HTTPStatusError) -> Optional[int]:
        """Parse the 'próximo disponível' hint from a duplicate-number 400 error."""
        raw = (exc.response.text or "") if exc.response is not None else ""
        m = re.search(r"[Nn][ºo°]\s*(\d+)\s*[ée]\s*o\s*pr[óo]ximo", raw)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
        return None

    @staticmethod
    def _is_duplicate_numero(exc: httpx.HTTPStatusError) -> bool:
        if exc.response is None or exc.response.status_code != 400:
            return False
        text = (exc.response.text or "").lower()
        return "número da venda informado já foi utilizado" in text or "numero da venda informado ja foi utilizado" in text

    def _create_sale(
        self,
        customer_id: str,
        product_id: str,
        numero: int,
        amount: float,
        service_desc: str,
        observacoes: str,
        sale_date: str,
        sale_index: int = 1,
    ) -> Dict[str, Any]:
        if self.dry_run:
            logger.debug("[DRY-RUN] Would create sale obs=%s amount=%.2f numero=%d", observacoes, amount, numero)
            return {"id": "dry-run"}

        # Realistic status mix for a tech-services B2B company:
        #   i % 3 == 0  →  EM_ANDAMENTO (service currently being delivered)
        #   otherwise   →  APROVADO     (project completed and accepted)
        # Valid values confirmed from CA API: only "EM_ANDAMENTO" or "APROVADO".
        # Both statuses appear in venda/busca, so get_financial_summary aggregates all.
        situacao = "EM_ANDAMENTO" if sale_index % 3 == 0 else "APROVADO"

        body: Dict[str, Any] = {
            "id_cliente": customer_id,
            "numero": numero,
            "situacao": situacao,
            "data_venda": sale_date,
            "observacoes": observacoes,
            "itens": [{"id": product_id, "descricao": service_desc, "valor": amount, "quantidade": 1}],
            # Schema per official CA API docs (https://developers.contaazul.com/docs/sales-apis-openapi/v1/createvenda):
            #   - condicao_pagamento is REQUIRED
            #   - parcelas is REQUIRED (data_vencimento + valor per installment)
            #   - opcao_condicao_pagamento: "À vista" | "30, 60" | "3x" etc.
            #   - tipo_pagamento: "SEM_PAGAMENTO".
            # NOTE:
            #   In the current CA behavior, APROVADO sales may still generate financial
            #   receivable events. This suite intentionally keeps that behavior and
            #   validates a mixed dataset:
            #     manual receivables + auto receivables from approved sales.
            "condicao_pagamento": {
                "opcao_condicao_pagamento": "À vista",
                "tipo_pagamento": "SEM_PAGAMENTO",
                "parcelas": [{
                    "data_vencimento": sale_date,
                    "valor": amount,
                }],
            },
        }
        return self._post("/v1/venda", body)


    @staticmethod
    def _sale_date_for(i: int, month_start: str) -> str:
        """Spread N_SALES evenly across days 1-28 of the month."""
        month_date = date.fromisoformat(month_start)
        day = ((i - 1) % 28) + 1
        return month_date.replace(day=day).isoformat()

    def ensure_sales(
        self,
        customers_by_name: Dict[str, str],
        batch_prefix: str,
        month_start: str,
        month_end: str,
    ) -> None:
        product_id = self.ensure_product(batch_prefix)
        logger.info("Product ID for sales: %s", product_id)

        logger.info("Checking existing sales in %s..%s …", month_start, month_end)
        existing_count = 0 if self.dry_run else self._count_month_sales(month_start, month_end)
        if existing_count >= N_SALES:
            logger.info("Skipping sales: %d found (>= %d target).", existing_count, N_SALES)
            return
        logger.info("Found %d / %d sales. Creating remaining.", existing_count, N_SALES)

        customer_names = [c["name"] for c in CUSTOMERS]
        created = failed = 0
        # On a clean account, numbers start at 1. On conflict, the API returns the next available.
        next_numero = existing_count + 1

        for i in range(1, N_SALES + 1):
            obs = f"{batch_prefix}_S{i:03d}"
            cname = customer_names[(i - 1) % len(customer_names)]
            cid = customers_by_name.get(cname, "")
            amount = _sale_amount(i)
            svc = SALE_SERVICES[(i - 1) % len(SALE_SERVICES)]
            sale_date = self._sale_date_for(i, month_start)
            try:
                self._create_sale(cid, product_id, next_numero, amount, svc, obs, sale_date, sale_index=i)
                next_numero += 1
                created += 1
                if created % 20 == 0:
                    logger.info("Progress: created=%d failed=%d / %d", created, failed, N_SALES)
            except httpx.HTTPStatusError as exc:
                if self._is_duplicate_numero(exc):
                    # API tells us the next available numero — use it and retry once.
                    suggested = self._extract_next_numero(exc)
                    next_numero = suggested if suggested is not None else next_numero + 1
                    logger.warning("Duplicate numero. Retrying sale %s with numero=%d.", obs, next_numero)
                    try:
                        self._create_sale(cid, product_id, next_numero, amount, svc, obs, sale_date, sale_index=i)
                        next_numero += 1
                        created += 1
                        continue
                    except httpx.HTTPStatusError as retry_exc:
                        failed += 1
                        logger.warning("Sale %s retry failed (http=%s): %s", obs, retry_exc.response.status_code, retry_exc.response.text[:200])
                        continue
                failed += 1
                logger.warning("Sale %s failed (http=%s): %s", obs, exc.response.status_code, exc.response.text[:200])

        logger.info("Sales done: created=%d failed=%d", created, failed)
        if failed:
            raise RuntimeError(f"{failed} sales failed — review logs above.")

    # ── Receivables ─────────────────────────────────────────────────────────────

    def _fetch_batch_receivables(
        self,
        batch_prefix: str,
        month_start: str,
        month_end: str,
        expected_signatures: Optional[Set[str]] = None,
    ) -> Set[str]:
        found: Set[str] = set()
        for page in range(1, 100):
            try:
                data = self._get(
                    "/v1/financeiro/eventos-financeiros/contas-a-receber/buscar",
                    params={"data_vencimento_de": month_start, "data_vencimento_ate": month_end,
                            "pagina": page, "tamanho_pagina": 100},
                )
            except httpx.HTTPStatusError as exc:
                logger.warning("fetch_batch_receivables page=%d error: %s", page, exc)
                break
            items = self._extract_items(data)
            for r in items:
                # Prefer explicit marker fields if available.
                marker_candidates = self._marker_candidates(r)
                matched = False
                for marker in marker_candidates:
                    if marker.startswith(batch_prefix):
                        found.add(marker)
                        matched = True
                        break
                # Fallback: deterministic signature for APIs that hide observation fields.
                if not matched and expected_signatures:
                    for sig in self._item_signatures(r):
                        if sig in expected_signatures:
                            found.add(sig)
                            break
            if len(items) < 100:
                break
        return found

    def _create_receivable(
        self,
        descricao: str,
        valor: float,
        data_vencimento: str,
        conta_financeira: str,
        id_categoria: str,
        contato: str,
    ) -> Dict[str, Any]:
        if self.dry_run:
            logger.debug("[DRY-RUN] Would create receivable desc=%s val=%.2f", descricao, valor)
            return {"id": "dry-run"}
        body = {
            "descricao": descricao,
            "observacao": descricao,
            "valor": valor,
            "data_competencia": data_vencimento,
            "contato": contato,
            "conta_financeira": conta_financeira,
            "rateio": [{"id_categoria": id_categoria, "valor": valor}],
            "condicao_pagamento": {
                "parcelas": [{
                    "descricao": "Parcela única",
                    "data_vencimento": data_vencimento,
                    "nota": "Seed eval Conta Azul",
                    "conta_financeira": conta_financeira,
                    "detalhe_valor": {
                        "valor_bruto": valor, "valor_liquido": valor,
                        "desconto": 0.0, "juros": 0.0, "multa": 0.0, "taxa": 0.0,
                    },
                }]
            },
        }
        return self._post("/v1/financeiro/eventos-financeiros/contas-a-receber", body)

    def ensure_receivables(
        self,
        contacts_by_name: Dict[str, str],
        refs: Dict[str, str],
        batch_prefix: str,
        month_start: str,
        month_end: str,
    ) -> None:
        """110 receivables distributed across 10 customers.

        Due-date strategy (deterministic, never depends on today):
          - First 30 items (i=1..30): due in the PREVIOUS month (days 1-28).
            These will always be ATRASADO regardless of when the eval runs.
          - Remaining 80 items (i=31..110): due in the CURRENT month (days 1-28).
            These start as EM_ABERTO and may flip to ATRASADO as days pass —
            but the TOTAL (201 112.50) and the ATRASADO sub-total from items 1-30
            are always deterministic.

        Idempotency: first tries marker fields (`observacao`/similar). If CA hides
        them on search responses, falls back to deterministic signatures.
        """
        logger.info("Checking existing receivables in %s..%s …", month_start, month_end)
        expected = self._expected_receivable_signatures(month_start)

        # Also scan the previous month window for the overdue slice
        prev_month_date = date.fromisoformat(month_start) - timedelta(days=1)
        prev_month_start = prev_month_date.replace(day=1).isoformat()
        prev_month_end = prev_month_date.isoformat()

        existing_curr = set() if self.dry_run else self._fetch_batch_receivables(
            batch_prefix, month_start, month_end, expected_signatures=expected["curr"]
        )
        existing_prev = set() if self.dry_run else self._fetch_batch_receivables(
            batch_prefix, prev_month_start, prev_month_end, expected_signatures=expected["prev"]
        )
        existing = existing_curr | existing_prev
        logger.info("Found %d / %d receivables (curr=%d prev=%d).",
                    len(existing), N_RECEIVABLES, len(existing_curr), len(existing_prev))

        curr_month_date = date.fromisoformat(month_start)
        customer_names = [c["name"] for c in CUSTOMERS]
        created = skipped = failed = 0

        for i in range(1, N_RECEIVABLES + 1):
            label = RECEIVABLE_DESCS[(i - 1) % len(RECEIVABLE_DESCS)]
            descricao = f"{batch_prefix}_R{i:03d}: {label}"
            due_day = ((i - 1) % 28) + 1
            cname = customer_names[(i - 1) % len(customer_names)]
            if i <= 30:
                # Overdue slice — always in the previous month → always ATRASADO
                due_date = prev_month_date.replace(day=due_day).isoformat()
            else:
                # Current-month slice
                due_date = curr_month_date.replace(day=due_day).isoformat()
            expected_sig = f"{due_date}|{_receivable_amount(i):.2f}|{cname.lower()}"
            expected_sig_relaxed = f"{due_date}|{_receivable_amount(i):.2f}|"
            contato_id = contacts_by_name.get(cname) or refs["contato"]
            if descricao in existing or expected_sig in existing or expected_sig_relaxed in existing:
                skipped += 1
                continue
            try:
                self._create_receivable(
                    descricao, _receivable_amount(i), due_date,
                    refs["conta_financeira"], refs["categoria_receita"], contato_id,
                )
                created += 1
                if created % 20 == 0:
                    logger.info("Progress: created=%d skipped=%d failed=%d / %d", created, skipped, failed, N_RECEIVABLES)
            except httpx.HTTPStatusError as exc:
                failed += 1
                logger.warning("Receivable %s failed (http=%s): %s", descricao, exc.response.status_code, exc.response.text[:200])

        logger.info("Receivables done: created=%d skipped=%d failed=%d", created, skipped, failed)
        if failed:
            raise RuntimeError(f"{failed} receivables failed — review logs above.")
        if not self.dry_run:
            expected_total = N_RECEIVABLES

            def _receivables_count() -> int:
                curr = self._fetch_batch_receivables(
                    batch_prefix, month_start, month_end, expected_signatures=expected["curr"]
                )
                prev = self._fetch_batch_receivables(
                    batch_prefix, prev_month_start, prev_month_end, expected_signatures=expected["prev"]
                )
                return len(curr | prev)

            visible = self._wait_until_count(
                "Receivables",
                _receivables_count,
                expected_total,
                timeout_seconds=90,
                poll_seconds=2.0,
            )
            if visible < expected_total:
                raise RuntimeError(
                    f"Receivables not fully visible after waiting: expected >= {expected_total}, got {visible}"
                )

    # ── Payables ────────────────────────────────────────────────────────────────

    def _fetch_batch_payables(
        self,
        batch_prefix: str,
        month_start: str,
        month_end: str,
        expected_signatures: Optional[Set[str]] = None,
    ) -> Set[str]:
        found: Set[str] = set()
        for page in range(1, 100):
            try:
                data = self._get(
                    "/v1/financeiro/eventos-financeiros/contas-a-pagar/buscar",
                    params={"data_vencimento_de": month_start, "data_vencimento_ate": month_end,
                            "pagina": page, "tamanho_pagina": 100},
                )
            except httpx.HTTPStatusError as exc:
                logger.warning("fetch_batch_payables page=%d error: %s", page, exc)
                break
            items = self._extract_items(data)
            for p in items:
                marker_candidates = self._marker_candidates(p)
                matched = False
                for marker in marker_candidates:
                    if marker.startswith(batch_prefix):
                        found.add(marker)
                        matched = True
                        break
                if not matched and expected_signatures:
                    for sig in self._item_signatures(p):
                        if sig in expected_signatures:
                            found.add(sig)
                            break
            if len(items) < 100:
                break
        return found

    def _create_payable(
        self,
        descricao: str,
        valor: float,
        data_vencimento: str,
        conta_financeira: str,
        id_categoria: str,
        contato: str,
    ) -> Dict[str, Any]:
        if self.dry_run:
            logger.debug("[DRY-RUN] Would create payable desc=%s val=%.2f", descricao, valor)
            return {"id": "dry-run"}
        body = {
            "descricao": descricao,
            "observacao": descricao,
            "valor": valor,
            "data_competencia": data_vencimento,
            "contato": contato,
            "conta_financeira": conta_financeira,
            "rateio": [{"id_categoria": id_categoria, "valor": valor}],
            "condicao_pagamento": {
                "parcelas": [{
                    "descricao": "Parcela única",
                    "data_vencimento": data_vencimento,
                    "nota": "Seed eval Conta Azul",
                    "conta_financeira": conta_financeira,
                    "detalhe_valor": {
                        "valor_bruto": valor, "valor_liquido": valor,
                        "desconto": 0.0, "juros": 0.0, "multa": 0.0, "taxa": 0.0,
                    },
                }]
            },
        }
        return self._post("/v1/financeiro/eventos-financeiros/contas-a-pagar", body)

    def ensure_payables(
        self,
        contacts_by_name: Dict[str, str],
        refs: Dict[str, str],
        batch_prefix: str,
        month_start: str,
        month_end: str,
    ) -> None:
        """55 payables (1 page), due dates spread across days 1-28."""
        logger.info("Checking existing payables in %s..%s …", month_start, month_end)
        expected = self._expected_payable_signatures(month_start)
        existing = set() if self.dry_run else self._fetch_batch_payables(
            batch_prefix, month_start, month_end, expected_signatures=expected
        )
        logger.info("Found %d / %d payables.", len(existing), N_PAYABLES)

        month_date = date.fromisoformat(month_start)
        customer_names = [c["name"] for c in CUSTOMERS]
        created = skipped = failed = 0

        for i in range(1, N_PAYABLES + 1):
            label = PAYABLE_DESCS[(i - 1) % len(PAYABLE_DESCS)]
            descricao = f"{batch_prefix}_P{i:03d}: {label}"
            due_day = ((i - 1) % 28) + 1
            due_date = month_date.replace(day=due_day).isoformat()
            cname = customer_names[(i - 1) % len(customer_names)]
            contato_id = contacts_by_name.get(cname) or refs["contato"]
            expected_sig = f"{due_date}|{_payable_amount(i):.2f}|{cname.lower()}"
            expected_sig_relaxed = f"{due_date}|{_payable_amount(i):.2f}|"
            if descricao in existing or expected_sig in existing or expected_sig_relaxed in existing:
                skipped += 1
                continue
            try:
                self._create_payable(
                    descricao, _payable_amount(i), due_date,
                    refs["conta_financeira"], refs["categoria_despesa"], contato_id,
                )
                created += 1
            except httpx.HTTPStatusError as exc:
                failed += 1
                logger.warning("Payable %s failed (http=%s): %s", descricao, exc.response.status_code, exc.response.text[:200])

        logger.info("Payables done: created=%d skipped=%d failed=%d", created, skipped, failed)
        if failed:
            raise RuntimeError(f"{failed} payables failed — review logs above.")
        if not self.dry_run:
            expected_total = N_PAYABLES

            def _payables_count() -> int:
                items = self._fetch_batch_payables(
                    batch_prefix, month_start, month_end, expected_signatures=expected
                )
                return len(items)

            visible = self._wait_until_count(
                "Payables",
                _payables_count,
                expected_total,
                timeout_seconds=90,
                poll_seconds=2.0,
            )
            if visible < expected_total:
                raise RuntimeError(
                    f"Payables not fully visible after waiting: expected >= {expected_total}, got {visible}"
                )


# ── Local DB registration ──────────────────────────────────────────────────────

def register_local_user(token_data: Dict[str, Any], dry_run: bool = False) -> None:
    logger.info("=" * 60)
    logger.info("STEP 2: Registering local DB user")
    logger.info("=" * 60)

    credential_json = json.dumps({
        "access_token": token_data.get("access_token", ""),
        "refresh_token": token_data.get("refresh_token", ""),
        "expires_at": token_data.get("expires_at", ""),
    })

    if dry_run:
        logger.info("[DRY-RUN] Would create/update user: %s", TEST_USER_EMAIL)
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
            logger.info("[SKIP] User: %s (id=%s)", TEST_USER_EMAIL, user.id)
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
                name="Eval ContaAzul",
                slug="eval-contaazul",
                is_active=True,
                invite_token=Workspace.generate_invite_token(),
            )
            db.add(workspace)
            db.flush()
            db.add(WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user.id,
                role=WorkspaceRole.OWNER.value,
                joined_at=datetime.utcnow(),
            ))
            db.add(Subscription(
                workspace_id=workspace.id,
                plan_type=PlanType.FREE.value,
                is_active=True,
                current_period_start=datetime.utcnow(),
            ))
            user.current_workspace_id = workspace.id
            db.flush()
            logger.info("[CREATED] Workspace: %s (id=%s)", workspace.slug, workspace.id)
        else:
            logger.info("[SKIP] Workspace: %s (id=%s)", workspace.slug, workspace.id)

        existing_cred = (
            db.query(APICredential)
            .filter(APICredential.workspace_id == workspace.id, APICredential.provider == PROVIDER_NAME)
            .first()
        )
        encrypted_key = encryption_service.encrypt(credential_json)
        if existing_cred:
            existing_cred.encrypted_token = encrypted_key
            existing_cred.is_active = True
            existing_cred.nickname = "ContaAzul ERP — Eval"
            logger.info("[UPDATED] Credential for '%s' refreshed.", PROVIDER_NAME)
        else:
            db.add(APICredential(
                user_id=user.id,
                workspace_id=workspace.id,
                provider=PROVIDER_NAME,
                nickname="ContaAzul ERP — Eval",
                encrypted_token=encrypted_key,
                is_active=True,
            ))
            logger.info("[CREATED] Credential for '%s'.", PROVIDER_NAME)

        db.commit()
        logger.info("User ready: %s", TEST_USER_EMAIL)
        logger.info("  python evals/seed_contaazul.py --update-credentials")
        logger.info("Run evals:")
        logger.info("  python run_evals.py --file evals/suites/contaazul_advanced.jsonl")
        logger.info("  python run_evals.py --file evals/suites/contaazul_only.jsonl")
    except Exception as exc:
        db.rollback()
        logger.error("Failed to register user: %s", exc)
        raise
    finally:
        db.close()


# ── Token resolution ───────────────────────────────────────────────────────────

def _load_token_from_db() -> Optional[Dict[str, Any]]:
    try:
        from dotenv import load_dotenv
        load_dotenv()
        from app.core.encryption import encryption_service
        from app.db.session import SessionLocal
        from app.models.api_credential import APICredential
        from app.models.user import User

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()
            if not user:
                return None
            workspace = user.get_primary_workspace()
            if not workspace:
                return None
            cred = (
                db.query(APICredential)
                .filter(
                    APICredential.workspace_id == workspace.id,
                    APICredential.provider == PROVIDER_NAME,
                    APICredential.is_active == True,
                )
                .first()
            )
            if not cred:
                return None
            return _parse_credential(encryption_service.decrypt(cred.encrypted_token))
        finally:
            db.close()
    except Exception as exc:
        logger.debug("Could not load token from DB: %s", exc)
        return None


def resolve_token(args: argparse.Namespace) -> Dict[str, Any]:
    raw = args.credential_json or os.getenv("CONTAAZUL_CREDENTIAL")
    if raw:
        token_data = _parse_credential(raw.strip())
    else:
        logger.info("No credential provided — reading from local DB…")
        token_data = _load_token_from_db()
        if not token_data:
            logger.error(
                "No credential found. Provide via --credential-json or "
                "CONTAAZUL_CREDENTIAL env var."
            )
            sys.exit(1)

    if _is_expired(token_data):
        logger.info("Token expired/expiring. Attempting refresh…")
        client_id = token_data.get("client_id") or os.getenv("CONTAAZUL_CLIENT_ID")
        client_secret = token_data.get("client_secret") or os.getenv("CONTAAZUL_CLIENT_SECRET")
        rt = token_data.get("refresh_token")
        if client_id and client_secret and rt:
            refreshed = _refresh_token(rt, client_id, client_secret)
            if refreshed:
                refreshed.setdefault("client_id", client_id)
                refreshed.setdefault("client_secret", client_secret)
                token_data = refreshed
                logger.info("Token refreshed successfully.")
            else:
                logger.error(
                    "Refresh failed. Reconnect Conta Azul OAuth and rerun with a fresh credential JSON."
                )
                sys.exit(1)
        else:
            logger.error(
                "Token expired and refresh not possible (missing client_id/secret/refresh_token). "
                "Provide a fresh token via --credential-json or CONTAAZUL_CREDENTIAL."
            )
            sys.exit(1)

    if not token_data.get("access_token"):
        logger.error("No access_token in credential data.")
        sys.exit(1)

    return token_data


# ── CLI ────────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed setup for Conta Azul eval suites.")
    parser.add_argument(
        "--credential-json",
        help='CA OAuth credential JSON: \'{"access_token":"...","refresh_token":"...","expires_at":"..."}\'. '
             "Also read from CONTAAZUL_CREDENTIAL env var.",
    )
    parser.add_argument(
        "--show-expected",
        action="store_true",
        help="Print expected assertion values as JSON and exit (no API calls).",
    )
    parser.add_argument(
        "--update-credentials",
        action="store_true",
        help="Only update local DB credential. Skip dataset population.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned actions without external or local writes.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.show_expected:
        print(json.dumps(compute_expected_values(), indent=2, ensure_ascii=False))
        return

    token_data = resolve_token(args)

    batch_prefix = _batch_prefix()
    window = _month_window()

    logger.info("=" * 60)
    logger.info("ContaAzul Advanced Eval — Seed Setup")
    logger.info("Batch prefix  : %s", batch_prefix)
    logger.info("Month window  : %s .. %s", window["start"], window["end"])
    logger.info("Dry run       : %s", args.dry_run)
    logger.info("=" * 60)
    log_expected_metrics()

    try:
        client = ContaAzulClient(token_data, dry_run=args.dry_run)
        client.validate_token()

        if not args.update_credentials:
            logger.info("=" * 60)
            logger.info("STEP 1: Populating dataset")
            logger.info("=" * 60)

            customers = client.ensure_customers()

            primary_contact = customers.get(CUSTOMERS[0]["name"], "")
            if not primary_contact and not args.dry_run:
                raise RuntimeError("Primary contact not found. Cannot resolve financial references.")
            refs = client.resolve_financial_references(primary_contact)

            client.ensure_sales(customers, batch_prefix, window["start"], window["end"])
            client.ensure_receivables(customers, refs, batch_prefix, window["start"], window["end"])
            client.ensure_payables(customers, refs, batch_prefix, window["start"], window["end"])

            logger.info("Dataset ready.")

            # Post-seed verification (asserts before marking complete)
            if not args.dry_run:
                logger.info("=" * 60)
                logger.info("STEP 2: Post-seed verification")
                logger.info("=" * 60)
                sales_count = client._count_month_sales(window["start"], window["end"])
                expected_rec = client._expected_receivable_signatures(window["start"])
                rec_curr = client._fetch_batch_receivables(
                    batch_prefix,
                    window["start"],
                    window["end"],
                    expected_signatures=expected_rec["curr"],
                )
                prev_month_date = date.fromisoformat(window["start"]) - timedelta(days=1)
                rec_prev = client._fetch_batch_receivables(
                    batch_prefix,
                    prev_month_date.replace(day=1).isoformat(),
                    prev_month_date.isoformat(),
                    expected_signatures=expected_rec["prev"],
                )
                rec_count = len(rec_curr) + len(rec_prev)
                expected_pay = client._expected_payable_signatures(window["start"])
                pay_count = len(client._fetch_batch_payables(
                    batch_prefix,
                    window["start"],
                    window["end"],
                    expected_signatures=expected_pay,
                ))
                ok = True
                if sales_count < N_SALES:
                    logger.error("VERIFY FAIL: expected ≥%d sales, found %d", N_SALES, sales_count)
                    ok = False
                else:
                    logger.info("VERIFY OK: %d sales (≥%d)", sales_count, N_SALES)
                if rec_count < N_RECEIVABLES:
                    logger.error("VERIFY FAIL: expected ≥%d receivables, found %d (curr=%d prev=%d)",
                                 N_RECEIVABLES, rec_count, len(rec_curr), len(rec_prev))
                    ok = False
                else:
                    logger.info("VERIFY OK: %d receivables (≥%d, curr=%d prev=%d)",
                                rec_count, N_RECEIVABLES, len(rec_curr), len(rec_prev))
                if pay_count < N_PAYABLES:
                    logger.error("VERIFY FAIL: expected ≥%d payables, found %d", N_PAYABLES, pay_count)
                    ok = False
                else:
                    logger.info("VERIFY OK: %d payables (≥%d)", pay_count, N_PAYABLES)
                if not ok:
                    raise RuntimeError("Post-seed verification failed — review logs above.")

        register_local_user(token_data, dry_run=args.dry_run)
        logger.info("Setup complete.")

    except Exception as exc:
        logger.error("Setup failed: %s", exc)
        sys.exit(2)


if __name__ == "__main__":
    main()

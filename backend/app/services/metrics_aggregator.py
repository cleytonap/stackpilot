"""
Metrics Aggregator Service

Aggregates data from multiple payment providers into unified metrics
for dashboard visualization.
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.api_credential import APICredential
from app.models.dashboard import MetricType
from app.agents.registry import AgentRegistry
from app.core.encryption import encryption_service

logger = logging.getLogger(__name__)


@dataclass
class MetricResult:
    """Result of a metric calculation"""
    value: Any
    comparison_value: Optional[Any] = None
    comparison_percentage: Optional[float] = None
    provider_breakdown: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


@dataclass
class AggregatedMetrics:
    """All aggregated metrics for a dashboard"""
    timestamp: datetime
    metrics: Dict[str, MetricResult] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)


class MetricsAggregator:
    """
    Service to aggregate metrics from multiple providers.
    
    This is the core service that powers the dashboard widgets
    by fetching data from all configured providers and consolidating
    into unified metrics.
    """
    
    SUPPORTED_PROVIDERS = ["asaas", "mercadopago", "pagseguro"]
    
    def __init__(self, db: Session, user_id: int):
        self.db = db
        self.user_id = user_id
        self.registry = AgentRegistry()
        self._credentials_cache: Dict[str, Dict] = {}
    
    async def get_all_metrics(
        self,
        metrics: List[str] = None,
        include_comparison: bool = True
    ) -> AggregatedMetrics:
        """
        Fetch all requested metrics from all providers.
        
        Args:
            metrics: List of MetricType values to fetch. None = all metrics
            include_comparison: Whether to include comparison with previous period
        
        Returns:
            AggregatedMetrics with all data
        """
        result = AggregatedMetrics(timestamp=datetime.utcnow())
        
        # Get user credentials
        credentials = await self._get_user_credentials()
        if not credentials:
            result.errors.append("Nenhuma integração configurada")
            return result
        
        # Determine which metrics to fetch
        if metrics is None:
            metrics = [m.value for m in MetricType]
        
        # Fetch metrics in parallel
        tasks = []
        for metric in metrics:
            tasks.append(self._fetch_metric(metric, credentials, include_comparison))
        
        metric_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        for metric, metric_result in zip(metrics, metric_results):
            if isinstance(metric_result, Exception):
                logger.error(f"Error fetching metric {metric}: {metric_result}")
                result.metrics[metric] = MetricResult(value=None, error=str(metric_result))
            else:
                result.metrics[metric] = metric_result
        
        return result
    
    async def get_metric(
        self,
        metric_type: str,
        include_comparison: bool = True
    ) -> MetricResult:
        """Fetch a single metric"""
        credentials = await self._get_user_credentials()
        if not credentials:
            return MetricResult(value=None, error="Nenhuma integração configurada")
        
        return await self._fetch_metric(metric_type, credentials, include_comparison)
    
    async def _get_user_credentials(self) -> Dict[str, Dict]:
        """Get decrypted credentials for all user's providers"""
        if self._credentials_cache:
            return self._credentials_cache
        
        creds = self.db.query(APICredential).filter(
            APICredential.user_id == self.user_id,
            APICredential.is_active == True
        ).all()
        
        for cred in creds:
            provider = cred.provider.value if hasattr(cred.provider, 'value') else cred.provider
            # Normalize provider to lowercase
            provider = provider.lower() if isinstance(provider, str) else provider
            if provider in self.SUPPORTED_PROVIDERS:
                try:
                    decrypted_key = encryption_service.decrypt(cred.encrypted_token)
                    self._credentials_cache[provider] = {
                        "api_key": decrypted_key,
                        "credential_id": cred.id,
                        "nickname": cred.nickname
                    }
                except Exception as e:
                    logger.error(f"Error decrypting credential {cred.id}: {e}")
        
        return self._credentials_cache
    
    async def _fetch_metric(
        self,
        metric_type: str,
        credentials: Dict[str, Dict],
        include_comparison: bool
    ) -> MetricResult:
        """Fetch a specific metric from all providers"""
        
        try:
            if metric_type == MetricType.TOTAL_BALANCE.value:
                return await self._get_total_balance(credentials)
            
            elif metric_type == MetricType.SALES_TODAY.value:
                return await self._get_sales(credentials, period="today", include_comparison=include_comparison)
            
            elif metric_type == MetricType.SALES_WEEK.value:
                return await self._get_sales(credentials, period="week", include_comparison=include_comparison)
            
            elif metric_type == MetricType.SALES_MONTH.value:
                return await self._get_sales(credentials, period="month", include_comparison=include_comparison)
            
            elif metric_type == MetricType.CHARGES_PENDING.value:
                return await self._get_charges_by_status(credentials, status="pending")
            
            elif metric_type == MetricType.CHARGES_OVERDUE.value:
                return await self._get_charges_by_status(credentials, status="overdue")
            
            elif metric_type == MetricType.CHARGES_RECEIVED.value:
                return await self._get_charges_by_status(credentials, status="received")
            
            elif metric_type == MetricType.TOTAL_CUSTOMERS.value:
                return await self._get_customer_count(credentials)
            
            elif metric_type == MetricType.AVERAGE_TICKET.value:
                return await self._get_average_ticket(credentials, include_comparison=include_comparison)
            
            elif metric_type == MetricType.TRANSACTION_COUNT.value:
                return await self._get_transaction_count(credentials, include_comparison=include_comparison)
            
            elif metric_type == MetricType.SALES_BY_DAY.value:
                return await self._get_sales_by_day(credentials)
            
            elif metric_type == MetricType.SALES_BY_PROVIDER.value:
                return await self._get_sales_by_provider(credentials)
            
            elif metric_type == MetricType.RECENT_TRANSACTIONS.value:
                return await self._get_recent_transactions(credentials)
            
            elif metric_type == MetricType.PENDING_CHARGES_LIST.value:
                return await self._get_pending_charges_list(credentials)
            
            else:
                return MetricResult(value=None, error=f"Métrica não suportada: {metric_type}")
                
        except Exception as e:
            logger.error(f"Error fetching metric {metric_type}: {e}", exc_info=True)
            return MetricResult(value=None, error=str(e))
    
    # ==================== METRIC IMPLEMENTATIONS ====================
    
    async def _get_total_balance(self, credentials: Dict[str, Dict]) -> MetricResult:
        """Get consolidated balance from all providers"""
        total = 0.0
        breakdown = {}
        
        tasks = []
        providers = []
        
        for provider, creds in credentials.items():
            agent = self.registry.get_agent(provider)
            if agent:
                tasks.append(agent.execute_action("get_balance", {}, creds))
                providers.append(provider)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for provider, result in zip(providers, results):
            if isinstance(result, Exception):
                logger.error(f"Balance error for {provider}: {result}")
                breakdown[provider] = {"error": str(result)}
                continue
            
            if result.success and result.data:
                # Normalize balance extraction across providers
                balance = self._extract_balance(provider, result.data)
                total += balance
                breakdown[provider] = {
                    "balance": balance,
                    "raw_data": result.data
                }
            else:
                breakdown[provider] = {"error": result.error or "Erro desconhecido"}
        
        return MetricResult(
            value=total,
            provider_breakdown=breakdown,
            metadata={"currency": "BRL", "providers_count": len(breakdown)}
        )
    
    def _extract_balance(self, provider: str, data: Dict) -> float:
        """Extract balance value from provider-specific response"""
        try:
            if provider == "asaas":
                return float(data.get("balance", 0))
            elif provider == "mercadopago":
                return float(data.get("available_balance", 0))
            elif provider == "pagseguro":
                # PagSeguro returns in different format
                if "available" in data:
                    return float(data["available"].get("amount", 0)) / 100
                return float(data.get("balance", 0))
            return 0.0
        except (TypeError, ValueError):
            return 0.0
    
    async def _get_sales(
        self,
        credentials: Dict[str, Dict],
        period: str,
        include_comparison: bool
    ) -> MetricResult:
        """Get sales for a specific period"""
        today = datetime.now().date()
        
        if period == "today":
            start_date = today
            end_date = today
            comparison_start = today - timedelta(days=1)
            comparison_end = today - timedelta(days=1)
        elif period == "week":
            start_date = today - timedelta(days=6)
            end_date = today
            comparison_start = today - timedelta(days=13)
            comparison_end = today - timedelta(days=7)
        else:  # month
            start_date = today.replace(day=1)
            end_date = today
            # Previous month
            first_of_month = today.replace(day=1)
            last_month_end = first_of_month - timedelta(days=1)
            comparison_start = last_month_end.replace(day=1)
            comparison_end = last_month_end
        
        # Fetch current period
        current_total, current_breakdown = await self._fetch_sales_for_period(
            credentials, start_date, end_date
        )
        
        result = MetricResult(
            value=current_total,
            provider_breakdown=current_breakdown,
            metadata={
                "period": period,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
        )
        
        # Fetch comparison period if requested
        if include_comparison:
            comparison_total, _ = await self._fetch_sales_for_period(
                credentials, comparison_start, comparison_end
            )
            result.comparison_value = comparison_total
            if comparison_total > 0:
                result.comparison_percentage = ((current_total - comparison_total) / comparison_total) * 100
            elif current_total > 0:
                result.comparison_percentage = 100.0
            else:
                result.comparison_percentage = 0.0
        
        return result
    
    async def _fetch_sales_for_period(
        self,
        credentials: Dict[str, Dict],
        start_date,
        end_date
    ) -> tuple:
        """Fetch sales from all providers for a date range"""
        total = 0.0
        breakdown = {}
        
        tasks = []
        providers = []
        
        for provider, creds in credentials.items():
            agent = self.registry.get_agent(provider)
            if not agent:
                continue
            
            # Build provider-specific params
            if provider == "asaas":
                params = {
                    "status": "RECEIVED",
                    "dateCreated[ge]": start_date.isoformat(),
                    "dateCreated[le]": end_date.isoformat(),
                    "limit": 100
                }
                action = "list_payments"
            elif provider == "mercadopago":
                params = {
                    "status": "approved",
                    "begin_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                }
                action = "get_period_metrics"
            elif provider == "pagseguro":
                params = {
                    "status": "PAID",
                    "created_at_start": f"{start_date.isoformat()}T00:00:00",
                    "created_at_end": f"{end_date.isoformat()}T23:59:59",
                    "limit": 100
                }
                action = "list_transactions"
            else:
                continue
            
            tasks.append(agent.execute_action(action, params, creds))
            providers.append(provider)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for provider, result in zip(providers, results):
            if isinstance(result, Exception):
                breakdown[provider] = {"error": str(result), "total": 0}
                continue
            
            if result.success and result.data:
                provider_total = self._extract_sales_total(provider, result.data)
                total += provider_total
                breakdown[provider] = {
                    "total": provider_total,
                    "count": self._extract_sales_count(provider, result.data)
                }
            else:
                breakdown[provider] = {"error": result.error, "total": 0}
        
        return total, breakdown
    
    def _extract_sales_total(self, provider: str, data: Dict) -> float:
        """Extract total sales from provider response"""
        try:
            if provider == "asaas":
                payments = data.get("data", [])
                return sum(float(p.get("value", 0)) for p in payments)
            elif provider == "mercadopago":
                # get_period_metrics returns gross_amount directly (fully paginated)
                return float(data.get("gross_amount", 0))
            elif provider == "pagseguro":
                charges = data.get("charges", [])
                return sum(c.get("amount", {}).get("value", 0) / 100 for c in charges)
            return 0.0
        except (TypeError, ValueError):
            return 0.0

    def _extract_sales_count(self, provider: str, data: Dict) -> int:
        """Extract transaction count from provider response"""
        try:
            if provider == "asaas":
                return len(data.get("data", []))
            elif provider == "mercadopago":
                # get_period_metrics returns total_results from API paging
                return int(data.get("total_results", 0))
            elif provider == "pagseguro":
                return len(data.get("charges", []))
            return 0
        except:
            return 0
    
    async def _get_charges_by_status(
        self,
        credentials: Dict[str, Dict],
        status: str
    ) -> MetricResult:
        """Get charges filtered by status"""
        total = 0.0
        count = 0
        breakdown = {}
        
        # Map status to provider-specific values
        status_map = {
            "pending": {"asaas": "PENDING", "mercadopago": "pending", "pagseguro": "WAITING"},
            "overdue": {"asaas": "OVERDUE", "mercadopago": None, "pagseguro": None},
            "received": {"asaas": "RECEIVED", "mercadopago": "approved", "pagseguro": "PAID"}
        }
        
        tasks = []
        providers = []
        
        for provider, creds in credentials.items():
            agent = self.registry.get_agent(provider)
            provider_status = status_map.get(status, {}).get(provider)
            
            if not agent or not provider_status:
                continue
            
            if provider == "asaas":
                params = {"status": provider_status, "limit": 100}
                action = "list_payments"
            elif provider == "mercadopago":
                params = {"status": provider_status, "limit": 100}
                action = "list_payments"
            elif provider == "pagseguro":
                params = {"status": provider_status, "limit": 100}
                action = "list_transactions"
            else:
                continue
            
            tasks.append(agent.execute_action(action, params, creds))
            providers.append(provider)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for provider, result in zip(providers, results):
            if isinstance(result, Exception):
                breakdown[provider] = {"error": str(result)}
                continue
            
            if result.success and result.data:
                provider_total = self._extract_sales_total(provider, result.data)
                provider_count = self._extract_sales_count(provider, result.data)
                total += provider_total
                count += provider_count
                breakdown[provider] = {"total": provider_total, "count": provider_count}
        
        return MetricResult(
            value=total,
            provider_breakdown=breakdown,
            metadata={"status": status, "count": count}
        )
    
    async def _get_customer_count(self, credentials: Dict[str, Dict]) -> MetricResult:
        """Get total customer count across providers"""
        total = 0
        breakdown = {}
        
        tasks = []
        providers = []
        
        for provider, creds in credentials.items():
            agent = self.registry.get_agent(provider)
            if agent:
                tasks.append(agent.execute_action("list_customers", {"limit": 1}, creds))
                providers.append(provider)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for provider, result in zip(providers, results):
            if isinstance(result, Exception):
                breakdown[provider] = {"error": str(result)}
                continue
            
            if result.success and result.data:
                # Try to get total from response
                if provider == "asaas":
                    count = result.data.get("totalCount", len(result.data.get("data", [])))
                elif provider == "mercadopago":
                    count = result.data.get("total", len(result.data.get("customers", [])))
                elif provider == "pagseguro":
                    count = result.data.get("total", len(result.data.get("customers", [])))
                else:
                    count = 0
                
                total += count
                breakdown[provider] = {"count": count}
        
        return MetricResult(value=total, provider_breakdown=breakdown)
    
    async def _get_average_ticket(
        self,
        credentials: Dict[str, Dict],
        include_comparison: bool
    ) -> MetricResult:
        """Calculate average ticket"""
        sales_result = await self._get_sales(credentials, period="week", include_comparison=include_comparison)
        
        total_sales = sales_result.value or 0
        total_count = sum(
            b.get("count", 0) 
            for b in sales_result.provider_breakdown.values() 
            if isinstance(b, dict)
        )
        
        avg_ticket = total_sales / total_count if total_count > 0 else 0
        
        result = MetricResult(
            value=avg_ticket,
            metadata={"total_sales": total_sales, "transaction_count": total_count}
        )
        
        if include_comparison and sales_result.comparison_value:
            # Calculate comparison avg ticket (simplified)
            comparison_avg = sales_result.comparison_value / total_count if total_count > 0 else 0
            result.comparison_value = comparison_avg
            if comparison_avg > 0:
                result.comparison_percentage = ((avg_ticket - comparison_avg) / comparison_avg) * 100
        
        return result
    
    async def _get_transaction_count(
        self,
        credentials: Dict[str, Dict],
        include_comparison: bool
    ) -> MetricResult:
        """Get transaction count for the week"""
        sales_result = await self._get_sales(credentials, period="week", include_comparison=False)
        
        total_count = sum(
            b.get("count", 0) 
            for b in sales_result.provider_breakdown.values() 
            if isinstance(b, dict)
        )
        
        return MetricResult(
            value=total_count,
            provider_breakdown={
                p: {"count": b.get("count", 0)} 
                for p, b in sales_result.provider_breakdown.items()
                if isinstance(b, dict)
            }
        )
    
    async def _get_sales_by_day(self, credentials: Dict[str, Dict]) -> MetricResult:
        """Get sales aggregated by day for the last 7 days"""
        today = datetime.now().date()
        daily_data = []
        
        for i in range(6, -1, -1):
            date = today - timedelta(days=i)
            total, breakdown = await self._fetch_sales_for_period(credentials, date, date)
            daily_data.append({
                "date": date.isoformat(),
                "day_name": date.strftime("%a"),
                "total": total,
                "breakdown": breakdown
            })
        
        return MetricResult(
            value=daily_data,
            metadata={"period": "7_days", "data_points": len(daily_data)}
        )
    
    async def _get_sales_by_provider(self, credentials: Dict[str, Dict]) -> MetricResult:
        """Get sales breakdown by provider for current week"""
        sales_result = await self._get_sales(credentials, period="week", include_comparison=False)
        
        provider_data = []
        for provider, data in sales_result.provider_breakdown.items():
            if isinstance(data, dict) and "total" in data:
                provider_data.append({
                    "provider": provider,
                    "display_name": self._get_provider_display_name(provider),
                    "total": data["total"],
                    "count": data.get("count", 0)
                })
        
        return MetricResult(
            value=provider_data,
            metadata={"period": "week"}
        )
    
    def _get_provider_display_name(self, provider: str) -> str:
        """Get display name for a provider"""
        names = {
            "asaas": "Asaas",
            "mercadopago": "Mercado Pago",
            "pagseguro": "PagSeguro"
        }
        return names.get(provider, provider.title())
    
    async def _get_recent_transactions(self, credentials: Dict[str, Dict]) -> MetricResult:
        """Get recent transactions from all providers"""
        all_transactions = []
        
        tasks = []
        providers = []
        
        for provider, creds in credentials.items():
            agent = self.registry.get_agent(provider)
            if not agent:
                continue
            
            if provider == "asaas":
                params = {"limit": 10}
                action = "list_payments"
            elif provider == "mercadopago":
                params = {"limit": 10}
                action = "list_payments"
            elif provider == "pagseguro":
                params = {"limit": 10}
                action = "list_transactions"
            else:
                continue
            
            tasks.append(agent.execute_action(action, params, creds))
            providers.append(provider)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for provider, result in zip(providers, results):
            if isinstance(result, Exception) or not result.success:
                continue
            
            transactions = self._normalize_transactions(provider, result.data)
            all_transactions.extend(transactions)
        
        # Sort by date and take top 10
        all_transactions.sort(key=lambda x: x.get("date", ""), reverse=True)
        
        return MetricResult(
            value=all_transactions[:10],
            metadata={"total_fetched": len(all_transactions)}
        )
    
    def _normalize_transactions(self, provider: str, data: Dict) -> List[Dict]:
        """Normalize transactions to a common format"""
        transactions = []
        
        try:
            if provider == "asaas":
                for p in data.get("data", []):
                    transactions.append({
                        "id": p.get("id"),
                        "provider": provider,
                        "amount": float(p.get("value", 0)),
                        "status": p.get("status"),
                        "description": p.get("description", ""),
                        "date": p.get("dateCreated", "")[:10],
                        "customer": p.get("customer", "")
                    })
            elif provider == "mercadopago":
                for p in data.get("payments", []):
                    transactions.append({
                        "id": str(p.get("id")),
                        "provider": provider,
                        "amount": float(p.get("transaction_amount", 0)),
                        "status": p.get("status"),
                        "description": p.get("description", ""),
                        "date": p.get("date_created", "")[:10],
                        "customer": p.get("payer_email", "")
                    })
            elif provider == "pagseguro":
                for c in data.get("charges", []):
                    transactions.append({
                        "id": c.get("id"),
                        "provider": provider,
                        "amount": float(c.get("amount", {}).get("value", 0)) / 100,
                        "status": c.get("status"),
                        "description": c.get("description", ""),
                        "date": c.get("created_at", "")[:10],
                        "customer": ""
                    })
        except Exception as e:
            logger.error(f"Error normalizing transactions for {provider}: {e}")
        
        return transactions
    
    async def _get_pending_charges_list(self, credentials: Dict[str, Dict]) -> MetricResult:
        """Get list of pending charges"""
        charges_result = await self._get_charges_by_status(credentials, "pending")
        
        # We need to fetch the actual list, not just totals
        # Reuse recent transactions logic but filter for pending
        all_pending = []
        
        tasks = []
        providers = []
        
        for provider, creds in credentials.items():
            agent = self.registry.get_agent(provider)
            if not agent:
                continue
            
            if provider == "asaas":
                params = {"status": "PENDING", "limit": 20}
                action = "list_payments"
            elif provider == "mercadopago":
                params = {"status": "pending", "limit": 20}
                action = "list_payments"
            elif provider == "pagseguro":
                params = {"status": "WAITING", "limit": 20}
                action = "list_transactions"
            else:
                continue
            
            tasks.append(agent.execute_action(action, params, creds))
            providers.append(provider)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for provider, result in zip(providers, results):
            if isinstance(result, Exception) or not result.success:
                continue
            
            transactions = self._normalize_transactions(provider, result.data)
            all_pending.extend(transactions)
        
        # Sort by date
        all_pending.sort(key=lambda x: x.get("date", ""), reverse=True)
        
        return MetricResult(
            value=all_pending[:20],
            metadata={
                "total_amount": sum(t.get("amount", 0) for t in all_pending),
                "count": len(all_pending)
            }
        )

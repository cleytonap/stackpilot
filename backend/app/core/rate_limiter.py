"""
Rate Limiter - Controle de requisições usando Redis

Implementa rate limiting por usuário para evitar abuso da API.
"""

import time
from typing import Optional
import redis.asyncio as redis
from functools import wraps

from app.core.config import settings


class RateLimiter:
    """
    Rate limiter usando Redis para controle distribuído.
    
    Implementa o algoritmo de sliding window para rate limiting.
    """
    
    def __init__(
        self,
        redis_url: str = None,
        requests_per_minute: int = 30,
        requests_per_hour: int = 500
    ):
        self.redis_url = redis_url or settings.REDIS_URL
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        self._redis: Optional[redis.Redis] = None
    
    async def get_redis(self) -> redis.Redis:
        """Retorna conexão Redis (lazy initialization)"""
        if self._redis is None:
            self._redis = redis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True
            )
        return self._redis
    
    async def close(self):
        """Fecha conexão Redis"""
        if self._redis:
            await self._redis.close()
            self._redis = None
    
    async def is_allowed(self, user_id: int, action: str = "api_call") -> tuple[bool, dict]:
        """
        Verifica se o usuário pode fazer mais requisições.
        
        Args:
            user_id: ID do usuário
            action: Tipo de ação (para diferentes limites por ação)
        
        Returns:
            tuple: (allowed: bool, info: dict com detalhes)
        """
        try:
            r = await self.get_redis()
            now = time.time()
            
            # Chaves para controle
            minute_key = f"rate_limit:{user_id}:{action}:minute"
            hour_key = f"rate_limit:{user_id}:{action}:hour"
            
            # Pipeline para operações atômicas
            pipe = r.pipeline()
            
            # Limpar entradas antigas e contar
            minute_start = now - 60
            hour_start = now - 3600
            
            # Remover timestamps antigos
            pipe.zremrangebyscore(minute_key, 0, minute_start)
            pipe.zremrangebyscore(hour_key, 0, hour_start)
            
            # Contar requisições atuais
            pipe.zcard(minute_key)
            pipe.zcard(hour_key)
            
            results = await pipe.execute()
            minute_count = results[2]
            hour_count = results[3]
            
            # Verificar limites
            if minute_count >= self.requests_per_minute:
                return False, {
                    "error": "rate_limit_exceeded",
                    "message": f"Limite de {self.requests_per_minute} requisições por minuto excedido",
                    "retry_after": 60,
                    "minute_count": minute_count,
                    "hour_count": hour_count
                }
            
            if hour_count >= self.requests_per_hour:
                return False, {
                    "error": "rate_limit_exceeded",
                    "message": f"Limite de {self.requests_per_hour} requisições por hora excedido",
                    "retry_after": 3600,
                    "minute_count": minute_count,
                    "hour_count": hour_count
                }
            
            # Registrar nova requisição
            pipe2 = r.pipeline()
            pipe2.zadd(minute_key, {str(now): now})
            pipe2.zadd(hour_key, {str(now): now})
            pipe2.expire(minute_key, 120)  # 2 minutos
            pipe2.expire(hour_key, 7200)   # 2 horas
            await pipe2.execute()
            
            return True, {
                "allowed": True,
                "minute_remaining": self.requests_per_minute - minute_count - 1,
                "hour_remaining": self.requests_per_hour - hour_count - 1,
                "minute_count": minute_count + 1,
                "hour_count": hour_count + 1
            }
            
        except redis.RedisError as e:
            # Em caso de falha do Redis, permite a requisição (fail-open)
            # mas loga o erro
            print(f"Rate limiter Redis error: {e}")
            return True, {"error": "redis_unavailable", "allowed": True}
    
    async def get_status(self, user_id: int, action: str = "api_call") -> dict:
        """
        Retorna status atual do rate limit do usuário.
        
        Args:
            user_id: ID do usuário
            action: Tipo de ação
            
        Returns:
            dict com informações de uso
        """
        try:
            r = await self.get_redis()
            now = time.time()
            
            minute_key = f"rate_limit:{user_id}:{action}:minute"
            hour_key = f"rate_limit:{user_id}:{action}:hour"
            
            pipe = r.pipeline()
            pipe.zremrangebyscore(minute_key, 0, now - 60)
            pipe.zremrangebyscore(hour_key, 0, now - 3600)
            pipe.zcard(minute_key)
            pipe.zcard(hour_key)
            
            results = await pipe.execute()
            minute_count = results[2]
            hour_count = results[3]
            
            return {
                "user_id": user_id,
                "action": action,
                "limits": {
                    "per_minute": self.requests_per_minute,
                    "per_hour": self.requests_per_hour
                },
                "usage": {
                    "minute": minute_count,
                    "hour": hour_count
                },
                "remaining": {
                    "minute": max(0, self.requests_per_minute - minute_count),
                    "hour": max(0, self.requests_per_hour - hour_count)
                }
            }
            
        except redis.RedisError as e:
            return {"error": str(e)}


# Instância global do rate limiter
rate_limiter = RateLimiter()


async def check_rate_limit(user_id: int, action: str = "api_call") -> tuple[bool, dict]:
    """
    Função helper para verificar rate limit.
    
    Args:
        user_id: ID do usuário
        action: Tipo de ação
        
    Returns:
        tuple: (allowed, info)
    """
    return await rate_limiter.is_allowed(user_id, action)

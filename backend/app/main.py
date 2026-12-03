"""
StackPilot Backend API

FastAPI application for natural language interface to multiple APIs.
"""
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import re
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

from app.agents.registry import get_agent_registry
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.api.v1.api import api_router
from app.services.analytics import init_analytics, close_analytics
from app.services.quota_service import init_quota_redis, close_quota_redis
# Import models to register them with SQLAlchemy
from app.models import User, APICredential, ChatMessage


# Initialize Sentry for error tracking (only if DSN is configured)
SENTRY_DSN = os.getenv("SENTRY_DSN")
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[
            FastApiIntegration(transaction_style="endpoint"),
            SqlalchemyIntegration(),
        ],
        traces_sample_rate=0.1,  # 10% of transactions for performance monitoring
        profiles_sample_rate=0.1,  # 10% of sampled transactions for profiling
        environment=os.getenv("ENVIRONMENT", "production"),
        release=settings.APP_VERSION,
        debug=False,  # Set to True temporarily if you need to debug Sentry
        send_default_pii=True,  # Include user info in errors
    )
    print(f"🔍 Sentry error tracking enabled (env: production, release: {settings.APP_VERSION})")
else:
    print("⚠️ Sentry DSN not configured - error tracking disabled")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events
    """
    # Startup
    print("🚀 Starting StackPilot API...")
    
    # Create database tables
    print("📊 Creating database tables...")
    Base.metadata.create_all(bind=engine)
    
    # Initialize database with test user
    print("👤 Initializing database...")
    db = SessionLocal()
    try:
        init_db(db)
    finally:
        db.close()
    
    # Initialize Agent Registry
    registry = get_agent_registry()
    print(f"✅ AgentRegistry: {len(registry.list_agents())} agentes carregados")
    for agent_name in registry.list_agents():
        print(f"   - {agent_name}")

    # Initialize shared Redis client for quota/idempotency checks
    await init_quota_redis()

    # Initialize analytics (PostHog or Noop)
    init_analytics()

    print("✅ StackPilot API ready!")

    yield

    # Shutdown
    close_analytics()
    await close_quota_redis()
    print("👋 Shutting down StackPilot API...")


# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    description="Natural language interface to multiple APIs",
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# Add rate limiter to app state
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Patterns for suspicious requests (vulnerability scanners)
SUSPICIOUS_PATTERNS = re.compile(
    r'(\.env|\.git|\.aws|\.ssh|wp-admin|wp-login|phpmyadmin|'
    r'wp-config|xmlrpc|test\.php|admin\.php|shell|eval\(|base64)',
    re.IGNORECASE
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    """
    Security middleware to block suspicious requests from vulnerability scanners.
    """
    path = request.url.path
    
    # Block requests matching suspicious patterns
    if SUSPICIOUS_PATTERNS.search(path):
        # Return 404 to not reveal information
        return JSONResponse(
            status_code=404,
            content={"detail": "Not Found"}
        )
    
    response = await call_next(request)
    
    # Add security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    
    return response


# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ===== Routes =====

# Include API v1 router
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Welcome to StackPilot API",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "api": "/api/v1"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    registry = get_agent_registry()
    
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "agents_loaded": len(registry.list_agents()),
        "agents": registry.list_agents()
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)

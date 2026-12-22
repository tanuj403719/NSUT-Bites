from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.integrations.swiggy.connection_manager import connection_manager
from app.routes import (
    auth_routes,
    campus_drop_routes,
    campus_find_routes,
    campus_pickup_point_routes,
    restaurant_routes,
    swiggy_order_routes,
    swiggy_routes,
    user_routes,
)


# App start/stop hook: on shutdown, cancel pending Swiggy logins, close listeners and wipe tokens.
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await connection_manager.shutdown()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
app.include_router(auth_routes.router)
app.include_router(user_routes.router)
app.include_router(swiggy_routes.router)
app.include_router(swiggy_order_routes.router)
app.include_router(restaurant_routes.router)
app.include_router(campus_find_routes.router)
app.include_router(campus_pickup_point_routes.router)
app.include_router(campus_drop_routes.router)


# Root endpoint: returns a simple welcome message.
@app.get("/")
def root() -> dict[str, str]:
    return {"message": f"Welcome to {settings.APP_NAME}"}


# Health endpoint: runs SELECT 1 and returns 503 if PostgreSQL is unreachable.
@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "database": "connected"}

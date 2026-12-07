from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import close_pool, ensure_blob_table, get_pool
from app.routes import audit as audit_routes
from app.routes import auth as auth_routes
from app.routes import documents as doc_routes
from app.routes import shares as share_routes


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_blob_table()
    get_pool()
    yield
    close_pool()


app = FastAPI(title="TrustVault API", version="1.0.0", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_origin.rstrip("/")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(auth_routes.router)
app.include_router(doc_routes.router)
app.include_router(share_routes.router)
app.include_router(audit_routes.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

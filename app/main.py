from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth, chat, conversations, evaluate, graph, health, ingest, memories, upload
from app.config import settings
from app.database import init_db


app = FastAPI(
    title=settings.app_name,
    description="Enterprise-grade local RAG + Agent knowledge assistant demo.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(ingest.router)
app.include_router(upload.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(memories.router)
app.include_router(evaluate.router)
app.include_router(graph.router)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def root():
    index = static_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"ok": True, "app": settings.app_name}

"""Servidor FastAPI del bot financiero.

Fase 1: arranca la app y crea las tablas de la base de datos al iniciar.
Las fases siguientes agregan el router /webhook, el cliente Groq y Evolution API.
"""
from contextlib import asynccontextmanager

import asyncio
import logging

from fastapi import FastAPI

from app.core import scheduler
from app.database import init_db
from app.routers import webhook

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Al arrancar: crear las tablas si no existen y lanzar el scheduler.
    init_db()
    tarea = asyncio.create_task(scheduler.loop_recordatorios())
    yield
    # Al apagar: frenar el scheduler.
    tarea.cancel()


app = FastAPI(
    title="Etam Finance Bot",
    description="Bot financiero por WhatsApp para registrar ingresos y gastos.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(webhook.router)


@app.get("/")
def root():
    return {"status": "ok", "servicio": "etam-finance-bot", "fase": 1}


@app.get("/health")
def health():
    return {"status": "healthy"}

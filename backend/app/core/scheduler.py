"""Scheduler de recordatorios: revisa la base cada 30s y manda los avisos vencidos."""
import asyncio
import logging
from datetime import timezone, datetime

from app import crud
from app.core import whatsapp
from app.database import SessionLocal

logger = logging.getLogger("scheduler")

INTERVALO_SEGUNDOS = 30


async def _revisar_y_enviar() -> None:
    """Busca recordatorios cuya hora ya llegó y los manda por WhatsApp."""
    ahora = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        vencidos = crud.recordatorios_vencidos(db, ahora)
        for r in vencidos:
            mensaje = f"⏰ Recordatorio:\n{r.texto}"
            try:
                await whatsapp.enviar_texto(r.destinatario, mensaje)
                crud.marcar_recordatorio_enviado(db, r)
                logger.info("Recordatorio %s enviado a %s", r.id, r.destinatario)
            except Exception:
                logger.exception("No se pudo enviar el recordatorio %s", r.id)
    finally:
        db.close()


async def loop_recordatorios() -> None:
    """Tarea de fondo: corre para siempre revisando recordatorios."""
    logger.info("Scheduler de recordatorios iniciado (cada %ss)", INTERVALO_SEGUNDOS)
    while True:
        try:
            await _revisar_y_enviar()
        except Exception:
            logger.exception("Error en el loop de recordatorios")
        await asyncio.sleep(INTERVALO_SEGUNDOS)

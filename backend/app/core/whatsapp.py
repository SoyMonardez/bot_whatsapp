"""Cliente de Evolution API: descargar media entrante y enviar respuestas."""
import base64
import logging

import httpx

from app.config import settings

logger = logging.getLogger("whatsapp")


def _headers() -> dict:
    return {"apikey": settings.evolution_api_key, "Content-Type": "application/json"}


async def descargar_audio(mensaje: dict) -> bytes:
    """Pide a Evolution el contenido del audio (desencriptado) y lo devuelve en bytes.

    `mensaje` es el objeto completo del webhook (el `data`, que incluye `key` y `message`).
    Evolution usa la `key` para ubicar el mensaje guardado y desencriptar el media.
    """
    url = (
        f"{settings.evolution_api_url}"
        f"/chat/getBase64FromMediaMessage/{settings.evolution_instance}"
    )
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            url,
            json={"message": mensaje, "convertToMp4": False},
            headers=_headers(),
        )
        resp.raise_for_status()
        data = resp.json()

    b64 = data.get("base64")
    if not b64:
        raise ValueError("Evolution no devolvió el base64 del audio")
    return base64.b64decode(b64)


async def enviar_texto(numero: str, texto: str) -> None:
    """Envía un mensaje de texto de vuelta al usuario por WhatsApp."""
    url = f"{settings.evolution_api_url}/message/sendText/{settings.evolution_instance}"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            url,
            json={"number": numero, "text": texto},
            headers=_headers(),
        )
        if resp.status_code >= 400:
            logger.error("Error enviando mensaje (%s): %s", resp.status_code, resp.text)
        else:
            logger.info("Respuesta enviada a %s", numero)

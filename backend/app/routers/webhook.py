"""Webhook de Evolution API (WhatsApp).

Flujo:
  1. Filtra: solo procesa mensajes del número autorizado.
  2. Si es audio → lo descarga de Evolution y lo transcribe con Whisper.
  3. Con el texto → lo parsea con Llama 3 para extraer el movimiento.
  4. Guarda la Transaccion en Postgres y responde por WhatsApp.
"""
import logging
import re
import time
from datetime import date, datetime

from fastapi import APIRouter, Request

from app import crud, tiempo
from app.config import settings
from app.core import ai_client, whatsapp
from app.database import SessionLocal

logger = logging.getLogger("webhook")

router = APIRouter(prefix="/webhook", tags=["webhook"])

# Separador visual para los mensajes de WhatsApp.
SEP = "━━━━━━━━━━━━"


def _money(monto: float) -> str:
    """Formatea un monto al estilo argentino: $1.732.000"""
    return f"${monto:,.0f}".replace(",", ".")


def _solo_digitos(numero: str) -> str:
    """Deja solo los dígitos de un número (saca +, espacios, guiones)."""
    return re.sub(r"\D", "", numero or "")


def _extraer_numero(remote_jid: str) -> str:
    """De un JID de WhatsApp ('549...@s.whatsapp.net' o '...:12@...') saca el número."""
    if not remote_jid:
        return ""
    numero = remote_jid.split("@", 1)[0].split(":", 1)[0]
    return _solo_digitos(numero)


def _detectar_tipo(message: dict) -> str:
    """Devuelve 'texto', 'audio' u 'otro' según el contenido del mensaje."""
    if not isinstance(message, dict):
        return "otro"
    if "audioMessage" in message:
        return "audio"
    if "conversation" in message or "extendedTextMessage" in message:
        return "texto"
    return "otro"


def _extraer_texto(message: dict) -> str | None:
    """Saca el texto plano de un mensaje de tipo texto."""
    if "conversation" in message:
        return message.get("conversation")
    extended = message.get("extendedTextMessage") or {}
    return extended.get("text")


def _guardar_movimiento(
    datos: dict, cargado_por: str, cargado_por_nombre: str | None
) -> str:
    """Valida el dict de Llama, lo guarda y devuelve el mensaje de confirmación."""
    tipo = datos.get("tipo")
    monto = datos.get("monto")
    concepto = (datos.get("concepto") or "").strip()
    destino = datos.get("destino_origen")
    categoria = datos.get("categoria")
    if categoria not in ("empresa", "familia", "personal"):
        categoria = None

    # Validación mínima antes de tocar la base.
    if tipo not in ("ingreso", "gasto") or not isinstance(monto, (int, float)) or monto <= 0:
        return (
            "No pude entender el movimiento 🤔. "
            "Probá de nuevo, por ejemplo: \"Gasté 15000 en cemento para la obra del centro\"."
        )

    # Fecha retroactiva (opcional): si la IA detectó una fecha pasada, la usamos.
    fecha = None
    fecha_str = datos.get("fecha")
    if fecha_str:
        try:
            fecha = tiempo.fecha_a_utc(date.fromisoformat(fecha_str))
        except ValueError:
            fecha = None

    db = SessionLocal()
    try:
        t = crud.crear_transaccion(
            db,
            tipo=tipo,
            monto=float(monto),
            concepto=concepto or "sin concepto",
            destino_origen=destino or None,
            categoria=categoria,
            cargado_por=cargado_por,
            cargado_por_nombre=cargado_por_nombre,
            fecha=fecha,
        )
        cat = t.categoria.value if t.categoria else None
        fecha_local = t.fecha.astimezone(tiempo.AR)
    finally:
        db.close()

    emoji = "🟢" if tipo == "ingreso" else "🔴"
    lineas = [
        "✅ *Anotado*",
        "",
        f"{emoji} *{tipo.capitalize()}* · {_money(t.monto)}",
        f"📝 {t.concepto}",
    ]
    if cat:
        lineas.append(f"🏷️ {cat}")
    if t.destino_origen:
        lineas.append(f"📍 {t.destino_origen}")
    # Solo mostramos la fecha si es retroactiva (distinta a hoy).
    if fecha_local.date() != tiempo.ahora_ar().date():
        lineas.append(f"📅 {fecha_local.strftime('%d/%m/%Y')}")
    return "\n".join(lineas)


def _guardar_recordatorio(
    datos: dict, destinatario: str, nombre: str | None
) -> str:
    """Valida el recordatorio, lo guarda y devuelve el mensaje de confirmación."""
    texto = (datos.get("texto") or "").strip()
    fecha_iso = datos.get("fecha_hora")

    if not texto or not fecha_iso:
        return "No me quedó claro qué o cuándo recordarte 🤔. Probá: \"recordame mañana a las 9 pagar a los muchachos\"."

    try:
        # La IA devuelve hora local de Argentina (naive); la pasamos a UTC para guardar.
        local = datetime.fromisoformat(fecha_iso)
        cuando_utc = tiempo.local_a_utc(local)
    except ValueError:
        return "No entendí la fecha 🤔. Decime algo como \"mañana a las 9\" o \"el viernes a las 18\"."

    if cuando_utc <= tiempo.ahora_ar().astimezone(cuando_utc.tzinfo):
        return "Esa fecha ya pasó ⏳. Decime un momento futuro."

    db = SessionLocal()
    try:
        r = crud.crear_recordatorio(
            db,
            texto=texto,
            fecha_hora=cuando_utc,
            destinatario=destinatario,
            creado_por_nombre=nombre,
        )
        cuando_local = r.fecha_hora.astimezone(tiempo.AR)
    finally:
        db.close()

    return (
        "⏰ *Recordatorio agendado*\n"
        "\n"
        f"📌 {texto}\n"
        f"🗓️ {cuando_local.strftime('%d/%m')} · {cuando_local.strftime('%H:%M')} hs"
    )


def _hacer_resumen(consulta: dict) -> str:
    """Arma el texto del resumen de gastos para el período pedido."""
    periodo = consulta.get("periodo")
    if periodo not in ("dia", "semana", "mes", "anio"):
        periodo = "mes"
    persona = (consulta.get("persona") or "").strip() or None
    categoria = consulta.get("categoria")
    if categoria not in ("empresa", "familia", "personal"):
        categoria = None

    inicio, fin = tiempo.rango_periodo(periodo, tiempo.ahora_ar())
    db = SessionLocal()
    try:
        r = crud.resumen_gastos(
            db, inicio=inicio, fin=fin, persona=persona, categoria=categoria
        )
    finally:
        db.close()

    etiqueta = tiempo.ETIQUETA_PERIODO.get(periodo, periodo)
    titulo = f"📊 *RESUMEN · {etiqueta}*"
    if categoria:
        titulo += f"\n🏷️ {categoria}"
    if persona:
        titulo += f"\n👤 {persona}"

    if r["cantidad"] == 0 and r["cantidad_ingresos"] == 0:
        return f"{titulo}\n\nNo hay movimientos registrados 🤷"

    # Mobile-first: líneas cortas, sin sangrías, separación con renglones en blanco.
    lineas = [titulo, ""]

    # ── GASTOS ──
    lineas.append(f"💸 *Gastos:* {_money(r['total_gastos'])}")
    if r["cantidad"] and not categoria and len(r["por_categoria"]) > 1:
        for cat, monto in sorted(r["por_categoria"].items(), key=lambda x: -x[1]):
            lineas.append(f"• {cat}: {_money(monto)}")

    # ── INGRESOS ──
    if r["cantidad_ingresos"]:
        lineas += ["", f"🟢 *Ingresos:* {_money(r['total_ingresos'])}"]

    # ── POR PERSONA (vista general unificada) ──
    if not persona and len(r["por_persona"]) > 1:
        lineas += ["", "👤 *Por persona*"]
        for quien, monto in sorted(r["por_persona"].items(), key=lambda x: -x[1]):
            lineas.append(f"• {quien}: {_money(monto)}")

    # ── LO QUE QUEDA (ingresos − gastos) — solo en la vista general ──
    if not categoria and (r["total_ingresos"] > 0 or r["total_gastos"] > 0):
        queda = r["total_ingresos"] - r["total_gastos"]
        lineas += ["", f"💰 *Te queda: {_money(queda)}*"]

    return "\n".join(lineas)


# Reinicios pendientes de confirmación: {numero: timestamp de la solicitud}.
_reset_pendiente: dict[str, float] = {}
RESET_VENTANA_SEG = 120  # 2 minutos para confirmar


def _hacer_historial(consulta: dict) -> str:
    """Lista todos los movimientos en el orden en que se cargaron (extracto)."""
    periodo = consulta.get("periodo")
    if periodo not in ("dia", "semana", "mes", "anio"):
        periodo = "mes"
    persona = (consulta.get("persona") or "").strip() or None
    categoria = consulta.get("categoria")
    if categoria not in ("empresa", "familia", "personal"):
        categoria = None

    inicio, fin = tiempo.rango_periodo(periodo, tiempo.ahora_ar())
    db = SessionLocal()
    try:
        r = crud.historial_movimientos(
            db, inicio=inicio, fin=fin, persona=persona, categoria=categoria
        )
    finally:
        db.close()

    etiqueta = tiempo.ETIQUETA_PERIODO.get(periodo, periodo)
    titulo = f"📜 *HISTORIAL · {etiqueta}*"
    if categoria:
        titulo += f"\n🏷️ {categoria}"
    if persona:
        titulo += f"\n👤 {persona}"

    movimientos = r["movimientos"]
    if not movimientos:
        return f"{titulo}\n\nNo hay movimientos registrados 🤷"

    TOPE = 40
    mostrar_fecha = periodo in ("mes", "anio")
    lineas = [titulo, "_editá/borrá con el #número_", ""]
    for m in movimientos[:TOPE]:
        emoji = "🟢" if m["tipo"] == "ingreso" else "🔴"
        fecha_local = m["fecha"].astimezone(tiempo.AR)
        prefijo = f"{fecha_local.strftime('%d/%m')} " if mostrar_fecha else ""
        quien = f" · {m['nombre']}" if (not persona and m.get("nombre")) else ""
        lineas.append(f"{emoji} #{m['id']} {prefijo}{m['concepto']} {_money(m['monto'])}{quien}")
    if len(movimientos) > TOPE:
        lineas.append(f"_…y {len(movimientos) - TOPE} más_")

    queda = r["total_ingresos"] - r["total_gastos"]
    lineas += [
        "",
        f"💸 *Gastos:* {_money(r['total_gastos'])}",
        f"🟢 *Ingresos:* {_money(r['total_ingresos'])}",
        f"💰 *Te queda: {_money(queda)}*",
    ]
    return "\n".join(lineas)


def _fmt_mov(t) -> str:
    """Resumen corto de un movimiento para mostrar en confirmaciones."""
    emoji = "🟢" if t.tipo.value == "ingreso" else "🔴"
    return f"{emoji} #{t.id} {t.concepto} — {_money(t.monto)}"


def _hacer_edicion(datos: dict, numero: str) -> str:
    """Corrige o borra un movimiento ya cargado.

    Apunta por id (cualquiera, como se ve en el historial), o por concepto/último
    entre los movimientos de quien lo pide.
    """
    operacion = datos.get("operacion")
    objetivo_id = datos.get("objetivo_id")
    concepto = (datos.get("objetivo_concepto") or "").strip() or None
    objetivo_tipo = datos.get("objetivo_tipo")
    if objetivo_tipo not in ("ingreso", "gasto"):
        objetivo_tipo = None
    try:
        cantidad = max(1, int(datos.get("cantidad") or 1))
    except (TypeError, ValueError):
        cantidad = 1

    db = SessionLocal()
    try:
        # ── BORRAR (puede ser uno o varios) ──
        if operacion == "borrar":
            if objetivo_id:
                t = crud.obtener_movimiento(db, int(objetivo_id))
                objetivos = [t] if t else []
            else:
                objetivos = crud.ultimos_movimientos(
                    db, cargado_por=numero, tipo=objetivo_tipo,
                    concepto=concepto, limite=cantidad,
                )
            if not objetivos:
                filtro = f" de tipo {objetivo_tipo}" if objetivo_tipo else ""
                return (
                    f"No encontré movimientos{filtro} para borrar 🤔. "
                    "Pedime el historial para ver los #números."
                )
            descripciones = [_fmt_mov(t) for t in objetivos]
            for t in objetivos:
                crud.borrar_movimiento(db, t)
            if len(descripciones) == 1:
                return f"🗑️ Borrado: {descripciones[0]}"
            return "🗑️ Borrados:\n" + "\n".join(descripciones)

        # ── CORREGIR (siempre uno) ──
        if objetivo_id:
            t = crud.obtener_movimiento(db, int(objetivo_id))
        else:
            res = crud.ultimos_movimientos(
                db, cargado_por=numero, tipo=objetivo_tipo, concepto=concepto, limite=1
            )
            t = res[0] if res else None
        if t is None:
            cual = f'"{concepto}"' if concepto else "el último"
            return f"No encontré {cual} para corregir 🤔. Pedime el historial para ver los #números."

        cambios = datos.get("cambios") or {}
        if not any(cambios.get(k) is not None for k in ("monto", "concepto", "tipo", "categoria")):
            return "¿Qué querés corregir? Decime el dato nuevo, ej: \"el de áridos eran 24 mil\"."
        antes = _fmt_mov(t)
        t = crud.actualizar_movimiento(db, t, cambios)
        return f"✏️ Corregido:\nAntes: {antes}\nAhora: {_fmt_mov(t)}"
    finally:
        db.close()


def _hacer_reset(numero: str) -> str:
    """Reinicia el historial. SOLO el admin, y con confirmación en 2 pasos."""
    admin = _solo_digitos(settings.admin_phone)
    if not admin or numero != admin:
        logger.warning("Reset rechazado: %s no es admin", numero)
        return "🔒 Solo el administrador puede reiniciar el historial."

    ahora = time.time()
    pendiente = _reset_pendiente.get(numero, 0)

    # Primer pedido (o expiró la ventana): pedir confirmación, NO borrar.
    if ahora - pendiente > RESET_VENTANA_SEG:
        _reset_pendiente[numero] = ahora
        return (
            "⚠️ Esto borra *TODO* el historial de gastos e ingresos y no se puede deshacer.\n"
            "Si estás seguro, mandá de nuevo \"reiniciá el historial\" dentro de 2 minutos para confirmar."
        )

    # Segundo pedido dentro de la ventana: confirmar y borrar.
    _reset_pendiente.pop(numero, None)
    db = SessionLocal()
    try:
        borrados = crud.reset_historial(db)
    finally:
        db.close()
    return f"♻️ Historial reiniciado. Se borraron {borrados} movimiento(s). Arrancamos de cero."


async def _procesar_texto(
    texto: str, numero: str, nombre: str | None = None
) -> None:
    """Interpreta el texto (movimientos, recordatorios, consultas, reset) y responde."""
    try:
        # Nombre lindo configurado (Alejo/Papá/Mamá/Anahí); si no, el de WhatsApp.
        nombre = settings.nombre_de(numero) or nombre

        datos = ai_client.interpretar_mensaje(texto, tiempo.ahora_ar_iso())
        movimientos = datos.get("movimientos") or []
        recordatorios = datos.get("recordatorios") or []
        consulta = datos.get("consulta")
        edicion = datos.get("edicion")

        # Si es una edición/borrado, NO crear movimientos nuevos (evita duplicar al corregir).
        if edicion:
            movimientos = []

        partes: list[str] = []
        for mov in movimientos:
            partes.append(
                _guardar_movimiento(mov, cargado_por=numero, cargado_por_nombre=nombre)
            )
        for rec in recordatorios:
            partes.append(
                _guardar_recordatorio(rec, destinatario=numero, nombre=nombre)
            )
        if edicion:
            partes.append(_hacer_edicion(edicion, numero))
        if consulta:
            if consulta.get("vista") == "historial":
                partes.append(_hacer_historial(consulta))
            else:
                partes.append(_hacer_resumen(consulta))
        if datos.get("reset"):
            partes.append(_hacer_reset(numero))

        if partes:
            respuesta = "\n\n".join(partes)
        else:
            respuesta = (
                "No entendí 🤔. Podés cargar un gasto/ingreso (\"gasté 15k en cemento\"), "
                "pedir un recordatorio (\"recordame mañana pagar a los muchachos\"), "
                "o un resumen (\"cuánto gasté este mes\")."
            )
    except Exception:
        logger.exception("Error interpretando el mensaje")
        respuesta = "Uf, se me complicó procesar eso 😅. Probá de nuevo en un toque."

    try:
        await whatsapp.enviar_texto(numero, respuesta)
    except Exception:
        logger.exception("No se pudo enviar la respuesta por WhatsApp")


@router.post("/whatsapp")
async def whatsapp_webhook(request: Request):
    """Recibe los eventos de Evolution API."""
    payload = await request.json()

    event = payload.get("event")
    if event not in ("messages.upsert", "MESSAGES_UPSERT", "messages.update"):
        logger.debug("Evento ignorado: %s", event)
        return {"status": "ignored", "reason": "evento no relevante"}

    data = payload.get("data") or {}
    if isinstance(data, list):
        data = data[0] if data else {}

    key = data.get("key") or {}

    if key.get("fromMe"):
        return {"status": "ignored", "reason": "mensaje propio"}

    numero = _extraer_numero(key.get("remoteJid", ""))
    nombre = data.get("pushName")
    autorizados = settings.numeros_autorizados

    # ── Filtro de seguridad: solo los números autorizados (la familia) ──
    if not autorizados:
        logger.warning("ALLOWED_PHONES no está configurado: se rechaza todo.")
        return {"status": "ignored", "reason": "sin números autorizados configurados"}

    if numero not in autorizados:
        logger.warning("Mensaje rechazado de número no autorizado: %s", numero)
        return {"status": "ignored", "reason": "número no autorizado"}

    # ── Mensaje válido: resolver el texto a procesar ──
    message = data.get("message") or {}
    tipo = _detectar_tipo(message)
    texto: str | None = None

    if tipo == "texto":
        texto = _extraer_texto(message)
        logger.info("Mensaje de TEXTO de %s: %r", numero, texto)
    elif tipo == "audio":
        audio = message.get("audioMessage") or {}
        logger.info("Mensaje de AUDIO de %s (mimetype=%s)", numero, audio.get("mimetype"))
        try:
            # Evolution necesita el objeto completo (con la key) para ubicar el media.
            audio_bytes = await whatsapp.descargar_audio(data)
            texto = ai_client.transcribir_audio(audio_bytes)
        except Exception:
            logger.exception("Error descargando/transcribiendo el audio")
            try:
                await whatsapp.enviar_texto(
                    numero, "No pude escuchar bien el audio 🎙️. ¿Lo mandás de nuevo?"
                )
            except Exception:
                logger.exception("Tampoco se pudo avisar del error de audio")
            return {"status": "error", "tipo": "audio"}
    else:
        logger.info("Mensaje de tipo no soportado (%s) de %s", tipo, numero)
        return {"status": "ignored", "reason": "tipo no soportado"}

    if not texto:
        return {"status": "ignored", "reason": "mensaje vacío"}

    await _procesar_texto(texto, numero, nombre)
    return {"status": "ok", "tipo": tipo, "numero": numero}

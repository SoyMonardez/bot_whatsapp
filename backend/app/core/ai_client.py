"""Cliente de Groq: transcribe audios (Whisper) y extrae el movimiento (Llama 3)."""
import json
import logging

from groq import Groq

from app.config import settings

logger = logging.getLogger("ai")

# Modelos de Groq
MODELO_WHISPER = "whisper-large-v3"
# El modelo de lenguaje se configura en el .env (GROQ_MODEL).

_client: Groq | None = None


def _get_client() -> Groq:
    """Crea el cliente de Groq la primera vez (lazy)."""
    global _client
    if _client is None:
        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY no está configurada en el .env")
        _client = Groq(api_key=settings.groq_api_key)
    return _client


def transcribir_audio(audio_bytes: bytes, filename: str = "audio.ogg") -> str:
    """Convierte un audio en texto usando Whisper (en español)."""
    client = _get_client()
    resultado = client.audio.transcriptions.create(
        file=(filename, audio_bytes),
        model=MODELO_WHISPER,
        language="es",
    )
    texto = resultado.text.strip()
    logger.info("Audio transcripto: %r", texto)
    return texto


# Instrucciones para que Llama devuelva SIEMPRE un JSON con el movimiento.
SYSTEM_PROMPT = """\
Sos un asistente que registra movimientos de plata de una familia que también tiene una empresa constructora.
El usuario te dicta un ingreso o un gasto en lenguaje natural (español rioplatense).
Tu tarea es extraer los datos y devolver SOLO un JSON válido con esta forma exacta:

{
  "tipo": "ingreso" | "gasto",
  "monto": número (sin símbolos ni puntos de miles, ej: 15000),
  "concepto": "texto corto de qué se compró o cobró",
  "destino_origen": "obra/cliente/proveedor relacionado, o null si no se menciona",
  "categoria": "empresa" | "familia" | "personal" | null
}

Reglas:
- "tipo" es "gasto" si sale plata (compras, pagos, adelantos) e "ingreso" si entra (cobros, ventas).
- "monto" siempre positivo, solo el número.
- "categoria":
    - "empresa" si menciona obra, cliente, proveedor, materiales de construcción (cemento, arena, ladrillos, hierro), pago a empleados, o gastos para los trabajadores. OJO con la jerga: "los muchachos", "los chicos", "los pibes", "el personal", "los obreros", "la gente de la obra" se refieren a los EMPLEADOS → empresa. Ej: "semitas para el desayuno de los muchachos" = empresa.
    - "familia" si es del hogar y la vida diaria de la casa: súper, verduras, comida "para la semana", colegio, servicios (luz, gas, agua), farmacia, cosas de los hijos. Ej: "verduras para la semana" = familia.
    - "personal" si es un gasto/ingreso individual de quien lo dicta: salidas, ropa propia, su sueldo, hobbies. Ej: "una salida con las chicas" = personal.
    - null SOLO si de verdad no hay ninguna pista.
- Interpretá la jerga de montos argentina: "k" = mil (45k = 45000), "luca"/"lucas"/"luka" = mil (100 lucas = 100000), "palo" = millón (2 palos = 2000000), "gamba" = 100, "mango"/"mangos"/"pesos" = unidad.
- Si no podés determinar el tipo o el monto, devolvé ese campo en null.
- No agregues texto fuera del JSON.
"""


def parsear_movimiento(texto: str) -> dict:
    """Le pasa el texto a Llama 3 y devuelve el movimiento como dict."""
    client = _get_client()
    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": texto},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    contenido = completion.choices[0].message.content
    datos = json.loads(contenido)
    logger.info("Movimiento parseado: %s", datos)
    return datos


# Prompt que extrae TODOS los movimientos y recordatorios de un mismo mensaje.
ROUTER_PROMPT = """\
Sos el asistente de una familia que también tiene una empresa constructora.
Recibís un mensaje (texto o audio transcripto) que puede contener UNA O VARIAS cosas a la vez:
- MOVIMIENTOS de plata (gastos o ingresos),
- RECORDATORIOS que la persona quiere que le recuerden más tarde,
- una CONSULTA de resumen de gastos, y/o
- un pedido de RESET (reiniciar el historial).

La fecha y hora actual en Argentina es: {ahora}

Devolvé SOLO un JSON válido con esta forma exacta:
{{
  "movimientos": [
    {{
      "tipo": "ingreso" | "gasto",
      "monto": número,
      "concepto": "texto corto",
      "destino_origen": "obra/cliente/proveedor o null",
      "categoria": "empresa" | "familia" | "personal" | null,
      "fecha": "YYYY-MM-DD" | null
    }}
  ],
  "recordatorios": [
    {{
      "texto": "qué hay que recordar, redactado para mostrarle a la persona",
      "fecha_hora": "YYYY-MM-DDTHH:MM"
    }}
  ],
  "consulta": {{ "periodo": "dia" | "semana" | "mes" | "anio", "persona": "nombre o null", "categoria": "empresa" | "familia" | "personal" | null, "vista": "resumen" | "historial" }} | null,
  "edicion": {{
    "operacion": "borrar" | "corregir",
    "objetivo_id": número del movimiento (si menciona "#14", "el 14", "el número 18") o null,
    "objetivo_concepto": "texto del movimiento a buscar, o null",
    "objetivo_tipo": "ingreso" | "gasto" | null,
    "cantidad": número de movimientos a borrar (1 por defecto),
    "cambios": {{ "monto": número|null, "concepto": texto|null, "tipo": "gasto"|"ingreso"|null, "categoria": "empresa"|"familia"|"personal"|null }}
  }} | null,
  "reset": true | false
}}

Reglas generales:
- Un mismo mensaje puede tener varios movimientos Y varios recordatorios. Metelos TODOS en las listas.
- Si no hay movimientos, "movimientos": []. Si no hay recordatorios, "recordatorios": []. Nunca null en las listas.
- Si no piden resumen, "consulta": null. Si no piden reiniciar, "reset": false.
- Separá las acciones aunque vengan unidas por "y".

Cómo reconocerlos:
- RECORDATORIO: pide que le recuerden/avisen algo ("recordame", "acordate", "avisame", "haceme acordar").
- MOVIMIENTO: describe plata que entró o salió (gastos, compras, pagos, cobros).
- CONSULTA: pide ver gastos/ingresos. Mapeá el período: hoy/día→"dia", semana→"semana", mes→"mes", año/anual→"anio" (si no aclara, usá "mes"). Si pregunta por una persona ("cuánto gastó mamá"), poné su nombre en "persona".
    - "categoria": si pide SOLO una categoría, poné "empresa", "familia" o "personal". Ej: "resumen de familia", "gastos de la empresa", "lo personal del mes". Si pide todo, null. OJO: "familia/empresa/personal" son CATEGORÍAS (van acá), mientras que nombres de personas (Alejo, mamá, papá, Anahí) van en "persona".
    - "vista": "historial" si pide la LISTA de movimientos EN ORDEN, uno por uno como se cargaron ("historial", "lista de movimientos", "mostrame todo en orden", "el extracto", "qué se anotó"). "resumen" si pide totales/cuánto/balance ("cuánto gasté", "resumen", "total"). Si no está claro, usá "resumen".
- EDICIÓN: pide corregir o borrar UN movimiento YA cargado (no es uno nuevo). ¡IMPORTANTE! Si es una edición, "movimientos" DEBE ir vacío [] — no dupliques el movimiento.
    - "operacion": "borrar" si lo elimina ("borrá el último", "eliminá el de áridos", "borrá el 18"); "corregir" si cambia algún dato ("el de áridos eran 24 mil no 240 mil", "cambiá el monto del último a 50 mil", "el último era ingreso no gasto", "el 18 era gasto").
    - "objetivo_id": si menciona un número de movimiento ("el 18", "#14", "el número 25"), poné ese número. Si no, null.
    - "objetivo_concepto": si menciona cuál por su nombre ("el de áridos", "la transferencia"), poné el texto a buscar; si dice "el último"/"lo último", dejá null.
    - "objetivo_tipo": ¡IMPORTANTE! Si dice "ingreso(s)" → "ingreso"; si dice "gasto(s)" → "gasto". Ej: "borrá los 2 últimos INGRESOS" → objetivo_tipo "ingreso". Si no especifica el tipo, null.
    - "cantidad": cuántos borrar. "los 2 últimos" → 2, "los últimos 3" → 3, "el último" → 1 (default 1). Solo aplica a borrar.
    - "cambios" (solo para corregir): SOLO los valores NUEVOS que menciona, el resto en null. "eran 24 mil no 240 mil" → {{"monto": 24000, ...}}. Aplicá la misma jerga de montos.
- RESET: pide reiniciar/borrar/empezar de cero TODO el historial ("reiniciá el historial", "borrá todo", "empezamos de cero"). En ese caso "reset": true. (Ojo: "borrá el último" NO es reset, es una edición de borrado.)

Reglas del MOVIMIENTO:
- "tipo": "gasto" si sale plata, "ingreso" si entra.
    - OJO con transferencias/pagos a otra persona: "le transferí/le pasé/le mandé/le di/le pagué plata A alguien" = sale plata = GASTO. Ej: "transferencia para papá", "le pasé 150 mil a mi hermano" = gasto.
    - Solo es INGRESO si la plata ENTRA hacia vos: "me transfirieron", "me pasaron", "cobré", "me depositaron", "me pagaron".
- "fecha": la fecha en que ocurrió el gasto/ingreso, en formato "YYYY-MM-DD". Si la persona la menciona ("ayer", "hace 2 días", "el lunes pasado", "la semana pasada", "el 15"), calculala respecto a la fecha actual de arriba. Si NO menciona ninguna fecha, dejá "fecha": null (significa hoy).
- "monto": ¡IMPORTANTE! SIEMPRE convertí al número completo en pesos, multiplicando la jerga:
    - "X mil" / "X lucas" / "X luca" / "Xk" = X × 1000  →  "25 mil" = 25000, "12k" = 12000, "8 lucas" = 8000, "40 lucas" = 40000.
    - "X palo" / "X palos" = X × 1000000  →  "2 palos" = 2000000.
    - "X gamba" / "X gambas" = X × 100.
    - "X mangos" / "X pesos" / solo el número = X tal cual.
  NUNCA dejes el monto sin multiplicar: para "25 mil" devolvé 25000, JAMÁS 25. Para "12k" devolvé 12000, JAMÁS 12.
- "categoria": "empresa" si menciona obra, cliente, proveedor, materiales (cemento, arena, hierro), o los empleados (OJO jerga: "los muchachos", "los chicos", "los pibes", "el personal", "los obreros" = EMPLEADOS → empresa). "familia" si es del hogar (súper, verduras, comida para la semana, colegio, servicios, farmacia). "personal" si es individual (salidas, ropa propia, sueldo). null si no hay pista.

Reglas del RECORDATORIO:
- "fecha_hora" en formato YYYY-MM-DDTHH:MM, hora de Argentina, resolviendo expresiones relativas respecto a la fecha actual de arriba. "mañana" = día siguiente; "en 2 horas" = ahora + 2h; "en 30 segundos"/"en 5 minutos" = ahora + ese rato; "el viernes" = el próximo viernes; "el lunes a la mañana" = lunes 09:00. Si no se menciona hora, asumí las 09:00. Si no se menciona día pero sí hora y ya pasó hoy, usá mañana.
- "texto": redactado claro y corto (ej: "Pagarle a los muchachos").
- Si no podés sacar una fecha/hora futura concreta para un recordatorio, no lo incluyas.

Jerga de montos argentina: "k"/"luca"/"lucas" = mil; "palo" = millón; "gamba" = 100; "mango"/"pesos" = unidad.
No agregues texto fuera del JSON.
"""


def interpretar_mensaje(texto: str, ahora: str) -> dict:
    """Extrae todos los movimientos y recordatorios de un mensaje.

    Devuelve {"movimientos": [...], "recordatorios": [...]}.
    `ahora` es la fecha/hora actual de Argentina en texto (para resolver "mañana", etc.).
    """
    client = _get_client()
    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": ROUTER_PROMPT.format(ahora=ahora)},
            {"role": "user", "content": texto},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    datos = json.loads(completion.choices[0].message.content)
    # Normalizar: garantizar que siempre haya listas y los campos nuevos.
    if not isinstance(datos.get("movimientos"), list):
        datos["movimientos"] = []
    if not isinstance(datos.get("recordatorios"), list):
        datos["recordatorios"] = []
    if not isinstance(datos.get("consulta"), dict):
        datos["consulta"] = None
    if not isinstance(datos.get("edicion"), dict):
        datos["edicion"] = None
    datos["reset"] = bool(datos.get("reset"))
    logger.info("Mensaje interpretado: %s", datos)
    return datos

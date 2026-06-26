"""Helpers de fecha/hora en zona horaria de Argentina."""
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo

AR = ZoneInfo("America/Argentina/Buenos_Aires")


def ahora_ar() -> datetime:
    """Fecha y hora actual en Argentina (con tz)."""
    return datetime.now(AR)


def ahora_ar_iso() -> str:
    """Fecha/hora actual de Argentina como texto legible para el prompt."""
    return ahora_ar().strftime("%Y-%m-%d %H:%M (%A)")


def local_a_utc(dt_naive_local: datetime) -> datetime:
    """Toma un datetime naive en hora de Argentina y lo devuelve aware en UTC."""
    return dt_naive_local.replace(tzinfo=AR).astimezone(timezone.utc)


def fecha_a_utc(d: date) -> datetime:
    """Una fecha (sin hora) → datetime al mediodía de Argentina, en UTC.

    Mediodía para que no se 'corra' de día al pasar a UTC.
    """
    local = datetime(d.year, d.month, d.day, 12, 0, tzinfo=AR)
    return local.astimezone(timezone.utc)


# Etiquetas legibles para cada período.
ETIQUETA_PERIODO = {
    "dia": "hoy",
    "semana": "esta semana",
    "mes": "este mes",
    "anio": "este año",
}


def rango_periodo(periodo: str, ahora: datetime) -> tuple[datetime, datetime]:
    """Devuelve (inicio, fin) en UTC para 'dia', 'semana', 'mes' o 'anio'.

    Los períodos son de calendario (semana = lunes a domingo; mes y año naturales),
    calculados en hora de Argentina.
    """
    hoy = ahora.astimezone(AR).replace(hour=0, minute=0, second=0, microsecond=0)

    if periodo == "dia":
        inicio, fin = hoy, hoy + timedelta(days=1)
    elif periodo == "semana":
        inicio = hoy - timedelta(days=hoy.weekday())  # lunes
        fin = inicio + timedelta(days=7)
    elif periodo == "mes":
        inicio = hoy.replace(day=1)
        fin = (
            inicio.replace(year=inicio.year + 1, month=1)
            if inicio.month == 12
            else inicio.replace(month=inicio.month + 1)
        )
    elif periodo == "anio":
        inicio = hoy.replace(month=1, day=1)
        fin = inicio.replace(year=inicio.year + 1)
    else:  # fallback: el mes
        inicio = hoy.replace(day=1)
        fin = (
            inicio.replace(year=inicio.year + 1, month=1)
            if inicio.month == 12
            else inicio.replace(month=inicio.month + 1)
        )

    return inicio.astimezone(timezone.utc), fin.astimezone(timezone.utc)

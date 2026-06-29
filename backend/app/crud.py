"""Operaciones de base de datos para transacciones y recordatorios."""
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    CategoriaMovimiento,
    Recordatorio,
    TipoMovimiento,
    Transaccion,
)


def crear_transaccion(
    db: Session,
    *,
    tipo: str,
    monto: float,
    concepto: str,
    destino_origen: str | None = None,
    categoria: str | None = None,
    cargado_por: str | None = None,
    cargado_por_nombre: str | None = None,
    fecha: datetime | None = None,
) -> Transaccion:
    """Inserta un movimiento en la base y lo devuelve.

    Si `fecha` es None, la base pone la hora actual (gasto de hoy).
    Si se pasa, se usa esa fecha (para anotar gastos retroactivos).
    """
    transaccion = Transaccion(
        tipo=TipoMovimiento(tipo),
        monto=monto,
        concepto=concepto,
        destino_origen=destino_origen,
        categoria=CategoriaMovimiento(categoria) if categoria else None,
        cargado_por=cargado_por,
        cargado_por_nombre=cargado_por_nombre,
    )
    if fecha is not None:
        transaccion.fecha = fecha
    db.add(transaccion)
    db.commit()
    db.refresh(transaccion)
    return transaccion


def resumen_gastos(
    db: Session,
    *,
    inicio: datetime,
    fin: datetime,
    persona: str | None = None,
    categoria: str | None = None,
) -> dict:
    """Totales de gastos e ingresos en un rango [inicio, fin).

    Devuelve total de gastos, desglose por categoría y por persona, e ingresos.
    Filtra por `persona` (nombre, case-insensitive) y/o `categoria` si se indican.
    """
    filtros = [Transaccion.fecha >= inicio, Transaccion.fecha < fin]
    if persona:
        filtros.append(func.lower(Transaccion.cargado_por_nombre) == persona.lower())
    if categoria in ("empresa", "familia", "personal"):
        filtros.append(Transaccion.categoria == CategoriaMovimiento(categoria))

    gastos = [Transaccion.tipo == TipoMovimiento.gasto, *filtros]
    ingresos = [Transaccion.tipo == TipoMovimiento.ingreso, *filtros]

    total_gastos = db.scalar(select(func.coalesce(func.sum(Transaccion.monto), 0)).where(*gastos))
    total_ingresos = db.scalar(select(func.coalesce(func.sum(Transaccion.monto), 0)).where(*ingresos))
    cantidad = db.scalar(select(func.count()).where(*gastos))

    por_categoria = dict(
        db.execute(
            select(Transaccion.categoria, func.sum(Transaccion.monto))
            .where(*gastos)
            .group_by(Transaccion.categoria)
        ).all()
    )
    por_persona = dict(
        db.execute(
            select(
                func.coalesce(Transaccion.cargado_por_nombre, "?"),
                func.sum(Transaccion.monto),
            )
            .where(*gastos)
            .group_by(Transaccion.cargado_por_nombre)
        ).all()
    )

    cantidad_ingresos = db.scalar(select(func.count()).where(*ingresos))

    def _items(condiciones: list) -> list[dict]:
        """Detalle ítem por ítem (más recientes primero)."""
        return [
            {
                "fecha": fecha,
                "concepto": concepto,
                "monto": float(monto),
                "categoria": cat.value if cat else None,
                "nombre": nombre,
            }
            for fecha, concepto, monto, cat, nombre in db.execute(
                select(
                    Transaccion.fecha,
                    Transaccion.concepto,
                    Transaccion.monto,
                    Transaccion.categoria,
                    Transaccion.cargado_por_nombre,
                )
                .where(*condiciones)
                .order_by(Transaccion.fecha.desc())
            ).all()
        ]

    return {
        "total_gastos": float(total_gastos or 0),
        "total_ingresos": float(total_ingresos or 0),
        "cantidad": int(cantidad or 0),
        "cantidad_ingresos": int(cantidad_ingresos or 0),
        "por_categoria": {
            (c.value if c else "sin categoría"): float(v) for c, v in por_categoria.items()
        },
        "por_persona": {str(k): float(v) for k, v in por_persona.items()},
        "items": _items(gastos),
        "items_ingresos": _items(ingresos),
    }


def historial_movimientos(
    db: Session,
    *,
    inicio: datetime,
    fin: datetime,
    persona: str | None = None,
    categoria: str | None = None,
) -> dict:
    """Todos los movimientos (gastos e ingresos) en el ORDEN en que se cargaron (por id).

    Devuelve la lista cronológica + los totales de gastos e ingresos.
    """
    filtros = [Transaccion.fecha >= inicio, Transaccion.fecha < fin]
    if persona:
        filtros.append(func.lower(Transaccion.cargado_por_nombre) == persona.lower())
    if categoria in ("empresa", "familia", "personal"):
        filtros.append(Transaccion.categoria == CategoriaMovimiento(categoria))

    filas = db.execute(
        select(
            Transaccion.id,
            Transaccion.tipo,
            Transaccion.concepto,
            Transaccion.monto,
            Transaccion.categoria,
            Transaccion.cargado_por_nombre,
            Transaccion.fecha,
        )
        .where(*filtros)
        .order_by(Transaccion.id.asc())  # orden de carga
    ).all()

    movimientos = [
        {
            "id": id_mov,
            "tipo": tipo.value,
            "concepto": concepto,
            "monto": float(monto),
            "categoria": cat.value if cat else None,
            "nombre": nombre,
            "fecha": fecha,
        }
        for id_mov, tipo, concepto, monto, cat, nombre, fecha in filas
    ]
    total_gastos = sum(m["monto"] for m in movimientos if m["tipo"] == "gasto")
    total_ingresos = sum(m["monto"] for m in movimientos if m["tipo"] == "ingreso")

    return {
        "movimientos": movimientos,
        "total_gastos": total_gastos,
        "total_ingresos": total_ingresos,
    }


def obtener_movimiento(db: Session, id_mov: int) -> Transaccion | None:
    """Devuelve un movimiento por su id (de cualquiera; se ve en el historial)."""
    return db.get(Transaccion, id_mov)


def ultimos_movimientos(
    db: Session,
    *,
    cargado_por: str,
    tipo: str | None = None,
    concepto: str | None = None,
    limite: int = 1,
) -> list[Transaccion]:
    """Los últimos N movimientos de esa persona (más reciente primero).

    Filtra por tipo (ingreso/gasto) y/o concepto si se indican.
    """
    stmt = select(Transaccion).where(Transaccion.cargado_por == cargado_por)
    if tipo in ("ingreso", "gasto"):
        stmt = stmt.where(Transaccion.tipo == TipoMovimiento(tipo))
    if concepto:
        stmt = stmt.where(Transaccion.concepto.ilike(f"%{concepto}%"))
    stmt = stmt.order_by(Transaccion.id.desc()).limit(max(1, limite))
    return list(db.scalars(stmt).all())


def buscar_movimiento(
    db: Session, *, cargado_por: str, concepto: str | None = None
) -> Transaccion | None:
    """Busca el movimiento más reciente de esa persona (uno solo)."""
    res = ultimos_movimientos(db, cargado_por=cargado_por, concepto=concepto, limite=1)
    return res[0] if res else None


def borrar_movimiento(db: Session, transaccion: Transaccion) -> None:
    db.delete(transaccion)
    db.commit()


def actualizar_movimiento(db: Session, transaccion: Transaccion, cambios: dict) -> Transaccion:
    """Aplica los cambios no-nulos a un movimiento."""
    if cambios.get("monto") is not None:
        transaccion.monto = float(cambios["monto"])
    if cambios.get("concepto"):
        transaccion.concepto = cambios["concepto"]
    if cambios.get("tipo") in ("gasto", "ingreso"):
        transaccion.tipo = TipoMovimiento(cambios["tipo"])
    if cambios.get("categoria") in ("empresa", "familia", "personal"):
        transaccion.categoria = CategoriaMovimiento(cambios["categoria"])
    db.commit()
    db.refresh(transaccion)
    return transaccion


def reset_historial(db: Session) -> int:
    """Borra TODOS los movimientos. Devuelve cuántos borró. (No toca recordatorios.)"""
    cantidad = db.scalar(select(func.count()).select_from(Transaccion)) or 0
    db.execute(delete(Transaccion))
    db.commit()
    return int(cantidad)


def crear_recordatorio(
    db: Session,
    *,
    texto: str,
    fecha_hora: datetime,
    destinatario: str,
    creado_por_nombre: str | None = None,
) -> Recordatorio:
    """Guarda un recordatorio programado."""
    recordatorio = Recordatorio(
        texto=texto,
        fecha_hora=fecha_hora,
        destinatario=destinatario,
        creado_por_nombre=creado_por_nombre,
    )
    db.add(recordatorio)
    db.commit()
    db.refresh(recordatorio)
    return recordatorio


def recordatorios_vencidos(db: Session, ahora: datetime) -> list[Recordatorio]:
    """Recordatorios pendientes cuya hora ya llegó."""
    stmt = select(Recordatorio).where(
        Recordatorio.enviado.is_(False),
        Recordatorio.fecha_hora <= ahora,
    )
    return list(db.scalars(stmt).all())


def marcar_recordatorio_enviado(db: Session, recordatorio: Recordatorio) -> None:
    recordatorio.enviado = True
    db.commit()

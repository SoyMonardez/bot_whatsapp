"""Modelos de la base de datos."""
import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TipoMovimiento(str, enum.Enum):
    """Una transacción es un ingreso (entra plata) o un gasto (sale plata)."""
    ingreso = "ingreso"
    gasto = "gasto"


class CategoriaMovimiento(str, enum.Enum):
    """A qué bolsillo pertenece el movimiento."""
    empresa = "empresa"
    familia = "familia"
    personal = "personal"


class Transaccion(Base):
    """Un movimiento económico dictado por el usuario."""
    __tablename__ = "transacciones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    tipo: Mapped[TipoMovimiento] = mapped_column(
        Enum(TipoMovimiento), nullable=False
    )

    monto: Mapped[float] = mapped_column(Float, nullable=False)

    # Qué se compró/cobró: "cemento", "pago adelanto", etc.
    concepto: Mapped[str] = mapped_column(String(255), nullable=False)

    # De dónde viene o a dónde va: "obra del centro", "cliente x".
    destino_origen: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # A qué bolsillo pertenece: empresa / familia / personal (null si no se pudo determinar).
    categoria: Mapped[CategoriaMovimiento | None] = mapped_column(
        Enum(CategoriaMovimiento), nullable=True
    )

    # Quién lo cargó (para saber quién gastó qué en la familia).
    cargado_por: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cargado_por_nombre: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Se completa solo con la hora del servidor al insertar la fila.
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<Transaccion id={self.id} tipo={self.tipo.value} "
            f"monto={self.monto} concepto={self.concepto!r}>"
        )


class Recordatorio(Base):
    """Un aviso que el bot manda por WhatsApp en una fecha/hora futura."""
    __tablename__ = "recordatorios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # Qué hay que recordar (ya redactado para mostrarle a la persona).
    texto: Mapped[str] = mapped_column(String(500), nullable=False)

    # Cuándo mandarlo (guardado en UTC).
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    # A qué número se le manda el aviso (normalmente quien lo pidió).
    destinatario: Mapped[str] = mapped_column(String(20), nullable=False)
    creado_por_nombre: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Se marca True cuando el scheduler ya lo envió.
    enviado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<Recordatorio id={self.id} {self.fecha_hora} "
            f"enviado={self.enviado} texto={self.texto!r}>"
        )

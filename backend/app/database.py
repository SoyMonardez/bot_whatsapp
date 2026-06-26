"""Conexión a la base de datos SQL con SQLAlchemy 2.0."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# SQLite necesita check_same_thread=False para usarse desde FastAPI (varios threads).
connect_args = (
    {"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {}
)

engine = create_engine(settings.database_url, connect_args=connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Clase base de la que heredan todos los modelos."""
    pass


def get_db():
    """Dependencia de FastAPI: entrega una sesión y la cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Crea todas las tablas declaradas en los modelos si no existen."""
    # Importar los modelos para que queden registrados en Base.metadata.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

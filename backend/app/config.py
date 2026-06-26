"""Configuración central: lee las variables de entorno desde .env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Base de datos
    database_url: str = "sqlite:///./finanzas.db"

    # Groq (Whisper + Llama 3) — se usan a partir de la Fase 3
    groq_api_key: str = ""
    # Modelo de lenguaje para estructurar el texto en JSON.
    # Opciones gratis: "llama-3.1-8b-instant" (rápido) o "llama-3.3-70b-versatile" (más preciso).
    groq_model: str = "llama-3.3-70b-versatile"

    # Evolution API (WhatsApp) — Fase 3
    evolution_api_url: str = ""
    evolution_api_key: str = ""
    evolution_instance: str = ""

    # Números autorizados a cargar movimientos (la familia).
    # Lista separada por comas, formato internacional sin "+", ej: 549264...,549261...
    allowed_phones: str = ""

    # Único número que puede reiniciar el historial (vos, Alejo).
    admin_phone: str = ""

    @property
    def numeros_autorizados(self) -> set[str]:
        """Devuelve el set de números autorizados (solo dígitos)."""
        import re
        return {
            re.sub(r"\D", "", n)
            for n in self.allowed_phones.split(",")
            if re.sub(r"\D", "", n)
        }

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

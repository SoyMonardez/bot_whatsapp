"""Configuración central: lee las variables de entorno desde .env."""
import re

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

    # Nombre lindo por número, ej: "549264...:Alejo,549264...:Papá"
    phone_names: str = ""

    @property
    def numeros_autorizados(self) -> set[str]:
        """Devuelve el set de números autorizados (solo dígitos)."""
        return {
            re.sub(r"\D", "", n)
            for n in self.allowed_phones.split(",")
            if re.sub(r"\D", "", n)
        }

    @property
    def mapa_nombres(self) -> dict[str, str]:
        """Mapa número→nombre legible (ej: {'549...': 'Alejo'})."""
        out: dict[str, str] = {}
        for par in self.phone_names.split(","):
            if ":" in par:
                num, nom = par.split(":", 1)
                num = re.sub(r"\D", "", num)
                if num and nom.strip():
                    out[num] = nom.strip()
        return out

    def nombre_de(self, numero: str) -> str | None:
        """Nombre lindo de un número, o None si no está mapeado."""
        return self.mapa_nombres.get(re.sub(r"\D", "", numero or ""))

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

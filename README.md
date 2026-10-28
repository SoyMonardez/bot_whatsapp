# 🎙️ FinBot WhatsApp

### Bot de finanzas familiares por WhatsApp, con IA (Whisper + Llama 3)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-Whisper%20%2B%20Llama%203.3-F55036)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

*English summary: a WhatsApp bot that records and queries family expenses from text or voice notes. Audio is transcribed with Whisper, an LLM (Llama 3.3 via Groq) turns free-form Argentine Spanish into structured JSON (amount, category, concept, intent), and FastAPI + PostgreSQL store it. Supports reports by period, natural-language corrections, scheduled reminders and phone-number allowlisting. Self-hosted WhatsApp gateway (Evolution API), fully dockerized.*

Proyecto **propio**, para uso personal/familiar. Mi familia maneja gastos de la casa, gastos de la empresa de mi papá y gastos personales, y todo se anotaba a mano o se perdía. Lo hice para que cualquiera de nosotros pueda registrar un movimiento simplemente hablándole al WhatsApp, como le hablaría a una persona.

## Por qué lo hice

Anotar gastos a mano (planilla, papel, memoria) tiene fricción: nadie lo hace de forma consistente, y cuando hay que mirar "¿en qué se fue la plata este mes?" no hay datos confiables. Probé otras apps de gastos y siempre fallan en lo mismo: hay que abrir la app, elegir categoría, tipear el monto. Eso no lo usa nadie más de tres días.

## Qué gano usándolo

- **Cero fricción real:** le mando un audio o un texto al bot como si le hablara a alguien ("pagué 45k de cemento", "12 lucas de súper") y queda registrado, categorizado y atribuido a quién lo cargó.
- **Visibilidad real de los gastos** de la familia, de la empresa de mi papá y personales, separados pero consultables juntos ("cuánto gastamos este mes", desglosado por categoría o por persona).
- **Recordatorios de pagos** sin depender de acordarme ("recordame mañana pagar a los muchachos").
- **Corrección sin perder tiempo:** si me equivoqué de monto o quiero borrar algo, se lo digo al bot y lo corrige, sin entrar a ninguna app.

---

## 🛠️ Stack Tecnológico

*   **Backend**: [FastAPI](https://fastapi.tiangolo.com/) (Python 3.12) - Framework de alto rendimiento y asíncrono.
*   **Procesamiento de Lenguaje Natural (IA)**: [Groq Cloud API](https://groq.com/)
    *   **Whisper (`whisper-large-v3`)**: Transcripción precisa de notas de voz en español.
    *   **Llama 3 (`llama-3.3-70b-versatile`)**: Extracción estructurada de entidades y datos a formato JSON.
*   **WhatsApp Gateway**: [Evolution API v2](https://evolution-api.com/) - Servidor autohospedado para interactuar con WhatsApp de forma robusta.
*   **Base de Datos**: [PostgreSQL 16](https://www.postgresql.org/) - Almacenamiento relacional de transacciones y recordatorios.
*   **Caché**: [Redis 7](https://redis.io/) - Gestión de sesiones y velocidad para Evolution API.
*   **ORM**: [SQLAlchemy 2.0](https://www.sqlalchemy.org/) con [Pydantic v2](https://docs.pydantic.dev/) para validación y configuración.
*   **Infraestructura**: [Docker](https://www.docker.com/) & [Docker Compose](https://docs.docker.com/compose/) - Orquestación completa de servicios.

---

## ✨ Características Clave

1.  **Registro Multimodal**: Acepta tanto mensajes de texto tradicionales como notas de voz enviadas a través de WhatsApp.
2.  **Comprensión de Jerga Financiera Argentina**: La IA interpreta expresiones cotidianas para montos en pesos argentinos:
    *   `K` / `luca` / `lucas` = Mil (ej: "45k" o "12 lucas" ➡️ $45,000 / $12,000)
    *   `palo` / `palos` = Millón (ej: "2 palos" ➡️ $2,000,000)
    *   `gamba` / `gambas` = Cien (ej: "5 gambas" ➡️ $500)
    *   `mangos` / `pesos` = Unidad (ej: "300 mangos" ➡️ $300)
3.  **Categorización Automática Inteligente**:
    *   `empresa`: Gastos relativos a la constructora (compras de cemento, arena, hierro, pago a "los muchachos", "obreros", "personal").
    *   `familia`: Gastos domésticos del hogar (súper, verduras, colegios, servicios de luz/gas).
    *   `personal`: Gastos propios del emisor (salidas, ropa, etc.).
4.  **Sistema de Recordatorios Integrado**: Mediante un scheduler asíncrono interno, el bot procesa peticiones como *"recordame mañana a las 9 pagar a los proveedores"*, guardando la tarea y enviando un mensaje de WhatsApp cuando llega la fecha/hora indicada.
5.  **Resúmenes y Reportes**:
    *   Reportes por períodos: diario, semanal, mensual o anual (ej: *"cuánto gastamos este mes"*).
    *   Visualización tipo **resumen** (totales agrupados por categoría/persona) o **historial** (lista cronológica del extracto).
6.  **Edición y Corrección al Instante**: Soporta comandos de voz o texto para corregir o borrar transacciones erróneas (ej: *"borrá el último"* o *"el de áridos eran 25 mil no 15 mil"*).
7.  **Seguridad y Filtros**: Solo responde a números de teléfono explícitamente autorizados y reserva comandos críticos (como reiniciar el historial) exclusivamente para el administrador.

---

## 📐 Arquitectura del Sistema

```mermaid
graph TD
    User([Usuario en WhatsApp]) -->|Envía texto / audio| WhatsApp[Servidores de WhatsApp]
    WhatsApp -->|Webhook| EvolutionAPI[Evolution API Container]
    EvolutionAPI -->|HTTP Post Webhook| FastAPI[FastAPI Backend Container]
    FastAPI -->|1. Descargar audio| EvolutionAPI
    FastAPI -->|2. Transcribir audio| GroqWhisper[Groq Whisper-large-v3 API]
    FastAPI -->|3. Extraer intención y JSON| GroqLlama[Groq Llama 3 API]
    FastAPI -->|4. Guardar datos| Postgres[(PostgreSQL DB)]
    FastAPI -->|5. Enviar confirmación| EvolutionAPI
    EvolutionAPI -->|Mensaje saliente| User
    
    Scheduler[FastAPI Background Scheduler] -->|Revisa recordatorios cada 30s| Postgres
    Scheduler -->|Envía recordatorios vencidos| EvolutionAPI
```

---

## 📂 Estructura del Proyecto

```text
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   ├── ai_client.py    # Cliente de Groq (Whisper + Llama 3)
│   │   │   ├── scheduler.py    # Tarea asíncrona que envía los recordatorios vencidos
│   │   │   └── whatsapp.py     # Cliente de comunicación con Evolution API
│   │   ├── routers/
│   │   │   └── webhook.py      # Endpoint receptor de eventos de Evolution API
│   │   ├── config.py           # Variables de entorno y configuraciones de Pydantic
│   │   ├── crud.py             # Consultas y escrituras en base de datos (SQLAlchemy)
│   │   ├── database.py         # Configuración del motor de DB e inicialización
│   │   ├── main.py             # Punto de entrada de la aplicación FastAPI
│   │   ├── models.py           # Modelos de SQLAlchemy (Transacciones y Recordatorios)
│   │   └── tiempo.py           # Utilidades de fecha y hora localizadas en Argentina
│   └── Dockerfile              # Dockerfile de producción para el backend
├── docker/
│   └── postgres/
│       └── init.sql            # Script para crear la base de datos adicional de Evolution
├── docker-compose.yml          # Configuración de Docker Compose para desarrollo local
├── docker-compose.prod.yml     # Configuración de Docker Compose blindada para producción
├── requirements.txt            # Dependencias del backend Python
├── .env.example                # Plantilla de variables de entorno requeridas
└── .gitignore                  # Exclusiones de Git
```

---

## 🚀 Instalación y Despliegue Local

### Requisitos Previos

*   [Docker](https://www.docker.com/) y [Docker Compose](https://docs.docker.com/compose/) instalados en el sistema.
*   Una API Key de [Groq Cloud](https://console.groq.com/).

### Paso 1: Configurar Variables de Entorno

Copia el archivo de ejemplo y completa los valores correspondientes:

```bash
cp .env.example .env
```

Abre el archivo `.env` recién creado y define:
*   `POSTGRES_USER` y `POSTGRES_PASSWORD`: Credenciales para la base de datos PostgreSQL.
*   `GROQ_API_KEY`: Tu clave privada de Groq.
*   `EVOLUTION_API_KEY`: Una clave secreta de tu elección para proteger tu Evolution API (ej: `mi_super_secreto`).
*   `ALLOWED_PHONES`: Los números de WhatsApp autorizados a ingresar transacciones (formato internacional, sin el signo `+` y separados por comas). Ej: `5492611234567,5493817654321`.
*   `ADMIN_PHONE`: El número del administrador con permisos de limpieza del historial.

### Paso 2: Levantar el Entorno con Docker Compose

Ejecuta el siguiente comando para construir el contenedor del backend y descargar las imágenes oficiales de PostgreSQL, Redis y Evolution API:

```bash
docker compose up -d --build
```

Esto levantará los siguientes servicios en tu máquina local:
*   **Base de Datos (Postgres)** en el puerto `5434`.
*   **Redis** (interno).
*   **FastAPI Backend** en el puerto `8010`.
*   **Evolution API** en el puerto `8080`.

### Paso 3: Vincular tu WhatsApp

1.  Abre el gestor de Evolution API en tu navegador (o usa herramientas como Postman/Curl) para crear una instancia vinculando tu número de WhatsApp.
2.  Accede a la API de Evolution y genera un código QR para escanearlo desde la aplicación de WhatsApp de tu celular (en la sección *Dispositivos Vinculados*).
3.  Configura el webhook de Evolution API apuntando al backend de FastAPI:
    *   **URL del Webhook**: `http://api:8000/webhook` (interna de Docker) o la IP externa si estás en entornos distribuidos.
    *   **Eventos**: Seleccionar `MESSAGES_UPSERT` para que el bot reaccione al recibir mensajes.

---

## 🔒 Seguridad e Integridad

*   **Exclusión de Datos Sensibles**: Este repositorio incluye una configuración de `.gitignore` robusta que impide subir archivos `.env`, bases de datos locales, carpetas virtuales (`.venv`) y temporales.
*   **Aislamiento de Puertos (Producción)**: El archivo `docker-compose.prod.yml` está diseñado específicamente para entornos VPS. Mantiene los puertos de la base de datos, Redis y FastAPI bloqueados del exterior, exponiendo únicamente la Evolution API localmente (`127.0.0.1`) para su emparejamiento mediante un túnel SSH seguro.

---

## 🧠 Decisiones técnicas

*   **La IA interpreta, el código decide.** Llama 3.3 devuelve siempre un JSON con formato forzado (`response_format: json_object`) que se valida antes de tocar la base. El modelo nunca escribe directo en PostgreSQL.
*   **Un solo paso de interpretación por mensaje.** El mismo llamado al modelo detecta la intención (registrar, consultar, corregir, borrar, recordar) y extrae los datos, para mantener la latencia baja en WhatsApp.
*   **Vocabulario local explícito.** Las reglas de jerga argentina ("lucas", "palos", "gambas") están en el *prompt* para que los montos se interpreten igual en texto y en audio.
*   **Acciones destructivas protegidas.** Reiniciar el historial sólo lo puede hacer el número administrador y requiere confirmación en dos pasos. Si `ALLOWED_PHONES` no está configurado, el bot rechaza todos los mensajes.
*   **Recordatorios sin infraestructura extra.** Una tarea asíncrona dentro de FastAPI revisa la base cada 30 segundos, sin sumar Celery ni un cron externo para un volumen familiar.
*   **Fechas en hora de Argentina.** Un módulo propio (`tiempo.py`) centraliza la zona horaria para que "hoy", "esta semana" y "mañana a las 9" signifiquen lo mismo en reportes y recordatorios.

## 👤 Autor

**Alejo Monárdez** — proyecto propio, en uso real por mi familia. Diseño, backend, integración de IA y despliegue en VPS.

[Portfolio](https://alejomonardez.com) · [LinkedIn](https://www.linkedin.com/in/alejo-monardez/) · [GitHub](https://github.com/SoyMonardez)

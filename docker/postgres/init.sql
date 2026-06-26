-- Se ejecuta una sola vez, cuando el volumen de Postgres está vacío.
-- La base "finanzas" ya la crea POSTGRES_DB; acá agregamos la de Evolution API.
SELECT 'CREATE DATABASE evolution'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'evolution')\gexec

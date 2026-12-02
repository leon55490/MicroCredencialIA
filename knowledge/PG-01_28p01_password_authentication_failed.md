---
id: PG-01
titulo: "PostgreSQL 28P01: password authentication failed / 3D000: database does not exist"
tecnologia: PostgreSQL
palabras_clave: "28P01, password authentication failed for user, 3D000, database does not exist, pg_hba.conf, psql, PostgreSQL"
fuente_referencia: "PostgreSQL Official Documentation — Appendix A. PostgreSQL Error Codes"
enlace_oficial: "https://www.postgresql.org/docs/current/errcodes-appendix.html"
---

# PG-01 · PostgreSQL 28P01: password authentication failed / 3D000: database does not exist

## Descripción del problema
Al conectar una aplicación Node.js, Prisma o el cliente `psql` a PostgreSQL, el servidor sí responde por red, pero rechaza las credenciales del usuario (`SQLSTATE 28P01` / código Prisma `P1000`) o indica que el nombre de la base de datos no ha sido creado aún (`SQLSTATE 3D000` / código Prisma `P1003`).

## Síntomas
- `error: password authentication failed for user "postgres"` (código `28P01`).
- `error: database "mi_proyecto_db" does not exist` (código `3D000`).

## Causas posibles
1. **Usuario o contraseña incorrectos en la cadena de conexión** local `.env`, o caracteres especiales en la contraseña (`@`, `#`, `:`, `/`) sin codificar en porcentaje (*URL-encoding*).
2. **La base de datos indicada en la URL todavía no existe** en la instancia local de PostgreSQL.
3. **Varias instalaciones locales de PostgreSQL** donde la aplicación se conecta a otra instancia distinta de la esperada.

## Procedimiento de diagnóstico
1. **Importante de seguridad:** nunca pegues ni compartas tu contraseña real en chats ni repositorios públicos.
2. Verifica si tu contraseña contiene caracteres especiales (`@`, `:`, `/`, `?`, `#`); en una URL `postgresql://...` rompen el formato si no están codificados (por ejemplo `@` debe escribirse `%40`).
3. Prueba conectarte localmente desde terminal con `psql -U postgres -h localhost -l` para listar las bases de datos existentes.

## Soluciones
1. **Codificar caracteres especiales (*URL-encode*) en la contraseña dentro de `DATABASE_URL`** o usar una contraseña local de desarrollo alfanumérica.
2. **Si el error es `3D000` (*database does not exist*), crear la base de datos primero** en `psql` o ejecutar `npx prisma migrate dev` (que ofrece crearla si el rol tiene permiso `CREATEDB`):
   ```sql
   CREATE DATABASE mi_proyecto_db;
   ```

## Fuente de referencia
- **Referencia:** PostgreSQL Current Official Documentation — *Appendix A: PostgreSQL Error Codes (`28P01`, `3D000`)*.
- **Enlace oficial:** https://www.postgresql.org/docs/current/errcodes-appendix.html

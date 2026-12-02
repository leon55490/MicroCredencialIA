---
id: PRISMA-02
titulo: "Error P2002: Unique constraint failed on the fields en Prisma"
tecnologia: Prisma
palabras_clave: "P2002, Unique constraint failed, PrismaClientKnownRequestError, @unique, duplicate, clave unica"
fuente_referencia: "Prisma Official Documentation — Error Reference (P2002)"
enlace_oficial: "https://www.prisma.io/docs/orm/reference/error-reference"
---

# PRISMA-02 · Error P2002: Unique constraint failed on the fields

## Descripción del problema
El error `P2002` (`PrismaClientKnownRequestError`) ocurre durante un `create`, `update` o `upsert` cuando se intenta guardar un valor duplicado en un campo o combinación de campos marcados con `@unique` o `@id` en `schema.prisma` (por ejemplo `email` o `documento`).

## Síntomas
- Excepción en tiempo de ejecución: `Invalid prisma.usuario.create() invocation: Unique constraint failed on the fields: ('email')` con `error.code === 'P2002'`.

## Causas posibles
1. **Registro duplicado legítimo del usuario:** una persona intenta registrarse con un correo electrónico que ya existe en la tabla.
2. **Secuencia de autoincremento desincronizada en PostgreSQL** tras importar datos manualmente con IDs fijos (`Unique constraint failed on the fields: ('id')`).
3. **Semillas de datos (`prisma db seed`) ejecutadas varias veces** usando `create` en lugar de `upsert`.

## Procedimiento de diagnóstico
1. Inspecciona `error.meta.target` en la excepción de Prisma para saber qué columna exacta violó la unicidad.
2. Revisa el modelo correspondiente en `prisma/schema.prisma` buscando `@unique`, `@@unique` o `@id`.
3. Comprueba en la base de datos (por ejemplo con `npx prisma studio`) si ya existe un registro con ese valor.

## Soluciones
1. **Capturar específicamente `P2002` y devolver una respuesta controlada (HTTP 409 Conflict):**
   ```typescript
   import { Prisma } from "@prisma/client";

   try {
     return await prisma.usuario.create({ data: { email, nombre } });
   } catch (err) {
     if (err instanceof Prisma.PrismaClientKnownRequestError && err.code === "P2002") {
       throw new Error("Ese correo electrónico ya está registrado.");
     }
     throw err;
   }
   ```
2. **En scripts de carga inicial (*seed*), usar `upsert`** para actualizar si ya existe o crear si no existe.

## Fuente de referencia
- **Referencia:** Prisma ORM Official Documentation — *Error Reference: Prisma Client (`P2002`)*.
- **Enlace oficial:** https://www.prisma.io/docs/orm/reference/error-reference

---
id: PRISMA-01
titulo: "Error P1001: Can't reach database server en Prisma y PostgreSQL"
tecnologia: Prisma
palabras_clave: "P1001, Can't reach database server, PrismaClientInitializationError, localhost:5432, DATABASE_URL, PostgreSQL"
fuente_referencia: "Prisma Official Documentation — Error Reference (P1001)"
enlace_oficial: "https://www.prisma.io/docs/orm/reference/error-reference"
---

# PRISMA-01 · Error P1001: Can't reach database server at `localhost:5432`

## Descripción del problema
El código de error `P1001` de Prisma ORM (`PrismaClientInitializationError`) indica que el cliente de Prisma o la CLI (`npx prisma migrate dev`) no logra establecer conexión TCP con el servidor de base de datos (como PostgreSQL) en el host y puerto configurados en `DATABASE_URL`.

## Síntomas
- Al ejecutar `npx prisma migrate dev`, `npx prisma db push` o una consulta de `PrismaClient`, aparece:
  `Error: P1001: Can't reach database server at 'localhost':'5432' Please make sure your database server is running at 'localhost':'5432'.`

## Causas posibles
1. **El servicio de PostgreSQL está detenido** en el sistema operativo.
2. **Host o puerto de conexión incorrectos en `DATABASE_URL`:** por ejemplo, la instancia activa escucha en `5433` pero `DATABASE_URL` apunta a `5432`. Esta URL configura cómo Prisma se conecta; no inicia, detiene ni configura el servicio del sistema operativo.
3. **Archivo `.env` no cargado o ubicado fuera de la carpeta de Prisma** (sin compartir nunca el contenido real de tus credenciales).

## Procedimiento de diagnóstico
1. Comprueba el servicio y el puerto con los comandos del sistema operativo correspondiente:
   - **Windows (PowerShell):** `Get-Service *postgres*` muestra los servicios cuyo nombre contiene `postgres`; revisa las columnas `Name` y `Status`.
   - **Windows (CMD o PowerShell):** `netstat -ano | findstr :5432` filtra las conexiones que contienen `:5432`; busca una fila cuyo estado sea `LISTENING`.
   - **Linux:** `sudo systemctl status postgresql` muestra el estado del servicio.
   - **Linux:** `sudo ss -ltnp | grep ':5432'` comprueba si hay un proceso escuchando en el puerto `5432`.
2. Si el servicio está detenido, inícialo con el comando correspondiente:
   - **Windows:** `net start <NombreDelServicio>` inicia el servicio indicado. Usa el nombre de servicio mostrado por `Get-Service`. `net stop <NombreDelServicio>` lo detiene; no lo uses para iniciar.
   - **Linux:** `sudo systemctl start postgresql` inicia el servicio PostgreSQL.
3. Revisa solo el **host y el puerto** de `DATABASE_URL` y comprueba que coincidan con los de la instancia PostgreSQL activa. `DATABASE_URL` es la configuración de conexión que usa Prisma; no controla el estado del servicio. No muestres ni compartas la URL completa, porque puede contener credenciales.

## Soluciones
1. Si el servicio está detenido, inícialo: en Windows usa `net start <NombreDelServicio>` (no `net stop`, que lo detiene); en Linux usa `sudo systemctl start postgresql`.
2. Si el servicio está activo, corrige el host o puerto de conexión en `DATABASE_URL` para que coincida con la instancia PostgreSQL activa. No confundas esta URL con la configuración del servicio y nunca publiques ni solicites contraseñas reales.
3. Vuelve a ejecutar el comando de Prisma que produjo el error para comprobar la conexión.

## Fuente de referencia
- **Referencia:** Prisma ORM Official Documentation — *Error Reference: Common (`P1001`)*.
- **Enlace oficial:** https://www.prisma.io/docs/orm/reference/error-reference
- **PowerShell (`Get-Service`):** https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-service
- **systemd (`systemctl`):** https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
- **Linux (`ss`):** https://man7.org/linux/man-pages/man8/ss.8.html

---
id: NODE-01
titulo: "Error: listen EADDRINUSE: address already in use :::3000"
tecnologia: Node.js
palabras_clave: "EADDRINUSE, address already in use, listen, port, puerto ocupado, 3000, Node.js, Express"
fuente_referencia: "Node.js Official Documentation — Common System Errors (EADDRINUSE)"
enlace_oficial: "https://nodejs.org/api/errors.html"
---

# NODE-01 · Error: listen EADDRINUSE: address already in use :::3000

## Descripción del problema
En Node.js (y servidores HTTP como Express), el error del sistema `EADDRINUSE` indica que el puerto de red en el que la aplicación intenta escuchar (por ejemplo `3000`, `4000` u `8080`) ya está ocupado por otro proceso activo en el equipo.

## Síntomas
- Al iniciar `node index.js` o `npm run dev`, el proceso termina inmediatamente mostrando: `Error: listen EADDRINUSE: address already in use :::3000`.

## Causas posibles
1. **Instancia previa aún abierta:** otra terminal o proceso en segundo plano sigue ejecutando el mismo servidor Node.js.
2. **Otro servicio local usa el mismo puerto:** por ejemplo otro proyecto web, React/Next.js o un contenedor local escuchando en `3000`.
3. **Doble llamada a `app.listen()`** dentro del mismo proyecto (por ejemplo, al importar `app` en pruebas cuando `app.listen` no está separado del archivo de configuración).

## Procedimiento de diagnóstico
1. Revisa todas las terminales abiertas en tu editor o sistema operativo para ver si ya hay un servidor corriendo.
2. Identifica qué proceso ocupa el puerto:
   - En **Windows (PowerShell o CMD):**
     ```powershell
     netstat -ano | findstr :3000
     ```
   - En **Linux / macOS:**
     ```bash
     lsof -i :3000
     ```
3. Verifica en el código que `app.listen(PORT)` solo se ejecute una vez en el punto de entrada principal.

## Soluciones
1. **Detener la instancia anterior** desde la terminal donde esté abierta con `Ctrl + C`.
2. **Si el proceso quedó huérfano, cerrarlo verificando antes su PID** para confirmar que corresponde a `node.exe` (**advertencia:** comprueba siempre qué proceso corresponde al PID antes de finalizarlo para no cerrar otro servicio del sistema):
   - En Windows: `tasklist /FI "PID eq <PID>"` y luego `taskkill /PID <PID> /F`.
3. **Usar una variable de entorno para el puerto** y elegir otro puerto libre si necesitas ambos servicios activos:
   ```javascript
   const PORT = process.env.PORT || 3001;
   app.listen(PORT, () => console.log(`Servidor en puerto ${PORT}`));
   ```

## Fuente de referencia
- **Referencia:** Node.js Official API Documentation — *Errors: Common System Errors (`EADDRINUSE`)*.
- **Enlace oficial:** https://nodejs.org/api/errors.html

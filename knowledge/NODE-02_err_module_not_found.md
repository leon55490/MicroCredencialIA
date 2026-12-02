---
id: NODE-02
titulo: "Error: Cannot find module / ERR_MODULE_NOT_FOUND en Node.js"
tecnologia: Node.js
palabras_clave: "Cannot find module, ERR_MODULE_NOT_FOUND, MODULE_NOT_FOUND, require, import, type module, extension .js"
fuente_referencia: "Node.js Official Documentation — ECMAScript Modules (ESM)"
enlace_oficial: "https://nodejs.org/api/esm.html"
---

# NODE-02 · Error: Cannot find module / ERR_MODULE_NOT_FOUND en Node.js

## Descripción del problema
El tiempo de ejecución de Node.js no logra resolver un módulo solicitado mediante `require()` (CommonJS) o `import` (ECMAScript Modules).

## Síntomas
- Con CommonJS: `Error: Cannot find module './rutas/usuarios' (code: 'MODULE_NOT_FOUND')`.
- Con ES Modules (`"type": "module"` en `package.json`): `Error [ERR_MODULE_NOT_FOUND]: Cannot find module '.../rutas/usuarios' imported from .../index.js`.

## Causas posibles
1. **Extensión de archivo omitida en ES Modules:** cuando `"type": "module"` está activo en `package.json`, Node.js exige escribir la extensión explícita en rutas locales (`import ruta from './rutas/usuarios.js'`).
2. **Paquete externo no instalado** porque falta ejecutar `npm install` tras clonar el proyecto.
3. **Directorio de trabajo incorrecto:** ejecutar `node app.js` estando ubicado fuera de la carpeta donde reside `app.js` o `src/app.js`.

## Procedimiento de diagnóstico
1. Observa la ruta exacta que aparece entre comillas en el mensaje de error.
2. Comprueba si `package.json` incluye `"type": "module"`.
3. Si el módulo es un paquete de terceros (sin `./` ni `../`), revisa si aparece listado en `dependencies` de `package.json` y dentro de `node_modules/`.
4. Si es un archivo propio, verifica su ubicación y extensión real.

## Soluciones
1. **Si usas ES Modules (`"type": "module"`), incluye la extensión `.js` en tus imports locales:**
   ```javascript
   import usuariosRouter from "./rutas/usuarios.js";
   ```
2. **Si falta una dependencia del proyecto, instala los paquetes declarados:**
   ```bash
   npm install
   ```
3. **Ejecuta el archivo desde la raíz del proyecto** (por ejemplo `node src/index.js` o mediante el script configurado en `package.json` con `npm start`).

## Fuente de referencia
- **Referencia:** Node.js Official Documentation — *Modules: ECMAScript Modules (Mandatory file extensions)*.
- **Enlace oficial:** https://nodejs.org/api/esm.html

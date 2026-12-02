---
id: JS-02
titulo: "SyntaxError: Unexpected token '<' ... is not valid JSON"
tecnologia: JavaScript
palabras_clave: "SyntaxError, Unexpected token, DOCTYPE, is not valid JSON, JSON.parse, res.json, fetch"
fuente_referencia: "MDN Web Docs — SyntaxError: JSON.parse: bad parsing"
enlace_oficial: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors/JSON_bad_parse"
---

# JS-02 · SyntaxError: Unexpected token '<', "<!DOCTYPE "... is not valid JSON

## Descripción del problema
Ocurre cuando `JSON.parse()` o `response.json()` intenta interpretar como JSON una cadena que en realidad contiene HTML (habitualmente una página de error 404, 500 o el `index.html` de una aplicación web).

## Síntomas
- Consola muestra `Uncaught (in promise) SyntaxError: Unexpected token '<', "<!DOCTYPE "... is not valid JSON`.
- La petición `fetch('/api/usuarios')` no lanza error de red, pero falla al ejecutar `await res.json()`.

## Causas posibles
1. **URL o ruta incorrecta (Error 404):** el servidor devuelve una página HTML de "No encontrado" en vez de JSON.
2. **Falta de proxy o puerto equivocado en desarrollo:** el frontend pide `/api/...` al servidor del frontend (por ejemplo puerto `4200` o `5173`), que responde con su propio `index.html` en lugar de consultar al backend (`3000`).
3. **Error interno del servidor (500) o redirección a login:** el backend devuelve una plantilla HTML de error.

## Procedimiento de diagnóstico
1. Abre las herramientas de desarrollo del navegador (*DevTools* → pestaña *Network* / Red).
2. Selecciona la petición que falló y revisa el código HTTP (`Status`: 200, 404, 500) y la cabecera `Content-Type` de la respuesta (`text/html` vs `application/json`).
3. En el código temporalmente cambia `await res.json()` por `console.log(await res.text())` para leer qué página HTML está llegando.

## Soluciones
1. **Verificar `response.ok` y `Content-Type` antes de parsear JSON:**
   ```javascript
   const res = await fetch("http://localhost:3000/api/usuarios");
   const tipo = res.headers.get("content-type") || "";
   if (!res.ok || !tipo.includes("application/json")) {
     const texto = await res.text();
     throw new Error(`Respuesta inválida (${res.status}): ${texto.slice(0, 120)}`);
   }
   const datos = await res.json();
   ```
2. **Corregir la URL base del backend** o configurar el proxy de desarrollo hacia el puerto donde escucha la API.

## Fuente de referencia
- **Referencia:** MDN Web Docs — *SyntaxError: JSON.parse: bad parsing*.
- **Enlace oficial:** https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors/JSON_bad_parse

---
id: EXP-02
titulo: "req.body es undefined al recibir peticiones POST o PUT en Express"
tecnologia: Express
palabras_clave: "req.body undefined, Cannot destructure property of req.body, express.json, Content-Type application/json, POST"
fuente_referencia: "Express Official 4.x/5.x API Reference — express.json()"
enlace_oficial: "https://expressjs.com/en/4x/api.html"
---

# EXP-02 · req.body es undefined al recibir peticiones POST o PUT en Express

## Descripción del problema
En Express, `req.body` vale `undefined` por defecto hasta que se registra un *middleware* analizador de cuerpo (*body-parser*), como `express.json()`, **antes** de declarar las rutas, y el cliente envía la cabecera `Content-Type` adecuada.

## Síntomas
- `console.log(req.body)` imprime `undefined`.
- Al desestructurar `const { nombre } = req.body;` lanza `TypeError: Cannot destructure property 'nombre' of 'req.body' as it is undefined`.

## Causas posibles
1. **No se registró `app.use(express.json())`** en la configuración de Express.
2. **Orden incorrecto:** `app.use(express.json())` se colocó **después** de `app.use('/api', rutas)`.
3. **Cabecera faltante en el cliente:** la petición desde `fetch`, Postman o Angular no incluye `Content-Type: application/json`.

## Procedimiento de diagnóstico
1. Revisa el archivo principal del servidor (`app.js` o `server.js`) y comprueba el orden de los `app.use(...)`.
2. Imprime `console.log(req.headers['content-type'])` dentro de la ruta para confirmar cómo envía los datos el cliente.
3. Si envías un formulario HTML clásico (`application/x-www-form-urlencoded`), recuerda que requiere `express.urlencoded({ extended: true })` además de `express.json()`.

## Soluciones
1. **Registrar los middlewares de parseo antes de las rutas en Express:**
   ```javascript
   const express = require("express");
   const app = express();

   app.use(express.json());
   app.use(express.urlencoded({ extended: true }));

   app.post("/api/productos", (req, res) => {
     const { nombre } = req.body || {};
     res.status(201).json({ recibido: nombre });
   });
   ```
2. **Incluir la cabecera `Content-Type: application/json` en el cliente (`fetch`):**
   ```javascript
   await fetch("/api/productos", {
     method: "POST",
     headers: { "Content-Type": "application/json" },
     body: JSON.stringify({ nombre: "Teclado" }),
   });
   ```

## Fuente de referencia
- **Referencia:** Express Official API Reference — `express.json([options])`.
- **Enlace oficial:** https://expressjs.com/en/4x/api.html

---
id: EXP-01
titulo: "Error [ERR_HTTP_HEADERS_SENT]: Cannot set headers after they are sent to the client"
tecnologia: Express
palabras_clave: "ERR_HTTP_HEADERS_SENT, Cannot set headers after they are sent, res.send, res.json, res.status, next, return"
fuente_referencia: "Express Official Documentation — Error Handling"
enlace_oficial: "https://expressjs.com/en/guide/error-handling.html"
---

# EXP-01 · Error [ERR_HTTP_HEADERS_SENT]: Cannot set headers after they are sent to the client

## Descripción del problema
En una ruta o *middleware* de Express (sobre Node.js), el servidor intenta enviar una segunda respuesta HTTP (`res.json()`, `res.send()`, `res.redirect()` o `res.status()`) para una misma petición cuya respuesta ya fue enviada al cliente.

## Síntomas
- La consola del servidor muestra: `Error [ERR_HTTP_HEADERS_SENT]: Cannot set headers after they are sent to the client`.
- Suele presentarse cuando entra en una validación condicional (`if (!token) res.status(401).json(...)`) y el controlador sigue ejecutándose hacia abajo.

## Causas posibles
1. **Falta de `return` al responder temprano:** se llama a `res.status(400).json(...)` dentro de un `if`, pero sin `return`, por lo que más abajo vuelve a ejecutarse otro `res.json(...)`.
2. **Llamar a `res.send()` y además a `next()`** en un mismo *middleware*.
3. **Enviar respuestas dentro de un bucle `for` o callback duplicado.**

## Procedimiento de diagnóstico
1. Revisa el controlador o *middleware* señalado en el *stack trace*.
2. Enumera todas las llamadas a `res.send`, `res.json`, `res.end`, `res.render` y `res.redirect` presentes en esa ruta y en los *middlewares* previos.
3. Comprueba si algún bloque `if / try / catch` envía una respuesta sin cortar la función con `return`.

## Soluciones
1. **Antepón siempre `return` cuando envíes una respuesta de salida temprana:**
   ```javascript
   app.post("/api/login", (req, res) => {
     if (!req.body?.email) {
       return res.status(400).json({ error: "El correo es obligatorio" });
     }
     return res.status(200).json({ mensaje: "Solicitud procesada" });
   });
   ```
2. **En manejadores de error personalizados, verifica `res.headersSent` antes de responder:**
   ```javascript
   function manejadorErrores(err, req, res, next) {
     if (res.headersSent) {
       return next(err);
     }
     res.status(500).json({ error: "Error interno del servidor" });
   }
   ```

## Fuente de referencia
- **Referencia:** Express Official Guide — *Error Handling (`res.headersSent`)*.
- **Enlace oficial:** https://expressjs.com/en/guide/error-handling.html

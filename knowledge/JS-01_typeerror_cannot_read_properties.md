---
id: JS-01
titulo: "TypeError: Cannot read properties of undefined (reading '...')"
tecnologia: JavaScript
palabras_clave: "TypeError, Cannot read properties of undefined, Cannot read property, undefined, null, optional chaining"
fuente_referencia: "MDN Web Docs — TypeError: can't access property"
enlace_oficial: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors/Cant_access_property"
---

# JS-01 · TypeError: Cannot read properties of undefined (reading '...')

## Descripción del problema
En JavaScript, este error ocurre en tiempo de ejecución cuando el código intenta leer una propiedad o invocar un método sobre una variable cuyo valor actual es `undefined` (o `null` en su variante `Cannot read properties of null`).

## Síntomas
- La consola del navegador o de Node.js detiene la ejecución y muestra: `Uncaught TypeError: Cannot read properties of undefined (reading 'nombre')` o en Firefox: `TypeError: can't access property "nombre", usuario is undefined`.
- Suele aparecer al renderizar listas o datos provenientes de una API asíncrona (`fetch`) antes de que la respuesta llegue.

## Causas posibles
1. **Datos asíncronos aún no cargados:** se accede a `datos.usuario.nombre` antes de que `await fetch(...)` resuelva la petición.
2. **Propiedad inexistente o mal escrita:** el objeto devuelto por el backend usa una clave distinta (por ejemplo, `user_name` en lugar de `userName`) o un índice fuera de rango en un arreglo (`lista[5].id`).
3. **Función sin retorno explícito:** una función auxiliar no ejecuta `return`, devolviendo `undefined` implícitamente.

## Procedimiento de diagnóstico
1. Ubica en el *stack trace* el archivo y el número exacto de línea donde ocurre el error.
2. Identifica qué expresión está **inmediatamente a la izquierda del punto** (`.`) de la propiedad mencionada en el mensaje.
3. Imprime temporalmente esa variable justo en la línea anterior con `console.log("Valor recibido:", objeto)` para comprobar si es `undefined`, un arreglo vacío o tiene otra estructura.
4. Si proviene de una API, inspecciona la pestaña *Network* del navegador para verificar el JSON real que devuelve el servidor.

## Soluciones
1. **Usar encadenamiento opcional (`?.`) y fusión nula (`??`):**
   ```javascript
   const nombre = respuesta?.usuario?.nombre ?? "Invitado";
   ```
2. **Validar la existencia de los datos antes de acceder a sus propiedades:**
   ```javascript
   if (respuesta && respuesta.usuario) {
     console.log(respuesta.usuario.nombre);
   }
   ```
3. **Inicializar un estado por defecto seguro** mientras termina la carga asíncrona (por ejemplo, `[]` para arreglos en lugar de dejar la variable sin inicializar).

## Fuente de referencia
- **Referencia:** MDN Web Docs — *JavaScript Error Reference: TypeError: can't access property "x" of "y"*.
- **Enlace oficial:** https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors/Cant_access_property

---
id: TS-01
titulo: "error TS2322: Type '...' is not assignable to type '...'"
tecnologia: TypeScript
palabras_clave: "TS2322, TS2345, not assignable to type, Type string is not assignable to type number, undefined is not assignable, strictNullChecks, TypeScript"
fuente_referencia: "TypeScript Official Documentation — Everyday Types"
enlace_oficial: "https://www.typescriptlang.org/docs/handbook/2/everyday-types.html"
---

# TS-01 · error TS2322: Type '...' is not assignable to type '...'

## Descripción del problema
El compilador de TypeScript (`tsc`) detecta en tiempo de compilación que se está asignando o retornando un valor cuyo tipo real no coincide con el tipo declarado en la propiedad de una `interface`, variable o firma de función.

## Síntomas
- Incompatibilidad directa entre tipos primitivos: `error TS2322: Type 'string' is not assignable to type 'number'` (por ejemplo, asignar un texto con comillas `"25"` a una propiedad declarada como `number`).
- Incompatibilidad con valores opcionales o nulos: `error TS2322: Type 'string | undefined' is not assignable to type 'string'` después de usar `Array.find()` o `localStorage.getItem()`.
- Variante en argumentos de función: `error TS2345: Argument of type '...' is not assignable to parameter of type '...'`.

## Causas posibles
1. **Literal de texto asignado donde se espera un número (o viceversa):** escribir un valor numérico entre comillas (`"25"` es `string`) en una propiedad cuya `interface` exige `number` (`25` sin comillas).
2. **Entrada externa sin convertir:** los campos de formularios HTML (`input.value`) o parámetros de ruta (`req.params`) llegan como `string` aunque el modelo espere `number`.
3. **Valores posiblemente `undefined` o `null` con `strictNullChecks` activo:** métodos como `Array.find()` pueden devolver `undefined` y requieren comprobación previa antes de asignarse a un tipo estricto.

## Procedimiento de diagnóstico
1. Lee en el mensaje `TS2322` qué tipo se está enviando realmente (primer tipo entre comillas) y qué tipo exige la declaración destino (segundo tipo entre comillas).
2. Revisa la declaración de la `interface` o tipo del objeto en la línea señalada por el compilador.
3. Comprueba el valor exacto asignado a la derecha de `:` o `=` (por ejemplo, si tiene comillas `"..."` es `string`).

## Soluciones
1. **Si asignaste un literal entre comillas a una propiedad `number`, quita las comillas para pasar un número real** (o conviértelo con `Number(valor)` comprobando `!Number.isNaN(...)` si proviene de texto dinámico):
   ```typescript
   // Ejemplo genérico A: corregir literal string -> number
   const registro: ModeloConNumero = {
     codigo: 25,
   };
   ```
2. **Si el mensaje incluye `| undefined` o `| null`, valida primero que el valor exista (*type narrowing*):**
   ```typescript
   // Ejemplo genérico B: descartar undefined antes de asignar
   if (elementoEncontrado !== undefined) {
     const valorSeguro: string = elementoEncontrado;
   }
   ```
3. **Evitar usar `any`**, ya que desactiva la verificación de tipos sin corregir el dato real.

## Fuente de referencia
- **Referencia:** TypeScript Official Handbook — *Everyday Types & Narrowing*.
- **Enlace oficial:** https://www.typescriptlang.org/docs/handbook/2/everyday-types.html

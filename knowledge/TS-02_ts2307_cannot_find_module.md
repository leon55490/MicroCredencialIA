---
id: TS-02
titulo: "error TS2307: Cannot find module '...' or its corresponding type declarations"
tecnologia: TypeScript
palabras_clave: "TS2307, Cannot find module, corresponding type declarations, @types, tsconfig.json, moduleResolution"
fuente_referencia: "TypeScript Official Documentation — Module Resolution"
enlace_oficial: "https://www.typescriptlang.org/docs/handbook/2/modules.html"
---

# TS-02 · error TS2307: Cannot find module '...' or its corresponding type declarations

## Descripción del problema
TypeScript no logra encontrar el archivo importado o las definiciones de tipos (`.d.ts`) asociadas a un paquete externo o ruta local.

## Síntomas
- Mensaje del compilador: `error TS2307: Cannot find module 'express' or its corresponding type declarations` o `Cannot find module './servicios/api'`.
- Subrayado rojo en sentencias `import ... from '...'`.

## Causas posibles
1. **Dependencia no instalada** en `node_modules` o falta ejecutar `npm install`.
2. **Paquete JavaScript sin tipos incluidos:** librerías como `express`, `cors` o `pg` requieren instalar aparte su paquete `@types/...` en `devDependencies`.
3. **Ruta relativa mal escrita, mayúsculas/minúsculas incorrectas o alias `paths`** en `tsconfig.json` mal configurado.

## Procedimiento de diagnóstico
1. Distingue si el import es una ruta local (`./` o `../`) o un paquete de `npm`.
2. Si es un paquete externo, revisa `package.json` y comprueba que exista `node_modules/<paquete>`.
3. Si el paquete existe en `node_modules`, verifica si incluye un campo `"types"` en su `package.json`; si no lo tiene, necesita `@types/<paquete>`.
4. Si es una ruta local, verifica el nombre exacto del archivo y las opciones `baseUrl`, `paths` y `moduleResolution` en `tsconfig.json`.

## Soluciones
1. **Instalar el paquete y sus declaraciones de tipos (si aplica):**
   ```bash
   npm install express
   npm install --save-dev @types/express
   ```
2. **Corregir la ruta relativa** respetando exactamente mayúsculas y minúsculas del archivo `.ts`.
3. **Reiniciar el servidor de lenguaje de TypeScript** en el editor si acabas de ejecutar `npm install` y el aviso persiste en caché.

## Fuente de referencia
- **Referencia:** TypeScript Official Handbook — *Modules*.
- **Enlace oficial:** https://www.typescriptlang.org/docs/handbook/2/modules.html

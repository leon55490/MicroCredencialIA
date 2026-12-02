---
id: NPM-01
titulo: "npm ERR! code ERESOLVE: unable to resolve dependency tree"
tecnologia: npm
palabras_clave: "ERESOLVE, unable to resolve dependency tree, peer dependency, peerDependencies, conflict, npm install, Angular, React"
fuente_referencia: "npm Official CLI Documentation — npm install & peerDependencies"
enlace_oficial: "https://docs.npmjs.com/cli/v10/commands/npm-install"
---

# NPM-01 · npm ERR! code ERESOLVE: unable to resolve dependency tree

## Descripción del problema
Desde npm v7+, el gestor instala automáticamente `peerDependencies` y valida que sus rangos de versiones sean compatibles. Cuando dos paquetes exigen versiones mutuamente incompatibles de una misma librería (por ejemplo `@angular/core@18` frente a un paquete que exige `@angular/core@^17.0.0`), `npm install` se detiene con `ERESOLVE`.

## Síntomas
- La terminal muestra:
  `npm error code ERESOLVE`
  `npm error ERESOLVE unable to resolve dependency tree`
  seguido de `Found: ...` y `Could not resolve dependency: peer ... from ...`.

## Causas posibles
1. **Librería secundaria desactualizada o adelantada** respecto a la versión principal del framework (Angular, TypeScript, Express).
2. **Mezcla de versiones mayores distintas** dentro de paquetes de una misma familia (por ejemplo `@angular/common@18` con `@angular/forms@17`).

## Procedimiento de diagnóstico
1. Lee las líneas `Found:` (versión actualmente en tu proyecto) y `Could not resolve dependency: peer ...` (versión que pide el paquete conflictivo).
2. Consulta las versiones disponibles del paquete conflictivo con:
   ```bash
   npm view <nombre-paquete> versions
   ```
3. Revisa en `package.json` si todas las dependencias del mismo ecosistema comparten la misma versión mayor.

## Soluciones
1. **Solución recomendada:** instalar una versión del paquete que sea compatible con tu versión del framework:
   ```bash
   npm install <nombre-paquete>@<version-compatible>
   ```
2. **Alinear paquetes oficiales del mismo ecosistema** (por ejemplo en Angular mediante `ng update`).
3. **Solo como último recurso temporal y con precaución:** usar `npm install --legacy-peer-deps` omite la validación estricta, pero **advertencia:** puede causar fallos en tiempo de compilación o ejecución si las APIs realmente son incompatibles.

## Fuente de referencia
- **Referencia:** npm Official CLI Docs — *`npm install` (`strict-peer-deps` / `ERESOLVE`)*.
- **Enlace oficial:** https://docs.npmjs.com/cli/v10/commands/npm-install

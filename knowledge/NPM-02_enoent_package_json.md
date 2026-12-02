---
id: NPM-02
titulo: "npm ERR! code ENOENT: no such file or directory, open '.../package.json'"
tecnologia: npm
palabras_clave: "ENOENT, no such file or directory, package.json, npm run dev, npm start, npm install"
fuente_referencia: "npm Official Documentation — Common Errors (ENOENT)"
enlace_oficial: "https://docs.npmjs.com/common-errors"
---

# NPM-02 · npm ERR! code ENOENT: no such file or directory, open '.../package.json'

## Descripción del problema
El comando `npm` (`npm install`, `npm start`, `npm run dev`) busca un archivo `package.json` en la carpeta actual (o superior inmediata) y no lo encuentra.

## Síntomas
- La consola muestra:
  `npm error code ENOENT`
  `npm error syscall open`
  `npm error path C:\ruta\proyecto\package.json`
  `npm error errno -4058`
  `npm error enoent Could not read package.json: Error: ENOENT: no such file or directory`.

## Causas posibles
1. **Terminal ubicada en la carpeta incorrecta:** abriste la carpeta raíz contenedora y el proyecto real está dentro de una subcarpeta (por ejemplo `frontend/` o `backend/`).
2. **Proyecto nuevo aún no inicializado:** todavía no se ha ejecutado `npm init -y`.

## Procedimiento de diagnóstico
1. Comprueba la ruta exacta que aparece en la línea `npm error path ...`.
2. Lista el contenido del directorio actual (`dir` o `ls` en PowerShell) para ver si `package.json` está allí o dentro de una subcarpeta.

## Soluciones
1. **Si el proyecto ya existe en una subcarpeta, cámbiate a ella antes de ejecutar `npm`:**
   ```bash
   cd nombre-de-subcarpeta
   npm install
   ```
2. **Si estás iniciando un proyecto Node.js desde cero en esa carpeta, crea el `package.json`:**
   ```bash
   npm init -y
   ```

## Fuente de referencia
- **Referencia:** npm Official Documentation — *Common errors (`ENOENT` / `package.json`)*.
- **Enlace oficial:** https://docs.npmjs.com/common-errors

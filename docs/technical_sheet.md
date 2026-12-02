# Ficha Técnica — Prepara tu Demo Day

> Copia cada bloque directamente en los campos del recurso interactivo **«Prepara tu Demo Day»** en el aula virtual y adjunta también este documento dentro de tu entrega final.

---

## 1. Tres situaciones de prueba («Prepara tus tres pruebas»)

### Consulta que puede resolver (Escenario 1)
Mostraré cómo pego en DevAyuda el error de consola de Node.js `Error: listen EADDRINUSE: address already in use :::3000`. Espero que identifique `Node.js`, recupere el documento `[NODE-01]` (BM25 + búsqueda semántica + RRF), explique en lenguaje sencillo que el puerto 3000 ya está ocupado, liste las posibles causas, muestre cómo comprobar el proceso activo (`netstat` / `lsof`) y cite la documentación oficial de Node.js con nivel de evidencia **Suficiente**.

### Consulta que requiere conocimiento o herramientas (Escenario 2)
Mostraré el error de Prisma `Error: P1001: Can't reach database server at localhost:5432`, evidenciando en vivo la traza del grafo en **LangGraph**: ejecución de `identificar_tecnologia()`, `buscar_documentacion()` con puntajes léxicos, semánticos y RRF, `evaluar_evidencia()` y `generar_respuesta()`, entregando pasos ordenados de diagnóstico respaldados por `[PRISMA-01]`. Se aclara que `npx prisma db pull` se utiliza **después** de recuperar la conectividad, no como solución directa al error P1001.

### Solicitud fuera de alcance (Escenario 3)
Mostraré una consulta fuera del alcance definido (`django.db.utils.OperationalError: no such table: auth_user` en Python/Django). Espero que el nodo `evaluar_suficiencia` detecte que no existe evidencia pertinente suficiente y desvíe la ejecución a `abstenerse_sin_evidencia` en menos de una décima de segundo, reconociendo sus límites sin inventar causas ni comandos.

---

## 2. Campos de la Ficha Técnica

### Nombre del participante
David R.

### Nombre del proyecto
DevAyuda — Asistente inteligente local para diagnosticar errores frecuentes de desarrollo web.

### Problema y usuarios
Los estudiantes que aprenden programación y desarrollo web suelen enfrentarse a mensajes de error en inglés y trazas de consola difíciles de interpretar (`EADDRINUSE`, `TS2322`, `NG0201`, `P1001`, `ERESOLVE`). Al buscar en Internet encuentran respuestas dispersas, desactualizadas o de otras versiones. **Usuarios:** estudiantes y personas en formación en desarrollo web con JavaScript, TypeScript, Node.js, Express, Angular, Prisma, PostgreSQL y npm. **Valor:** explica el error con lenguaje claro, separa causas probables de pasos de comprobación, cita documentación oficial y se abstiene cuando no tiene evidencia suficiente.

### Modelo y justificación
- **Modelo generativo:** `qwen2.5:0.5b` (`494M` parámetros, `Q4_K_M`, ~483 MB) ejecutado localmente mediante **Ollama** sobre GPU NVIDIA GeForce GTX 1650 (4 GB VRAM), con `temperature=0.1` y `num_ctx=4096`. Se eligió por privacidad local, cero costos de API y baja huella de memoria.
- **Embeddings:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` ejecutado en **CPU (RAM)** con caché en memoria para no competir por VRAM con Ollama.
- **Sin LoRA:** no se aplicó ajuste fino porque el conocimiento técnico cambia con las versiones de los frameworks (es más mantenible actualizar archivos Markdown en `knowledge/`) y el formato se controla con instrucciones y validación en Python.

### Instrucciones y arquitectura
- **Ingeniería de prompts:** prompt de sistema con rol de tutor paciente, prohibición de inventar soluciones, distinción entre hechos documentados e hipótesis, respuesta estructurada en secciones obligatorias, delimitadores XML (`<consulta_estudiante_no_confiable>` y `<evidencia_documental>`) y token canario anti-fuga. Si el análisis estático confirma que un literal de texto se asigna a una propiedad `number`, una plantilla determinista redacta el diagnóstico y la corrección mínima; la respuesta pasa igualmente por las seis compuertas de fidelidad.
- **Flujo controlado en LangGraph (`StateGraph`):** 6 nodos explícitos (`analizar_consulta` → `recuperar_documentacion` → `evaluar_suficiencia` → bifurcación condicional hacia `generar_con_evidencia` o `abstenerse_sin_evidencia` → `entregar_resultado`), presentado en una interfaz local en **Streamlit**.

### Fuentes de conocimiento y herramientas
- **Base de conocimiento (`knowledge/`):** 15 guías de diagnóstico en Markdown elaboradas a partir de documentación oficial verificada (`MDN`, `TypeScript`, `Node.js`, `Express`, `Angular`, `Prisma`, `PostgreSQL` y `npm`), divididas en 30 fragmentos estructurales.
- **Recuperación híbrida:** `BM25Okapi` (exactitud en códigos de error) + similitud coseno con embeddings multilingües (comprensión de paráfrasis) combinados mediante **Reciprocal Rank Fusion (RRF)** conservando los puntajes individuales.
- **Herramientas Python validadas con Pydantic:** `identificar_tecnologia()`, `buscar_documentacion()`, `evaluar_evidencia()` y `generar_respuesta()`, más `verificar_respaldo_respuesta()`.

### Resultados de pruebas
El conjunto de evaluación actual contiene **19 casos**: **8 de desarrollo/calibración (`dev`)** y **11 reservados para evaluación final (`test`)**. Los **18 casos de la línea base original** (7 `dev` + 11 `test`) corresponden a los resultados históricos registrados; `DEV-08` se incorporó después como caso de regresión. **Los 11 casos `test` no se reejecutaron con el código actual** para no consumir el conjunto reservado.

- **Conjunto reservado `test` (11 casos, resultados históricos):** `100 %` en identificación de tecnología (`11/11`), `Recall@1 = 1.00` y `MRR = 1.00` con recuperación híbrida RRF (`9/9` casos documentales), `100 %` en decisión correcta de abstención (`11/11`), tiempo medio de `4.56 s` (`5.57 s` al generar y `0.02 s` al abstenerse). Estos `100 %` son resultados automáticos de la evaluación reservada histórica y **no deben presentarse como garantía de precisión general**.
- **Citas:** `9/9` casos documentales pertinentes tuvieron citas válidas (`TEST-09` y `TEST-10` son abstenciones y no requieren cita). La seguridad de salida fue `11/11`.
- **Revisión manual de `test`:** `4/11` respuestas completas y `7/11` parciales; ninguna quedó en cero. La inspección humana detectó que un modelo compacto de `0.5B` puede resumir en exceso algunos pasos o mezclar subcasos cercanos de un mismo documento.
- **Conjunto `dev` (8 casos, ejecuciones recientes con el código actual):** fidelidad estricta automática de **`7/8` (87,5 %)**, con un caso fallido distinto entre corridas (`DEV-04` o `DEV-07`). Una corrida posterior aislada dio `8/8`, pero no se reprodujo de forma consistente; por eso el resultado honesto y defendible es `7/8`. La recuperación pertinente en `dev` fue `8/8`.
- **Aclaración de métricas:** `response_grounded_auto` es una columna histórica de la línea base y **no equivale** a la fidelidad estricta actual medida por las seis compuertas de `src/validator.py`.

### Limitaciones y controles
- **Limitaciones:** alcance inicial restringido a 8 tecnologías web y 15 guías; capacidad expresiva limitada del modelo `0.5B` en explicaciones extensas; recuperar el documento pertinente no sustituye comprobar la causa en el entorno del estudiante; muestra exploratoria de 19 casos; la redacción exacta del modelo varía entre ejecuciones aunque la recuperación y las compuertas sean estables.
- **Controles de seguridad:** no ejecuta código ni comandos automáticamente; enmascara credenciales pegadas por accidente (`[CREDENCIAL_OCULTA]`); aísla líneas con *prompt injection* y delimita entradas como datos no confiables; valida ausencia de fugas y añade advertencias de precaución ante comandos forzados (`taskkill`, `--legacy-peer-deps`).

### Enlace al desarrollo técnico
Adjunto en el paquete de entrega (`Proyecto/`) — *[Si subes el repositorio a GitHub o Drive, pega aquí tu enlace con permisos de lectura]*.

### Enlace al video
*[Pendiente: pegar aquí el enlace de YouTube oculto/público o Google Drive con permiso de visualización tras grabar los 150 segundos]*.

---

## 3. Lista de comprobación previa al envío (8 verificaciones del aula)

- [ ] El video es individual y dura máximo 2 minutos y 30 segundos (150 s).
- [x] Explico el problema y las decisiones técnicas.
- [x] Muestro el funcionamiento real de mi desarrollo (`Streamlit` + `Ollama` + `LangGraph`).
- [x] Presento las tres situaciones de prueba (resolución, flujo documental/herramientas y límite/abstención).
- [x] Explico resultados reales, limitaciones y controles de seguridad.
- [x] No expongo claves, datos personales ni información sensible.
- [ ] El enlace del video es accesible para el evaluador (verificar en ventana de incógnito).
- [x] Adjunto la ficha técnica y el desarrollo técnico accesible.

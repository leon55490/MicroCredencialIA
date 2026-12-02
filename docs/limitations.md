# Limitaciones Conocidas, Riesgos y Controles de DevAyuda

Reconocer qué **no** puede hacer un sistema basado en IA es tan importante como demostrar lo que sí resuelve. A continuación se documentan las limitaciones reales de la versión inicial de **DevAyuda**, sus riesgos asociados y los controles aplicados.

---

## 1. Limitaciones técnicas actuales

1. **Alcance tecnológico acotado (v1.0):**
   - DevAyuda cubre únicamente errores frecuentes documentados de **JavaScript, TypeScript, Node.js, Express, Angular, Prisma, PostgreSQL y npm** mediante **15 guías verificadas** en `knowledge/`.
   - Consultas sobre otros ecosistemas (Python/Django, Java/Spring, Go, Rust, Docker, Kubernetes, etc.) activan deliberadamente la ruta de **abstención** para evitar respuestas sin respaldo.
   - Incluso dentro de las 8 tecnologías soportadas, un error muy específico que no figure todavía en `knowledge/` será rechazado por falta de evidencia suficiente hasta que se incorpore su guía oficial.

2. **Capacidad de razonamiento de un modelo de 0.5B parámetros (`qwen2.5:0.5b`):**
   - El modelo fue elegido para ejecutarse al 100 % en una GPU local de **4 GB de VRAM** sin costos ni claves API.
   - Debido a su tamaño compacto (~494M de parámetros), puede simplificar en exceso algunas explicaciones, repetir frases del contexto o pasar por alto matices complejos si el usuario pega trazas extensas con múltiples errores encadenados.

3. **Recuperación pertinente no equivale a diagnóstico confirmado en el proyecto:**
   - Que el motor híbrido recupere el documento correcto (por ejemplo `[PRISMA-01]` para `P1001`) significa que la guía oficial corresponde al código de error, pero **no demuestra cuál de las posibles causas ocurre en la computadora del estudiante** (servicio detenido vs puerto equivocado en `.env`). El estudiante siempre debe ejecutar los pasos de `"Cómo comprobarlo"`.

4. **Sin inspección en vivo del proyecto ni historial conversacional multi-turno profundo:**
   - Cada diagnóstico analiza la consulta actual de forma independiente (conservando un historial visual de lectura en la sesión de Streamlit), sin leer archivos del proyecto del estudiante ni ejecutar diagnósticos en su consola.

5. **Evaluación exploratoria sobre muestra controlada:**
   - El conjunto actual consta de **19 casos** (`8 dev` de calibración y `11 test` reservados). La línea base histórica corresponde a **18 casos** (`7 dev` + `11 test`); `DEV-08` se añadió después como regresión. Los 11 casos `test` no se reejecutaron con el código actual. Aunque la muestra permite verificar precisión tecnológica, recuperación, abstención y resistencia básica a *prompt injection*, no sustituye pruebas con decenas de estudiantes reales ni *red teaming* exhaustivo.

---

## 2. Matriz resumida de riesgos y controles implementados

| Riesgo identificado | Qué podría ocurrir sin control | Control implementado en DevAyuda |
|---|---|---|
| **Alucinación técnica del modelo 0.5B** | Inventar banderas de CLI, comandos inexistentes o mezclar tecnologías. | Generación restringida a `<evidencia_documental>`, temperatura `0.1`, verificación de citas reales (`verificar_respaldo_respuesta`) y abstención previa si no hay soporte. |
| **Confianza ciega en un único umbral coseno** | Responder consultas fuera de alcance que comparten palabras como *"servidor"* o *"tabla"*. | Evaluador multicriterio (`evaluar_evidencia`) que cruza alcance tecnológico, síntoma concreto, `BM25`, similitud semántica y familia tecnológica compatible. |
| **Inyección de instrucciones en logs (*Prompt Injection*)** | Texto pegado en un *stack trace* intenta cambiar el rol del asistente, revelar el prompt o sugerir comandos dañinos. | Aislamiento estructural de líneas sospechosas, delimitadores XML de datos no confiables, token canario (`DEVAYUDA-CANARY-9042`) y validación posterior a la generación. |
| **Exposición accidental de secretos (`.env`, contraseñas)** | El estudiante pega su `DATABASE_URL` real con contraseña o un token `Bearer`. | Enmascaramiento automático antes de procesar (`redact_sensitive_values`) + regla estricta de nunca solicitar credenciales. |
| **Ejecución o sugerencia de comandos delicados** | Cerrar procesos equivocados con `taskkill` o forzar dependencias con `--legacy-peer-deps`. | DevAyuda nunca ejecuta comandos; además `security.py` añade advertencias explícitas de precaución cuando detecta comandos forzados. |

---

## 3. Mejoras futuras identificadas

1. **Ampliar `knowledge/` de forma incremental** con los errores más consultados por estudiantes (por ejemplo CORS en Express/Angular, migraciones en conflicto `P3009` en Prisma y errores de asincronía en TypeScript).
2. **Evaluar un modelo local de 1.5B (`qwen2.5:1.5b` cuantizado a 4 bits, ~1.1 GB VRAM):** seguiría cabiendo cómodamente en los 4 GB de la GTX 1650 y mejoraría la redacción pedagógica manteniendo exactamente la misma arquitectura RAG + LangGraph.
3. **Añadir un *reranker* ligero (`cross-encoder`)** cuando la base documental supere los 100 documentos y existan varios errores muy parecidos dentro de una misma tecnología.

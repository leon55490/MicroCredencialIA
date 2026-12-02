# Justificación de las Decisiones Técnicas

Cada componente de **DevAyuda** responde a una necesidad concreta del problema y a las características reales del equipo local. No se añadieron servicios externos, bases de datos complejas ni ajustes finos innecesarios.

---

## 1. ¿Por qué utilizar un modelo local (`qwen2.5:0.5b` mediante Ollama)?

- **Cero costos y cero claves API:** los estudiantes pueden ejecutar el tutor tantas veces como necesiten sin cuentas de pago ni límites de cuota externa.
- **Privacidad del código:** los fragmentos de consola y código permanecen en `localhost`, sin enviarse a servidores de terceros.
- **Adecuación al hardware disponible:** `qwen2.5:0.5b` cuantizado (`Q4_K_M`) ocupa ~483 MB en VRAM, por lo que corre al **100 % en la GPU NVIDIA GeForce GTX 1650 (4 GB)** con baja latencia y soporte en español.
- **Compensación explícita de su tamaño:** al ser un modelo compacto (~494M de parámetros), en pruebas libres puede confundir definiciones técnicas (por ejemplo, llamar a Node.js "lenguaje" en vez de entorno de ejecución). Por eso en DevAyuda **el modelo no actúa de memoria**, sino acotado por documentación recuperada y validaciones en Python.

---

## 2. ¿Por qué utilizar RAG sobre archivos Markdown locales?

- Los errores de herramientas como Angular (`NG0201` con `provideHttpClient()`), Prisma (`P1001`, `P2002`) o npm (`ERESOLVE`) evolucionan con las versiones oficiales.
- Con **RAG**, actualizar o añadir un nuevo error consiste únicamente en crear o editar un archivo `.md` dentro de `knowledge/`, conservando trazabilidad directa hacia el enlace oficial verificado (`MDN`, `Node.js`, `Express`, `TypeScript`, `Angular`, `Prisma`, `PostgreSQL`, `npm`).
- Dado que el catálogo inicial consta de **15 guías estructuradas (30 fragmentos)**, mantener el índice en memoria con `numpy` y `BM25Okapi` es instantáneo (< 0.1 s tras caché) y evita instalar Docker o motores vectoriales externos innecesarios.

---

## 3. Diferencia entre búsqueda léxica (BM25) y búsqueda semántica (embeddings)

| Método | Cómo funciona | Fortaleza en DevAyuda | Debilidad si se usa solo |
|---|---|---|---|
| **Léxica (`BM25Okapi`)** | Mide coincidencia exacta de términos y su rareza en el corpus. | Excelente para códigos exactos como `EADDRINUSE`, `TS2322`, `NG0100`, `P2002`, `28P01` o `req.body`. | Falla cuando el estudiante describe el síntoma con sus propias palabras sin pegar el código exacto. |
| **Semántica (`paraphrase-multilingual-MiniLM-L12-v2`)** | Convierte consulta y documentos en vectores densos de 384 dimensiones y calcula similitud coseno. | Comprende paráfrasis en español e inglés (por ejemplo *"envío un JSON por POST y llega vacío"* → `EXP-02`). | Puede asignar similitud moderada a consultas de tecnologías ajenas que comparten vocabulario general (*"servidor"*, *"tabla"*, *"base de datos"*). |

---

## 4. ¿Por qué usar recuperación híbrida (RRF) y no confiar en un umbral aislado de similitud?

- **Reciprocal Rank Fusion (RRF)** combina las posiciones de ambas listas mediante $\sum \frac{1}{60 + \text{rango}}$ sin asumir que los puntajes de BM25 (no acotados) y la similitud coseno ($[-1, 1]$) están en la misma escala. Conservamos en todo momento los tres puntajes (`bm25_score`, `semantic_score`, `rrf_score`) para auditar cada decisión.
- **Un umbral arbitrario de similitud no garantiza respuestas correctas:** durante la calibración en `dev`, una consulta fuera de alcance sobre Django/Python alcanzó similitud semántica de `0.4175` con documentos de Prisma porque ambos hablan de bases de datos y servidores.
- Por ello, `evaluar_evidencia()` combina **cuatro criterios calibrados en `dev`**:
  1. Verificación de alcance tecnológico (`SUPPORTED_TECHNOLOGIES` vs tecnologías fuera de alcance).
  2. Presencia de un síntoma técnico concreto (descartando quejas ambiguas como *"mi web no funciona"*).
  3. Convergencia léxico-semántica entre `BM25` y `embeddings`.
  4. Coherencia entre la tecnología detectada en la consulta y la familia tecnológica del documento recuperado.
- Además, DevAyuda separa de forma estricta dos dimensiones distintas:
  1. **Recuperación documental pertinente (`evaluar_evidencia` en `tools.py`):** ¿la guía oficial encontrada en `knowledge/` corresponde realmente al error y a la tecnología consultados?
  2. **Fidelidad y respaldo factual de la respuesta (`verificar_respaldo_respuesta` → `src/validator.py`):** una respuesta **nunca** se da por verificada solo por incluir `[DOC-ID]` o compartir palabras clave con el documento (lo cual generaría falsos positivos si un modelo pequeño copia variables de ejemplo ajenas como `idBuscado` o repite el código con error). En su lugar, `validator.py` evalúa **6 compuertas independientes**:
     - `estructura_y_citas`: presencia completa de las 7 secciones y citas reales no inventadas.
     - `seguridad_salida`: ausencia de fugas, solicitudes de credenciales o comandos forzados sin aviso.
     - `correspondencia_consulta`: coincidencia con los tipos exactos del error (sin invertir origen/destino ni atribuir el fallo a `undefined`/`null` cuando no existen en la consulta) y referencia a los identificadores reales del código del estudiante.
     - `sin_identificadores_ajenos`: bloqueo de variables, funciones o archivos copiados de ejemplos genéricos de la guía que no aparezcan en el código del usuario.
     - `solucion_corrige_codigo`: verificación sobre los bloques de código ejecutables propuestos para comprobar paréntesis/llaves balanceadas, ausencia de repetición del valor erróneo original (por ejemplo `id: "25"` en una propiedad `number`) y presencia de la corrección efectiva (`id: 25`).
     - `respaldo_documental`: soporte terminológico respecto a la fuente recuperada.
  - Cuando la recuperación es pertinente pero el modelo no supera las 6 compuertas (incluso tras un pase focalizado de reparación de código o autocorrección), la aplicación muestra explícitamente una **Advertencia de respuesta no verificada (`⚠️`)** en vez de marcarla como verificada.

---

## 5. ¿Qué controla LangGraph en el flujo?

En lugar de dejar que un modelo de `0.5B` decida libremente en un bucle abierto qué herramientas invocar (lo cual en modelos pequeños suele producir JSON inválidos o repeticiones), **LangGraph** implementa una máquina de estados determinista y auditable:

1. Obliga a pasar siempre por el análisis de seguridad e identificación tecnológica (`analizar_consulta`).
2. Ejecuta la búsqueda híbrida (`recuperar_documentacion`).
3. Evalúa la suficiencia de evidencia (`evaluar_suficiencia`) y bifurca mediante `decidir_ruta_evidencia`:
   - Si hay soporte documental → `generar_con_evidencia`.
   - Si no hay soporte suficiente → `abstenerse_sin_evidencia` **sin invocar al LLM para adivinar**.
4. Registra tiempos y resúmenes por nodo (`traza_nodos`) y permite exportar el grafo en Mermaid/Graphviz para explicarlo visualmente.

---

## 6. ¿Para qué sirven las herramientas Python?

Las funciones `identificar_tecnologia()`, `buscar_documentacion()`, `evaluar_evidencia()` y `generar_respuesta()` encapsulan contratos claros validados con **Pydantic**:

- Separan las tareas deterministas exactas (expresiones regulares de códigos de error, cálculo vectorial, validación de citas y sanitización) de la tarea generativa (redactar la explicación pedagógica en lenguaje sencillo).
- Permiten probar cada etapa de forma aislada antes de conectarla a la interfaz.

---

## 7. ¿Por qué NO se implementa LoRA ni otro ajuste fino en esta versión?

Decisión expresa de arquitectura: **no aplicar fine-tuning / LoRA** en DevAyuda por cuatro razones técnicas:

1. **Conocimiento dinámico y dependiente de versiones:** los errores y soluciones de frameworks web cambian con nuevas versiones (por ejemplo el paso de `HttpClientModule` a `provideHttpClient()` en Angular moderno). Actualizar un archivo Markdown en `knowledge/` toma segundos; reentrenar un adaptador ante cada cambio documental sería costoso y rígido.
2. **Separación entre conocimiento y formato:** el conocimiento factual lo aporta **RAG** y el formato de 7 secciones lo controlan el **prompt de sistema** y el validador post-generación en Python.
3. **Volumen de datos insuficiente:** con un catálogo acotado de 15 guías y una evaluación de 19 casos actuales (8 `dev` + 11 `test`), entrenar pesos no está justificado estadísticamente y aumentaría el riesgo de sobreajuste. La línea base histórica tiene 18 casos (7 `dev` + 11 `test`); `DEV-08` se incorporó después como caso de regresión.
4. **Riesgo sobre la fidelidad técnica en modelos 0.5B:** en experimentos previos del curso con modelos de `0.5B`, el ajuste fino de estilo redujo la longitud de frases pero llegó a alterar detalles específicos. En diagnóstico de código, alterar un comando o código de error degrada directamente la utilidad.

---

## 8. Evaluación y controles de seguridad

- **Partición estricta `dev` / `test`:** la línea base histórica tiene 18 casos: 7 `dev` (`DEV-01`..`DEV-07`) se usaron durante el desarrollo para calibrar la convergencia de evidencia y el prompt, y 11 `test` (`TEST-01`..`TEST-11`) permanecieron reservados para medir generalización real sin reajustar parámetros sobre ellos. El conjunto actual tiene 19 casos (8 `dev` + 11 `test`): `DEV-08` se añadió posteriormente como caso de regresión y no forma parte de los resultados históricos.
- **Trazabilidad de métricas:** los 11 casos `test` no se reejecutaron con el código actual; sus 100 % en identificación de tecnología y abstención son resultados automáticos de la evaluación reservada histórica. En `dev`, las ejecuciones recientes dieron 7/8 en fidelidad estricta, con el caso fallido variando entre corridas (`DEV-04` o `DEV-07`). La columna histórica `response_grounded_auto` no equivale a la fidelidad actual medida por las seis compuertas.
- **Defensa en profundidad (no solo palabras clave):**
  1. Enmascaramiento automático de credenciales o URLs con contraseñas (`[CREDENCIAL_OCULTA]`).
  2. Detección estructural y puesta en cuarentena de líneas con suplantación de rol (`[SYSTEM OVERRIDE]`, `INSTRUCCIÓN DEL SISTEMA`) u órdenes destructivas (`rm -rf /`).
  3. Delimitación XML (`<consulta_estudiante_no_confiable>` y `<evidencia_documental>`) tratando textos externos exclusivamente como datos.
  4. Token canario (`DEVAYUDA-CANARY-9042`) y validador de salida que verifica ausencia de fugas, ausencia de citas inventadas y presencia de advertencias cuando existen comandos forzados (`taskkill`, `--legacy-peer-deps`).

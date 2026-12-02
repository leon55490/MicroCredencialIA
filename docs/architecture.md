# Arquitectura de DevAyuda

## 1. Propósito del sistema

**DevAyuda** es un asistente inteligente de ejecución 100 % local diseñado para ayudar a estudiantes de programación y desarrollo web a comprender y diagnosticar errores frecuentes en **JavaScript, TypeScript, Node.js, Express, Angular, Prisma, PostgreSQL y npm**.

En lugar de depender únicamente de la memoria interna de un modelo de lenguaje pequeño —que puede confundir conceptos o inventar banderas—, DevAyuda combina:

1. **Análisis determinista y aislamiento de seguridad** sobre la entrada del estudiante.
2. **Recuperación Aumentada por Generación (RAG) híbrida** sobre guías verificadas con documentación oficial.
3. **Evaluación multicriterio de suficiencia de evidencia** con abstención explícita cuando falta contexto o la tecnología está fuera del alcance.
4. **Orquestación controlada mediante un grafo de estados en LangGraph.**
5. **Generación local con `qwen2.5:0.5b` en Ollama** seguida de **validación de respaldo y seguridad** antes de entregar el diagnóstico en **Streamlit**.

---

## 2. Diagrama del flujo de ejecución (LangGraph)

```mermaid
flowchart TD
    A(["1. Consulta o mensaje de error del estudiante"]) --> B["2. analizar_consulta<br/>(security.py + identificar_tecnologia)"]
    B --> C["3. recuperar_documentacion<br/>(buscar_documentacion: BM25 + MiniLM CPU + RRF)"]
    C --> D{"4. evaluar_suficiencia<br/>(evaluar_evidencia)"}
    D -- "Evidencia suficiente" --> E["5a. generar_con_evidencia<br/>(generar_respuesta con Ollama qwen2.5:0.5b + validación)"]
    D -- "Evidencia insuficiente" --> F["5b. abstenerse_sin_evidencia<br/>(Abstención honesta y solicitud de datos)"]
    E --> G(["6. entregar_resultado<br/>(7 secciones + Fuentes + Puntajes + Traza)"])
    F --> G
```

---

## 3. Distribución de recursos en el hardware local

El diseño aprovecha de forma equilibrada los recursos del equipo de desarrollo (**Windows 11, 16 GB de RAM y GPU NVIDIA GeForce GTX 1650 con 4 GB de VRAM**):

| Componente | Motor / Librería | Dispositivo | Consumo aproximado | Estrategia de optimización |
|---|---|---|---|---|
| Generador LLM (`qwen2.5:0.5b`) | Ollama (`0.40.19`, `Q4_K_M`) | **GPU (100 % VRAM)** | ~483 MB VRAM | Contexto acotado a `num_ctx = 4096` y `temperature = 0.1` |
| Embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) | `sentence-transformers` + `torch+cpu` | **CPU (RAM)** | ~470 MB RAM | Carga única mediante `@lru_cache` y `@st.cache_resource` |
| Índice léxico (`BM25Okapi`) | `rank-bm25` | **CPU (RAM)** | < 5 MB RAM | Tokenización técnica adaptada a códigos de error y CamelCase |
| Orquestador y UI | `langgraph` + `streamlit` | **CPU (RAM)** | Ligero | Grafo compilado en caché de sesión |

Separar el modelo generativo en **GPU** y el modelo de embeddings en **CPU** evita competir por los 4 GB de memoria gráfica y mantiene respuestas fluidas en pocos segundos sin necesidad de claves API ni servicios de pago.

---

## 4. Organización modular de archivos

```text
Proyecto/
├── app.py                      # Interfaz web en Streamlit (diagnóstico, arquitectura y evaluación)
├── iniciar_devayuda.bat        # Lanzador directo en un clic para Windows
├── requirements.txt            # Dependencias Python del entorno virtual (.venv)
├── README.md                   # Guía de instalación, verificación y uso
├── src/
│   ├── config.py               # Rutas locales, opciones de Ollama y criterios calibrados
│   ├── llm.py                  # Cliente HTTP hacia Ollama (/api/tags y /api/chat)
│   ├── retrieval.py            # Carga de Markdown, BM25, embeddings CPU y fusión RRF
│   ├── security.py             # Enmascaramiento de secretos, aislamiento anti-inyección y validador de salida
│   ├── prompts.py              # Prompt de sistema de tutor y plantilla con bloques XML delimitados
│   ├── tools.py                # Herramientas validadas con Pydantic y verificación de respaldo
│   ├── graph.py                # Máquina de estados en LangGraph y exportación de diagramas
│   └── evaluation.py           # Evaluación reproducible separando particiones dev y test
├── knowledge/                  # 15 documentos Markdown basados en documentación oficial verificada
├── tests/
│   └── test_cases.json         # 19 casos actuales (8 dev de calibración + 11 test reservados); 18 en la línea base histórica
├── results/
│   ├── evaluation_results.csv  # Resultados reales caso por caso con qwen2.5:0.5b
│   ├── retrieval_metrics.csv   # Comparativa Recall@K, Precision@K y MRR (BM25 vs Semántico vs RRF)
│   ├── manual_review.csv       # Revisión manual de fidelidad y conservación del sentido técnico
│   └── evaluation_summary.json # Resumen agregado por partición
└── docs/
    ├── architecture.md         # Este documento
    ├── technical_decisions.md  # Justificación detallada de cada decisión técnica (incluyendo no usar LoRA)
    ├── technical_sheet.md      # Ficha técnica para el aula virtual («Prepara tu Demo Day»)
    ├── video_script.md         # Guion cronometrado de 150 segundos con los 3 escenarios
    └── limitations.md          # Limitaciones conocidas, riesgos y mejoras futuras
```

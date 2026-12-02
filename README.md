# 🛠️ DevAyuda — Asistente Local de Diagnóstico para Desarrollo Web

**DevAyuda** es una aplicación local en Python diseñada como proyecto integrador final de la microcredencial en Inteligencia Artificial Generativa. Ayuda a estudiantes de programación y desarrollo web a comprender mensajes de error de consola, identificar la tecnología involucrada, revisar posibles causas documentadas, comprobar el origen del fallo paso a paso y reconocer explícitamente cuándo la evidencia disponible no es suficiente.

---

## 1. Alcance tecnológico (v1.0)

Esta primera versión está enfocada de forma deliberada en errores frecuentes respaldados por documentación oficial verificada de:

- **JavaScript** y **TypeScript**
- **Node.js** y **Express**
- **Angular**
- **Prisma** y **PostgreSQL**
- **npm**

Cuando recibe consultas ambiguas sin contexto técnico o errores de tecnologías fuera de este alcance (por ejemplo Python/Django o Kubernetes), DevAyuda **se abstiene de inventar** y solicita información adicional o informa su límite de cobertura.

---

## 2. Arquitectura tecnológica

| Componente | Tecnología utilizada | Propósito |
|---|---|---|
| Lenguaje y entorno | Python `3.12` (`.venv` aislado) | Ejecución local limpia sin alterar paquetes globales |
| Interfaz de usuario | `Streamlit` (`app.py`) | Diagnóstico por secciones, puntajes de fuentes, historial y visualización del grafo |
| Modelo generativo | `qwen2.5:0.5b` vía **Ollama** (`GPU`) | Redacción pedagógica local en español sin claves API ni costos externos |
| Embeddings | `paraphrase-multilingual-MiniLM-L12-v2` (`CPU`) | Búsqueda semántica en RAM para no competir por los 4 GB de VRAM con Ollama |
| Recuperación RAG | `BM25Okapi` + similitud coseno + **RRF** | Combina exactitud en códigos de error (`EADDRINUSE`, `P1001`, `NG0201`) con comprensión de paráfrasis |
| Orquestación | `LangGraph` (`StateGraph`) | Flujo controlado de 6 nodos con compuerta condicional de evidencia |
| Herramientas y seguridad | Funciones Python + `Pydantic` | Identificación tecnológica, evaluación multicriterio, enmascaramiento de secretos y validación de citas |

---

## 3. Requisitos previos

1. **Windows 10/11** con **Python 3.12** disponible en el lanzador `py` (`py -3.12 --version`).
2. **Ollama** instalado y en ejecución local (`http://localhost:11434`) con el modelo descargado:
   ```powershell
   ollama list
   # Si no aparece qwen2.5:0.5b:
   ollama pull qwen2.5:0.5b
   ```

---

## 4. Instalación y ejecución paso a paso

Abre PowerShell dentro de la carpeta `Proyecto/`:

### Opción A · Inicio rápido (si `.venv` ya está creado)

Haz doble clic en `iniciar_devayuda.bat` o ejecuta:

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```

La interfaz se abrirá en `http://localhost:8501`.

### Opción B · Instalación desde cero del entorno virtual

```powershell
# 1. Crear entorno virtual con Python 3.12
py -3.12 -m venv .venv

# 2. Instalar PyTorch ligero para CPU (embeddings en RAM)
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu

# 3. Instalar dependencias de DevAyuda
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 4. Iniciar la aplicación Streamlit
.\.venv\Scripts\streamlit.exe run app.py
```

---

## 5. Ejecutar el conjunto de evaluación

Para reproducir las métricas de recuperación (`Recall@K`, `Precision@K`, `MRR`) y la evaluación extremo a extremo sobre los **19 casos actuales** (8 `dev` y 11 `test` reservados); los 18 casos de la línea base original corresponden a los resultados históricos registrados y `DEV-08` se incorporó después como caso de regresión:

```powershell
.\.venv\Scripts\python.exe -m src.evaluation
```

Los resultados reales se guardan en:
- `results/retrieval_metrics.csv`
- `results/evaluation_results.csv`
- `results/evaluation_summary.json`
- `results/manual_review.csv`

---

## 6. Documentación del proyecto y Demo Day

- [docs/architecture.md](docs/architecture.md) — Diseño de componentes, diagrama LangGraph y reparto GPU/CPU.
- [docs/technical_decisions.md](docs/technical_decisions.md) — Justificación técnica de cada elección (incluyendo por qué no se usa LoRA).
- [docs/limitations.md](docs/limitations.md) — Limitaciones conocidas, matriz de riesgos y mejoras futuras.
- [docs/technical_sheet.md](docs/technical_sheet.md) — Ficha técnica completa lista para «Prepara tu Demo Day».
- [docs/video_script.md](docs/video_script.md) — Guion cronometrado de 150 segundos con los tres escenarios reales de demostración.

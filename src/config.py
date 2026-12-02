"""Configuración centralizada de DevAyuda.

Mantiene todas las rutas locales, los parámetros del modelo en Ollama,
la configuración de embeddings en CPU y los criterios calibrados de evidencia.
"""

import os
from pathlib import Path

# Desactiva avisos de symlinks de Hugging Face en Windows sin modo desarrollador
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

# Rutas del proyecto (todo vive dentro de Proyecto/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"
TESTS_DIR = PROJECT_ROOT / "tests"
RESULTS_DIR = PROJECT_ROOT / "results"
DOCS_DIR = PROJECT_ROOT / "docs"

# Servicio local Ollama (ejecutándose en GPU NVIDIA GTX 1650)
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL = "qwen2.5:0.5b"
OLLAMA_TIMEOUT_SECONDS = 90

# Opciones de generación conservadoras para priorizar fidelidad técnica y reproducibilidad
OLLAMA_OPTIONS = {
    "temperature": 0.1,
    "top_p": 0.9,
    "num_ctx": 4096,
    "num_predict": 600,
    "seed": 42,
}

# Modelo de embeddings multilingüe ejecutado estrictamente en CPU (RAM)
# para no competir por los 4 GB de VRAM con Ollama.
EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DEVICE = "cpu"

# Alcance explícito de la primera versión de DevAyuda
SUPPORTED_TECHNOLOGIES = [
    "JavaScript",
    "TypeScript",
    "Node.js",
    "Express",
    "Angular",
    "Prisma",
    "PostgreSQL",
    "npm",
]

# Tecnologías frecuentes fuera del alcance inicial (para mensajes de abstención claros)
KNOWN_OUT_OF_SCOPE_TECHS = {
    "python": "Python",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "java": "Java",
    "spring": "Spring Boot",
    "c#": "C# / .NET",
    "dotnet": ".NET",
    "php": "PHP / Laravel",
    "laravel": "Laravel",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "rust": "Rust",
    "golang": "Go",
    "react native": "React Native",
    "flutter": "Flutter",
}

# Parámetros de recuperación híbrida (BM25 + Semántica + RRF)
RRF_K = 60
TOP_K_CANDIDATES = 8
TOP_K_FINAL = 3

# Criterios multicapa de suficiencia de evidencia (calibrados con casos de desarrollo,
# nunca basados en un único umbral ciego de similitud):
# 1. El mejor candidato debe tener respaldo léxico o semántico mínimo y coincidencia
#    coherente con la tecnología o síntomas observados.
MIN_SEMANTIC_SCORE_STRONG = 0.46
MIN_SEMANTIC_SCORE_WITH_LEXICAL = 0.34
MIN_BM25_SCORE_ACTIVE = 1.20
MIN_RRF_SCORE = 0.020
MIN_QUERY_MEANINGFUL_CHARS = 12

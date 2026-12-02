"""Motor de gestión del conocimiento y recuperación híbrida (RAG) para DevAyuda.

Implementa:
1. Carga y fragmentación estructural de documentos Markdown en `knowledge/`.
2. Tokenización técnica adaptada a mensajes de error y stack traces (BM25).
3. Embeddings multilingües en CPU (`paraphrase-multilingual-MiniLM-L12-v2`) con caché en memoria
   para no recargar el modelo ni competir por VRAM con Ollama.
4. Fusión híbrida Reciprocal Rank Fusion (RRF) conservando las puntuaciones individuales
   (`bm25_score`, `bm25_rank`, `semantic_score`, `semantic_rank`, `rrf_score`).
"""

from __future__ import annotations

import functools
import re
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from src.config import (
    EMBEDDING_DEVICE,
    EMBEDDING_MODEL_NAME,
    KNOWLEDGE_DIR,
    RRF_K,
    TOP_K_CANDIDATES,
    TOP_K_FINAL,
)

SPANISH_STOPWORDS = {
    "de", "la", "que", "el", "en", "y", "a", "los", "del", "se", "las", "por",
    "un", "para", "con", "no", "una", "su", "al", "lo", "como", "mas", "pero",
    "sus", "le", "ya", "o", "este", "si", "porque", "esta", "entre", "cuando",
    "muy", "sin", "sobre", "tambien", "me", "hasta", "hay", "donde", "quien",
    "desde", "todo", "nos", "durante", "todos", "uno", "les", "ni", "contra",
    "otros", "ese", "eso", "ante", "ellos", "e", "esto", "mi", "antes", "algunos",
    "que", "como", "cual", "puedo", "sale", "aparece", "tengo", "hacer", "ayuda",
}


@dataclass
class KnowledgeChunk:
    """Unidad recuperable con metadatos completos de trazabilidad."""

    chunk_id: str
    doc_id: str
    titulo: str
    tecnologia: str
    bloque: str
    palabras_clave: str
    fuente_referencia: str
    enlace_oficial: str
    archivo: str
    texto: str
    documento_completo: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_text(text: str) -> str:
    """Normaliza espacios y representación Unicode conservando saltos de línea."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def tokenize_technical(text: str) -> list[str]:
    """Tokeniza preservando códigos técnicos (TS2322, P1001, EADDRINUSE, req.body) y dividiendo CamelCase."""
    norm = unicodedata.normalize("NFKD", text)
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    # Añade separación suave en CamelCase además del token original
    camel_split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", norm)
    combined = f"{norm} {camel_split}".lower()
    raw_tokens = re.findall(r"[a-z0-9_@#.-]{2,}", combined)
    tokens: list[str] = []
    for tok in raw_tokens:
        clean = tok.strip(".-_")
        if len(clean) < 2 or clean in SPANISH_STOPWORDS:
            continue
        tokens.append(clean)
        # También indexa sub-partes separadas por punto o guion (ej. req.body -> req, body)
        if "." in clean or "-" in clean or "_" in clean:
            for sub in re.split(r"[._-]+", clean):
                if len(sub) >= 2 and sub not in SPANISH_STOPWORDS:
                    tokens.append(sub)
    return tokens


def _parse_frontmatter(raw_md: str) -> tuple[dict[str, str], str]:
    """Extrae metadatos YAML sencillos del encabezado `--- ... ---`."""
    meta: dict[str, str] = {}
    body = raw_md
    if raw_md.startswith("---\n"):
        end_idx = raw_md.find("\n---\n", 4)
        if end_idx != -1:
            header = raw_md[4:end_idx]
            body = raw_md[end_idx + 5 :]
            for line in header.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, normalize_text(body)


def _extract_sections(body: str) -> dict[str, str]:
    """Separa un documento Markdown por sus encabezados de segundo nivel (`## ...`)."""
    sections: dict[str, list[str]] = {}
    current = "encabezado"
    sections[current] = []
    for line in body.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
        else:
            sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def load_knowledge_chunks(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[KnowledgeChunk]:
    """Carga los documentos Markdown y genera fragmentos estructurales complementarios.

    Cada documento produce dos fragmentos con sentido completo:
    - `diagnostico`: Descripción del problema + Síntomas + Causas posibles.
    - `solucion`: Procedimiento de diagnóstico + Soluciones + Fuente de referencia.
    """
    chunks: list[KnowledgeChunk] = []
    for md_path in sorted(knowledge_dir.glob("*.md")):
        raw = md_path.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(raw)
        sections = _extract_sections(body)

        doc_id = meta.get("id", md_path.stem)
        titulo = meta.get("titulo", doc_id)
        tecnologia = meta.get("tecnologia", "General")
        palabras_clave = meta.get("palabras_clave", "")
        fuente_referencia = meta.get("fuente_referencia", "")
        enlace_oficial = meta.get("enlace_oficial", "")

        header_prefix = (
            f"[{doc_id}] {titulo} (Tecnología: {tecnologia})\n"
            f"Palabras clave: {palabras_clave}\n"
        )

        diag_parts = [
            f"## {sec}\n{sections[sec]}"
            for sec in ("Descripción del problema", "Síntomas", "Causas posibles")
            if sec in sections
        ]
        sol_parts = [
            f"## {sec}\n{sections[sec]}"
            for sec in ("Procedimiento de diagnóstico", "Soluciones", "Fuente de referencia")
            if sec in sections
        ]

        chunks.append(
            KnowledgeChunk(
                chunk_id=f"{doc_id}#diagnostico",
                doc_id=doc_id,
                titulo=titulo,
                tecnologia=tecnologia,
                bloque="Diagnóstico y causas",
                palabras_clave=palabras_clave,
                fuente_referencia=fuente_referencia,
                enlace_oficial=enlace_oficial,
                archivo=md_path.name,
                texto=header_prefix + "\n\n".join(diag_parts),
                documento_completo=body,
            )
        )
        chunks.append(
            KnowledgeChunk(
                chunk_id=f"{doc_id}#solucion",
                doc_id=doc_id,
                titulo=titulo,
                tecnologia=tecnologia,
                bloque="Procedimiento y soluciones",
                palabras_clave=palabras_clave,
                fuente_referencia=fuente_referencia,
                enlace_oficial=enlace_oficial,
                archivo=md_path.name,
                texto=header_prefix + "\n\n".join(sol_parts),
                documento_completo=body,
            )
        )
    return chunks


@functools.lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """Carga una única vez el modelo de embeddings en CPU (caché de proceso)."""
    return SentenceTransformer(EMBEDDING_MODEL_NAME, device=EMBEDDING_DEVICE)


class HybridRetriever:
    """Índice local híbrido (BM25 + Embeddings normalizados + RRF)."""

    def __init__(self, knowledge_dir: Path = KNOWLEDGE_DIR, load_embeddings: bool = True) -> None:
        self.knowledge_dir = knowledge_dir
        self.chunks: list[KnowledgeChunk] = load_knowledge_chunks(knowledge_dir)
        self.tokenized_corpus: list[list[str]] = [
            tokenize_technical(c.texto) for c in self.chunks
        ]
        self.bm25 = BM25Okapi(self.tokenized_corpus)
        self.embeddings: np.ndarray | None = None
        if load_embeddings:
            self._ensure_embeddings()

    def _ensure_embeddings(self) -> np.ndarray:
        if self.embeddings is None:
            model = get_embedding_model()
            texts = [c.texto for c in self.chunks]
            self.embeddings = model.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        return self.embeddings

    def search_bm25(self, query: str, top_k: int = TOP_K_CANDIDATES) -> list[dict[str, Any]]:
        """Recuperación léxica pura con BM25."""
        q_tokens = tokenize_technical(query)
        scores = (
            self.bm25.get_scores(q_tokens)
            if q_tokens
            else np.zeros(len(self.chunks), dtype=float)
        )
        order = np.argsort(scores)[::-1][:top_k]
        results: list[dict[str, Any]] = []
        for rank_idx, idx in enumerate(order, start=1):
            chunk = self.chunks[int(idx)]
            results.append(
                {
                    **chunk.to_dict(),
                    "bm25_score": round(float(scores[int(idx)]), 4),
                    "bm25_rank": rank_idx,
                }
            )
        return results

    def search_semantic(self, query: str, top_k: int = TOP_K_CANDIDATES) -> list[dict[str, Any]]:
        """Recuperación semántica pura mediante similitud coseno en CPU."""
        emb_matrix = self._ensure_embeddings()
        model = get_embedding_model()
        q_vec = model.encode(
            [normalize_text(query)],
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )[0]
        sims = emb_matrix @ q_vec
        order = np.argsort(sims)[::-1][:top_k]
        results: list[dict[str, Any]] = []
        for rank_idx, idx in enumerate(order, start=1):
            chunk = self.chunks[int(idx)]
            results.append(
                {
                    **chunk.to_dict(),
                    "semantic_score": round(float(sims[int(idx)]), 4),
                    "semantic_rank": rank_idx,
                }
            )
        return results

    def search_hybrid(
        self,
        query: str,
        top_k: int = TOP_K_FINAL,
        detected_tech: str | None = None,
    ) -> list[dict[str, Any]]:
        """Combina BM25 + búsqueda semántica con Reciprocal Rank Fusion (RRF).

        Conserva las puntuaciones y posiciones de ambas estrategias y deduplica
        por documento cuando corresponde para entregar evidencia diversa y completa.
        """
        q_tokens = tokenize_technical(query)
        bm25_scores = (
            self.bm25.get_scores(q_tokens)
            if q_tokens
            else np.zeros(len(self.chunks), dtype=float)
        )
        bm25_order = np.argsort(bm25_scores)[::-1]
        bm25_ranks = {int(idx): rank for rank, idx in enumerate(bm25_order, start=1)}

        emb_matrix = self._ensure_embeddings()
        model = get_embedding_model()
        q_vec = model.encode(
            [normalize_text(query)],
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )[0]
        sem_scores = emb_matrix @ q_vec
        sem_order = np.argsort(sem_scores)[::-1]
        sem_ranks = {int(idx): rank for rank, idx in enumerate(sem_order, start=1)}

        candidates: list[dict[str, Any]] = []
        for idx, chunk in enumerate(self.chunks):
            b_score = float(bm25_scores[idx])
            s_score = float(sem_scores[idx])
            b_rank = bm25_ranks[idx]
            s_rank = sem_ranks[idx]

            # Solo suma la componente léxica a RRF cuando realmente hubo coincidencia BM25 (> 0)
            rrf_lex = (1.0 / (RRF_K + b_rank)) if b_score > 0.0 else 0.0
            rrf_sem = 1.0 / (RRF_K + s_rank)
            rrf_total = rrf_lex + rrf_sem

            tech_match = bool(
                detected_tech
                and detected_tech not in ("Desconocida", "Fuera de alcance")
                and chunk.tecnologia.lower() == detected_tech.lower()
            )
            # Pequeño desempate transparente cuando la tecnología identificada coincide
            if tech_match and (b_score > 0.0 or s_score >= 0.35):
                rrf_total += 0.0025

            candidates.append(
                {
                    **chunk.to_dict(),
                    "bm25_score": round(b_score, 4),
                    "bm25_rank": b_rank if b_score > 0.0 else None,
                    "semantic_score": round(s_score, 4),
                    "semantic_rank": s_rank,
                    "rrf_score": round(rrf_total, 5),
                    "tech_match": tech_match,
                }
            )

        candidates.sort(
            key=lambda item: (item["rrf_score"], item["semantic_score"], item["bm25_score"]),
            reverse=True,
        )

        # Selecciona hasta top_k documentos distintos conservando el mejor fragmento de cada uno
        # (y adjuntando el documento completo para que el generador tenga causas + pasos + solución).
        selected: list[dict[str, Any]] = []
        seen_docs: set[str] = set()
        for cand in candidates:
            if cand["doc_id"] in seen_docs:
                continue
            seen_docs.add(cand["doc_id"])
            selected.append(cand)
            if len(selected) >= top_k:
                break
        return selected


@functools.lru_cache(maxsize=1)
def get_retriever() -> HybridRetriever:
    """Devuelve una única instancia reutilizable del recuperador híbrido."""
    return HybridRetriever(KNOWLEDGE_DIR, load_embeddings=True)

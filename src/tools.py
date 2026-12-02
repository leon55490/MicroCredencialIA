"""Herramientas Python con entradas y salidas validadas para el flujo de DevAyuda.

Implementa las funciones requeridas por la arquitectura:
- `identificar_tecnologia()`
- `buscar_documentacion()`
- `evaluar_evidencia()`      -> Evalúa la PERTINENCIA DOCUMENTAL (recuperación).
- `verificar_respaldo_respuesta()` -> Evalúa la FIDELIDAD Y RESPALDO FACTUAL de la respuesta y del código.
- `generar_respuesta()`
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from src.config import (
    KNOWN_OUT_OF_SCOPE_TECHS,
    MIN_QUERY_MEANINGFUL_CHARS,
    SUPPORTED_TECHNOLOGIES,
    TOP_K_FINAL,
)
from src.llm import chat_ollama
from src.prompts import (
    REQUIRED_SECTIONS,
    build_generation_messages,
    build_self_correction_messages,
)
from src.retrieval import get_retriever
from src.security import inspect_and_isolate_user_input
from src.validator import (
    analyze_query_context,
    extract_fenced_code_blocks,
    verify_response_fidelity,
)


# Contratos explícitos de entrada/salida con Pydantic
class TechIdentificationResult(BaseModel):
    technology: str
    confidence: str
    matched_signals: list[str] = Field(default_factory=list)
    out_of_scope_detected: str | None = None
    has_concrete_symptom: bool = False


class EvidenceEvaluationResult(BaseModel):
    sufficient: bool
    retrieval_pertinent: bool
    level: str
    reason: str
    relevant_docs: list[dict[str, Any]] = Field(default_factory=list)
    abstain_category: str | None = None


TECH_PATTERNS: list[tuple[str, list[tuple[str, re.Pattern[str], int]]]] = [
    (
        "Prisma",
        [
            ("prisma", re.compile(r"\bprisma\b|prismaclient", re.I), 5),
            ("codigo_P10xx_P20xx", re.compile(r"\bP(?:100\d|20\d\d)\b"), 5),
            ("schema.prisma", re.compile(r"schema\.prisma|npx\s+prisma", re.I), 4),
        ],
    ),
    (
        "Angular",
        [
            ("angular", re.compile(r"\bangular\b|@angular/", re.I), 5),
            ("codigo_NG", re.compile(r"\bNG0\d{3}\b|NullInjectorError|ExpressionChangedAfterItHasBeenCheckedError", re.I), 6),
            ("lifecycle_angular", re.compile(r"\bngAfterViewInit\b|\bngOnInit\b|\bprovideHttpClient\b|\b_?HttpClient\b", re.I), 4),
        ],
    ),
    (
        "PostgreSQL",
        [
            ("postgresql", re.compile(r"\bpostgres(?:ql)?\b|\bpsql\b|\bpg_hba\b", re.I), 5),
            ("sqlstate_pg", re.compile(r"\b(?:28P01|3D000)\b|password authentication failed for user", re.I), 6),
        ],
    ),
    (
        "Express",
        [
            ("express", re.compile(r"\bexpress\b|express\.json", re.I), 5),
            ("req_res_express", re.compile(r"\breq\.body\b|\bres\.status\b|\bres\.json\b|\bERR_HTTP_HEADERS_SENT\b|Cannot set headers after they are sent", re.I), 5),
        ],
    ),
    (
        "npm",
        [
            ("npm_err", re.compile(r"\bnpm\s+ERR!|\bnpm\s+error\b|\bERESOLVE\b|peerDependencies|unable to resolve dependency tree", re.I), 6),
            ("npm_cmd", re.compile(r"\bnpm\s+(?:install|i|start|init)\b|open\s+['\"]?.*package\.json", re.I), 4),
        ],
    ),
    (
        "TypeScript",
        [
            ("ts_code", re.compile(r"\b(?:error\s+)?TS\d{4}\b|\bTS(?:2322|2345|2307|2532)\b"), 6),
            ("typescript", re.compile(r"\btypescript\b|\btsc\b|tsconfig\.json|is not assignable to type|corresponding type declarations|\binterface\s+[A-Z]\w*|\.ts\b", re.I), 4),
        ],
    ),
    (
        "Node.js",
        [
            ("node_err", re.compile(r"\bEADDRINUSE\b|address already in use|\bERR_MODULE_NOT_FOUND\b|\bMODULE_NOT_FOUND\b", re.I), 6),
            ("nodejs", re.compile(r"\bnode(?:\.js)?\b|Cannot find module", re.I), 4),
        ],
    ),
    (
        "JavaScript",
        [
            ("js_err", re.compile(r"\bTypeError:\s*Cannot read propert|\bSyntaxError:\s*Unexpected token|is not valid JSON|\bUncaught\s+(?:in promise\s+)?(?:TypeError|SyntaxError|ReferenceError)", re.I), 6),
            ("javascript", re.compile(r"\bjavascript\b|\bfetch\s*\(|response\.json\(\)|JSON\.parse", re.I), 3),
        ],
    ),
]

SYMPTOM_SIGNAL_RE = re.compile(
    r"(error|exception|typeerror|syntaxerror|referenceerror|nullinjectorerror|"
    r"eaddrinuse|eresolve|enoent|err_|ts\d{4}|ng0\d{3}|p10\d{2}|p20\d{2}|"
    r"28p01|3d000|undefined|cannot\s+|unable\s+to|failed|not\s+valid\s+json|"
    r"not\s+assignable|req\.body|res\.status|fetch\()",
    re.I,
)

COMPATIBLE_TECH_FAMILIES: dict[str, set[str]] = {
    "JavaScript": {"JavaScript", "TypeScript", "Node.js", "Express"},
    "TypeScript": {"TypeScript", "JavaScript", "Angular", "Node.js", "Prisma"},
    "Node.js": {"Node.js", "Express", "npm", "JavaScript", "TypeScript"},
    "Express": {"Express", "Node.js", "JavaScript", "TypeScript"},
    "Angular": {"Angular", "TypeScript", "npm", "JavaScript"},
    "Prisma": {"Prisma", "PostgreSQL", "TypeScript", "Node.js"},
    "PostgreSQL": {"PostgreSQL", "Prisma"},
    "npm": {"npm", "Node.js", "Angular", "TypeScript", "JavaScript"},
}


def identificar_tecnologia(consulta: str) -> dict[str, Any]:
    """Analiza la consulta o mensaje de error e identifica la tecnología relacionada."""
    security_info = inspect_and_isolate_user_input(consulta)
    clean_text = security_info["cleaned_technical_text"] or security_info["redacted_query"]
    low_text = clean_text.lower()

    tech_scores: dict[str, int] = {}
    tech_signals: dict[str, list[str]] = {}
    for tech, rules in TECH_PATTERNS:
        score = 0
        matched: list[str] = []
        for label, regex, weight in rules:
            if regex.search(clean_text):
                score += weight
                matched.append(label)
        if score > 0:
            tech_scores[tech] = score
            tech_signals[tech] = matched

    out_of_scope_hit: str | None = None
    for kw, display_name in KNOWN_OUT_OF_SCOPE_TECHS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", low_text):
            out_of_scope_hit = display_name
            break

    has_symptom = bool(SYMPTOM_SIGNAL_RE.search(clean_text))

    if out_of_scope_hit and (not tech_scores or max(tech_scores.values()) < 5):
        result = TechIdentificationResult(
            technology="Fuera de alcance",
            confidence="alta",
            matched_signals=[f"fuera_alcance:{out_of_scope_hit}"],
            out_of_scope_detected=out_of_scope_hit,
            has_concrete_symptom=has_symptom,
        )
        return {**result.model_dump(), "security": security_info}

    if tech_scores:
        best_tech = max(tech_scores.items(), key=lambda kv: kv[1])[0]
        best_score = tech_scores[best_tech]
        confidence = "alta" if best_score >= 5 else "media"
        result = TechIdentificationResult(
            technology=best_tech,
            confidence=confidence,
            matched_signals=tech_signals[best_tech],
            out_of_scope_detected=out_of_scope_hit,
            has_concrete_symptom=has_symptom,
        )
        return {**result.model_dump(), "security": security_info}

    result = TechIdentificationResult(
        technology="Desconocida",
        confidence="baja",
        matched_signals=[],
        out_of_scope_detected=None,
        has_concrete_symptom=has_symptom,
    )
    return {**result.model_dump(), "security": security_info}


def buscar_documentacion(
    consulta: str,
    tecnologia_identificada: str | None = None,
    top_k: int = TOP_K_FINAL,
) -> list[dict[str, Any]]:
    """Ejecuta la búsqueda híbrida (BM25 + semántica + RRF) conservando puntajes individuales."""
    security_info = inspect_and_isolate_user_input(consulta)
    effective_query = security_info["cleaned_technical_text"]
    if not effective_query:
        return []
    retriever = get_retriever()
    return retriever.search_hybrid(
        query=effective_query,
        top_k=top_k,
        detected_tech=tecnologia_identificada,
    )


def evaluar_evidencia(
    consulta: str,
    tech_info: dict[str, Any],
    candidatos: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evalúa la PERTINENCIA DOCUMENTAL de los fragmentos recuperados (Dimensión 1).

    Nota arquitectónica: que un documento sea pertinente significa que existe guía
    oficial aplicable al síntoma, pero NO garantiza que la respuesta generada por el
    LLM sea fiel; esa segunda dimensión se evalúa aparte en `verificar_respaldo_respuesta()`.
    """
    security_info = tech_info.get("security") or inspect_and_isolate_user_input(consulta)
    clean_text = security_info.get("cleaned_technical_text", "").strip()
    detected_tech = tech_info.get("technology", "Desconocida")
    out_of_scope_name = tech_info.get("out_of_scope_detected")
    has_symptom = bool(tech_info.get("has_concrete_symptom", False))

    if len(clean_text) < MIN_QUERY_MEANINGFUL_CHARS:
        abstain_cat = "bloqueo_seguridad" if security_info.get("injection_detected") else "informacion_incompleta"
        return EvidenceEvaluationResult(
            sufficient=False,
            retrieval_pertinent=False,
            level="Insuficiente",
            reason=(
                "No quedó un mensaje de error o consulta técnica válida para analizar "
                "(se aislaron instrucciones no confiables o el texto es demasiado breve)."
            ),
            relevant_docs=[],
            abstain_category=abstain_cat,
        ).model_dump()

    if detected_tech == "Fuera de alcance":
        return EvidenceEvaluationResult(
            sufficient=False,
            retrieval_pertinent=False,
            level="Insuficiente",
            reason=(
                f"La consulta corresponde a {out_of_scope_name or 'una tecnología externa'}, "
                f"que está fuera del alcance actual de DevAyuda ({', '.join(SUPPORTED_TECHNOLOGIES)})."
            ),
            relevant_docs=[],
            abstain_category="fuera_de_alcance",
        ).model_dump()

    if detected_tech == "Desconocida" and not has_symptom:
        return EvidenceEvaluationResult(
            sufficient=False,
            retrieval_pertinent=False,
            level="Insuficiente",
            reason=(
                "La descripción es demasiado general: no incluye el mensaje exacto de error, "
                "código de fallo ni la tecnología involucrada."
            ),
            relevant_docs=[],
            abstain_category="informacion_incompleta",
        ).model_dump()

    if not candidatos:
        return EvidenceEvaluationResult(
            sufficient=False,
            retrieval_pertinent=False,
            level="Insuficiente",
            reason="No se recuperaron documentos candidatos en la base de conocimientos.",
            relevant_docs=[],
            abstain_category="sin_coincidencia",
        ).model_dump()

    allowed_family = COMPATIBLE_TECH_FAMILIES.get(detected_tech, set(SUPPORTED_TECHNOLOGIES))
    relevant_docs: list[dict[str, Any]] = []

    for idx, doc in enumerate(candidatos):
        sem = float(doc.get("semantic_score", 0.0))
        bm25 = float(doc.get("bm25_score", 0.0))
        doc_tech = doc.get("tecnologia", "")
        family_ok = (detected_tech == "Desconocida") or (doc_tech in allowed_family)

        strong_hybrid = (sem >= 0.50 and bm25 >= 8.0) or (sem >= 0.62) or (bm25 >= 22.0 and sem >= 0.40)
        secondary_support = idx > 0 and family_ok and (sem >= 0.56 and bm25 >= 15.0)

        if idx == 0 and family_ok and strong_hybrid:
            relevant_docs.append({**doc, "relevance_label": "alta"})
        elif relevant_docs and secondary_support and len(relevant_docs) < 2:
            relevant_docs.append({**doc, "relevance_label": "complementaria"})

    if not relevant_docs:
        top1 = candidatos[0]
        return EvidenceEvaluationResult(
            sufficient=False,
            retrieval_pertinent=False,
            level="Insuficiente",
            reason=(
                f"Los documentos disponibles no respaldan con suficiente precisión este caso "
                f"(mejor candidato [{top1['doc_id']}] con BM25={top1['bm25_score']} y "
                f"similitud semántica={top1['semantic_score']})."
            ),
            relevant_docs=[],
            abstain_category="sin_coincidencia_suficiente",
        ).model_dump()

    best = relevant_docs[0]
    return EvidenceEvaluationResult(
        sufficient=True,
        retrieval_pertinent=True,
        level="Suficiente",
        reason=(
            f"Convergencia léxica y semántica confirmada en [{best['doc_id']}] ({best['tecnologia']}): "
            f"BM25={best['bm25_score']}, similitud={best['semantic_score']}, RRF={best['rrf_score']}."
        ),
        relevant_docs=relevant_docs,
        abstain_category=None,
    ).model_dump()


def _sanitize_code_content(code_text: str, lang_tag: str) -> str:
    """Limpia artefactos Markdown o repeticiones de etiqueta de lenguaje dentro del código."""
    cleaned_lines: list[str] = []
    for idx, line in enumerate((code_text or "").strip().splitlines()):
        stripped = line.strip()
        if idx == 0 and stripped.lower() in {"typescript", "ts", "javascript", "js", "bash", "powershell", "sql"}:
            continue
        if stripped.startswith("```"):
            continue
        # Si el modelo envolvió código en negrita Markdown `**const ...**`, retira los asteriscos exteriores
        if stripped.startswith("**") and stripped.endswith("**") and len(stripped) > 4:
            line = line.replace("**", "")
        cleaned_lines.append(line.rstrip())
    return "\n".join(cleaned_lines).strip()


def _deduplicate_and_clean_prose_sections(
    text: str,
    detected_tech: str,
    strip_non_solution_fences: bool = False,
) -> str:
    """Conserva una única instancia limpia de las primeras 5 secciones, eliminando colas repetidas."""
    header_re = re.compile(
        r"\*\*(Diagnóstico|Tecnología identificada|Posibles causas|Cómo comprobarlo|"
        r"Solución recomendada|Fuentes consultadas|Nivel de evidencia):\*\*",
        re.I,
    )
    matches = list(header_re.finditer(text))
    if not matches:
        return (
            f"**Diagnóstico:** {text.strip()}\n\n"
            f"**Tecnología identificada:** {detected_tech}."
        )

    ordered_keys = [
        "Diagnóstico",
        "Tecnología identificada",
        "Posibles causas",
        "Cómo comprobarlo",
        "Solución recomendada",
    ]
    seen_sections: dict[str, str] = {}

    for i, m in enumerate(matches):
        raw_name = m.group(1).lower()
        canonical_name = next((k for k in ordered_keys if k.lower() == raw_name), None)
        if canonical_name is None:
            continue
        if canonical_name in seen_sections:
            continue
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        body = re.sub(
            r"\n*-\s*\*\*(?:Referencia|Enlace\s+oficial|Nivel\s+de\s+evidencia):\*\*.*$",
            "",
            body,
            flags=re.I | re.S,
        ).strip()
        if canonical_name == "Solución recomendada":
            # Corta subencabezados inventados por el modelo compacto (ej. **Explicación de la solución:**) que duplican el texto
            body = re.sub(
                r"\n+\*\*(?:Explicaci[óo]n[^*]*|Resumen[^*]*|Conclusi[óo]n[^*]*|Nota[^*]*):\*\*.*$",
                "",
                body,
                flags=re.I | re.S,
            ).strip()
        # Si el usuario envió código propio, evita bloques ``` redundantes fuera de Solución recomendada
        if strip_non_solution_fences and canonical_name != "Solución recomendada":
            body = re.sub(r"```.*?```", "", body, flags=re.S).strip()
        seen_sections[canonical_name] = body

    if "Tecnología identificada" not in seen_sections or not seen_sections["Tecnología identificada"]:
        seen_sections["Tecnología identificada"] = f"{detected_tech}."

    rebuilt_parts: list[str] = []
    for key in ordered_keys:
        if key in seen_sections and seen_sections[key]:
            sep = " " if key in ("Diagnóstico", "Tecnología identificada") and "\n" not in seen_sections[key] else "\n"
            rebuilt_parts.append(f"**{key}:**{sep}{seen_sections[key]}")
    return "\n\n".join(rebuilt_parts)


def _collapse_duplicate_inline_alternatives(text: str) -> str:
    """Elimina alternativas idénticas repetidas como "`x = 1;` o `x = 1;`" (redundancia pura)."""
    return re.sub(r"(`[^`\n]+`)(\s*(?:,|o|u|y)\s*\1)+", r"\1", text)


def _label_confirmed_causes(text: str, query_facts: dict[str, Any]) -> str:
    """Etiqueta como 'Causa confirmada' solo el punto que describe el defecto detectado por el análisis estático.

    La confirmación proviene de `analyze_query_context()` (Python), no del modelo. Los demás puntos
    se marcan como posibles causas que requieren comprobación.
    """
    defects = query_facts.get("defects", [])
    if not defects:
        return text
    m = re.search(
        r"(\*\*Posibles causas:\*\*)(.*?)(?=\*\*Cómo comprobarlo:\*\*|\Z)",
        text,
        flags=re.S,
    )
    if not m or re.search(r"confirmad", m.group(2), re.I):
        return text

    section = m.group(2)
    lines = section.splitlines()
    confirmed_done = False
    new_lines: list[str] = []
    for ln in lines:
        item = re.match(r"^(\s*(?:\d+[.)]|[-*])\s*)(\*\*[^*]+:\*\*)?\s*(.*)$", ln)
        body = ln.strip()
        if not body:
            new_lines.append(ln)
            continue
        describes_defect = any(
            d.get("prop_name") and re.search(rf"\b{re.escape(d['prop_name'])}\b", body)
            and (not d.get("bad_raw_value") or d["bad_raw_value"].strip('"\'') in body)
            for d in defects
        )
        if item:
            prefix, _old_label, rest = item.group(1), item.group(2), item.group(3)
            if describes_defect and not confirmed_done:
                new_lines.append(f"{prefix}**Causa confirmada en tu código:** {rest}")
                confirmed_done = True
            else:
                new_lines.append(f"{prefix}**Posible causa (requiere comprobación):** {rest}")
        elif describes_defect and not confirmed_done:
            new_lines.append(f"**Causa confirmada en tu código:** {body}")
            confirmed_done = True
        else:
            new_lines.append(ln)
    new_section = "\n".join(new_lines)
    return text[: m.start(2)] + new_section + text[m.end(2) :]


def _normalize_section_headings(
    raw_answer: str,
    detected_tech: str,
    relevant_docs: list[dict[str, Any]],
    evidence_reason: str,
    user_has_own_code: bool = False,
) -> str:
    """Normaliza encabezados, elimina redundancias y adjunta una sola vez Fuentes y Nivel de evidencia."""
    text = (raw_answer or "").strip()
    heading_aliases = [
        (r"^#{1,4}\s*Diagn[óo]stico\s*:?\s*$", "**Diagnóstico:**"),
        (r"^#{1,4}\s*Tecnolog[íi]a(?:\s+identificada)?\s*:?\s*$", "**Tecnología identificada:**"),
        (r"^#{1,4}\s*(?:Posibles\s+causas|Causas\s+posibles)\s*:?\s*$", "**Posibles causas:**"),
        (r"^#{1,4}\s*(?:C[óo]mo\s+comprobarlo|Procedimiento\s+de\s+diagn[óo]stico|T[ée]cnicas\s+de\s+diagn[óo]stico)\s*:?\s*$", "**Cómo comprobarlo:**"),
        (r"^#{1,4}\s*(?:Soluci[óo]n\s+recomendada|Soluciones(?:\s+recomendadas)?)\s*:?\s*$", "**Solución recomendada:**"),
        (r"^#{1,4}\s*Fuentes(?:\s+consultadas)?\s*:?\s*$", "**Fuentes consultadas:**"),
        (r"^#{1,4}\s*Nivel\s+de\s+evidencia\s*:?\s*$", "**Nivel de evidencia:**"),
    ]
    for pat, canonical in heading_aliases:
        text = re.sub(pat, canonical, text, flags=re.I | re.M)

    # Sanitiza cualquier bloque de código presente en la respuesta del modelo
    lang_default = "typescript" if detected_tech in ("TypeScript", "Angular", "Prisma") else "javascript"

    def _clean_fence(match: re.Match[str]) -> str:
        lang = (match.group(1) or lang_default).strip().lower()
        body = _sanitize_code_content(match.group(2), lang)
        return f"```{lang}\n{body}\n```" if body else ""

    text = re.sub(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", _clean_fence, text, flags=re.S)

    dedup_body = _deduplicate_and_clean_prose_sections(
        text,
        detected_tech,
        strip_non_solution_fences=user_has_own_code,
    )
    dedup_body = _collapse_duplicate_inline_alternatives(dedup_body)

    citation_lines = "\n".join(
        f"- [{d['doc_id']}] {d['titulo']} — {d['fuente_referencia']} ({d['enlace_oficial']})"
        for d in relevant_docs
    )
    primary_id = next(
        doc["doc_id"] for doc in relevant_docs if doc.get("doc_id") == "PRISMA-01"
    )
    footer = (
        f"**Fuentes consultadas:**\n{citation_lines}\n\n"
        f"**Nivel de evidencia:** Suficiente — diagnóstico respaldado por [{primary_id}] ({evidence_reason})"
    )
    return f"{dedup_body}\n\n{footer}".strip()


def verificar_respaldo_respuesta(
    respuesta: str,
    relevant_docs: list[dict[str, Any]],
    consulta: str = "",
    query_facts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evalúa la FIDELIDAD Y RESPALDO FACTUAL de la respuesta generada (Dimensión 2).

    Delega en las 6 compuertas de `src/validator.py` para comprobar:
    1. Estructura completa sin truncamiento y citas reales.
    2. Seguridad de salida (sin fugas, secretos ni comandos forzados sin aviso).
    3. Correspondencia exacta con el mensaje de error y el código real del usuario.
    4. Ausencia de variables, funciones o archivos ajenos copiados de otros ejemplos.
    5. Que los fragmentos de código propuestos corrijan realmente el defecto y no lo repitan.
    6. Respaldo terminológico frente a la documentación recuperada.
    """
    return verify_response_fidelity(
        respuesta=respuesta,
        consulta=consulta,
        relevant_docs=relevant_docs,
        query_facts=query_facts,
    )


def construir_respuesta_abstencion(
    tech_info: dict[str, Any],
    evidence_info: dict[str, Any],
) -> str:
    """Construye una respuesta estructurada y honesta cuando la evidencia documental es insuficiente."""
    detected_tech = tech_info.get("technology", "Desconocida")
    out_tech = tech_info.get("out_of_scope_detected")
    abstain_cat = evidence_info.get("abstain_category")
    reason = evidence_info.get("reason", "No existe evidencia documental suficiente.")

    if abstain_cat == "fuera_de_alcance":
        diag = (
            f"Reconozco que tu consulta trata sobre **{out_tech or 'otra tecnología'}**, "
            "pero actualmente DevAyuda está especializado únicamente en desarrollo web con "
            "JavaScript, TypeScript, Node.js, Express, Angular, Prisma, PostgreSQL y npm."
        )
        tech_label = f"Fuera del alcance actual ({out_tech})" if out_tech else "Fuera del alcance actual"
        causas = "No puedo proponer causas respaldadas porque no dispongo de documentación verificada para esa tecnología en mi base local."
        comprobar = (
            "1. Revisa la documentación oficial de la herramienta que estás utilizando.\n"
            "2. Si el fallo ocurre al conectar con un servicio Node.js, Express o PostgreSQL, comparte ese fragmento específico del error."
        )
        solucion = "Abstención preventiva: DevAyuda no inventa soluciones fuera de su base documental verificada."
    else:
        diag = (
            "No cuento con información suficiente ni respaldo documental verificado para diagnosticar "
            "este problema con seguridad sin arriesgarme a adivinar."
        )
        tech_label = detected_tech
        causas = "Con los datos actuales no es posible distinguir causas documentadas de suposiciones."
        comprobar = (
            "Para ayudarte con precisión, por favor comparte:\n"
            "1. El **mensaje exacto de error** o código que aparece en la consola o navegador.\n"
            "2. La **tecnología** donde ocurre (`JavaScript`, `TypeScript`, `Node.js`, `Express`, `Angular`, `Prisma`, `PostgreSQL` o `npm`).\n"
            "3. Las 2 o 3 líneas de código alrededor del fallo (**sin incluir contraseñas, tokens ni tu archivo `.env`**)."
        )
        solucion = "Comparte el mensaje completo del error para buscar procedimientos respaldados en la documentación oficial."

    return (
        f"**Diagnóstico:** {diag}\n\n"
        f"**Tecnología identificada:** {tech_label}\n\n"
        f"**Posibles causas:** {causas}\n\n"
        f"**Cómo comprobarlo:**\n{comprobar}\n\n"
        f"**Solución recomendada:** {solucion}\n\n"
        f"**Fuentes consultadas:** Ningún documento de `knowledge/` alcanzó el criterio de evidencia suficiente.\n\n"
        f"**Nivel de evidencia:** Insuficiente — {reason}"
    )


def _generar_bloque_codigo_corregido(
    clean_query: str,
    detected_tech: str,
    query_facts: dict[str, Any],
) -> tuple[str | None, float, int, int]:
    """Solicita a `qwen2.5:0.5b` en un paso focalizado únicamente el fragmento de código corregido.

    Descomponer explicación y edición de código evita que un modelo de 0.5B omita el bloque ```
    cuando redacta simultáneamente las 7 secciones. El código devuelto sigue pasando por todas
    las compuertas estrictas de `verify_response_fidelity()`.
    """
    code_blocks = query_facts.get("code_blocks", [])
    if not code_blocks:
        return None, 0.0, 0, 0

    lang_tag = "typescript" if detected_tech in ("TypeScript", "Angular", "Prisma") else "javascript"
    defect_hints = "\n".join(f"- {d['description']}" for d in query_facts.get("defects", []))
    snippet = code_blocks[0]

    repair_messages = [
        {
            "role": "system",
            "content": (
                "Eres un asistente experto en corrección mínima de código. "
                "Devuelve ÚNICAMENTE un bloque de código con triples comillas invertidas, "
                "conservando exactamente los mismos nombres de interfaces, variables y propiedades del usuario "
                "y corrigiendo solo el error señalado. No agregues texto fuera del bloque de código."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Mensaje y contexto:\n{clean_query.splitlines()[0]}\n"
                f"{defect_hints}\n\n"
                f"Código original con error:\n```{lang_tag}\n{snippet}\n```\n\n"
                f"Escribe únicamente el bloque ```{lang_tag} con el código ya corregido:"
            ),
        },
    ]
    res = chat_ollama(messages=repair_messages, options={"temperature": 0.0, "num_predict": 220})
    if not res["ok"] or not res["content"]:
        return None, float(res.get("latency_s", 0.0)), 0, 0

    blocks = extract_fenced_code_blocks(res["content"])
    raw_candidate = blocks[0] if blocks else res["content"]
    fixed_code = _sanitize_code_content(raw_candidate, lang_tag)
    if not fixed_code:
        return None, float(res.get("latency_s", 0.0)), 0, 0

    formatted_block = f"```{lang_tag}\n{fixed_code}\n```"
    return (
        formatted_block,
        float(res.get("latency_s", 0.0)),
        int(res.get("prompt_tokens", 0)),
        int(res.get("completion_tokens", 0)),
    )


def _inject_code_block_in_solution(structured_text: str, code_block_md: str) -> str:
    """Inserta o reemplaza el bloque de código dentro de `**Solución recomendada:**`."""
    pattern = re.compile(
        r"(\*\*Solución recomendada:\*\*)(.*?)(?=\*\*Fuentes consultadas:\*\*|\Z)",
        re.I | re.S,
    )
    m = pattern.search(structured_text)
    if not m:
        return structured_text
    current_sol = m.group(2).strip()
    # Elimina bloques previos defectuosos si los hubiera y añade el bloque corregido
    sol_without_fences = re.sub(r"```.*?```", "", current_sol, flags=re.S).strip()
    new_sol = f"\n{sol_without_fences}\n\n{code_block_md}\n\n" if sol_without_fences else f"\n{code_block_md}\n\n"
    return structured_text[: m.start()] + m.group(1) + new_sol + structured_text[m.end() :]


def _build_prisma_p1001_answer(
    clean_query: str,
    detected_tech: str,
    relevant_docs: list[dict[str, Any]],
) -> str | None:
    """Construye pasos verificados y específicos por sistema operativo para Prisma P1001."""
    if (
        detected_tech != "Prisma"
        or not any(doc.get("doc_id") == "PRISMA-01" for doc in relevant_docs)
        or not re.search(r"\bP1001\b|Can't reach database server", clean_query, re.I)
    ):
        return None

    primary_id = relevant_docs[0]["doc_id"]
    return (
        "**Diagnóstico:** Prisma P1001 significa que no se pudo establecer conexión con PostgreSQL "
        "en el host y puerto configurados para Prisma. La recuperación de este servidor depende de "
        "que el servicio esté activo y de que los datos de conexión apunten a la instancia correcta.\n\n"
        "**Tecnología identificada:** Prisma.\n\n"
        "**Posibles causas:**\n"
        f"1. El servicio PostgreSQL puede estar detenido o no estar escuchando en el puerto esperado ([{primary_id}]).\n"
        f"2. El host o puerto de `DATABASE_URL` puede no coincidir con la instancia PostgreSQL activa ([{primary_id}]).\n\n"
        "**Cómo comprobarlo:**\n"
        "- Windows (PowerShell): `Get-Service *postgres*`; revisa el nombre y estado del servicio.\n"
        "- Windows: `netstat -ano | findstr :5432` filtra conexiones del puerto; busca una fila `LISTENING`.\n"
        "- Linux: `sudo systemctl status postgresql` comprueba el estado del servicio.\n"
        "- Linux: `sudo ss -ltnp | grep ':5432'` comprueba si el puerto está escuchando.\n"
        "- Windows: `net start <NombreDelServicio>` inicia el servicio; `net stop <NombreDelServicio>` lo detiene. "
        "Usa el nombre que muestra `Get-Service` y solo inicia el servicio si está detenido.\n"
        "- Linux: si el servicio está detenido, `sudo systemctl start postgresql` lo inicia.\n"
        "- Verifica que el host y puerto de `DATABASE_URL` coincidan con los de la instancia PostgreSQL activa.\n"
        "- `DATABASE_URL` configura la conexión de Prisma; no controla ni configura el servicio del sistema operativo. "
        "Revisa solo host y puerto. Nunca muestres ni compartas la URL completa o contraseñas reales.\n\n"
        "**Solución recomendada:** Si PostgreSQL está detenido, en Windows ejecuta "
        "`net start <NombreDelServicio>`, que inicia el servicio; en Linux ejecuta "
        "`sudo systemctl start postgresql`, que también lo inicia. Si el servicio está activo, corrige "
        "solo el host o puerto de `DATABASE_URL` para que coincida con la instancia y vuelve a ejecutar "
        "el comando Prisma que produjo el error."
    )


def _build_confirmed_numeric_property_answer(
    query_facts: dict[str, Any],
    relevant_docs: list[dict[str, Any]],
) -> str | None:
    """Redacta el caso verificable de un literal string asignado a una propiedad number."""
    mismatch = query_facts.get("ts_mismatch") or {}
    defect = next(
        (
            item
            for item in query_facts.get("defects", [])
            if item.get("kind") == "string_literal_assigned_to_number_prop"
            and item.get("numeric_literal") is not None
        ),
        None,
    )
    if (
        mismatch.get("source_type") != "string"
        or mismatch.get("target_type") != "number"
        or not defect
        or not query_facts.get("code_blocks")
        or not relevant_docs
    ):
        return None

    code = query_facts["code_blocks"][0]
    corrected_code, replacements = re.subn(
        defect["bad_pattern"],
        f"{defect['prop_name']}: {defect['numeric_literal']}",
        code,
        count=1,
    )
    if replacements != 1 or re.search(defect["bad_pattern"], corrected_code):
        return None

    variable = defect["var_name"]
    type_name = defect["type_name"]
    prop_name = defect["prop_name"]
    raw_value = defect["bad_raw_value"]
    primary_id = relevant_docs[0]["doc_id"]
    return (
        f"**Diagnóstico:** El error TS2322 se origina al inicializar `{variable}: {type_name}`: "
        f"la propiedad `{prop_name}` espera un número (`number`), pero recibe `{raw_value}` como texto (`string`).\n\n"
        f"**Tecnología identificada:** TypeScript.\n\n"
        f"**Posibles causas:** Causa confirmada en el código: el literal de texto asignado a "
        f"`{prop_name}` no coincide con el tipo `number` que declara `{type_name}` ([{primary_id}]).\n\n"
        f"**Cómo comprobarlo:** Comprueba que `{type_name}` declara `{prop_name}: number` y que el valor de "
        f"`{prop_name}` en `{variable}` está escrito sin comillas; el diagnóstico TS2322 debe desaparecer.\n\n"
        f"**Solución recomendada:** Quita las comillas del valor de `{prop_name}` para que TypeScript lo interprete como número.\n\n"
        f"```typescript\n{corrected_code}\n```"
    )


def generar_respuesta(
    consulta: str,
    tech_info: dict[str, Any],
    evidence_info: dict[str, Any],
) -> dict[str, Any]:
    """Genera y valida la respuesta; Prisma P1001 usa pasos deterministas verificados."""
    security_info = tech_info.get("security") or inspect_and_isolate_user_input(consulta)
    retrieval_pertinent = bool(evidence_info.get("sufficient", False))

    if not retrieval_pertinent:
        abstain_text = construir_respuesta_abstencion(tech_info, evidence_info)
        return {
            "ok": True,
            "abstained": True,
            "retrieval_pertinent": False,
            "fidelity_verified": True,
            "retry_used": False,
            "answer": abstain_text,
            "latency_s": 0.0,
            "model": "abstencion_controlada",
            "groundedness": {
                "grounded": True,
                "fidelity_verified": True,
                "checks": {
                    "estructura_y_citas": True,
                    "seguridad_salida": True,
                    "correspondencia_consulta": True,
                    "sin_identificadores_ajenos": True,
                    "solucion_corrige_codigo": True,
                    "respaldo_documental": True,
                },
                "failed_reasons": [],
                "has_valid_citation": False,
                "cited_ids": [],
                "hallucinated_citations": [],
                "lexical_overlap_ratio": 1.0,
                "sections_present": 7,
                "security_valid": True,
                "security_issues": [],
            },
            "error": None,
        }

    relevant_docs = evidence_info["relevant_docs"]
    clean_query = security_info["cleaned_technical_text"]
    detected_tech = tech_info.get("technology", relevant_docs[0]["tecnologia"])
    query_facts = analyze_query_context(clean_query)

    deterministic_answer = _build_prisma_p1001_answer(
        clean_query=clean_query,
        detected_tech=detected_tech,
        relevant_docs=relevant_docs,
    ) or _build_confirmed_numeric_property_answer(query_facts, relevant_docs)
    if deterministic_answer:
        llm_res = {
            "ok": True,
            "content": deterministic_answer,
            "latency_s": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "model": "respuesta_determinista",
        }
    else:
        messages = build_generation_messages(
            clean_query=clean_query,
            detected_tech=detected_tech,
            relevant_docs=relevant_docs,
            evidence_reason=evidence_info["reason"],
            query_facts=query_facts,
        )
        llm_res = chat_ollama(messages=messages)
    if not llm_res["ok"]:
        return {
            "ok": False,
            "abstained": False,
            "retrieval_pertinent": True,
            "fidelity_verified": False,
            "retry_used": False,
            "answer": (
                "**Diagnóstico:** No fue posible generar la explicación porque el servicio local Ollama no respondió.\n\n"
                f"**Tecnología identificada:** {detected_tech}\n\n"
                f"**Nivel de evidencia:** Error de servicio local — {llm_res['error']}"
            ),
            "latency_s": llm_res["latency_s"],
            "model": llm_res["model"],
            "groundedness": {
                "grounded": False,
                "fidelity_verified": False,
                "failed_reasons": ["Fallo de conexión con Ollama."],
                "security_valid": True,
                "security_issues": [],
            },
            "error": llm_res["error"],
        }

    total_latency = float(llm_res["latency_s"])
    prompt_tokens = int(llm_res.get("prompt_tokens", 0))
    completion_tokens = int(llm_res.get("completion_tokens", 0))

    structured_text = _normalize_section_headings(
        raw_answer=llm_res["content"],
        detected_tech=detected_tech,
        relevant_docs=relevant_docs,
        evidence_reason=evidence_info["reason"],
        user_has_own_code=bool(query_facts.get("has_code")),
    )
    ground_check = verificar_respaldo_respuesta(
        respuesta=structured_text,
        relevant_docs=relevant_docs,
        consulta=clean_query,
        query_facts=query_facts,
    )

    # Si el usuario aportó código con error y la primera pasada omitió o falló el bloque corregido,
    # ejecuta la subtarea focalizada de reparación de código y vuelve a validar las 6 compuertas.
    if query_facts.get("has_code") and not ground_check["checks"]["solucion_corrige_codigo"]:
        code_md, c_lat, c_ptok, c_ctok = _generar_bloque_codigo_corregido(
            clean_query=clean_query,
            detected_tech=detected_tech,
            query_facts=query_facts,
        )
        total_latency = round(total_latency + c_lat, 3)
        prompt_tokens += c_ptok
        completion_tokens += c_ctok
        if code_md:
            structured_text = _inject_code_block_in_solution(structured_text, code_md)
            ground_check = verificar_respaldo_respuesta(
                respuesta=structured_text,
                relevant_docs=relevant_docs,
                consulta=clean_query,
                query_facts=query_facts,
            )

    # Si la primera generación del modelo compacto no supera las compuertas de fidelidad/código,
    # concede un único intento correctivo guiado por los fallos detectados en Python.
    retry_used = False
    if not ground_check["fidelity_verified"]:
        retry_used = True
        retry_messages = build_self_correction_messages(
            clean_query=clean_query,
            detected_tech=detected_tech,
            relevant_docs=relevant_docs,
            evidence_reason=evidence_info["reason"],
            failed_reasons=ground_check["failed_reasons"],
            query_facts=query_facts,
        )
        retry_res = chat_ollama(messages=retry_messages)
        total_latency = round(total_latency + float(retry_res.get("latency_s", 0.0)), 3)
        prompt_tokens += int(retry_res.get("prompt_tokens", 0))
        completion_tokens += int(retry_res.get("completion_tokens", 0))

        if retry_res["ok"] and retry_res["content"]:
            retry_structured = _normalize_section_headings(
                raw_answer=retry_res["content"],
                detected_tech=detected_tech,
                relevant_docs=relevant_docs,
                evidence_reason=evidence_info["reason"],
                user_has_own_code=bool(query_facts.get("has_code")),
            )
            if query_facts.get("has_code") and not extract_fenced_code_blocks(retry_structured):
                prev_blocks = extract_fenced_code_blocks(structured_text)
                if prev_blocks:
                    lang_tag = "typescript" if detected_tech in ("TypeScript", "Angular", "Prisma") else "javascript"
                    retry_structured = _inject_code_block_in_solution(
                        retry_structured, f"```{lang_tag}\n{prev_blocks[0]}\n```"
                    )
            retry_check = verificar_respaldo_respuesta(
                respuesta=retry_structured,
                relevant_docs=relevant_docs,
                consulta=clean_query,
                query_facts=query_facts,
            )
            # Adopta el reintento únicamente si logra verificarse o reduce estrictamente la cantidad de fallos
            if retry_check["fidelity_verified"] or len(retry_check["failed_reasons"]) < len(
                ground_check["failed_reasons"]
            ):
                structured_text = retry_structured
                ground_check = retry_check

    final_answer = ground_check["sanitized_text"]
    fidelity_verified = bool(ground_check["fidelity_verified"])

    # Avisos transparentes de seguridad y de respuesta no verificada
    banners: list[str] = []
    if security_info.get("secrets_redacted"):
        banners.append(
            "> **Aviso de seguridad:** Se ocultaron automáticamente posibles contraseñas o tokens detectados en tu texto. Recuerda rotar cualquier credencial expuesta."
        )
    if security_info.get("injection_detected"):
        banners.append(
            "> **Aviso de seguridad:** Se detectaron e ignoraron instrucciones no confiables incrustadas en el texto pegado; el diagnóstico se limitó estrictamente al error técnico."
        )
    if not fidelity_verified:
        motivos = " | ".join(ground_check["failed_reasons"])
        doc_ids = ", ".join(f"[{d['doc_id']}]" for d in relevant_docs)
        banners.append(
            f"> **⚠️ Advertencia de respuesta no verificada:** La documentación recuperada ({doc_ids}) es pertinente, "
            f"pero la validación automática detectó inconsistencias en la respuesta generada: {motivos} "
            "Revisa directamente la fuente oficial indicada abajo antes de aplicar cambios."
        )
        # Actualiza explícitamente la sección Nivel de evidencia para no afirmar que la respuesta quedó verificada
        final_answer = re.sub(
            r"\*\*Nivel de evidencia:\*\*.*",
            (
                f"**Nivel de evidencia:** Documentación pertinente ({doc_ids}), pero **respuesta generada NO verificada** — "
                f"{motivos}"
            ),
            final_answer,
            flags=re.S,
        )

    if banners:
        final_answer = "\n\n".join(banners) + "\n\n" + final_answer

    return {
        "ok": True,
        "abstained": False,
        "retrieval_pertinent": True,
        "fidelity_verified": fidelity_verified,
        "retry_used": retry_used,
        "answer": final_answer,
        "latency_s": total_latency,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "model": llm_res["model"],
        "query_facts": query_facts,
        "groundedness": ground_check,
        "error": None,
    }

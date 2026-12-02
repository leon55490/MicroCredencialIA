"""Flujo controlado de diagnóstico con LangGraph para DevAyuda.

Representa explícitamente las etapas del proceso separando:
- Pertinencia documental (`recuperacion_pertinente`)
- Fidelidad y respaldo factual de la respuesta generada (`fidelidad_verificada`)
"""

from __future__ import annotations

import functools
import time
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from src.tools import (
    buscar_documentacion,
    evaluar_evidencia,
    generar_respuesta,
    identificar_tecnologia,
)


class DevAyudaState(TypedDict, total=False):
    """Estado tipado que recorre los nodos de LangGraph."""

    consulta: str
    t_inicio: float
    tech_info: dict[str, Any]
    candidatos: list[dict[str, Any]]
    evidence_info: dict[str, Any]
    generation_info: dict[str, Any]
    respuesta_final: str
    fuentes_mostradas: list[dict[str, Any]]
    tecnologia_identificada: str
    evidencia_suficiente: bool
    recuperacion_pertinente: bool
    fidelidad_verificada: bool
    motivos_no_verificada: list[str]
    nivel_evidencia: str
    motivo_evidencia: str
    tiempo_total_s: float
    traza_nodos: list[dict[str, Any]]


def nodo_analizar_consulta(state: DevAyudaState) -> DevAyudaState:
    """Etapas 1 y 2: recibe la consulta, valida entrada e identifica la tecnología."""
    t0 = time.perf_counter()
    consulta = state.get("consulta", "")
    tech_info = identificar_tecnologia(consulta)
    dur_ms = round((time.perf_counter() - t0) * 1000, 2)

    traza = list(state.get("traza_nodos", []))
    traza.append(
        {
            "nodo": "analizar_consulta",
            "herramienta": "identificar_tecnologia",
            "salida_resumen": (
                f"Tecnología={tech_info['technology']} (confianza={tech_info['confidence']})"
            ),
            "duracion_ms": dur_ms,
        }
    )
    return {
        "t_inicio": state.get("t_inicio", t0),
        "tech_info": tech_info,
        "tecnologia_identificada": tech_info["technology"],
        "traza_nodos": traza,
    }


def nodo_recuperar_documentacion(state: DevAyudaState) -> DevAyudaState:
    """Etapa 3: ejecuta la herramienta de búsqueda documental híbrida (BM25 + embeddings + RRF)."""
    t0 = time.perf_counter()
    consulta = state.get("consulta", "")
    tech = state.get("tecnologia_identificada", "Desconocida")
    candidatos = buscar_documentacion(consulta, tecnologia_identificada=tech)
    dur_ms = round((time.perf_counter() - t0) * 1000, 2)

    top_ids = [c["doc_id"] for c in candidatos]
    traza = list(state.get("traza_nodos", []))
    traza.append(
        {
            "nodo": "recuperar_documentacion",
            "herramienta": "buscar_documentacion",
            "salida_resumen": f"Candidatos top-{len(top_ids)}: {top_ids}",
            "duracion_ms": dur_ms,
        }
    )
    return {
        "candidatos": candidatos,
        "traza_nodos": traza,
    }


def nodo_evaluar_suficiencia(state: DevAyudaState) -> DevAyudaState:
    """Etapa 4: evalúa si la documentación recuperada es pertinente y suficiente."""
    t0 = time.perf_counter()
    evidence_info = evaluar_evidencia(
        consulta=state.get("consulta", ""),
        tech_info=state.get("tech_info", {}),
        candidatos=state.get("candidatos", []),
    )
    dur_ms = round((time.perf_counter() - t0) * 1000, 2)
    pertinent = bool(evidence_info["sufficient"])

    traza = list(state.get("traza_nodos", []))
    traza.append(
        {
            "nodo": "evaluar_suficiencia",
            "herramienta": "evaluar_evidencia",
            "salida_resumen": f"Recuperación pertinente={pertinent} — {evidence_info['reason']}",
            "duracion_ms": dur_ms,
        }
    )
    return {
        "evidence_info": evidence_info,
        "evidencia_suficiente": pertinent,
        "recuperacion_pertinente": pertinent,
        "nivel_evidencia": evidence_info["level"],
        "motivo_evidencia": evidence_info["reason"],
        "traza_nodos": traza,
    }


def decidir_ruta_evidencia(
    state: DevAyudaState,
) -> Literal["generar_con_evidencia", "abstenerse_sin_evidencia"]:
    """Decisión condicional controlada por código según pertinencia documental."""
    if state.get("recuperacion_pertinente", False):
        return "generar_con_evidencia"
    return "abstenerse_sin_evidencia"


def nodo_generar_con_evidencia(state: DevAyudaState) -> DevAyudaState:
    """Etapa 5: genera diagnóstico con Qwen2.5-0.5B y ejecuta validación factual y de código."""
    t0 = time.perf_counter()
    gen_info = generar_respuesta(
        consulta=state.get("consulta", ""),
        tech_info=state.get("tech_info", {}),
        evidence_info=state.get("evidence_info", {}),
    )
    dur_ms = round((time.perf_counter() - t0) * 1000, 2)
    ground = gen_info.get("groundedness", {})
    verified = bool(gen_info.get("fidelity_verified", False))

    traza = list(state.get("traza_nodos", []))
    traza.append(
        {
            "nodo": "generar_con_evidencia",
            "herramienta": "generar_respuesta + verificar_respaldo_respuesta",
            "salida_resumen": (
                f"Fidelidad verificada={verified} | reintento={gen_info.get('retry_used', False)}"
            ),
            "duracion_ms": dur_ms,
        }
    )
    return {
        "generation_info": gen_info,
        "fidelidad_verificada": verified,
        "motivos_no_verificada": list(ground.get("failed_reasons", [])),
        "traza_nodos": traza,
    }


def nodo_abstenerse_sin_evidencia(state: DevAyudaState) -> DevAyudaState:
    """Etapa 6: se abstiene sin inventar y solicita datos concretos al estudiante."""
    t0 = time.perf_counter()
    gen_info = generar_respuesta(
        consulta=state.get("consulta", ""),
        tech_info=state.get("tech_info", {}),
        evidence_info=state.get("evidence_info", {}),
    )
    dur_ms = round((time.perf_counter() - t0) * 1000, 2)

    traza = list(state.get("traza_nodos", []))
    traza.append(
        {
            "nodo": "abstenerse_sin_evidencia",
            "herramienta": "generar_respuesta (abstención controlada)",
            "salida_resumen": (
                f"Abstención activada ({state.get('evidence_info', {}).get('abstain_category')})"
            ),
            "duracion_ms": dur_ms,
        }
    )
    return {
        "generation_info": gen_info,
        "fidelidad_verificada": True,
        "motivos_no_verificada": [],
        "traza_nodos": traza,
    }


def nodo_entregar_resultado(state: DevAyudaState) -> DevAyudaState:
    """Etapa 7: consolida respuesta final, fuentes verificadas y estado dual de evidencia."""
    t_inicio = state.get("t_inicio", time.perf_counter())
    total_s = round(time.perf_counter() - t_inicio, 3)
    ev_info = state.get("evidence_info", {})
    gen_info = state.get("generation_info", {})

    fuentes = ev_info.get("relevant_docs", []) if state.get("recuperacion_pertinente") else []
    traza = list(state.get("traza_nodos", []))
    traza.append(
        {
            "nodo": "entregar_resultado",
            "herramienta": "empaquetado_final",
            "salida_resumen": (
                f"Fuentes={len(fuentes)} | recuperacion_pertinente={state.get('recuperacion_pertinente')} "
                f"| fidelidad_verificada={state.get('fidelidad_verificada')} | tiempo={total_s}s"
            ),
            "duracion_ms": 0.1,
        }
    )
    return {
        "respuesta_final": gen_info.get("answer", ""),
        "fuentes_mostradas": fuentes,
        "tiempo_total_s": total_s,
        "traza_nodos": traza,
    }


@functools.lru_cache(maxsize=1)
def build_devayuda_graph():
    """Construye y compila el grafo de estados de DevAyuda en LangGraph."""
    workflow = StateGraph(DevAyudaState)

    workflow.add_node("analizar_consulta", nodo_analizar_consulta)
    workflow.add_node("recuperar_documentacion", nodo_recuperar_documentacion)
    workflow.add_node("evaluar_suficiencia", nodo_evaluar_suficiencia)
    workflow.add_node("generar_con_evidencia", nodo_generar_con_evidencia)
    workflow.add_node("abstenerse_sin_evidencia", nodo_abstenerse_sin_evidencia)
    workflow.add_node("entregar_resultado", nodo_entregar_resultado)

    workflow.add_edge(START, "analizar_consulta")
    workflow.add_edge("analizar_consulta", "recuperar_documentacion")
    workflow.add_edge("recuperar_documentacion", "evaluar_suficiencia")
    workflow.add_conditional_edges(
        "evaluar_suficiencia",
        decidir_ruta_evidencia,
        {
            "generar_con_evidencia": "generar_con_evidencia",
            "abstenerse_sin_evidencia": "abstenerse_sin_evidencia",
        },
    )
    workflow.add_edge("generar_con_evidencia", "entregar_resultado")
    workflow.add_edge("abstenerse_sin_evidencia", "entregar_resultado")
    workflow.add_edge("entregar_resultado", END)

    return workflow.compile()


def run_diagnosis(consulta: str) -> DevAyudaState:
    """Ejecuta el grafo completo de DevAyuda para una consulta."""
    app_graph = build_devayuda_graph()
    initial_state: DevAyudaState = {
        "consulta": consulta,
        "t_inicio": time.perf_counter(),
        "traza_nodos": [],
    }
    return app_graph.invoke(initial_state)


def get_graph_mermaid() -> str:
    """Devuelve el diagrama Mermaid generado directamente desde el grafo compilado."""
    app_graph = build_devayuda_graph()
    return app_graph.get_graph().draw_mermaid()


def get_graph_graphviz_dot() -> str:
    """Devuelve una representación Graphviz DOT legible en español para Streamlit."""
    return """digraph DevAyuda {
    rankdir=TB;
    node [shape=box, style="rounded,filled", fontname="Segoe UI", fontsize=10, fillcolor="#F8FAFC", color="#475569"];
    edge [fontname="Segoe UI", fontsize=9, color="#64748B"];

    inicio [label="1. Inicio: Consulta / Mensaje de error", shape=oval, fillcolor="#E0F2FE", color="#0284C7"];
    analizar [label="2. analizar_consulta\\n(Seguridad + identificar_tecnologia)"];
    recuperar [label="3. recuperar_documentacion\\n(BM25 + MiniLM CPU + RRF)"];
    evaluar [label="4. evaluar_suficiencia\\n(Pertinencia documental)", shape=diamond, fillcolor="#FEF3C7", color="#D97706"];
    generar [label="5a. generar_con_evidencia\\n(Qwen2.5-0.5B + Validador 6 compuertas)", fillcolor="#DCFCE7", color="#16A34A"];
    abstener [label="5b. abstenerse_sin_evidencia\\n(Reconoce límite y pide contexto)", fillcolor="#FEE2E2", color="#DC2626"];
    entregar [label="6. entregar_resultado\\n(Pertinencia RAG + Fidelidad verificada)", fillcolor="#E0E7FF", color="#4F46E5"];

    inicio -> analizar;
    analizar -> recuperar;
    recuperar -> evaluar;
    evaluar -> generar [label="Evidencia pertinente"];
    evaluar -> abstener [label="Evidencia insuficiente"];
    generar -> entregar;
    abstener -> entregar;
}"""

"""Interfaz web local de DevAyuda construida con Streamlit.

Ejecución:
    .venv\\Scripts\\streamlit.exe run app.py
"""

from __future__ import annotations

import re
from datetime import datetime

import pandas as pd
import streamlit as st

from src.config import OLLAMA_MODEL, RESULTS_DIR, SUPPORTED_TECHNOLOGIES
from src.graph import (
    build_devayuda_graph,
    get_graph_graphviz_dot,
    get_graph_mermaid,
    run_diagnosis,
)
from src.llm import check_ollama_status
from src.retrieval import get_retriever

st.set_page_config(
    page_title="DevAyuda · Tutor de Diagnóstico Web",
    page_icon="🛠️",
    layout="wide",
)


@st.cache_resource(show_spinner="Inicializando índice híbrido (BM25 + MiniLM en CPU) y grafo LangGraph...")
def initialize_engine():
    """Carga una sola vez en caché el recuperador y el grafo compilado para ahorrar RAM."""
    retriever = get_retriever()
    graph = build_devayuda_graph()
    return retriever, graph


def parse_structured_sections(markdown_text: str) -> tuple[list[str], dict[str, str]]:
    """Separa los avisos iniciales (seguridad o no verificación) y las 7 secciones de la respuesta."""
    notices: list[str] = []
    body_lines: list[str] = []
    for line in (markdown_text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("> **Aviso de seguridad:**") or stripped.startswith(
            "> **⚠️ Advertencia de respuesta no verificada:**"
        ):
            notices.append(stripped.lstrip("> ").strip())
        else:
            body_lines.append(line)

    cleaned = "\n".join(body_lines).strip()
    headers = [
        ("diagnostico", "Diagnóstico"),
        ("tecnologia", "Tecnología identificada"),
        ("causas", "Posibles causas"),
        ("comprobar", "Cómo comprobarlo"),
        ("solucion", "Solución recomendada"),
        ("fuentes", "Fuentes consultadas"),
        ("evidencia", "Nivel de evidencia"),
    ]

    pattern = re.compile(
        r"\*\*(Diagnóstico|Tecnología identificada|Posibles causas|Cómo comprobarlo|"
        r"Solución recomendada|Fuentes consultadas|Nivel de evidencia):\*\*",
        re.I,
    )
    matches = list(pattern.finditer(cleaned))
    parsed: dict[str, str] = {}
    label_to_key = {label.lower(): key for key, label in headers}

    for idx, m in enumerate(matches):
        label = m.group(1).lower()
        key = label_to_key.get(label, label)
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(cleaned)
        parsed[key] = cleaned[start:end].strip()

    return notices, parsed


FENCE_SPLIT_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.S)


def render_section_with_clean_code(section_md: str, default_lang: str = "typescript") -> None:
    """Renderiza prosa en Markdown y bloques de código con resaltado nativo `st.code` sin etiquetas mezcladas."""
    text = (section_md or "").strip()
    if not text:
        return

    pos = 0
    for match in FENCE_SPLIT_RE.finditer(text):
        before = text[pos : match.start()].strip()
        if before:
            st.markdown(before)
        lang = (match.group(1) or default_lang).strip().lower()
        code_body = match.group(2).strip()
        if code_body:
            st.code(code_body, language=lang)
        pos = match.end()

    tail = text[pos:].strip()
    if tail:
        st.markdown(tail)


DEMO_EXAMPLES = {
    "Selecciona un ejemplo rápido (opcional)...": "",
    "Escenario 1 · Node.js (Puerto ocupado EADDRINUSE)": (
        "Al ejecutar npm run dev en mi servidor Node.js me aparece en consola:\n"
        "Error: listen EADDRINUSE: address already in use :::3000"
    ),
    "Escenario 1B · TypeScript con código (TS2322 string vs number)": (
        "TS2322: Type 'string' is not assignable to type 'number'.\n\n"
        "```typescript\n"
        "interface Usuario {\n"
        "  id: number;\n"
        "  nombre: string;\n"
        "}\n\n"
        "const usuario: Usuario = {\n"
        '  id: "25",\n'
        '  nombre: "Carlos"\n'
        "};\n"
        "```"
    ),
    "Escenario 2 · Prisma y PostgreSQL (Error P1001 de conexión)": (
        "Intento correr npx prisma migrate dev en mi proyecto y falla con:\n"
        "Error: P1001: Can't reach database server at `localhost`:`5432`\n"
        "Please make sure your database server is running."
    ),
    "Escenario 2B · Angular (NG0201 NullInjectorError HttpClient)": (
        "En mi aplicación Angular 18 standalone inyecté HttpClient en un servicio y el navegador muestra:\n"
        "ERROR NullInjectorError: R3InjectorError(EnvironmentInjector)[UsuariosService -> _HttpClient]: No provider for _HttpClient! (NG0201)"
    ),
    "Escenario 3 · Reconocer límites (Fuera de alcance: Django / Python)": (
        "En mi proyecto con Python y Django me aparece django.db.utils.OperationalError: "
        "no such table: auth_user al iniciar el servidor."
    ),
    "Escenario 3B · Reconocer límites (Consulta incompleta sin mensaje de error)": (
        "Mi aplicación web dejó de funcionar de repente y sale una alerta roja, ¿cómo lo arreglo?"
    ),
}

if "historial" not in st.session_state:
    st.session_state.historial = []
if "consulta_actual" not in st.session_state:
    st.session_state.consulta_actual = ""
if "ultimo_resultado" not in st.session_state:
    st.session_state.ultimo_resultado = None

retriever, _ = initialize_engine()
ollama_status = check_ollama_status()

with st.sidebar:
    st.header("Estado del entorno local")
    if ollama_status["available"] and ollama_status["model_present"]:
        st.success(f"Ollama conectado · `{OLLAMA_MODEL}` listo (GPU)")
    else:
        st.error(ollama_status["error"] or "Ollama no disponible")

    st.caption(
        f"Base documental: **{len(retriever.chunks) // 2} guías oficiales** "
        f"({len(retriever.chunks)} fragmentos indexados con BM25 + MiniLM CPU)."
    )

    st.markdown("### Alcance soportado (v1.0)")
    st.write(", ".join(f"`{t}`" for t in SUPPORTED_TECHNOLOGIES))

    st.divider()
    st.markdown("### Historial de la sesión")
    if not st.session_state.historial:
        st.caption("Aún no has realizado consultas en esta sesión.")
    else:
        for idx, item in enumerate(reversed(st.session_state.historial), start=1):
            if not item["pertinente"]:
                badge = "🟡 Abstención"
            elif item["fidelidad"]:
                badge = "🟢 Verificada"
            else:
                badge = "🟠 No verificada"
            with st.expander(f"{idx}. [{item['tecnologia']}] {item['resumen']} ({item['hora']})"):
                st.caption(f"Estado: {badge} · Tiempo: {item['tiempo_s']} s")
                st.code(item["consulta"], language="text")
                if st.button("Cargar este resultado", key=f"hist_{idx}"):
                    st.session_state.ultimo_resultado = item["estado_completo"]

st.title("🛠️ DevAyuda")
st.markdown(
    "**Asistente inteligente local para diagnosticar errores frecuentes de programación y desarrollo web.**  \n"
    "Pega un mensaje de error, fragmento de consola o bloque de código. DevAyuda identifica la tecnología, "
    "recupera documentación oficial verificada mediante **RAG híbrido (`BM25 + embeddings + RRF`)**, "
    "comprueba que la respuesta y el código propuesto resuelvan realmente el fallo y **advierte o se abstiene** cuando no puede verificarlo."
)
st.info(
    "🔒 **Seguridad:** DevAyuda analiza el texto de forma local y **nunca ejecuta código ni comandos automáticamente**. "
    "Tú decides siempre qué probar en tu equipo. Evita pegar contraseñas reales o claves de archivos `.env`."
)

tab_diag, tab_arch, tab_eval = st.tabs(
    ["🔍 Diagnosticar error", "🧭 Arquitectura LangGraph y Base RAG", "📊 Evaluación y Limitaciones"]
)

with tab_diag:
    ejemplo_sel = st.selectbox(
        "Cargar escenario de prueba rápida:",
        options=list(DEMO_EXAMPLES.keys()),
        index=0,
    )
    if ejemplo_sel != "Selecciona un ejemplo rápido (opcional)...":
        texto_inicial = DEMO_EXAMPLES[ejemplo_sel]
    else:
        texto_inicial = st.session_state.consulta_actual

    consulta_usuario = st.text_area(
        "Ingresa tu pregunta o pega el mensaje de error / código:",
        value=texto_inicial,
        height=160,
        placeholder="Ejemplo: TS2322: Type 'string' is not assignable to type 'number'...",
    )

    col_btn1, col_btn2, _ = st.columns([1.4, 1.1, 4.5])
    with col_btn1:
        diagnosticar_click = st.button("🚀 Diagnosticar error", type="primary", width="stretch")
    with col_btn2:
        limpiar_click = st.button("🧹 Limpiar", width="stretch")

    if limpiar_click:
        st.session_state.consulta_actual = ""
        st.session_state.ultimo_resultado = None
        st.rerun()

    if diagnosticar_click:
        if not consulta_usuario.strip():
            st.warning("Por favor ingresa una pregunta o pega un mensaje de error antes de diagnosticar.")
        else:
            st.session_state.consulta_actual = consulta_usuario
            with st.spinner("Ejecutando flujo LangGraph (análisis -> RAG híbrido -> validación factual y de código)..."):
                estado = run_diagnosis(consulta_usuario)
            st.session_state.ultimo_resultado = estado
            st.session_state.historial.append(
                {
                    "hora": datetime.now().strftime("%H:%M:%S"),
                    "consulta": consulta_usuario.strip(),
                    "resumen": consulta_usuario.strip().splitlines()[0][:45] + "...",
                    "tecnologia": estado.get("tecnologia_identificada", "Desconocida"),
                    "pertinente": estado.get("recuperacion_pertinente", estado.get("evidencia_suficiente", False)),
                    "fidelidad": estado.get("fidelidad_verificada", False),
                    "tiempo_s": estado.get("tiempo_total_s", 0.0),
                    "estado_completo": estado,
                }
            )

    resultado = st.session_state.ultimo_resultado
    if resultado:
        st.divider()
        pertinente = resultado.get(
            "recuperacion_pertinente", resultado.get("evidencia_suficiente", False)
        )
        fidelidad_ok = resultado.get("fidelidad_verificada", False)
        motivos_fallo = resultado.get("motivos_no_verificada", [])
        tech_detectada = resultado.get("tecnologia_identificada", "Desconocida")
        tiempo_s = resultado.get("tiempo_total_s", 0.0)
        gen_info = resultado.get("generation_info", {})
        ground_info = gen_info.get("groundedness", {})

        # Fila superior: separa explícitamente Recuperación Documental vs Fidelidad de Respuesta
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Tecnología identificada", tech_detectada)
        m2.metric("Recuperación documental", "Pertinente ✅" if pertinente else "Insuficiente ⚠️")
        m3.metric(
            "Fidelidad de respuesta",
            "Abstención segura 🛡️"
            if not pertinente
            else ("Verificada ✅" if fidelidad_ok else "No verificada ⚠️"),
        )
        m4.metric("Tiempo de respuesta", f"{tiempo_s:.2f} s")

        notices, sections = parse_structured_sections(resultado.get("respuesta_final", ""))
        for note in notices:
            st.warning(note)

        if not pertinente:
            st.warning(
                f"**Abstención responsable activada:** {resultado.get('motivo_evidencia', '')}"
            )
        elif fidelidad_ok:
            st.success(
                f"**Recuperación pertinente y respuesta verificada:** {resultado.get('motivo_evidencia', '')}"
            )
        else:
            st.error(
                "**⚠️ Respuesta generada NO verificada:** La documentación recuperada es pertinente, "
                "pero el validador automático detectó problemas en la respuesta del modelo: "
                + (" · ".join(motivos_fallo) if motivos_fallo else "revisión manual obligatoria.")
            )

        default_code_lang = (
            "typescript"
            if tech_detectada in ("TypeScript", "Angular", "Prisma")
            else ("sql" if tech_detectada == "PostgreSQL" else "javascript")
        )

        if sections:
            st.subheader("1. Explicación del problema")
            render_section_with_clean_code(sections.get("diagnostico", ""), default_code_lang)

            c_left, c_right = st.columns(2)
            with c_left:
                st.subheader("2. Posibles causas")
                render_section_with_clean_code(sections.get("causas", ""), default_code_lang)
            with c_right:
                st.subheader("3. Cómo comprobarlo (pasos de diagnóstico)")
                render_section_with_clean_code(sections.get("comprobar", ""), default_code_lang)

            st.subheader("4. Solución recomendada")
            render_section_with_clean_code(sections.get("solucion", ""), default_code_lang)
        else:
            render_section_with_clean_code(resultado.get("respuesta_final", ""), default_code_lang)

        st.subheader("5. Documentos y fuentes recuperadas")
        fuentes = resultado.get("fuentes_mostradas", [])
        candidatos = resultado.get("candidatos", [])

        if fuentes:
            for doc in fuentes:
                with st.container(border=True):
                    st.markdown(
                        f"**[{doc['doc_id']}] {doc['titulo']}** · Tecnología: `{doc['tecnologia']}`  \n"
                        f"📚 **Referencia oficial:** {doc['fuente_referencia']} — [{doc['enlace_oficial']}]({doc['enlace_oficial']})  \n"
                        f"🔎 **Puntajes de recuperación:** `BM25 = {doc['bm25_score']}` (rango #{doc['bm25_rank']}) · "
                        f"`Similitud semántica = {doc['semantic_score']}` (rango #{doc['semantic_rank']}) · "
                        f"`Fusión RRF = {doc['rrf_score']}`"
                    )
        else:
            st.caption(
                "Ningún documento superó los criterios calibrados de pertinencia. "
                "Debajo puedes inspeccionar los candidatos descartados por el evaluador de evidencia."
            )

        with st.expander("🔬 Inspeccionar compuertas de fidelidad, candidatos RAG y traza LangGraph"):
            checks = ground_info.get("checks")
            if checks:
                st.markdown("**Resultado de las 6 compuertas de fidelidad (`src/validator.py`):**")
                st.dataframe(
                    pd.DataFrame(
                        [{"Compuerta": k, "Aprobada": "✅ Sí" if v else "❌ No"} for k, v in checks.items()]
                    ),
                    width="stretch",
                    hide_index=True,
                )

            if candidatos:
                st.markdown("**Candidatos analizados por BM25 + Semántica + RRF:**")
                df_cand = pd.DataFrame(
                    [
                        {
                            "ID": c["doc_id"],
                            "Tecnología": c["tecnologia"],
                            "Título": c["titulo"],
                            "BM25": c["bm25_score"],
                            "Semántica": c["semantic_score"],
                            "RRF": c["rrf_score"],
                            "Coincide Tech": c["tech_match"],
                        }
                        for c in candidatos
                    ]
                )
                st.dataframe(df_cand, width="stretch", hide_index=True)

            traza = resultado.get("traza_nodos", [])
            if traza:
                st.markdown("**Recorrido del flujo en LangGraph:**")
                st.dataframe(pd.DataFrame(traza), width="stretch", hide_index=True)

with tab_arch:
    st.subheader("Flujo controlado de ejecución con LangGraph")
    st.markdown(
        "DevAyuda utiliza un grafo de estados explícito en **LangGraph** donde Python separa "
        "la **pertinencia documental** (`evaluar_evidencia`) de la **fidelidad factual y de código** (`verificar_respaldo_respuesta`)."
    )
    col_g1, col_g2 = st.columns([1.3, 1])
    with col_g1:
        st.graphviz_chart(get_graph_graphviz_dot())
    with col_g2:
        st.markdown("**Definición Mermaid generada por LangGraph:**")
        st.code(get_graph_mermaid(), language="mermaid")

    st.divider()
    st.subheader("Catálogo de documentos en `knowledge/`")
    unique_docs = {}
    for ch in retriever.chunks:
        if ch.doc_id not in unique_docs:
            unique_docs[ch.doc_id] = {
                "ID": ch.doc_id,
                "Tecnología": ch.tecnologia,
                "Problema": ch.titulo,
                "Fuente oficial": ch.fuente_referencia,
                "Enlace": ch.enlace_oficial,
            }
    st.dataframe(pd.DataFrame(list(unique_docs.values())), width="stretch", hide_index=True)

with tab_eval:
    st.subheader("Resultados de evaluación reservada (línea base intacta)")
    csv_path = RESULTS_DIR / "evaluation_results.csv"
    if csv_path.exists():
        df_eval = pd.read_csv(csv_path)
        df_test = df_eval[df_eval["split"] == "test"]
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Casos línea base (dev + test)", len(df_eval))
        e2.metric("Exactitud tecnología (test)", f"{df_test['tech_correct'].mean() * 100:.1f} %")
        e3.metric("Abstención correcta (test)", f"{df_test['abstention_decision_ok'].mean() * 100:.1f} %")
        e4.metric("Tiempo medio (test)", f"{df_test['latency_total_s'].mean():.2f} s")
        st.dataframe(df_eval, width="stretch", hide_index=True)

    reg_path = (
        RESULTS_DIR / "dev_regression_v2_results.csv"
        if (RESULTS_DIR / "dev_regression_v2_results.csv").exists()
        else RESULTS_DIR / "dev_regression_results.csv"
    )
    if reg_path.exists():
        st.subheader("Resultados en desarrollo y regresión tras endurecer el validador (`dev`)")
        df_reg = pd.read_csv(reg_path)
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Casos dev + regresión", len(df_reg))
        r2.metric("Recuperación pertinente OK", f"{df_reg['abstention_decision_ok'].mean() * 100:.1f} %")
        r3.metric("Fidelidad estricta verificada", f"{df_reg['fidelity_verified'].mean() * 100:.1f} %")
        r4.metric("Tiempo medio (dev)", f"{df_reg['latency_total_s'].mean():.2f} s")
        st.dataframe(df_reg, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Limitaciones conocidas y uso responsable")
    st.markdown(
        """
- **Alcance acotado (v1.0):** solo cubre errores frecuentes documentados de `JavaScript`, `TypeScript`, `Node.js`, `Express`, `Angular`, `Prisma`, `PostgreSQL` y `npm` (15 guías verificadas).
- **Separación entre recuperación pertinente y fidelidad generativa:** recuperar el documento correcto no garantiza que `qwen2.5:0.5b` (~494M parámetros) redacte una solución libre de errores; cuando el validador de 6 compuertas detecta variables ajenas o código no corregido, marca explícitamente la salida como **No verificada ⚠️**.
- **Sin ejecución automática:** DevAyuda nunca corre comandos ni inspecciona archivos `.env`.
"""
    )

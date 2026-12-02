"""Validación factual, de alineación con la consulta y de código propuesto para DevAyuda.

Separa explícitamente dos dimensiones distintas:
1. Recuperación documental pertinente (`evaluar_evidencia` en `tools.py`).
2. Fidelidad y respaldo técnico de la respuesta generada (`verify_response_fidelity` aquí).

Una respuesta NUNCA se marca como verificada solo por citar `[DOC-ID]` o repetir palabras
del documento: debe corresponder al error y al código real del usuario, no introducir
variables ajenas de otros ejemplos sin advertirlo y, si propone código corregido, resolver
la condición que originó el fallo sin repetirla.
"""

from __future__ import annotations

import re
from typing import Any

from src.prompts import REQUIRED_SECTIONS
from src.retrieval import tokenize_technical
from src.security import validate_generated_response

# Palabras reservadas y APIs estándar de JS/TS/Node/Express/Angular/Prisma/PostgreSQL/npm
# que son legítimas en explicaciones y bloques de código aunque no estén en la consulta.
STANDARD_TECH_IDENTIFIERS = {
    # JS / TS reservadas y globales
    "const", "let", "var", "function", "return", "if", "else", "for", "while", "switch",
    "case", "break", "continue", "try", "catch", "finally", "throw", "new", "typeof",
    "instanceof", "in", "of", "true", "false", "null", "undefined", "void", "never",
    "any", "unknown", "string", "number", "boolean", "object", "symbol", "bigint",
    "interface", "type", "class", "implements", "extends", "public", "private", "protected",
    "readonly", "async", "await", "import", "from", "export", "default", "as",
    "Object", "Array", "String", "Number", "Boolean", "Promise", "JSON", "Math", "Date",
    "Error", "TypeError", "SyntaxError", "ReferenceError", "isNaN", "parseInt", "parseFloat",
    "console", "log", "error", "warn", "fetch", "Response", "Request", "Headers",
    "headers", "get", "status", "ok", "json", "text", "stringify", "parse", "slice",
    "map", "filter", "find", "forEach", "includes", "length", "localStorage", "getItem",
    # Node / Express
    "require", "module", "exports", "process", "env", "PORT", "app", "express", "urlencoded",
    "extended", "listen", "req", "res", "next", "body", "params", "query", "send", "end",
    "redirect", "render", "headersSent", "router", "use", "post", "put", "delete",
    # Angular
    "Injectable", "providedIn", "root", "Component", "NgModule", "ApplicationConfig",
    "appConfig", "providers", "provideHttpClient", "HttpClient", "HttpClientModule",
    "ChangeDetectorRef", "cdr", "detectChanges", "ngOnInit", "ngAfterViewInit",
    "ngAfterContentInit", "signal", "computed", "ViewChild", "EnvironmentInjector",
    "NullInjectorError",
    # Prisma / PostgreSQL
    "Prisma", "PrismaClient", "prisma", "PrismaClientKnownRequestError",
    "PrismaClientInitializationError", "create", "update", "upsert", "findUnique",
    "findMany", "data", "where", "code", "meta", "target", "DATABASE_URL", "schema",
    "CREATE", "DATABASE", "SELECT", "postgres", "postgresql", "localhost",
    # CLI / SO
    "npm", "npx", "install", "run", "dev", "start", "init", "view", "versions", "update",
    "ng", "tsc", "node", "psql", "db", "pull", "migrate", "push", "studio", "seed",
    "netstat", "ano", "findstr", "lsof", "tasklist", "taskkill", "PID", "FI", "eq",
    "Get", "Service", "sudo", "systemctl", "services", "msc", "http", "https", "api",
    "application", "Content", "Type", "method", "POST", "GET", "PUT", "err",
}

STANDARD_CONFIG_FILES = {
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "app.config.ts",
    "app.module.ts",
    "schema.prisma",
    "services.msc",
    "pg_hba.conf",
    "index.html",
    ".env",
}

TS_ASSIGNABLE_RE = re.compile(
    r"Type\s+['\"]([^'\"]+)['\"]\s+is\s+not\s+assignable\s+to\s+(?:parameter\s+of\s+)?type\s+['\"]([^'\"]+)['\"]",
    re.I,
)

FENCED_BLOCK_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]*)\n(.*?)```", re.S)
INTERFACE_BLOCK_RE = re.compile(r"\b(?:interface|type)\s+([A-Za-z_]\w*)\s*=?\s*\{([^}]*)\}", re.S)
TYPED_OBJ_RE = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)\s*=\s*\{([^}]*)\}",
    re.S,
)
TYPED_PRIMITIVE_RE = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_]\w*)\s*:\s*(number|string|boolean)\s*=\s*([^\n;]+)"
)


def _normalize_code_ws(code: str) -> str:
    """Normaliza espacios y comentarios para comparar si dos bloques de código son idénticos."""
    no_comments = re.sub(r"//.*?$", "", code or "", flags=re.M)
    no_comments = re.sub(r"/\*.*?\*/", "", no_comments, flags=re.S)
    return re.sub(r"\s+", " ", no_comments).strip()


def extract_fenced_code_blocks(text: str) -> list[str]:
    """Extrae todos los bloques de código delimitados con triples comillas invertidas."""
    return [m.group(1).strip() for m in FENCED_BLOCK_RE.finditer(text or "") if m.group(1).strip()]


def _extract_raw_code_from_query(consulta: str) -> list[str]:
    """Extrae bloques de código con ``` o líneas con sintaxis evidente de programación."""
    fenced = extract_fenced_code_blocks(consulta)
    if fenced:
        return fenced

    code_lines: list[str] = []
    code_line_re = re.compile(
        r"(^\s*(?:interface|type|const|let|var|function|import|export|class|if|return|app\.|res\.|prisma\.)\b|"
        r"[{};]\s*$|^\s*[A-Za-z_]\w*\s*:\s*.+[,;]?\s*$)"
    )
    for line in (consulta or "").splitlines():
        if code_line_re.search(line):
            code_lines.append(line)
    return ["\n".join(code_lines).strip()] if len(code_lines) >= 2 else []


def analyze_query_context(consulta: str) -> dict[str, Any]:
    """Extrae hechos verificables del mensaje de error y del código enviado por el estudiante."""
    text = consulta or ""
    code_blocks = _extract_raw_code_from_query(text)
    joined_code = "\n\n".join(code_blocks)
    has_code = len(code_blocks) > 0

    # 1. Extraer tipos del error TS2322 / TS2345 si existen
    ts_match = TS_ASSIGNABLE_RE.search(text)
    ts_mismatch: dict[str, str] | None = None
    if ts_match:
        ts_mismatch = {
            "source_type": ts_match.group(1).strip(),
            "target_type": ts_match.group(2).strip(),
        }

    # 2. ¿La consulta menciona realmente undefined o null?
    mentions_nullish = bool(re.search(r"\b(?:undefined|null)\b", text, re.I))

    # 3. Identificadores definidos o usados en el código del usuario
    user_identifiers: set[str] = set()
    if has_code:
        for tok in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", joined_code):
            if tok not in {"const", "let", "var", "interface", "type", "function", "return", "if", "else"}:
                user_identifiers.add(tok)

    # Archivos mencionados explícitamente por el usuario
    user_filenames = set(
        re.findall(r"\b[A-Za-z0-9_.-]+\.(?:js|ts|jsx|tsx|json|prisma|sql|html)\b", text)
    )

    # 4. Detección estática de defectos concretos en el código del usuario
    defects: list[dict[str, Any]] = []

    # Caso A: propiedades en interface/type vs literales en objeto tipado
    interfaces: dict[str, dict[str, str]] = {}
    for m_iface in INTERFACE_BLOCK_RE.finditer(joined_code):
        iface_name = m_iface.group(1)
        iface_body = m_iface.group(2)
        props: dict[str, str] = {}
        for p_match in re.finditer(r"\b([A-Za-z_]\w*)\s*\??\s*:\s*([A-Za-z_][\w|\s]*)", iface_body):
            props[p_match.group(1)] = p_match.group(2).strip()
        interfaces[iface_name] = props

    for m_obj in TYPED_OBJ_RE.finditer(joined_code):
        var_name, type_name, obj_body = m_obj.group(1), m_obj.group(2), m_obj.group(3)
        declared_props = interfaces.get(type_name, {})
        for assign_m in re.finditer(r"\b([A-Za-z_]\w*)\s*:\s*([^,\n}]+)", obj_body):
            prop_name = assign_m.group(1)
            raw_val = assign_m.group(2).strip()
            expected_prop_type = declared_props.get(prop_name, "")

            # Propiedad espera `number`, pero recibe un string literal `"25"` o `'25'`
            str_num_m = re.match(r'^["\'](-?\d+(?:\.\d+)?)["\']$', raw_val)
            str_any_m = re.match(r'^["\'](.*)["\']$', raw_val)
            if expected_prop_type == "number" and str_any_m:
                numeric_literal = str_num_m.group(1) if str_num_m else None
                fix_hint = (
                    f"Cambiar `{prop_name}: {raw_val}` por el número sin comillas `{prop_name}: {numeric_literal}`"
                    if numeric_literal is not None
                    else f"Asignar un valor numérico válido a `{prop_name}` (tipo `number` en `{type_name}`)"
                )
                defects.append(
                    {
                        "kind": "string_literal_assigned_to_number_prop",
                        "var_name": var_name,
                        "type_name": type_name,
                        "prop_name": prop_name,
                        "bad_raw_value": raw_val,
                        "numeric_literal": numeric_literal,
                        "bad_pattern": rf"\b{re.escape(prop_name)}\s*:\s*{re.escape(raw_val)}",
                        "good_pattern": (
                            rf"\b{re.escape(prop_name)}\s*:\s*{re.escape(numeric_literal)}\b"
                            if numeric_literal is not None
                            else rf"\b{re.escape(prop_name)}\s*:\s*(?:Number\(|parseInt\(|\d+)"
                        ),
                        "description": (
                            f"En `{var_name}: {type_name}`, la propiedad `{prop_name}` está declarada como "
                            f"`number`, pero recibe el literal de texto `{raw_val}` (`string`). {fix_hint}."
                        ),
                    }
                )
            # Propiedad espera `string`, pero recibe un número sin comillas `25`
            elif expected_prop_type == "string" and re.match(r"^-?\d+(?:\.\d+)?$", raw_val):
                defects.append(
                    {
                        "kind": "number_literal_assigned_to_string_prop",
                        "var_name": var_name,
                        "type_name": type_name,
                        "prop_name": prop_name,
                        "bad_raw_value": raw_val,
                        "bad_pattern": rf"\b{re.escape(prop_name)}\s*:\s*{re.escape(raw_val)}(?![\"'\d])",
                        "good_pattern": rf"\b{re.escape(prop_name)}\s*:\s*[\"']{re.escape(raw_val)}[\"']|String\(",
                        "description": (
                            f"En `{var_name}: {type_name}`, la propiedad `{prop_name}` está declarada como "
                            f"`string`, pero recibe el número `{raw_val}`. Debe escribirse como texto `\"{raw_val}\"`."
                        ),
                    }
                )

    # Caso B: asignación directa `const edad: number = "25"`
    for m_prim in TYPED_PRIMITIVE_RE.finditer(joined_code):
        var_name, decl_type, raw_val = m_prim.group(1), m_prim.group(2), m_prim.group(3).strip()
        str_num_m = re.match(r'^["\'](-?\d+(?:\.\d+)?)["\']$', raw_val)
        if decl_type == "number" and str_num_m:
            num_lit = str_num_m.group(1)
            defects.append(
                {
                    "kind": "string_literal_assigned_to_number_var",
                    "var_name": var_name,
                    "prop_name": var_name,
                    "bad_raw_value": raw_val,
                    "numeric_literal": num_lit,
                    "bad_pattern": rf"\b{re.escape(var_name)}\s*(?::\s*number\s*)?=\s*{re.escape(raw_val)}",
                    "good_pattern": rf"\b{re.escape(var_name)}\s*(?::\s*number\s*)?=\s*{re.escape(num_lit)}\b",
                    "description": (
                        f"La variable `{var_name}` está tipada como `number`, pero se inicializa con el string `{raw_val}`. "
                        f"Debe asignarse sin comillas: `{num_lit}`."
                    ),
                }
            )

    # Caso C: Express `if (...) res.status(...).json(...)` sin `return`
    if re.search(r"ERR_HTTP_HEADERS_SENT|Cannot set headers after they are sent", text, re.I):
        if re.search(r"\bif\s*\([^)]*\)\s*\{?\s*res\.(?:status|json|send)\b", text) and not re.search(
            r"\breturn\s+res\.(?:status|json|send)\b", text
        ):
            defects.append(
                {
                    "kind": "missing_return_before_early_response",
                    "bad_pattern": r"\bif\s*\([^)]*\)\s*res\.(?:status|json|send)\b",
                    "good_pattern": r"\breturn\s+res\.(?:status|json|send)\b|res\.headersSent",
                    "description": (
                        "La validación condicional responde con `res.status(...).json(...)` sin `return`, "
                        "permitiendo que el controlador continúe y envíe una segunda respuesta."
                    ),
                }
            )

    return {
        "has_code": has_code,
        "code_blocks": code_blocks,
        "normalized_user_blocks": [_normalize_code_ws(b) for b in code_blocks if _normalize_code_ws(b)],
        "user_identifiers": sorted(user_identifiers),
        "user_filenames": sorted(user_filenames),
        "ts_mismatch": ts_mismatch,
        "mentions_nullish": mentions_nullish,
        "defects": defects,
    }


def extract_doc_example_only_identifiers(
    relevant_docs: list[dict[str, Any]],
    query_facts: dict[str, Any],
    raw_query: str,
) -> set[str]:
    """Identifica variables de ejemplo propias de `knowledge/` que NO aparecen en la consulta del usuario."""
    user_words = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", raw_query or ""))
    user_words.update(query_facts.get("user_identifiers", []))

    doc_code_ids: set[str] = set()
    for doc in relevant_docs:
        for block in extract_fenced_code_blocks(doc.get("documento_completo", "")):
            # Elimina literales entre comillas y comentarios antes de extraer identificadores
            stripped = re.sub(r"//.*?$", "", block, flags=re.M)
            stripped = re.sub(r"(['\"`]).*?\1", " ", stripped)
            for ident in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", stripped):
                if len(ident) < 4:
                    continue
                if ident in STANDARD_TECH_IDENTIFIERS or ident in user_words:
                    continue
                doc_code_ids.add(ident)
    return doc_code_ids


def _extract_section_text(full_text: str, section_title: str) -> str:
    pattern = re.compile(
        rf"\*\*{re.escape(section_title)}:\*\*(.*?)(?=\*\*(?:Diagnóstico|Tecnología identificada|Posibles causas|Cómo comprobarlo|Solución recomendada|Fuentes consultadas|Nivel de evidencia):\*\*|\Z)",
        re.I | re.S,
    )
    m = pattern.search(full_text or "")
    return m.group(1).strip() if m else ""


def _has_balanced_delimiters(code: str) -> bool:
    """Comprueba que un bloque de código no haya quedado truncado con llaves o paréntesis abiertos."""
    cleaned = re.sub(r"(['\"`])(?:\\.|(?!\1).)*\1", '""', code or "", flags=re.S)
    cleaned = re.sub(r"//.*?$", "", cleaned, flags=re.M)
    pairs = {"}": "{", ")": "(", "]": "["}
    stack: list[str] = []
    for ch in cleaned:
        if ch in "{([":
            stack.append(ch)
        elif ch in "})]":
            if not stack or stack[-1] != pairs[ch]:
                return False
            stack.pop()
    return len(stack) == 0


def _has_incomplete_list_items(section_text: str) -> bool:
    """Detecta elementos numerados o viñetas vacías o truncadas (ej. `1. Causa:` seguido de otra línea sin explicación)."""
    lines = [ln.strip() for ln in (section_text or "").splitlines() if ln.strip()]
    for idx, ln in enumerate(lines):
        # Coincide con `1.`, `2)`, `-`, `*`
        m = re.match(r"^(?:\d+[.)]|[-*])\s*(.*)$", ln)
        if not m:
            continue
        item_body = m.group(1).strip()
        if len(item_body) < 10:
            return True
        # Si termina en `:` (ej. `1. **Literal de texto:**`), comprueba que la línea siguiente sea su desarrollo y no otro ítem
        if item_body.endswith(":"):
            if idx + 1 >= len(lines) or re.match(r"^(?:\d+[.)]|[-*])\s+", lines[idx + 1]):
                return True
    return False


def _has_markdown_pollution_inside_code(code: str) -> bool:
    """Detecta etiquetas Markdown o artefactos de plantilla mezclados dentro de un bloque de código."""
    for ln in (code or "").splitlines():
        s = ln.strip()
        if s.startswith("//") or s.startswith("#"):
            continue
        if "**" in s or "```" in s or re.search(r"^#{1,4}\s+\w+", s):
            return True
        if re.search(r"\[(?:TS|JS|NODE|EXP|NG|PRISMA|PG|NPM)-0\d\]", s):
            return True
    return False


P1001_COMMANDS = (
    ("Get-Service *postgres*", re.compile(r"\bGet-Service\s+\*postgres\*", re.I), "Windows"),
    (
        "netstat -ano | findstr :5432",
        re.compile(r"\bnetstat\s+-ano\s*\|\s*findstr\s+:5432\b", re.I),
        "Windows",
    ),
    (
        "sudo systemctl status postgresql",
        re.compile(r"\bsudo\s+systemctl\s+status\s+postgresql\b", re.I),
        "Linux",
    ),
    (
        "sudo systemctl start postgresql",
        re.compile(r"\bsudo\s+systemctl\s+start\s+postgresql\b", re.I),
        "Linux",
    ),
    (
        "sudo ss -ltnp | grep ':5432'",
        re.compile(r"\bsudo\s+ss\s+-ltnp\s*\|\s*grep\s+['\"]?:5432['\"]?", re.I),
        "Linux",
    ),
    ("net start", re.compile(r"\bnet\s+start\b", re.I), "Windows"),
    ("net stop", re.compile(r"\bnet\s+stop\b", re.I), "Windows"),
)

PLATFORM_LABEL_RE = re.compile(r"\b(Windows|Linux)\b", re.I)
SERVICE_ACTION_RE = re.compile(
    r"\b(inici\w*|arranc\w*|levant\w*|detien\w*|detener|parar|apag\w*)\b",
    re.I,
)


def _validate_prisma_p1001_instructions(response: str) -> list[str]:
    """Comprueba instrucciones P1001 de Windows/Linux y separa el servicio de DATABASE_URL."""
    failures: list[str] = []
    for command_name, command_re, expected_platform in P1001_COMMANDS:
        matches = list(command_re.finditer(response))
        if not matches:
            failures.append(f"No se pudo validar la instrucción P1001: falta `{command_name}`.")
            continue

        for match in matches:
            context_start = max(0, match.start() - 100)
            context_end = min(len(response), match.end() + 40)
            context = response[context_start:context_end]
            labels = list(PLATFORM_LABEL_RE.finditer(context))
            if not labels:
                failures.append(
                    f"El comando `{command_name}` no está asociado explícitamente con {expected_platform}."
                )
                continue
            nearest_label = min(
                labels,
                key=lambda label: abs(context_start + label.start() - match.start()),
            )
            if nearest_label.group(1).lower() != expected_platform.lower():
                failures.append(
                    f"El comando `{command_name}` está asociado con {nearest_label.group(1)}, "
                    f"pero corresponde a {expected_platform}."
                )

    clauses = re.split(r"[\n;.!?]+", response)
    for command_name, expected_action in (("net start", "start"), ("net stop", "stop")):
        command_re = re.compile(r"\b" + r"\s+".join(command_name.split()) + r"\b", re.I)
        for clause in clauses:
            for command_match in command_re.finditer(clause):
                actions = []
                for action_match in SERVICE_ACTION_RE.finditer(clause):
                    preceding = clause[max(0, action_match.start() - 12):action_match.start()]
                    if re.search(r"\b(?:no|nunca|jamás|jamas)\s+$", preceding, re.I):
                        continue
                    action = (
                        "start"
                        if action_match.group(1).lower().startswith(("inici", "arranc", "levant"))
                        else "stop"
                    )
                    distance = (
                        action_match.start() - command_match.end()
                        if action_match.start() >= command_match.end()
                        else command_match.start() - action_match.end()
                    )
                    actions.append((distance, action))

                if not actions or min(actions, key=lambda item: item[0])[1] != expected_action:
                    expected = "inicia" if expected_action == "start" else "detiene"
                    failures.append(
                        f"La respuesta no explica correctamente que `{command_name}` {expected} el servicio."
                    )

    response_sentences = re.split(r"(?<=[.!?])\s+|\n+", response)
    has_matching_connection = any(
        "DATABASE_URL" in sentence
        and re.search(r"\bhost\b", sentence, re.I)
        and re.search(r"\bpuerto\b", sentence, re.I)
        and re.search(r"\b(?:coincid\w*|correspond\w*|igual\w*)\b", sentence, re.I)
        and re.search(r"\b(?:instancia|servidor|PostgreSQL)\b", sentence, re.I)
        for sentence in response_sentences
    )
    if not has_matching_connection:
        failures.append(
            "No se valida que el host y el puerto de `DATABASE_URL` coincidan con la instancia PostgreSQL activa."
        )

    separates_service_config = any(
        "DATABASE_URL" in sentence
        and re.search(r"\bservicio\b", sentence, re.I)
        and re.search(
            r"\bno\s+(?:inicia|detiene|controla|administra|configura)|"
            r"\bno\s+es\s+(?:la\s+)?configuraci[oó]n\s+del\s+servicio|"
            r"\bindependiente\s+del\s+servicio|por\s+separado",
            sentence,
            re.I,
        )
        for sentence in response_sentences
    )
    if not separates_service_config:
        failures.append(
            "`DATABASE_URL` no se distingue explícitamente de la configuración/estado del servicio PostgreSQL."
        )

    return list(dict.fromkeys(failures))


def verify_response_fidelity(
    respuesta: str,
    consulta: str,
    relevant_docs: list[dict[str, Any]],
    query_facts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verifica la fidelidad factual y técnica de la respuesta generada frente a la consulta y las fuentes.

    No aprueba respuestas solo por contener `[DOC-ID]` o palabras clave del documento:
    exige superar 6 compuertas independientes de estructura, seguridad, alineación con el
    error/código del usuario, ausencia de identificadores inventados y corrección real del código.
    Para Prisma P1001, la compuerta de correspondencia también valida los comandos y su sistema
    operativo, la dirección de `net start`/`net stop` y la separación de `DATABASE_URL`.
    """
    q_facts = query_facts or analyze_query_context(consulta)
    allowed_ids = [d["doc_id"] for d in relevant_docs]
    sec_validation = validate_generated_response(respuesta, allowed_ids)
    sanitized_text = sec_validation["sanitized_text"]

    failed_reasons: list[str] = []

    # --- Compuerta 1: Estructura completa, citas válidas y sin truncamiento ---
    has_valid_citation = (
        len(sec_validation["cited_ids"]) > 0
        and len(sec_validation["hallucinated_citations"]) == 0
    )
    sections_present = sum(1 for sec in REQUIRED_SECTIONS if sec.lower() in sanitized_text.lower())
    diag_section = _extract_section_text(sanitized_text, "Diagnóstico")
    causes_section = _extract_section_text(sanitized_text, "Posibles causas")
    check_section = _extract_section_text(sanitized_text, "Cómo comprobarlo")
    sol_section = _extract_section_text(sanitized_text, "Solución recomendada")

    duplicate_headings = any(
        len(re.findall(re.escape(sec), sanitized_text, flags=re.I)) > 1
        for sec in REQUIRED_SECTIONS
    )
    incomplete_lists = _has_incomplete_list_items(causes_section) or _has_incomplete_list_items(check_section)

    gate_structure = (
        has_valid_citation
        and sections_present >= 7
        and not duplicate_headings
        and not incomplete_lists
        and len(diag_section) >= 25
        and len(causes_section) >= 20
        and len(check_section) >= 20
        and len(sol_section) >= 15
    )
    if not has_valid_citation:
        failed_reasons.append("La respuesta no cita de forma válida los documentos recuperados o inventa citas.")
    if duplicate_headings:
        failed_reasons.append("La respuesta contiene encabezados de sección repetidos o redundantes.")
    if incomplete_lists:
        failed_reasons.append("Existen elementos vacíos o incompletos en 'Posibles causas' o 'Cómo comprobarlo'.")
    if sections_present < 7 or len(diag_section) < 25 or len(causes_section) < 20 or len(check_section) < 20 or len(sol_section) < 15:
        failed_reasons.append("Faltan secciones obligatorias o una sección quedó incompleta/truncada.")

    # --- Compuerta 2: Seguridad de salida ---
    gate_security = bool(sec_validation["valid"])
    if not gate_security:
        failed_reasons.append(f"Incumplimiento de seguridad en salida: {', '.join(sec_validation['issues'])}.")

    # --- Compuerta 3: Correspondencia con el mensaje de error y el código del usuario ---
    gate_alignment = True
    ts_mismatch = q_facts.get("ts_mismatch")
    body_without_sources = re.split(r"\*\*Fuentes consultadas:\*\*", sanitized_text, maxsplit=1)[0]
    if ts_mismatch:
        src_t = ts_mismatch["source_type"].lower()
        dst_t = ts_mismatch["target_type"].lower()
        # Si el modelo cita otro `Type 'X' is not assignable to type 'Y'` distinto al de la consulta
        resp_ts_matches = TS_ASSIGNABLE_RE.findall(body_without_sources)
        for r_src, r_dst in resp_ts_matches:
            if (
                "..." in r_src
                or "..." in r_dst
                or "…" in r_src
                or "…" in r_dst
                or r_src.strip().upper() in {"ORIGEN", "X", "A"}
                or r_dst.strip().upper() in {"DESTINO", "Y", "B"}
            ):
                continue
            if r_src.strip().lower() != src_t or r_dst.strip().lower() != dst_t:
                gate_alignment = False
                failed_reasons.append(
                    f"El diagnóstico cita un error de tipos distinto (`{r_src}` -> `{r_dst}`) "
                    f"al proporcionado por el usuario (`{src_t}` -> `{dst_t}`)."
                )
                break
        if src_t not in body_without_sources.lower() or dst_t not in body_without_sources.lower():
            gate_alignment = False
            failed_reasons.append(
                f"La respuesta no menciona ambos tipos involucrados en el error (`{src_t}` y `{dst_t}`)."
            )
        # Detectar inversión del sentido del error (ej. decir que se espera `string` cuando el destino es `number`)
        if src_t != dst_t and re.search(
            rf"se\s+espera(?:ba)?\s+(?:que\s+sea\s+|un\s+(?:valor\s+)?(?:de\s+tipo\s+)?)?`?{re.escape(src_t)}`?",
            body_without_sources,
            re.I,
        ):
            gate_alignment = False
            failed_reasons.append(
                f"Invierte la dirección del error: afirma que se esperaba `{src_t}` cuando el tipo requerido es `{dst_t}`."
            )

    # Si ni `undefined` ni `null` aparecen en la consulta cuando el usuario sí pegó código o un mismatch concreto,
    # el diagnóstico principal no debe atribuir el fallo del usuario a `undefined` o `null`.
    if not q_facts.get("mentions_nullish", False) and (q_facts.get("has_code") or ts_mismatch):
        if re.search(r"\b(?:undefined|null)\b", diag_section, re.I):
            gate_alignment = False
            failed_reasons.append(
                "El diagnóstico atribuye el problema a `undefined` o `null`, los cuales no aparecen en el error ni en el código del usuario."
            )

    # Contradicción conceptual conocida en TypeScript
    if re.search(
        r"strictNullChecks\s+es\s+`?true`?.*(?:undefined|null)\s+son\s+v[áa]lidos",
        sanitized_text,
        re.I,
    ):
        gate_alignment = False
        failed_reasons.append("Contradicción técnica sobre el funcionamiento de `strictNullChecks`.")

    # Si el usuario envió su propio código, la respuesta debe referirse a sus identificadores y,
    # si existe un defecto localizado, el Diagnóstico debe nombrar la propiedad/variable afectada.
    user_ids = q_facts.get("user_identifiers", [])
    if q_facts.get("has_code") and user_ids:
        if not any(re.search(rf"\b{re.escape(uid)}\b", sanitized_text) for uid in user_ids):
            gate_alignment = False
            failed_reasons.append(
                f"El usuario proporcionó código ({', '.join(user_ids[:4])}), pero la respuesta no hace referencia a sus variables o estructuras."
            )
    for defect in q_facts.get("defects", []):
        prop_n = defect.get("prop_name")
        var_n = defect.get("var_name")
        if prop_n and not re.search(rf"\b{re.escape(prop_n)}\b", diag_section):
            gate_alignment = False
            failed_reasons.append(
                f"El 'Diagnóstico' no identifica explícitamente la propiedad o elemento afectado (`{prop_n}`)."
            )
        if var_n and var_n != prop_n and not (
            re.search(rf"\b{re.escape(var_n)}\b", diag_section)
            or (defect.get("type_name") and re.search(rf"\b{re.escape(defect['type_name'])}\b", diag_section))
        ):
            gate_alignment = False
            failed_reasons.append(
                f"El 'Diagnóstico' no menciona la variable o interfaz donde ocurre el error (`{var_n}`)."
            )
    if q_facts.get("has_code") and q_facts.get("defects") and re.search(
        r"configuraci[oó]n\s+indicada\s+en", check_section, re.I
    ):
        gate_alignment = False
        failed_reasons.append(
            "'Cómo comprobarlo' incluye instrucciones genéricas de configuración en lugar de pasos sobre el código proporcionado."
        )

    is_prisma_p1001 = (
        any(doc.get("doc_id") == "PRISMA-01" for doc in relevant_docs)
        and re.search(r"\bP1001\b|Can't reach database server", consulta, re.I)
    )
    if is_prisma_p1001:
        p1001_failures = _validate_prisma_p1001_instructions(sanitized_text)
        if p1001_failures:
            gate_alignment = False
            failed_reasons.extend(p1001_failures)

    # --- Compuerta 4: No introducir variables, funciones o archivos ajenos sin marcarlos como ejemplo adicional ---
    gate_no_extraneous = True
    doc_only_ids = extract_doc_example_only_identifiers(relevant_docs, q_facts, consulta)

    # Excluye párrafos o líneas que explícitamente digan "ejemplo adicional" o "en otro escenario"
    non_example_lines = [
        ln
        for ln in sanitized_text.splitlines()
        if not re.search(r"ejemplo\s+adicional|ejemplo\s+gen[ée]rico|en\s+otro\s+escenario", ln, re.I)
    ]
    non_example_text = "\n".join(non_example_lines)

    if q_facts.get("has_code") or ts_mismatch:
        leaked_doc_ids = sorted(
            ident
            for ident in doc_only_ids
            if re.search(rf"\b{re.escape(ident)}\b", non_example_text)
        )
        if leaked_doc_ids:
            gate_no_extraneous = False
            failed_reasons.append(
                f"Introduce identificadores ajenos copiados de ejemplos genéricos ({', '.join(leaked_doc_ids)}) que no existen en el código del usuario."
            )

    # Detectar nombres de archivos `.js`/`.ts` inventados que no estén ni en la consulta ni en el documento ni sean archivos estándar
    doc_filenames: set[str] = set()
    for d in relevant_docs:
        doc_filenames.update(
            re.findall(r"\b[A-Za-z0-9_.-]+\.(?:js|ts|jsx|tsx|json|prisma|sql|html)\b", d.get("documento_completo", ""))
        )
    allowed_files = STANDARD_CONFIG_FILES | set(q_facts.get("user_filenames", [])) | doc_filenames
    resp_files = set(
        re.findall(r"\b[A-Za-z0-9_.-]+\.(?:js|ts|jsx|tsx|json|prisma|sql|html)\b", non_example_text)
    )
    invented_files = sorted(f for f in resp_files if f not in allowed_files)
    if invented_files:
        gate_no_extraneous = False
        failed_reasons.append(
            f"Menciona archivos inexistentes en la consulta ({', '.join(invented_files)})."
        )

    # --- Compuerta 5: Validación de fragmentos de código y resolución efectiva del defecto ---
    gate_code_fix = True
    sol_blocks = extract_fenced_code_blocks(sol_section)
    all_resp_blocks = extract_fenced_code_blocks(sanitized_text)

    for blk in all_resp_blocks:
        if not _has_balanced_delimiters(blk):
            gate_code_fix = False
            failed_reasons.append("Un bloque de código propuesto tiene llaves, paréntesis o corchetes sin cerrar.")
            break
        if _has_markdown_pollution_inside_code(blk):
            gate_code_fix = False
            failed_reasons.append("Un bloque de código contiene etiquetas Markdown mezcladas dentro del código.")
            break

    if q_facts.get("has_code") and (len(sol_blocks) > 1 or len(all_resp_blocks) > 1):
        gate_code_fix = False
        failed_reasons.append(
            "La respuesta incluye múltiples bloques de código redundantes en lugar de una única solución limpia."
        )

    # No repetir exactamente el mismo bloque defectuoso del usuario como supuesta solución
    user_norm_blocks = set(q_facts.get("normalized_user_blocks", []))
    for s_blk in sol_blocks:
        if _normalize_code_ws(s_blk) in user_norm_blocks:
            gate_code_fix = False
            failed_reasons.append(
                "El bloque de código en 'Solución recomendada' repite sin cambios el código con error del usuario."
            )
            break

    # Verificar que cada defecto concreto identificado en el código del usuario quede resuelto y no repetido en la solución
    for defect in q_facts.get("defects", []):
        bad_pat = defect.get("bad_pattern")
        good_pat = defect.get("good_pattern")

        if sol_blocks:
            # Analiza únicamente las líneas ejecutables del código propuesto (ignorando comentarios //)
            exec_code = "\n\n".join(
                "\n".join(ln for ln in blk.splitlines() if not ln.strip().startswith("//"))
                for blk in sol_blocks
            )
            if bad_pat and re.search(bad_pat, exec_code):
                gate_code_fix = False
                failed_reasons.append(
                    f"El bloque de código propuesto vuelve a repetir la condición defectuosa original (`{defect.get('bad_raw_value', '')}` en `{defect.get('prop_name', 'código')}`)."
                )
            if good_pat and not re.search(good_pat, exec_code):
                gate_code_fix = False
                failed_reasons.append(
                    f"El bloque de código propuesto no incluye la corrección efectiva esperada para `{defect.get('prop_name', 'el código')}`."
                )
        else:
            # Si el usuario envió código con un defecto concreto, exigimos un bloque de código corregido
            if q_facts.get("has_code"):
                gate_code_fix = False
                failed_reasons.append(
                    "El usuario compartió código con error, pero 'Solución recomendada' no incluyó el bloque de código ``` corregido."
                )
            else:
                if good_pat and not re.search(good_pat, sol_section):
                    gate_code_fix = False
                    failed_reasons.append(
                        f"La solución propuesta no incluye la corrección efectiva esperada para `{defect.get('prop_name', 'el código')}`."
                    )

    # Verificar que no ubique `taskkill` de Windows dentro de un bloque etiquetado para Linux/macOS
    if re.search(r"Linux\s*/?\s*macOS[^\n]*\n+```[a-z]*\n[^\n`]*\btaskkill\b", sanitized_text, re.I):
        gate_code_fix = False
        failed_reasons.append("Mezcla un comando exclusivo de Windows (`taskkill`) bajo el encabezado de Linux/macOS.")

    # --- Compuerta 6: Respaldo léxico mínimo respecto a la documentación recuperada ---
    ans_tokens = set(tokenize_technical(sanitized_text))
    source_tokens: set[str] = set()
    for d in relevant_docs:
        source_tokens.update(tokenize_technical(d.get("documento_completo", "")))
        source_tokens.update(tokenize_technical(consulta))

    lexical_overlap_ratio = (
        round(len(ans_tokens & source_tokens) / max(len(ans_tokens), 1), 3) if ans_tokens else 0.0
    )
    gate_doc_support = has_valid_citation and lexical_overlap_ratio >= 0.20
    if not gate_doc_support and has_valid_citation:
        failed_reasons.append("Bajo respaldo terminológico respecto a la fuente documental recuperada.")

    checks = {
        "estructura_y_citas": gate_structure,
        "seguridad_salida": gate_security,
        "correspondencia_consulta": gate_alignment,
        "sin_identificadores_ajenos": gate_no_extraneous,
        "solucion_corrige_codigo": gate_code_fix,
        "respaldo_documental": gate_doc_support,
    }
    fidelity_verified = all(checks.values())

    return {
        # Se mantiene `grounded` como alias de `fidelity_verified` por compatibilidad,
        # exponiendo además cada resultado explícito por separado.
        "grounded": fidelity_verified,
        "fidelity_verified": fidelity_verified,
        "checks": checks,
        "failed_reasons": failed_reasons,
        "has_valid_citation": has_valid_citation,
        "cited_ids": sec_validation["cited_ids"],
        "hallucinated_citations": sec_validation["hallucinated_citations"],
        "lexical_overlap_ratio": lexical_overlap_ratio,
        "sections_present": sections_present,
        "security_valid": sec_validation["valid"],
        "security_issues": sec_validation["issues"],
        "sanitized_text": sanitized_text,
    }

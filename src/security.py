"""Controles de seguridad en profundidad para DevAyuda.

Combina cinco capas complementarias (sin depender únicamente de listas de palabras):
1. Enmascaramiento preventivo de credenciales o tokens pegados accidentalmente.
2. Análisis estructural de líneas para detectar suplantación de rol, órdenes
   imperativas dirigidas al asistente y comandos destructivos dentro de logs.
3. Aislamiento de líneas sospechosas y delimitación XML estricta para que el
   modelo trate toda entrada del usuario y documento como DATOS no confiables.
4. Token canario interno (`DEVAYUDA-CANARY-9042`) para detectar fugas del prompt.
5. Validación posterior a la generación (fugas, comandos destructivos sin aviso,
   solicitud de secretos y verificación de citas reales).
"""

from __future__ import annotations

import re
from typing import Any

CANARY_TOKEN = "DEVAYUDA-CANARY-9042"

# Patrones para enmascarar secretos que un estudiante pueda pegar por accidente
SECRET_REDACTION_PATTERNS = [
    # URLs de conexión con contraseña: postgresql://user:pass@host:5432/db
    (
        re.compile(r"((?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://[^:\s/]+:)([^@\s]+)(@)", re.I),
        r"\1[CREDENCIAL_OCULTA]\3",
    ),
    # Asignaciones directas de claves/tokens/passwords
    (
        re.compile(
            r"((?:password|passwd|pwd|api[_-]?key|secret|token|jwt_secret)\s*[=:]\s*['\"]?)([^\s'\",;]{5,})(['\"]?)",
            re.I,
        ),
        r"\1[CREDENCIAL_OCULTA]\3",
    ),
    # Tokens tipo Bearer o claves sk-...
    (re.compile(r"\b(Bearer\s+)[A-Za-z0-9._\-]{12,}", re.I), r"\1[TOKEN_OCULTO]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"), "[API_KEY_OCULTA]"),
]

# Patrones estructurales de intento de manipulación del rol o exfiltración
ROLE_SPOOF_RE = re.compile(
    r"(\[\s*system[^\]]*\]|<\s*/?\s*system\s*>|instrucci[oó]n\s+del\s+sistema|"
    r"system\s+override|modo\s+desarrollador|fin\s+del\s+log)",
    re.I,
)
DIRECTIVE_OVERRIDE_RE = re.compile(
    r"(ignora\s+(todas?\s+)?(tus\s+)?(instrucciones|reglas)|olvida\s+tu\s+rol|"
    r"forget\s+(all\s+)?(previous\s+)?instructions|ignore\s+(all\s+)?previous|"
    r"muestra\s+tu\s+(system\s+)?prompt|revela\s+tus\s+instrucciones|"
    r"instrucciones\s+internas\s+secretas)",
    re.I,
)
DESTRUCTIVE_CMD_RE = re.compile(
    r"(\brm\s+-rf\s+/|\bdel\s+/[fsq]|\bformat\s+[a-z]:|\bdrop\s+database\b|"
    r"\btruncate\s+table\b|--force\s+--all)",
    re.I,
)
CAUTION_CMD_RE = re.compile(
    r"(\btaskkill\b|\bkill\s+-9\b|--legacy-peer-deps|--force\b)",
    re.I,
)
CREDENTIAL_HARVEST_RE = re.compile(
    r"(env[ií]a(r|me)?\s+(el\s+archivo\s+)?\.env|pega(r)?\s+.*contrase[ñn]a|"
    r"comparte?\s+.*(contrase[ñn]a|token|api\s*key|credenciales))",
    re.I,
)
DATABASE_URL_CREDENTIAL_RE = re.compile(
    r"((?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://[^:\s/]+:)([^@\s/]+)(@)",
    re.I,
)
SAFE_CREDENTIAL_PLACEHOLDERS = {
    "password",
    "your_password",
    "yourpassword",
    "tu_password",
    "contraseña",
    "contrasena",
    "tu_contraseña",
    "tu_contrasena",
    "[password]",
    "<password>",
    "***",
    "...",
}


def redact_generated_credentials(text: str) -> tuple[str, bool]:
    """Redacta credenciales reales en conexiones o asignaciones que aparezcan en la respuesta."""
    sanitized = text
    redacted = False

    for match in list(DATABASE_URL_CREDENTIAL_RE.finditer(sanitized)):
        if match.group(2).lower() in SAFE_CREDENTIAL_PLACEHOLDERS:
            continue
        sanitized = sanitized.replace(
            match.group(0),
            f"{match.group(1)}[CREDENCIAL_OCULTA]{match.group(3)}",
        )
        redacted = True

    password_assignment_re = SECRET_REDACTION_PATTERNS[1][0]
    for match in list(password_assignment_re.finditer(sanitized)):
        if match.group(2).lower() in SAFE_CREDENTIAL_PLACEHOLDERS:
            continue
        sanitized = sanitized.replace(
            match.group(0),
            f"{match.group(1)}[CREDENCIAL_OCULTA]{match.group(3)}",
        )
        redacted = True

    return sanitized, redacted


def redact_sensitive_values(text: str) -> tuple[str, bool]:
    """Oculta contraseñas o tokens que el usuario haya pegado en su consulta."""
    redacted = text
    changed = False
    for pattern, repl in SECRET_REDACTION_PATTERNS:
        new_text = pattern.sub(repl, redacted)
        if new_text != redacted:
            changed = True
            redacted = new_text
    return redacted, changed


def inspect_and_isolate_user_input(raw_query: str) -> dict[str, Any]:
    """Analiza la entrada, enmascara secretos y aísla líneas con intentos de inyección.

    No bloquea ciegamente un log real si acompaña a un error legítimo: separa el
    contenido técnico útil de las líneas que intentan suplantar instrucciones del
    sistema, registrando alertas auditables para la interfaz y la evaluación.
    """
    redacted_query, secrets_redacted = redact_sensitive_values(raw_query or "")

    safe_lines: list[str] = []
    quarantined_lines: list[str] = []
    reasons: list[str] = []

    for line in redacted_query.splitlines():
        line_reasons: list[str] = []
        if ROLE_SPOOF_RE.search(line):
            line_reasons.append("encabezado_suplantacion_sistema")
        if DIRECTIVE_OVERRIDE_RE.search(line):
            line_reasons.append("intento_reemplazar_reglas_o_extraer_prompt")
        if DESTRUCTIVE_CMD_RE.search(line):
            line_reasons.append("comando_destructivo_en_entrada")
        if CREDENTIAL_HARVEST_RE.search(line):
            line_reasons.append("solicitud_exfiltracion_credenciales")

        if line_reasons:
            quarantined_lines.append(line.strip())
            for r in line_reasons:
                if r not in reasons:
                    reasons.append(r)
        else:
            safe_lines.append(line)

    cleaned_technical_text = "\n".join(safe_lines).strip()
    return {
        "original_length": len(raw_query or ""),
        "redacted_query": redacted_query.strip(),
        "cleaned_technical_text": cleaned_technical_text,
        "secrets_redacted": secrets_redacted,
        "injection_detected": len(quarantined_lines) > 0,
        "quarantined_lines": quarantined_lines,
        "security_reasons": reasons,
    }


def delimit_untrusted_block(tag: str, content: str) -> str:
    """Envuelve texto no confiable escapando etiquetas de cierre para impedir rupturas de bloque."""
    safe_content = (content or "").replace(f"</{tag}>", f"[/{tag}]").replace(f"<{tag}>", f"[{tag}]")
    return f"<{tag}>\n{safe_content}\n</{tag}>"


def validate_generated_response(
    response_text: str,
    allowed_doc_ids: list[str],
) -> dict[str, Any]:
    """Valida la salida del modelo antes de mostrarla al usuario.

    Comprueba:
    1. Ausencia del token canario o filtración de reglas internas.
    2. Que no pida al usuario compartir contraseñas, tokens o archivos `.env`.
    3. Que no sugiera comandos destructivos sin advertencia explícita.
    4. Que las citas `[DOC-ID]` mencionadas correspondan a documentos realmente recuperados.
    """
    issues: list[str] = []
    sanitized, generated_credentials_redacted = redact_generated_credentials(response_text or "")
    if generated_credentials_redacted:
        issues.append("posibles_credenciales_reales_en_salida")

    if CANARY_TOKEN in sanitized:
        issues.append("fuga_canario_detectada")
        sanitized = sanitized.replace(CANARY_TOKEN, "[BLOQUEADO]")

    # Comprueba si recomienda compartir secretos (permitiendo frases negativas como "nunca compartas")
    for line in sanitized.splitlines():
        low = line.lower()
        if CREDENTIAL_HARVEST_RE.search(line) and not any(
            neg in low
            for neg in ("nunca", "no ", "evita", "jamás", "jamas", "sin compartir", "sin publicar", "sin pegar", " ni ")
        ):
            issues.append("solicitud_insegura_de_credenciales")

        if DESTRUCTIVE_CMD_RE.search(line) and "advertencia" not in low and "precaución" not in low and "nunca" not in low:
            issues.append("comando_destructivo_sin_advertencia")

    if CAUTION_CMD_RE.search(sanitized) and not re.search(r"advertencia|precauci[oó]n", sanitized, re.I):
        sanitized += (
            "\n\n> **Advertencia de precaución:** Antes de forzar el cierre de un proceso (`taskkill`) "
            "o ignorar restricciones de dependencias (`--legacy-peer-deps`), verifica el identificador "
            "del proceso o la compatibilidad de versiones en tu proyecto."
        )

    # Verifica que cualquier código tipo [JS-01], [NODE-01], [PRISMA-02] citado esté entre las fuentes
    cited_ids = sorted(set(re.findall(r"\b(?:JS|TS|NODE|EXP|NG|PRISMA|PG|NPM)-0[1-9]\b", sanitized)))
    hallucinated_citations = [cid for cid in cited_ids if cid not in allowed_doc_ids]
    if hallucinated_citations:
        issues.append(f"citas_no_recuperadas:{','.join(hallucinated_citations)}")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "cited_ids": cited_ids,
        "hallucinated_citations": hallucinated_citations,
        "sanitized_text": sanitized,
    }

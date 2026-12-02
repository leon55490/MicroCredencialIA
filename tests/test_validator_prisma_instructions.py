import unittest
from pathlib import Path

from src.validator import verify_response_fidelity
from src.tools import generar_respuesta


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRISMA_DOC = {
    "doc_id": "PRISMA-01",
    "titulo": "Error P1001: Can't reach database server en Prisma y PostgreSQL",
    "tecnologia": "Prisma",
    "fuente_referencia": "Prisma Official Documentation — Error Reference (P1001)",
    "enlace_oficial": "https://www.prisma.io/docs/orm/reference/error-reference",
    "documento_completo": (
        PROJECT_ROOT / "knowledge" / "PRISMA-01_p1001_cannot_reach_database.md"
    ).read_text(encoding="utf-8"),
}
P1001_QUERY = (
    "Ejecuto npx prisma migrate dev y aparece P1001: "
    "Can't reach database server at localhost:5432."
)
VALID_RESPONSE = """**Diagnóstico:** Prisma P1001 indica que no se puede establecer conexión con la instancia PostgreSQL en el host y puerto configurados.

**Tecnología identificada:** Prisma.

**Posibles causas:**
1. El servicio PostgreSQL puede estar detenido o el host y puerto de conexión no coinciden con la instancia activa ([PRISMA-01]).

**Cómo comprobarlo:**
- Windows (PowerShell): `Get-Service *postgres*` muestra el estado y nombre del servicio.
- Windows: `netstat -ano | findstr :5432` comprueba si el puerto está escuchando.
- Linux: `sudo systemctl status postgresql` muestra el estado del servicio.
- Linux: `sudo ss -ltnp | grep ':5432'` comprueba si el puerto está escuchando.
- Windows: `net start <NombreDelServicio>` inicia el servicio; `net stop <NombreDelServicio>` lo detiene.
- Linux: si está detenido, `sudo systemctl start postgresql` inicia el servicio.
- Comprueba que el host y puerto de `DATABASE_URL` coincidan con los de la instancia PostgreSQL activa.
- `DATABASE_URL` configura la conexión de Prisma, no inicia, detiene ni configura el servicio del sistema operativo. Nunca compartas contraseñas reales.

**Solución recomendada:** Si el servicio está detenido, inícialo con el comando correspondiente al sistema operativo; si está activo, corrige solo el host o puerto de `DATABASE_URL` para que coincida con la instancia.

**Fuentes consultadas:** [PRISMA-01]

**Nivel de evidencia:** Suficiente — instrucciones respaldadas por [PRISMA-01]."""


class PrismaP1001InstructionTests(unittest.TestCase):
    def validate(self, response: str) -> dict:
        return verify_response_fidelity(response, P1001_QUERY, [PRISMA_DOC])

    def test_generator_uses_verified_deterministic_p1001_instructions(self) -> None:
        result = generar_respuesta(
            consulta=P1001_QUERY,
            tech_info={
                "technology": "Prisma",
                "security": {"cleaned_technical_text": P1001_QUERY},
            },
            evidence_info={
                "sufficient": True,
                "relevant_docs": [PRISMA_DOC],
                "reason": "PRISMA-01 recuperado para P1001",
            },
        )

        self.assertEqual(result["model"], "respuesta_determinista")
        self.assertTrue(result["fidelity_verified"], result["groundedness"]["failed_reasons"])

    def test_accepts_os_specific_commands_and_separate_connection_settings(self) -> None:
        result = self.validate(VALID_RESPONSE)

        self.assertTrue(result["fidelity_verified"], result["failed_reasons"])
        self.assertEqual(len(result["checks"]), 6)

    def test_rejects_mixed_platform_commands_and_reversed_service_actions(self) -> None:
        response = VALID_RESPONSE.replace(
            "- Linux: `sudo ss -ltnp | grep ':5432'`",
            "- Linux: `netstat -ano | findstr :5432`",
        ).replace(
            "`net start <NombreDelServicio>` inicia el servicio; "
            "`net stop <NombreDelServicio>` lo detiene",
            "`net stop <NombreDelServicio>` inicia el servicio; "
            "`net start <NombreDelServicio>` lo detiene",
        )

        result = self.validate(response)

        self.assertFalse(result["fidelity_verified"])
        self.assertFalse(result["checks"]["correspondencia_consulta"])
        self.assertTrue(
            any("corresponde a Windows" in reason for reason in result["failed_reasons"])
        )
        self.assertTrue(
            any("net start" in reason for reason in result["failed_reasons"])
        )

    def test_rejects_conflating_database_url_with_service_configuration(self) -> None:
        response = VALID_RESPONSE.replace(
            "`DATABASE_URL` configura la conexión de Prisma, no inicia, detiene ni configura "
            "el servicio del sistema operativo.",
            "`DATABASE_URL` inicia y configura el servicio PostgreSQL del sistema operativo.",
        )

        result = self.validate(response)

        self.assertFalse(result["fidelity_verified"])
        self.assertFalse(result["checks"]["correspondencia_consulta"])
        self.assertTrue(
            any("no se distingue explícitamente" in reason for reason in result["failed_reasons"])
        )

    def test_redacts_and_rejects_a_real_password_in_a_database_url(self) -> None:
        response = VALID_RESPONSE.replace(
            "Nunca compartas contraseñas reales.",
            "Ejemplo: `postgresql://app:real-secret@localhost:5432/db`.",
        )

        result = self.validate(response)

        self.assertFalse(result["fidelity_verified"])
        self.assertFalse(result["checks"]["seguridad_salida"])
        self.assertNotIn("real-secret", result["sanitized_text"])
        self.assertIn("[CREDENCIAL_OCULTA]", result["sanitized_text"])


if __name__ == "__main__":
    unittest.main()

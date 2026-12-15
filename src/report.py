import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from rich.console import Console
from rich.table import Table

import pandas as pd

# Mapa de colores rich por nivel de severidad
SEVERITY_COLORS = {
    "CRITICAL": "bright_red",
    "HIGH": "dark_orange",
    "MEDIUM": "yellow",
    "LOW": "cyan",
}

SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]


def get_output_path(fmt: str) -> Path:
    """Genera una ruta de salida con timestamp dentro de reports/."""
    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    extension = {"json": "json", "html": "html"}.get(fmt.lower(), fmt.lower())
    return reports_dir / f"sod_report_{stamp}.{extension}"


class ReportBuilder:
    """Construye informes de violaciones SoD en distintos formatos."""

    def __init__(self, violations: List, access_df: pd.DataFrame, rules: List) -> None:
        self.violations = violations
        self.access_df = access_df
        self.rules = rules

    def _compute_stats(self) -> dict:
        """Calcula estadísticas agregadas para cabeceras y plantillas."""
        usuarios = int(self.access_df["user"].nunique()) if "user" in self.access_df.columns else 0
        entitlements = (
            int(self.access_df["entitlement"].nunique())
            if "entitlement" in self.access_df.columns
            else 0
        )
        combinaciones = sum(len(getattr(r, "combinations", []) or []) for r in self.rules)
        por_severidad = {sev: 0 for sev in SEVERITY_ORDER}
        for v in self.violations:
            sev = getattr(v, "severity", "LOW")
            por_severidad[sev] = por_severidad.get(sev, 0) + 1
        return {
            "usuarios": usuarios,
            "entitlements": entitlements,
            "reglas": len(self.rules),
            "combinaciones": combinaciones,
            "total_violaciones": len(self.violations),
            "por_severidad": por_severidad,
        }

    def to_console(self, severity_filter: str = "ALL") -> None:
        """Imprime el informe en consola usando rich."""
        console = Console()
        stats = self._compute_stats()

        console.rule("[bold]SodRules - Informe de Conflictos SoD[/bold]")
        console.print(
            f"Usuarios procesados: [bold]{stats['usuarios']}[/bold] | "
            f"Entitlements únicos: [bold]{stats['entitlements']}[/bold] | "
            f"Reglas evaluadas: [bold]{stats['reglas']}[/bold] | "
            f"Combinaciones evaluadas: [bold]{stats['combinaciones']}[/bold] | "
            f"Violaciones: [bold]{stats['total_violaciones']}[/bold]"
        )

        filtro = severity_filter.upper()
        filtradas = [
            v
            for v in self.violations
            if filtro == "ALL" or getattr(v, "severity", "").upper() == filtro
        ]

        table = Table(title="Violaciones detectadas", show_lines=False)
        table.add_column("USUARIO", style="bold")
        table.add_column("REGLA")
        table.add_column("RIESGO")
        table.add_column("ENTITLEMENTS EN CONFLICTO")

        for v in filtradas:
            sev = getattr(v, "severity", "LOW").upper()
            color = SEVERITY_COLORS.get(sev, "white")
            entitlements = getattr(v, "entitlements", [])
            ent_str = ", ".join(entitlements) if isinstance(entitlements, (list, tuple)) else str(entitlements)
            table.add_row(
                str(getattr(v, "user", "")),
                str(getattr(v, "rule_name", getattr(v, "rule", ""))),
                f"[{color}]{sev}[/{color}]",
                ent_str,
            )

        console.print(table)

        resumen = Table(title="Resumen por severidad")
        resumen.add_column("SEVERIDAD")
        resumen.add_column("TOTAL", justify="right")
        for sev in SEVERITY_ORDER:
            color = SEVERITY_COLORS.get(sev, "white")
            resumen.add_row(f"[{color}]{sev}[/{color}]", str(stats["por_severidad"].get(sev, 0)))
        console.print(resumen)

    def to_json(self, output_path: Path) -> None:
        """Serializa violaciones y metadatos a un fichero JSON."""
        stats = self._compute_stats()
        payload = {
            "generated_at": datetime.now().isoformat(),
            "stats": stats,
            "violations": [asdict(v) if hasattr(v, "__dataclass_fields__") else v for v in self.violations],
        }
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, default=str)

    def to_html(self, output_path: Path, templates_dir: Optional[Path] = None) -> None:
        """Renderiza el informe HTML con Jinja2."""
        base_dir = Path(templates_dir) if templates_dir else Path("templates")
        env = Environment(
            loader=FileSystemLoader(str(base_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )
        template = env.get_template("sod_report.html.j2")
        stats = self._compute_stats()
        html = template.render(
            violations=self.violations,
            stats=stats,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html, encoding="utf-8")

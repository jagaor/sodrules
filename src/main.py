"""Punto de entrada CLI de SodRules.

Autor: Javier Garrido Ortiz

Expone los comandos `check`, `validate-rules` y `serve` mediante click.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console

from engine import RuleEngine
from loader import AccessLoader
from matrix import EntitlementMatrix
from report import ReportBuilder

console = Console()

VERSION = "1.0.0"
DEFAULT_RULES = "rules/sod_rules.yaml"


@click.group()
@click.version_option(version=VERSION, prog_name="sodrules")
def cli() -> None:
    """SodRules: motor de detección de conflictos SoD sobre exportaciones de accesos."""


@cli.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Fichero de accesos en formato CSV o Excel.",
)
@click.option(
    "--rules",
    "rules_path",
    default=DEFAULT_RULES,
    show_default=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Fichero YAML con las reglas SoD.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "json", "html"], case_sensitive=False),
    default="table",
    show_default=True,
    help="Formato del informe de salida.",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Fichero de salida opcional. Si no se indica, se imprime por consola.",
)
@click.option(
    "--severity",
    "severity",
    type=click.Choice(["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW"], case_sensitive=False),
    default="ALL",
    show_default=True,
    help="Severidad mínima a reportar.",
)
def check(
    input_path: Path,
    rules_path: Path,
    output_format: str,
    output_path: Path | None,
    severity: str,
) -> None:
    """Analiza una exportación de accesos y detecta conflictos SoD."""
    try:
        console.print(f"[cyan]Cargando accesos desde[/cyan] {input_path}")
        loader = AccessLoader(input_path)
        df = loader.load()
        console.print(f"[green]Accesos cargados:[/green] {len(df)} filas")

        console.print("[cyan]Construyendo matriz de entitlements...[/cyan]")
        matrix = EntitlementMatrix(df)
        console.print(
            f"[green]Matriz construida:[/green] {matrix.num_users} usuarios x "
            f"{matrix.num_entitlements} entitlements"
        )

        console.print(f"[cyan]Evaluando reglas desde[/cyan] {rules_path}")
        engine = RuleEngine(rules_path)
        violations = engine.evaluate(matrix)
        console.print(f"[green]Reglas evaluadas:[/green] {engine.rule_count}")

        # Filtrado por severidad mínima
        filtered = engine.filter_by_severity(violations, severity.upper())
        console.print(f"[yellow]Violaciones detectadas:[/yellow] {len(filtered)}")

        builder = ReportBuilder(filtered, output_format=output_format.lower())
        if output_path is not None:
            builder.write(output_path)
            console.print(f"[green]Informe escrito en[/green] {output_path}")
        else:
            builder.render_to_console(console)

    except Exception as exc:  # noqa: BLE001 - mostramos el error de forma amigable
        console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


@cli.command("validate-rules")
@click.option(
    "--rules",
    "rules_path",
    default=DEFAULT_RULES,
    show_default=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Fichero YAML de reglas a validar.",
)
def validate_rules(rules_path: Path) -> None:
    """Valida la sintaxis del fichero YAML de reglas sin procesar accesos."""
    try:
        engine = RuleEngine(rules_path)
        engine.validate()
        console.print(
            f"[green]Reglas válidas:[/green] {engine.rule_count} reglas en {rules_path}"
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"[bold red]Reglas inválidas:[/bold red] {exc}")
        sys.exit(1)


@cli.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="Host de escucha.")
@click.option("--port", default=8000, show_default=True, type=int, help="Puerto de escucha.")
def serve(host: str, port: int) -> None:
    """Arranca la API REST de SodRules con uvicorn."""
    import uvicorn

    console.print(f"[cyan]Iniciando API SodRules en[/cyan] http://{host}:{port}")
    uvicorn.run("api:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    cli()

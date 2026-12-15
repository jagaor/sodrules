"""API REST de SodRules.

Expone el motor de detección de conflictos SoD mediante FastAPI para su
integración en pipelines CI/CD y herramientas GRC.

Autor: Javier Garrido Ortiz
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from src.engine import RuleEngine
from src.loader import AccessLoader
from src.matrix import EntitlementMatrix
from src.report import ReportBuilder

logger = logging.getLogger("sodrules.api")

app = FastAPI(title="SodRules API", version="1.0.0")

DEFAULT_RULES_PATH = "rules/sod_rules.yaml"
API_VERSION = "1.0.0"


def _resolver_ruta_reglas(rules_path: str) -> Path:
    """Valida y resuelve la ruta al fichero de reglas YAML."""
    ruta = Path(rules_path).expanduser().resolve()
    if not ruta.is_file():
        raise HTTPException(
            status_code=400,
            detail=f"El fichero de reglas no existe: {rules_path}",
        )
    return ruta


@app.get("/health")
async def health() -> dict:
    """Comprobación de salud del servicio."""
    return {"status": "ok", "version": API_VERSION}


@app.get("/rules")
async def list_rules(rules_path: str = DEFAULT_RULES_PATH) -> JSONResponse:
    """Devuelve la lista de reglas SoD declaradas en el YAML."""
    try:
        ruta = _resolver_ruta_reglas(rules_path)
        motor = RuleEngine(ruta)
        reglas = motor.load_rules()
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error cargando reglas")
        raise HTTPException(status_code=500, detail=f"Error interno: {exc}") from exc

    return JSONResponse(content={"rules": reglas})


@app.post("/analyze")
async def analyze(
    file: UploadFile = File(...),
    rules_path: str = Form(DEFAULT_RULES_PATH),
    severity: str = Form("ALL"),
) -> JSONResponse:
    """Analiza una exportación de accesos y devuelve las violaciones SoD."""
    ruta_reglas = _resolver_ruta_reglas(rules_path)

    sufijo = Path(file.filename or "accesos.csv").suffix or ".csv"
    tmp_path: Path | None = None
    try:
        contenido = await file.read()
        if not contenido:
            raise HTTPException(status_code=400, detail="El fichero subido está vacío")

        with tempfile.NamedTemporaryFile(delete=False, suffix=sufijo) as tmp:
            tmp.write(contenido)
            tmp_path = Path(tmp.name)

        loader = AccessLoader(tmp_path)
        df_accesos = loader.load()
        if df_accesos.empty:
            raise HTTPException(
                status_code=400,
                detail="La exportación de accesos no contiene filas válidas",
            )

        matriz = EntitlementMatrix(df_accesos)
        matriz.build()

        motor = RuleEngine(ruta_reglas)
        motor.load_rules()
        violaciones = motor.evaluate(matriz)

        builder = ReportBuilder(violaciones)
        builder.filter_by_severity(severity)
        resumen = builder.summary()
        listado = builder.to_dicts()

        return JSONResponse(
            content={
                "summary": {
                    "total_violations": resumen.get("total_violations", len(listado)),
                    "by_risk": resumen.get("by_risk", {}),
                },
                "violations": listado,
            }
        )
    except HTTPException:
        raise
    except (ValueError, KeyError) as exc:
        logger.warning("Fichero inválido: %s", exc)
        raise HTTPException(status_code=400, detail=f"Fichero inválido: {exc}") from exc
    except Exception as exc:
        logger.exception("Error interno durante el análisis")
        raise HTTPException(status_code=500, detail=f"Error interno: {exc}") from exc
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

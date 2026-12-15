import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

COLUMNAS_REQUERIDAS = [
    "user_id",
    "username",
    "entitlement_id",
    "entitlement_name",
    "application",
]

EXTENSIONES_EXCEL = {".xlsx", ".xls"}
EXTENSIONES_CSV = {".csv"}


class AccessLoader:
    """Carga exportaciones de accesos desde CSV o Excel y las normaliza."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> pd.DataFrame:
        """Lee el fichero, valida columnas y devuelve un DataFrame limpio."""
        if not self.path.exists():
            raise FileNotFoundError(f"No existe el fichero de accesos: {self.path}")

        extension = self.path.suffix.lower()
        if extension in EXTENSIONES_CSV:
            df = pd.read_csv(self.path)
        elif extension in EXTENSIONES_EXCEL:
            df = pd.read_excel(self.path, engine="openpyxl")
        else:
            raise ValueError(
                f"Extensión no soportada '{extension}'. "
                f"Use una de: {sorted(EXTENSIONES_CSV | EXTENSIONES_EXCEL)}"
            )

        self._validar_columnas(df)
        df = self._limpiar(df)
        logger.info(
            "Cargadas %d filas de accesos desde %s", len(df), self.path
        )
        return df

    def _validar_columnas(self, df: pd.DataFrame) -> None:
        """Comprueba que estén todas las columnas obligatorias."""
        faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in df.columns]
        if faltantes:
            raise ValueError(
                "El fichero de accesos no contiene las columnas requeridas: "
                f"{faltantes}. Columnas encontradas: {list(df.columns)}"
            )

    def _limpiar(self, df: pd.DataFrame) -> pd.DataFrame:
        """Elimina filas con claves nulas y normaliza dtypes a string."""
        antes = len(df)
        df = df.dropna(subset=["user_id", "entitlement_id"]).copy()
        descartadas = antes - len(df)
        if descartadas:
            logger.warning(
                "Descartadas %d filas con user_id o entitlement_id nulos",
                descartadas,
            )

        # Normaliza todas las columnas como texto, sin espacios sobrantes
        for columna in df.columns:
            df[columna] = df[columna].astype(str).str.strip()

        return df.reset_index(drop=True)


def load_mock() -> pd.DataFrame:
    """Carga el CSV de ejemplo ubicado en data/sample_access.csv."""
    ruta_mock = Path(__file__).resolve().parent.parent / "data" / "sample_access.csv"
    return AccessLoader(ruta_mock).load()

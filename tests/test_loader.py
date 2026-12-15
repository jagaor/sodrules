import pandas as pd
import pytest
from openpyxl import Workbook
from pathlib import Path

from src.loader import AccessLoader


def _write_csv(path: Path, rows: list[dict]) -> Path:
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False)
    return path


def test_load_csv_valid(tmp_path):
    csv_path = _write_csv(
        tmp_path / "access.csv",
        [
            {"user_id": "u001", "entitlement": "FIN_APPROVE_PO"},
            {"user_id": "u002", "entitlement": "FIN_CREATE_PO"},
        ],
    )
    loader = AccessLoader()
    df = loader.load(csv_path)
    assert isinstance(df, pd.DataFrame)
    assert {"user_id", "entitlement"}.issubset(set(df.columns))
    assert len(df) == 2


def test_load_csv_missing_columns(tmp_path):
    csv_path = _write_csv(
        tmp_path / "bad.csv",
        [{"user_id": "u001", "other": "x"}],
    )
    loader = AccessLoader()
    with pytest.raises(ValueError):
        loader.load(csv_path)


def test_load_csv_drops_nulls(tmp_path):
    csv_path = _write_csv(
        tmp_path / "nulls.csv",
        [
            {"user_id": "u001", "entitlement": "FIN_APPROVE_PO"},
            {"user_id": None, "entitlement": "FIN_CREATE_PO"},
            {"user_id": "u003", "entitlement": "HR_PAYROLL_EDIT"},
        ],
    )
    loader = AccessLoader()
    df = loader.load(csv_path)
    assert df["user_id"].isna().sum() == 0
    assert len(df) == 2


def test_load_xlsx(tmp_path):
    xlsx_path = tmp_path / "access.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["user_id", "entitlement"])
    ws.append(["u001", "FIN_APPROVE_PO"])
    ws.append(["u002", "FIN_CREATE_PO"])
    wb.save(xlsx_path)

    loader = AccessLoader()
    df = loader.load(xlsx_path)
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 2
    assert set(df["user_id"]) == {"u001", "u002"}


def test_load_unsupported_format(tmp_path):
    txt_path = tmp_path / "access.txt"
    txt_path.write_text("user_id,entitlement\nu001,X\n", encoding="utf-8")
    loader = AccessLoader()
    with pytest.raises(ValueError):
        loader.load(txt_path)

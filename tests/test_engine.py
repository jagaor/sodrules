import pandas as pd
import pytest

from src.engine import RuleEngine, SodRule, Violation, load_rules
from src.matrix import EntitlementMatrix


@pytest.fixture
def sample_df():
    """DataFrame pequeño en memoria con 5 usuarios y 8 entitlements."""
    return pd.DataFrame(
        {
            "user": [
                "alice", "alice", "alice", "bob", "bob",
                "carl", "carl", "dave", "dave", "erin",
            ],
            "entitlement": [
                "create_vendor", "approve_invoice", "pay_invoice",
                "create_vendor", "approve_invoice",
                "read_ledger", "post_journal",
                "approve_invoice", "pay_invoice",
                "read_ledger",
            ],
        }
    )


@pytest.fixture
def sample_rules_yaml(tmp_path):
    """Fichero YAML temporal con 3 reglas SoD."""
    contenido = """
- name: vendor_invoice_conflict
  description: Un usuario no puede crear proveedores y aprobar facturas
  risk: CRITICAL
  sets:
    - [create_vendor, approve_invoice]
- name: invoice_payment_conflict
  description: Aprobar y pagar facturas simultáneamente
  risk: HIGH
  sets:
    - [approve_invoice, pay_invoice]
- name: ledger_journal_conflict
  description: Leer el libro mayor y contabilizar asientos
  risk: MEDIUM
  sets:
    - [read_ledger, post_journal]
"""
    ruta = tmp_path / "rules.yaml"
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


def test_matrix_build(sample_df):
    matriz = EntitlementMatrix.build(sample_df)
    assert matriz.shape == (5, 8)
    assert set(matriz.index) == {"alice", "bob", "carl", "dave", "erin"}


def test_has_entitlements_true(sample_df):
    matriz = EntitlementMatrix.build(sample_df)
    assert matriz.has_entitlements("alice", ["create_vendor", "approve_invoice"])


def test_has_entitlements_false(sample_df):
    matriz = EntitlementMatrix.build(sample_df)
    assert not matriz.has_entitlements("bob", ["create_vendor", "pay_invoice"])


def test_load_rules_valid(sample_rules_yaml):
    reglas = load_rules(sample_rules_yaml)
    assert len(reglas) == 3
    assert all(isinstance(r, SodRule) for r in reglas)
    assert reglas[0].name == "vendor_invoice_conflict"
    assert reglas[0].risk == "CRITICAL"


def test_load_rules_missing_field(tmp_path):
    ruta = tmp_path / "invalido.yaml"
    ruta.write_text("- name: sin_riesgo\n  sets: [[a, b]]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(ruta)


def test_evaluate_detects_violation(sample_df, sample_rules_yaml):
    matriz = EntitlementMatrix.build(sample_df)
    reglas = load_rules(sample_rules_yaml)
    motor = RuleEngine(reglas, matriz)
    violaciones = motor.evaluate()
    alice = [v for v in violaciones if v.user == "alice"]
    assert len(alice) >= 1
    assert any(
        v.rule.name == "vendor_invoice_conflict" for v in alice
    )
    assert isinstance(alice[0], Violation)


def test_evaluate_no_violation(sample_df, sample_rules_yaml):
    matriz = EntitlementMatrix.build(sample_df)
    reglas = load_rules(sample_rules_yaml)
    motor = RuleEngine(reglas, matriz)
    violaciones = motor.evaluate()
    assert all(v.user != "erin" for v in violaciones)


def test_violation_risk_level(sample_df, sample_rules_yaml):
    matriz = EntitlementMatrix.build(sample_df)
    reglas = load_rules(sample_rules_yaml)
    motor = RuleEngine(reglas, matriz)
    violaciones = motor.evaluate()
    por_regla = {v.rule.name: v.rule.risk for v in violaciones}
    assert por_regla["vendor_invoice_conflict"] == "CRITICAL"
    assert por_regla["invoice_payment_conflict"] == "HIGH"

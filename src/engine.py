import yaml
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from matrix import EntitlementMatrix


RISK_LEVELS = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
REQUIRED_FIELDS = ("id", "name", "description", "risk", "entitlement_sets")


@dataclass(frozen=True)
class SodRule:
    """Regla SoD declarativa cargada desde YAML.

    Hay conflicto cuando un usuario posee al menos un entitlement de CADA
    conjunto de `entitlement_sets` (AND entre conjuntos, OR dentro de cada uno).
    """

    id: str
    name: str
    description: str
    risk: str
    entitlement_sets: list[list[str]] = field(default_factory=list)


@dataclass
class Violation:
    """Conflicto SoD detectado para un usuario concreto."""

    user_id: str
    username: str
    rule_id: str
    rule_name: str
    risk: str
    conflicting_entitlements: list[str]
    timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RuleEngine:
    """Carga reglas SoD desde YAML y las evalúa sobre una matriz de accesos."""

    def __init__(self, rules_path: Path) -> None:
        self.rules_path = Path(rules_path)
        self._rules: list[SodRule] | None = None

    def load_rules(self) -> list[SodRule]:
        """Parsea el fichero YAML y valida la estructura de cada regla.

        Lanza ValueError si el fichero no existe, no es YAML válido o alguna
        regla carece de campos obligatorios o tiene un nivel de riesgo inválido.
        """
        if not self.rules_path.is_file():
            raise ValueError(f"No existe el fichero de reglas: {self.rules_path}")

        try:
            raw = yaml.safe_load(self.rules_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML inválido en {self.rules_path}: {exc}") from exc

        if not isinstance(raw, dict) or "rules" not in raw:
            raise ValueError("El YAML debe contener una clave raíz 'rules' con una lista")

        rules_raw = raw["rules"]
        if not isinstance(rules_raw, list) or not rules_raw:
            raise ValueError("La clave 'rules' debe ser una lista no vacía")

        rules: list[SodRule] = []
        for idx, item in enumerate(rules_raw):
            if not isinstance(item, dict):
                raise ValueError(f"La regla #{idx} no es un mapeo YAML")
            missing = [f for f in REQUIRED_FIELDS if f not in item]
            if missing:
                raise ValueError(
                    f"La regla #{idx} ({item.get('id', 'sin id')}) omite campos: {missing}"
                )
            risk = str(item["risk"]).upper()
            if risk not in RISK_LEVELS:
                raise ValueError(
                    f"Riesgo inválido '{item['risk']}' en regla {item['id']}; "
                    f"valores permitidos: {sorted(RISK_LEVELS)}"
                )
            sets = item["entitlement_sets"]
            if not isinstance(sets, list) or not sets:
                raise ValueError(f"La regla {item['id']} requiere 'entitlement_sets' no vacío")
            normalized_sets: list[list[str]] = []
            for s in sets:
                if not isinstance(s, list) or not s:
                    raise ValueError(
                        f"Cada conjunto de entitlements de la regla {item['id']} debe ser una lista no vacía"
                    )
                normalized_sets.append([str(e) for e in s])

            rules.append(
                SodRule(
                    id=str(item["id"]),
                    name=str(item["name"]),
                    description=str(item["description"]),
                    risk=risk,
                    entitlement_sets=normalized_sets,
                )
            )

        self._rules = rules
        return rules

    def evaluate(
        self, matrix: EntitlementMatrix, access_df: pd.DataFrame
    ) -> list[Violation]:
        """Evalúa todas las reglas sobre todos los usuarios de la matriz.

        `access_df` se usa para resolver el username asociado a cada user_id.
        Devuelve la lista de violaciones detectadas con timestamp ISO8601.
        """
        rules = self._rules if self._rules is not None else self.load_rules()
        timestamp = datetime.now(timezone.utc).isoformat()

        # Mapa user_id -> username para enriquecer la violación
        username_map: dict[str, str] = {}
        if {"user_id", "username"}.issubset(access_df.columns):
            for uid, uname in access_df[["user_id", "username"]].drop_duplicates().itertuples(
                index=False
            ):
                username_map[str(uid)] = str(uname)

        violations: list[Violation] = []
        user_ids = list(matrix.user_ids())

        for user_id in user_ids:
            owned = matrix.entitlements_for(user_id)
            if not owned:
                continue
            for rule in rules:
                matched: list[str] = []
                conflicted = True
                for ent_set in rule.entitlement_sets:
                    hit = next((e for e in ent_set if e in owned), None)
                    if hit is None:
                        conflicted = False
                        break
                    matched.append(hit)
                if conflicted:
                    violations.append(
                        Violation(
                            user_id=str(user_id),
                            username=username_map.get(str(user_id), str(user_id)),
                            rule_id=rule.id,
                            rule_name=rule.name,
                            risk=rule.risk,
                            conflicting_entitlements=matched,
                            timestamp=timestamp,
                        )
                    )

        return violations

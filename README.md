![banner](docs/banner.png)

## Arquitectura

![architecture](docs/architecture.png)

## Demo

![demo](docs/demo.png)

> 🇬🇧 Read this in [English](README.en.md).

[![Python](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![IGA](https://img.shields.io/badge/domain-IGA%20%2F%20SoD-orange.svg)](#)

# SodRules

Motor de detección de conflictos de Separación de Funciones (SoD) sobre exportaciones de accesos, basado en reglas YAML declarativas. Diseñado para equipos de identidad y GRC que necesitan auditar permisos de forma rápida, reproducible y versionable.

## ¿Por qué importa SoD en IGA?

La Separación de Funciones (Segregation of Duties) es un control fundamental en cualquier marco de gobierno de identidades (IGA). Un conflicto SoD se produce cuando un mismo usuario acumula permisos que, combinados, permiten ejecutar un ciclo completo de negocio sin supervisión: crear un proveedor y aprobar su factura, dar de alta a un empleado y aprobar su nómina, o solicitar un pago y autorizarlo.

Estos conflictos son una fuente habitual de fraude interno, errores materiales y hallazgos en auditorías (SOX, ISO 27001, SOC 2). Detectar SoD de forma manual sobre exportaciones de IAM es lento, propenso a errores y no escala. SodRules automatiza esa detección con reglas declarativas versionadas en Git, de modo que el control se convierte en código auditable.

## Arquitectura

El flujo de datos sigue cuatro capas bien diferenciadas:

```mermaid
graph TD
    A[AccessLoader<br/>CSV / Excel / mock] --> B[EntitlementMatrix<br/>usuario x entitlement]
    B --> C[RuleEngine<br/>reglas YAML SoD]
    C --> D[ViolationCollector<br/>contexto y timestamp]
    D --> E[ReportBuilder<br/>rich / JSON / HTML]
    D --> F[API REST<br/>POST /analyze]
```

- **AccessLoader**: lee exportaciones de accesos en CSV o Excel y las normaliza en un DataFrame `(user_id, entitlement_id)`.
- **EntitlementMatrix**: pivota el DataFrame en una matriz booleana usuario×entitlement para evaluar coexistencia de permisos en O(1) por usuario.
- **RuleEngine**: carga las reglas YAML y evalúa cada usuario contra cada regla con operaciones vectorizadas.
- **ViolationCollector**: recolecta las violaciones con contexto (regla, riesgo, entitlements implicados, timestamp).
- **ReportBuilder**: genera la salida en consola (rich), JSON o HTML (Jinja2).
- **API REST**: expone `POST /analyze` para integración con pipelines CI/CD y herramientas GRC.

## Estructura del repositorio

```
SodRules/
├── README.md
├── README.en.md
├── LICENSE
├── requirements.txt
├── .gitignore
├── src/
│   ├── main.py
│   ├── loader.py
│   ├── matrix.py
│   ├── engine.py
│   ├── report.py
│   └── api.py
├── rules/
│   └── sod_rules.yaml
├── data/
│   └── sample_access.csv
├── templates/
│   └── sod_report.html.j2
└── tests/
    ├── test_loader.py
    └── test_engine.py
```

## Instalación

Requiere Python 3.11 o superior.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Uso CLI

El punto de entrada principal es `src/main.py`. El comando `check` evalúa un fichero de accesos contra un fichero de reglas:

```bash
python src/main.py check \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml
```

Salida en consola con `rich`:

```bash
python src/main.py check \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml \
  --format table
```

Generar informe JSON:

```bash
python src/main.py check \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml \
  --format json \
  --output report.json
```

Generar informe HTML:

```bash
python src/main.py check \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml \
  --format html \
  --output report.html
```

El código de salida es `0` si no hay violaciones y distinto de `0` si se detectan conflictos, lo que permite encadenarlo en un pipeline CI.

## Formato del fichero YAML de reglas

Cada regla declara un identificador, nombre, descripción, nivel de riesgo y una lista de conjuntos de entitlements que no pueden coexistir en un mismo usuario.

```yaml
rules:
  - id: SOD-FIN-001
    name: Crear proveedor y aprobar factura
    description: >
      Un usuario no debe poder dar de alta un proveedor y aprobar
      simultáneamente facturas emitidas por ese proveedor.
    risk: CRITICAL
    entitlement_sets:
      - - SAP_VENDOR_CREATE
        - SAP_INVOICE_APPROVE

  - id: SOD-HR-002
    name: Alta de empleado y aprobación de nómina
    description: >
      Conflicto entre el alta de empleados y la aprobación de nóminas.
    risk: HIGH
    entitlement_sets:
      - - HR_EMPLOYEE_CREATE
        - HR_PAYROLL_APPROVE

  - id: SOD-PUR-003
    name: Solicitud y aprobación de compra
    description: >
      Un usuario no debe poder solicitar y aprobar una orden de compra.
    risk: HIGH
    entitlement_sets:
      - - PROC_PR_CREATE
        - PROC_PR_APPROVE
```

Los niveles de riesgo admitidos son `CRITICAL`, `HIGH`, `MEDIUM` y `LOW`.

## Formato del CSV de entrada

El fichero de accesos debe contener las siguientes columnas:

| Columna | Descripción |
| --- | --- |
| `user_id` | Identificador único del usuario |
| `username` | Nombre de login |
| `entitlement_id` | Identificador del entitlement |
| `entitlement_name` | Nombre legible del entitlement |
| `application` | Aplicación de origen |

Ejemplo:

```csv
user_id,username,entitlement_id,entitlement_name,application
U001,jperez,SAP_VENDOR_CREATE,Crear proveedor,SAP
U001,jperez,SAP_INVOICE_APPROVE,Aprobar factura,SAP
U002,mgarcia,HR_EMPLOYEE_CREATE,Alta empleado,HR
```

## Uso de la API REST

Arranca el servidor con uvicorn:

```bash
uvicorn src.api:app --host 0.0.0.0 --port 8000
```

El endpoint `POST /analyze` acepta un `multipart/form-data` con el fichero de accesos y la ruta a las reglas:

```bash
curl -X POST http://localhost:8000/analyze \
  -F "access_file=@data/sample_access.csv" \
  -F "rules_path=rules/sod_rules.yaml"
```

Respuesta JSON de ejemplo:

```json
{
  "violations": [
    {
      "user_id": "U001",
      "username": "jperez",
      "rule_id": "SOD-FIN-001",
      "risk": "CRITICAL",
      "entitlements": ["SAP_VENDOR_CREATE", "SAP_INVOICE_APPROVE"]
    }
  ],
  "total": 1
}
```

## Mock data incluido

El directorio `data/` incluye un fichero `sample_access.csv` con datos sintéticos que simulan exportaciones de un IAM tipo SailPoint IdentityNow. Los perfiles y entitlements cubren dominios estándar (Finanzas, Compras, RRHH) y no contienen referencias a clientes reales. Están pensados para probar las reglas de ejemplo de `rules/sod_rules.yaml`.

## Contexto defensivo (MITRE ATT&CK)

La detección de conflictos SoD se relaciona con las siguientes técnicas del marco MITRE ATT&CK:

- **T1098 — Account Manipulation**: la acumulación indebida de permisos puede ser un indicador de manipulación de cuentas orientada a mantener acceso o elevar privilegios.
- **T1078 — Valid Accounts**: cuentas con permisos excesivos o mal segregados son un vector habitual para el uso de credenciales legítimas con fines maliciosos.

SodRules no es una herramienta de detección de intrusión, sino un control preventivo y de auditoría que reduce la superficie de exposición de estas técnicas.

## Licencia

Este proyecto se distribuye bajo licencia MIT. Consulta el fichero [LICENSE](LICENSE) para más detalles.

Autor: Javier Garrido Ortiz.

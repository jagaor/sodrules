import pandas as pd


class EntitlementMatrix:
    """Matriz booleana usuario x entitlement para evaluar reglas SoD de forma rápida.

    Recibe el DataFrame normalizado por AccessLoader (columnas user_id y
    entitlement_id) y construye una matriz pivote donde cada celda indica si
    un usuario posee un entitlement concreto. Esto permite comprobar la
    coexistencia de permisos en O(1) por usuario.
    """

    def __init__(self
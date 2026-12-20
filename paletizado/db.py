"""Conexión a PostgreSQL.

Las conexiones se reusan (pool): abrir una nueva cuesta ~6 ms y cada pantalla hace
~10 consultas, así que reusarlas hace que las pantallas carguen hasta 4 veces más rápido.
Si el paquete psycopg-pool no está instalado, se abre una conexión por consulta como antes.
"""

import atexit
import threading

import psycopg
from psycopg.rows import dict_row

import config

try:
    from psycopg_pool import ConnectionPool
except ImportError:  # instalación vieja sin el paquete: funciona igual, solo más lento
    ConnectionPool = None

_pool = None
_candado = threading.Lock()


def _el_pool():
    global _pool
    if _pool is None:
        with _candado:
            if _pool is None:
                _pool = ConnectionPool(
                    config.DATABASE_URL,
                    kwargs={"row_factory": dict_row},
                    min_size=2, max_size=20,          # 8 hilos del servidor, a veces 2 consultas a la vez
                    timeout=5,                         # sin base: aviso en 5 s, no 30
                    max_idle=300,                      # cierra las que sobran tras 5 min
                    check=ConnectionPool.check_connection,  # si PostgreSQL se reinició, reconecta
                    name="tarimas", open=True,
                )
                atexit.register(_cerrar)
    return _pool


def _cerrar():
    """Al apagar (o al terminar init_db.py) cierra el pool sin hacer esperar."""
    if _pool is not None:
        _pool.close(timeout=1)


def conectar():
    """Una conexión para usar con `with db.conectar() as con:`.
    Al salir del `with` se guarda (commit) o se deshace si hubo error."""
    if ConnectionPool is None:
        return psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
    return _el_pool().connection()

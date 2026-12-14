"""Prueba mínima de conexión Streamlit -> Azure SQL con un usuario de solo lectura.

Lee server, database, user y password de st.secrets y no muestra ningún dato secreto.
"""
import re
import time

import pyodbc
import streamlit as st

DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
CLAVES = ("server", "database", "user", "password")
REINTENTOS = 3
ESPERA = 20


def ocultar(texto: str, cfg: dict) -> str:
    """Quita de un mensaje de error el servidor, la contraseña y las direcciones IP."""
    secretos = [(cfg["server"], "<server>"), (cfg["password"], "<password>"),
                (cfg["server"].split(".")[0], "<servidor>")]
    for valor, marca in secretos:
        if valor:
            texto = re.sub(re.escape(valor), lambda _: marca, texto, flags=re.IGNORECASE)
    return re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<IP>", texto)


def elegir_driver(instalados: list) -> str | None:
    return next((d for d in DRIVERS if d in instalados), None)


def _llaves(valor: str) -> str:
    return "{" + valor.replace("}", "}}") + "}"


def conectar(cfg: dict, driver: str, avisar) -> pyodbc.Connection | None:
    cadena = (f"DRIVER={{{driver}}};SERVER={cfg['server']};DATABASE={cfg['database']};"
              f"UID={_llaves(cfg['user'])};PWD={_llaves(cfg['password'])};"
              "Encrypt=yes;TrustServerCertificate=no")
    for intento in range(1, REINTENTOS + 2):
        inicio = time.monotonic()
        try:
            conexion = pyodbc.connect(cadena, autocommit=True, timeout=60)
        except pyodbc.Error as error:
            avisar(f"Intento {intento}: falló en {time.monotonic() - inicio:.1f} s: {ocultar(str(error), cfg)}")
            if intento <= REINTENTOS:
                time.sleep(ESPERA)
        else:
            avisar(f"Intento {intento}: conectado en {time.monotonic() - inicio:.1f} s")
            return conexion
    return None


def consultar(conexion: pyodbc.Connection) -> dict:
    cursor = conexion.cursor()
    motor, intercalacion = cursor.execute(
        "SELECT CAST(SERVERPROPERTY('EngineEdition') AS INT), "
        "CAST(DATABASEPROPERTYEX(DB_NAME(), 'Collation') AS NVARCHAR(128))").fetchone()
    return {
        "EngineEdition": motor,
        "Intercalación": intercalacion,
        "Texto de prueba_conexion": cursor.execute("SELECT texto FROM dbo.prueba_conexion WHERE id = 1").fetchone()[0],
        "Usuario conectado": cursor.execute("SELECT USER_NAME()").fetchone()[0],
    }


def main() -> None:
    st.title("Prueba de conexión a Azure SQL")

    instalados = pyodbc.drivers()
    st.text(f"pyodbc.drivers(): {instalados}")
    driver = elegir_driver(instalados)
    if driver is None:
        st.error("No hay ODBC Driver 18 ni 17 instalado.")
        return
    st.text(f"Driver elegido: {driver}")

    try:
        cfg = {clave: str(st.secrets[clave]) for clave in CLAVES}
    except (KeyError, FileNotFoundError):
        st.error("Faltan secretos: server, database, user y password.")
        return

    inicio = time.monotonic()
    conexion = conectar(cfg, driver, st.text)
    st.text(f"Tiempo total de conexión: {time.monotonic() - inicio:.1f} s")
    if conexion is None:
        st.error("No se pudo conectar.")
        return

    try:
        for nombre, valor in consultar(conexion).items():
            st.text(f"{nombre}: {valor}")
    except pyodbc.Error as error:
        st.error(ocultar(str(error), cfg))
    else:
        st.success("Conexión y lectura correctas.")
    finally:
        conexion.close()


if __name__ == "__main__":
    main()

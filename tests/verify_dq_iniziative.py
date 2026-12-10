"""Verifica IDCanale di DoppieQuote contro le tabelle delle iniziative.

Il controllo riusa ``cross_table_existence`` (una condizione per famiglia di
``CanaleDQ``) piu' una condizione separata per ``IDCanale`` 0/NULL.

Uso tipico (fixture sintetica, nessun database reale):

    python tests/verify_dq_iniziative.py

Per esportare le condizioni pronte da importare nell'app:

    python tests/verify_dq_iniziative.py --export presets/verifica_dq_iniziative.json

Per eseguire le stesse condizioni su un database indicato dall'utente:

    python tests/verify_dq_iniziative.py --db "C:\\percorso\\copia.accdb"

La fixture sintetica include apposta i casi che un controllo contro l'unione
delle quattro tabelle non vedrebbe: un ID presente solo nella tabella sbagliata
per la famiglia dichiarata.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db_manager import DatabaseManager  # noqa: E402
from engines import ConditionExecutor  # noqa: E402

SOURCE_TABLE = "DoppieQuote"
DISPLAY_COLUMNS = ["ID", "CanaleDQ", "IDCanale", "Dat", "Diffusore"]

# Famiglia di CanaleDQ -> tabella delle iniziative (CDA_REGOLE.md).
FAMILIES = {
    "Casa-Quartiere": ["Sost", "MSzo", "MSfz", "Quart"],
    "Fabbrica": ["Fabbr", "FabbrMS", "FabbrAO"],
    "Scuola": ["Scuola"],
    "Sede": ["SedeSimp", "SedeMC", "SedeMassa"],
}


def build_conditions():
    """Le cinque condizioni, nel formato salvato dalla libreria dell'app."""
    conditions = []
    for table, values in FAMILIES.items():
        inner = [
            {"column": "CanaleDQ", "operator": "=", "value": value,
             "logic": "AND" if i == 0 else "OR"}
            for i, value in enumerate(values)
        ]
        conditions.append({
            "type": "cross_table_existence",
            "name": f"DQ - {table}: IDCanale orfano",
            "description": (
                "DoppieQuote con CanaleDQ " + "/".join(values) +
                f" e IDCanale assente da {table}.ID"
            ),
            "tag": "Datico",
            "table": SOURCE_TABLE,
            "source_table": SOURCE_TABLE,
            "key_source": "IDCanale",
            "conditions": inner,
            "destinations": [{"table": table, "key": "ID"}],
            "dest_logic": "ALMENO_UNA",
            "display_columns": DISPLAY_COLUMNS,
        })
    conditions.append({
        "type": "value_comparison",
        "name": "DQ - IDCanale 0 o vuoto",
        "description": "DoppieQuote con IDCanale = 0 oppure NULL (caso distinto dall'orfano)",
        "tag": "Datico",
        "table": SOURCE_TABLE,
        "conditions": [
            {"column": "IDCanale", "operator": "IS NULL", "value": "", "logic": "AND"},
            {"column": "IDCanale", "operator": "=", "value": "0", "logic": "OR"},
        ],
        "display_columns": DISPLAY_COLUMNS,
    })
    return conditions


def union_condition():
    """Controllo 'ingenuo' contro l'unione delle quattro tabelle.

    Serve solo a dimostrare che nasconde gli ID presenti nella tabella
    sbagliata: NON e' la condizione consigliata.
    """
    return {
        "type": "cross_table_existence",
        "name": "SOLO DIMOSTRAZIONE - unione 4 tabelle",
        "source_table": SOURCE_TABLE,
        "key_source": "IDCanale",
        "conditions": [],
        "destinations": [{"table": t, "key": "ID"} for t in FAMILIES],
        "dest_logic": "ALMENO_UNA",
        "display_columns": DISPLAY_COLUMNS,
    }


# --------------------------------------------------------------------------- #
# Fixture sintetica (nessun dato reale)
# --------------------------------------------------------------------------- #

def _create_empty_accdb(path):
    """Crea un .accdb vuoto con ADOX (COM), poi rilascia il file."""
    try:
        import win32com.client
    except ImportError as exc:
        raise SystemExit(
            "pywin32 non installato: la fixture .accdb richiede ADOX.\n"
            "Installa pywin32 oppure esegui su un tuo database con --db."
        ) from exc

    if os.path.exists(path):
        os.remove(path)
    catalog = win32com.client.Dispatch("ADOX.Catalog")
    catalog.Create("Provider=Microsoft.ACE.OLEDB.12.0;Data Source=" + path)
    del catalog
    gc.collect()


def create_synthetic_db(path):
    """Database inventato con le 5 tabelle e i casi limite da riconoscere."""
    import pyodbc

    _create_empty_accdb(path)
    cn = pyodbc.connect(
        "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + path + ";",
        autocommit=True,
    )
    cur = cn.cursor()
    cur.execute(
        "CREATE TABLE [Casa-Quartiere] ("
        "ID COUNTER PRIMARY KEY, CanaleAtt TEXT(20), Diffusore TEXT(50))")
    cur.execute(
        "CREATE TABLE [Fabbrica] (ID COUNTER PRIMARY KEY, Diffusore TEXT(50))")
    cur.execute(
        "CREATE TABLE [Scuola] (ID COUNTER PRIMARY KEY, Diffusore TEXT(50))")
    cur.execute(
        "CREATE TABLE [Sede] (ID COUNTER PRIMARY KEY, Diffusore TEXT(50))")
    cur.execute(
        "CREATE TABLE [DoppieQuote] ("
        "ID COUNTER PRIMARY KEY, CanaleDQ TEXT(20), IDCanale LONG, "
        "Dat DATETIME, Diffusore TEXT(50), Mese TEXT(5), Sett LONG)")

    # Iniziative valide. Gli ID 1..3 si ripetono apposta tra le tabelle:
    # e' il motivo per cui l'unione delle quattro tabelle non e' affidabile.
    for canale in FAMILIES["Casa-Quartiere"]:
        cur.execute("INSERT INTO [Casa-Quartiere] (CanaleAtt, Diffusore) VALUES (?, ?)",
                    canale, "Iniziativa " + canale)
    for canale in FAMILIES["Fabbrica"]:
        cur.execute("INSERT INTO [Fabbrica] (Diffusore) VALUES (?)", "Iniziativa " + canale)
    # ID alti e isolati: la Scuola non condivide il range con le altre tabelle.
    cur.execute("INSERT INTO [Scuola] (ID, Diffusore) VALUES (?, ?)",
                100, "Iniziativa Scuola")
    cur.execute("INSERT INTO [Scuola] (ID, Diffusore) VALUES (?, ?)",
                101, "Iniziativa solo Scuola")
    for canale in FAMILIES["Sede"]:
        cur.execute("INSERT INTO [Sede] (Diffusore) VALUES (?)", "Iniziativa " + canale)

    def dq(canale, id_canale, diffusore):
        cur.execute(
            "INSERT INTO [DoppieQuote] (CanaleDQ, IDCanale, Dat, Diffusore, Mese, Sett) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            canale, id_canale, datetime(2026, 1, 4), diffusore, "DIC", 5)

    # 11 righe valide (una per ogni valore di CanaleDQ).
    valid = [("Sost", 1), ("MSzo", 2), ("MSfz", 3), ("Quart", 4)]
    valid += [("Fabbr", 1), ("FabbrMS", 2), ("FabbrAO", 3)]
    valid += [("Scuola", 100)]
    valid += [("SedeSimp", 1), ("SedeMC", 2), ("SedeMassa", 3)]
    for canale, id_canale in valid:
        dq(canale, id_canale, "Valida " + canale)

    # Casi limite inventati.
    dq("Sost", 999999, "Orfana: ID inesistente")
    dq("MSzo", 0, "Orfana: IDCanale 0")
    dq("Scuola", None, "Orfana: IDCanale NULL")
    # ID 101 esiste in Scuola, ma la famiglia dichiarata e' Casa: la verifica
    # per famiglia lo segnala, quella contro l'unione lo nasconde.
    dq("Sost", 101, "Orfana: ID solo in un'altra tabella")
    cn.close()


# --------------------------------------------------------------------------- #
# Oracolo indipendente (SQL scritto a mano, senza engines.py)
# --------------------------------------------------------------------------- #

def independent_counts(path):
    import pyodbc

    cn = pyodbc.connect(
        "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + path
        + ";ReadOnly=True", autocommit=True)
    cur = cn.cursor()
    per_family = {}
    for table, values in FAMILIES.items():
        marks = ", ".join("?" for _ in values)
        sql = (
            f"SELECT COUNT(*) FROM [{SOURCE_TABLE}] d "
            f"WHERE d.[CanaleDQ] IN ({marks}) AND NOT EXISTS ("
            f"SELECT 1 FROM [{table}] x WHERE x.[ID] = d.[IDCanale])"
        )
        per_family[table] = cur.execute(sql, values).fetchone()[0]
    zero_null = cur.execute(
        f"SELECT COUNT(*) FROM [{SOURCE_TABLE}] "
        "WHERE [IDCanale] IS NULL OR [IDCanale] = 0").fetchone()[0]
    union = cur.execute(
        f"SELECT COUNT(*) FROM [{SOURCE_TABLE}] d WHERE NOT ("
        + " OR ".join(
            f"EXISTS (SELECT 1 FROM [{t}] x WHERE x.[ID] = d.[IDCanale])"
            for t in FAMILIES)
        + ")").fetchone()[0]
    cn.close()
    return per_family, zero_null, union


def run(path):
    db = DatabaseManager()
    db.connect(path)
    try:
        executor = ConditionExecutor(db)
        outputs = []
        for cond in build_conditions():
            res = executor.run(cond)
            if res.get("is_error"):
                raise RuntimeError(f"{cond['name']}: {res.get('description')}")
            outputs.append((cond["name"], res))
        union_res = executor.run(union_condition())
    finally:
        db.disconnect()
    return outputs, union_res


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", help="database su cui eseguire le condizioni")
    parser.add_argument("--export", help="scrive le condizioni in un file JSON")
    parser.add_argument("--keep", action="store_true", help="non elimina la fixture")
    args = parser.parse_args(argv)

    conditions = build_conditions()
    if args.export:
        out = os.path.abspath(args.export)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(conditions, fh, indent=2, ensure_ascii=False)
        print(f"Condizioni esportate in {out}")

    path = os.path.abspath(args.db) if args.db else os.path.join(
        tempfile.gettempdir(), "accessdbtool_dq_fixture.accdb")
    synthetic = not args.db
    if synthetic:
        create_synthetic_db(path)

    try:
        outputs, union_res = run(path)
        oracle_family, oracle_zero_null, oracle_union = independent_counts(path)

        print(f"\nDatabase: {path}")
        print(f"{'Condizione':45s} {'engine':>7s} {'oracolo':>8s}")
        total_engine = total_oracle = 0
        for (name, res), table in zip(outputs, FAMILIES):
            oracle = oracle_family[table]
            print(f"{name:45s} {res['count']:7d} {oracle:8d}")
            total_engine += res["count"]
            total_oracle += oracle
        zero_null_res = outputs[-1][1]
        print(f"{outputs[-1][0]:45s} {zero_null_res['count']:7d} {oracle_zero_null:8d}")
        print(f"{'TOTALE orfani (4 famiglie)':45s} {total_engine:7d} {total_oracle:8d}")
        print(f"\nControllo 'ingenuo' contro l'unione delle 4 tabelle: "
              f"{union_res['count']} (oracolo {oracle_union})")

        if synthetic:
            expected_family = 4
            expected_zero_null = 2
            assert total_engine == expected_family, (
                f"attesi {expected_family} orfani, trovati {total_engine}")
            assert zero_null_res["count"] == expected_zero_null, (
                f"attesi {expected_zero_null} IDCanale 0/NULL, "
                f"trovati {zero_null_res['count']}")
            assert union_res["count"] == 3, (
                "il controllo contro l'unione deve nascondere l'ID presente "
                f"solo nella tabella sbagliata (trovati {union_res['count']})")
            assert total_engine == total_oracle
            assert zero_null_res["count"] == oracle_zero_null
            # Il caso 'tabella sbagliata' deve stare proprio nel report della
            # famiglia dichiarata (Casa), non solo nel totale.
            casa = {(row[1], row[2]) for row in outputs[0][1]["rows"]}
            assert ("Sost", 101) in casa, "caso tabella sbagliata non segnalato"
            assert ("Sost", 999999) in casa
            assert ("MSzo", 0) in casa
            scuola = {(row[1], row[2]) for row in outputs[2][1]["rows"]}
            assert ("Scuola", None) in scuola
            print("\nFixture sintetica: OK (4 orfani per famiglia, 2 casi 0/NULL, "
                  "1 caso nascosto dall'unione)")
            for name, res in outputs:
                for row in res["rows"]:
                    print(f"  {name}: {row}")
    finally:
        if synthetic and not args.keep and os.path.exists(path):
            os.remove(path)


if __name__ == "__main__":
    main()

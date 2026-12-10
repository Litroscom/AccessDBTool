"""Verifica dei tre controlli qualità sulle iniziative (fixture sintetica).

Controlli:
  A) doppio inserimento: righe identiche su tutti i campi tranne ID;
  B) Tocc >= Trov (solo Casa-Quartiere: e' l'unica tabella con le due colonne);
  C) coerenza Mese/Sett con Dat (settimana che contiene il giorno 1; Sett <= 0
     sono anticipi legittimi e non vengono segnalati);
  D) Mura Massimo alle Generali tre torri deve essere interna (Tipo = 1);
  E) fabbriche con TipoFabb = 'C' in ElencoFabbriche devono essere esterne
     (Tipo = 0).

Nessun database reale viene aperto: la fixture .accdb e' creata da zero in
Temp con dati inventati. Ogni controllo viene eseguito con lo stesso motore
dell'app e confrontato con un oracolo SQL indipendente.

Uso:

    python tests/verify_qualita_iniziative.py
    python tests/verify_qualita_iniziative.py --export-dir presets
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db_manager import DatabaseManager  # noqa: E402
from engines import ConditionExecutor  # noqa: E402

MONTHS = ["GEN", "FEB", "MAR", "APR", "MAG", "GIU",
          "LUG", "AGO", "SET", "OTT", "NOV", "DIC"]

INITIATIVE_TABLES = ["Casa-Quartiere", "Fabbrica", "Scuola", "Sede"]
DQ_TABLE = "DoppieQuote"

# Colonne della fixture, nell'ordine in cui vengono create (ID escluso).
TABLE_COLUMNS = {
    "Casa-Quartiere": [
        "CanaleAtt", "Cellula", "CO", "Dat", "Diffusore", "IDcns", "IDdif",
        "Iniz", "Mese", "Mh", "Proposte", "Quartiere", "Sett", "Tocc",
        "Trov", "Zona",
    ],
    "Fabbrica": [
        "Cellula", "CO", "Dat", "Diffusore", "Fabbrica", "InizFa", "Mese",
        "Sett", "Tipo",
    ],
    "Scuola": [
        "Cellula", "CO", "Dat", "Diffusore", "InizSc", "Med/Unv", "Mese",
        "Sett", "Scuola",
    ],
    "Sede": [
        "Cellula", "CO", "Dat", "Diffusore", "InizSed", "Mese", "Sett",
    ],
    "DoppieQuote": [
        "CanaleDQ", "IDCanale", "Dat", "Diffusore", "Mese", "Sett", "Cellula",
    ],
}

DISPLAY_DUPLICATES = {
    "Casa-Quartiere": ["ID", "Diffusore", "Dat", "Mese", "Sett", "CanaleAtt",
                       "Cellula", "Quartiere", "Tocc", "Trov"],
    "Fabbrica": ["ID", "Diffusore", "Dat", "Mese", "Sett", "Fabbrica",
                 "Cellula", "Tipo"],
    "Scuola": ["ID", "Diffusore", "Dat", "Mese", "Sett", "Scuola",
               "Cellula", "Med/Unv"],
    "Sede": ["ID", "Diffusore", "Dat", "Mese", "Sett", "Cellula", "InizSed"],
    "DoppieQuote": ["ID", "CanaleDQ", "IDCanale", "Dat", "Mese", "Sett",
                    "Diffusore", "Cellula"],
}

DISPLAY_CALENDAR = {
    "Casa-Quartiere": ["ID", "Dat", "Mese", "Sett", "Diffusore", "CanaleAtt"],
    "Fabbrica": ["ID", "Dat", "Mese", "Sett", "Diffusore", "Fabbrica"],
    "Scuola": ["ID", "Dat", "Mese", "Sett", "Diffusore", "Scuola"],
    "Sede": ["ID", "Dat", "Mese", "Sett", "Diffusore"],
    "DoppieQuote": ["ID", "Dat", "Mese", "Sett", "CanaleDQ", "IDCanale",
                    "Diffusore"],
}


# --------------------------------------------------------------------------- #
# Condizioni (formato salvato dalla libreria)
# --------------------------------------------------------------------------- #

def build_duplicate_conditions():
    conditions = []
    for table in INITIATIVE_TABLES + [DQ_TABLE]:
        conditions.append({
            "type": "duplicate_check",
            "name": f"{table}: doppio inserimento",
            "description": (
                "Righe identiche in tutti i campi tranne ID (NULL uguali; "
                "confronto senza distinzione tra maiuscole e spazi esterni). "
                "Mostra entrambe le righe del gruppo con l'ID."
            ),
            "tag": "Datico",
            "table": table,
            "column": "",
            "key_column": "ID",
            "compare_all_columns": True,
            "exclude_columns": ["ID"],
            "display_columns": DISPLAY_DUPLICATES[table],
        })
    return conditions


def build_tocc_conditions():
    return [{
        "type": "row_cross_column_check",
        "name": "Casa-Quartiere: Tocc < Trov",
        "description": (
            "Tocc non puo' essere inferiore a Trov. Le righe con Tocc o Trov "
            "vuoti non vengono segnalate (servono entrambi i valori)."
        ),
        "tag": "Datico",
        "table": "Casa-Quartiere",
        "left_column": "Tocc",
        "operator": ">=",
        "right_column": "Trov",
        "ignore_nulls": True,
        "display_columns": ["ID", "Diffusore", "Dat", "Mese", "Sett",
                            "CanaleAtt", "Cellula", "Tocc", "Trov"],
    }]


def mura_formula():
    """D: Mura Massimo alle Generali tre torri deve essere interna (Tipo = 1)."""
    return (
        "UCase(Trim([Diffusore])) = 'MURA MASSIMO' "
        "AND UCase(Trim([Fabbrica])) = 'GENERALI TRE TORRI' "
        "AND ([Tipo] <> 1 OR [Tipo] Is Null)"
    )


def sindacato_formula():
    """E: fabbriche con TipoFabb = 'C' devono essere esterne (Tipo = 0).

    La subquery e' filtrata sulla destinazione (TipoFabb) e usa UCase(Trim())
    sul nome: cross_table_existence non offre filtri sulla destinazione ne'
    normalizzazione del testo, quindi qui si riusa formula_condition.
    """
    return (
        "([Tipo] <> 0 OR [Tipo] Is Null) AND [ID] In ("
        "SELECT f.[ID] FROM [Fabbrica] AS f "
        "INNER JOIN [ElencoFabbriche] AS e "
        "ON UCase(Trim(e.[Fabbrica])) = UCase(Trim(f.[Fabbrica])) "
        "WHERE UCase(Trim(e.[TipoFabb])) = 'C')"
    )


def build_mura_conditions():
    return [{
        "type": "formula_condition",
        "name": "Fabbrica: Mura Massimo a Generali tre torri interna",
        "description": (
            "Se Diffusore e' 'Mura Massimo' e Fabbrica e' 'Generali tre torri', "
            "Tipo deve essere 1 (interna). Confronto senza maiuscole/spazi ai "
            "bordi; Tipo diverso da 1 o NULL viene segnalato."
        ),
        "tag": "Datico",
        "table": "Fabbrica",
        "formula": mura_formula(),
        "display_columns": ["ID", "Diffusore", "Fabbrica", "Tipo", "Dat",
                            "Mese", "Sett"],
    }]


def build_sindacato_conditions():
    return [{
        "type": "formula_condition",
        "name": "Fabbrica: sindacato deve essere esterna",
        "description": (
            "Ogni Fabbrica presente in ElencoFabbriche con TipoFabb = 'C' "
            "deve avere Tipo = 0 (esterna). Confronto senza maiuscole/spazi; "
            "Tipo diverso da 0 o NULL viene segnalato; fabbrica assente "
            "dall'elenco non viene segnalata."
        ),
        "tag": "Datico",
        "table": "Fabbrica",
        "formula": sindacato_formula(),
        "display_columns": ["ID", "Diffusore", "Fabbrica", "Tipo", "Dat",
                            "Mese", "Sett"],
    }]


def calendar_formula(dat="[Dat]", mese="[Mese]", sett="[Sett]"):
    """Clausola WHERE per la coerenza Mese/Sett con Dat (dialetto Access).

    Regola: la settimana 1 e' quella che contiene il giorno 1 del mese; le
    settimane iniziano di lunedi'. Il mese di una data e' quindi il mese della
    domenica della sua settimana (se la settimana contiene il giorno 1, la
    domenica cade nel mese nuovo). Il numero e' la distanza in settimane dal
    lunedi' della settimana che contiene il giorno 1 di quel mese.

    Sett <= 0 = anticipo: la data puo' stare nel mese precedente ed e'
    legittima, quindi il confronto Mese/Sett non si applica. Restano segnalati
    Dat/Mese/Sett vuoti e un Mese fuori elenco.
    """
    # DateValue toglie l'ora: la settimana dipende dal giorno.
    # IIf evita DateSerial(Null, ...) sulle righe con Dat vuota.
    d = f"IIf({dat} Is Null, DateSerial(2000, 1, 1), DateValue({dat}))"
    sunday = f"DateAdd('d', 7 - Weekday({d}, 2), {d})"
    first = f"DateSerial(Year({sunday}), Month({sunday}), 1)"
    week1 = f"DateAdd('d', 1 - Weekday({first}, 2), {first})"
    month_values = ", ".join("'%s'" % m for m in MONTHS)
    expected_month = (
        "Choose(Month(" + sunday + "), " +
        ", ".join("'%s'" % m for m in MONTHS) + ")"
    )
    expected_week = f"Int(DateDiff('d', {week1}, {d}) / 7) + 1"
    return (
        f"{dat} Is Null OR {mese} Is Null OR {sett} Is Null "
        f"OR {mese} Not In ({month_values}) "
        f"OR ({sett} > 0 AND ({mese} <> {expected_month} "
        f"OR {sett} <> {expected_week}))"
    )


def build_calendar_conditions():
    conditions = []
    for table in INITIATIVE_TABLES + [DQ_TABLE]:
        conditions.append({
            "type": "formula_condition",
            "name": f"{table}: Mese/Sett vs Dat",
            "description": (
                "Dat vuota, Mese/Sett vuoti o non coerenti con la settimana "
                "che contiene il giorno 1. Sett <= 0 = anticipo legittimo."
            ),
            "tag": "Datico",
            "table": table,
            "formula": calendar_formula(),
            "display_columns": DISPLAY_CALENDAR[table],
        })
    return conditions


def all_condition_sets():
    return {
        "doppio_inserimento": build_duplicate_conditions(),
        "tocc_trov": build_tocc_conditions(),
        "coerenza_data": build_calendar_conditions(),
        "mura_generali": build_mura_conditions(),
        "fabbriche_sindacato": build_sindacato_conditions(),
    }


# --------------------------------------------------------------------------- #
# Fixture sintetica (nessun dato reale)
# --------------------------------------------------------------------------- #

def _create_empty_accdb(path):
    try:
        import win32com.client
    except ImportError as exc:
        raise SystemExit(
            "pywin32 non installato: la fixture .accdb richiede ADOX."
        ) from exc
    if os.path.exists(path):
        os.remove(path)
    catalog = win32com.client.Dispatch("ADOX.Catalog")
    catalog.Create("Provider=Microsoft.ACE.OLEDB.12.0;Data Source=" + path)
    del catalog
    gc.collect()


def expected_week(day):
    """Riferimento indipendente: settimana del mese che contiene il giorno 1."""
    if isinstance(day, datetime):
        day = day.date()
    monday = day - timedelta(days=day.weekday())
    sunday = monday + timedelta(days=6)
    month = MONTHS[sunday.month - 1]
    first = date(sunday.year, sunday.month, 1)
    week1 = first - timedelta(days=first.weekday())
    return month, (day - week1).days // 7 + 1


def _create_tables(cur):
    cur.execute(
        "CREATE TABLE [Casa-Quartiere] ("
        "ID COUNTER PRIMARY KEY, CanaleAtt TEXT(10), Cellula TEXT(20), "
        "CO TEXT(2), Dat DATETIME, Diffusore TEXT(30), IDcns LONG, IDdif LONG, "
        "Iniz TEXT(20), Mese TEXT(3), Mh LONG, Proposte LONG, "
        "Quartiere TEXT(30), Sett LONG, Tocc LONG, Trov LONG, Zona TEXT(20))")
    cur.execute(
        "CREATE TABLE [Fabbrica] ("
        "ID COUNTER PRIMARY KEY, Cellula TEXT(20), CO TEXT(2), Dat DATETIME, "
        "Diffusore TEXT(30), Fabbrica TEXT(30), InizFa TEXT(20), Mese TEXT(3), "
        "Sett LONG, Tipo BYTE)")
    cur.execute(
        "CREATE TABLE [Scuola] ("
        "ID COUNTER PRIMARY KEY, Cellula TEXT(20), CO TEXT(2), Dat DATETIME, "
        "Diffusore TEXT(30), InizSc TEXT(20), [Med/Unv] TEXT(10), Mese TEXT(3), "
        "Sett LONG, Scuola TEXT(30))")
    cur.execute(
        "CREATE TABLE [Sede] ("
        "ID COUNTER PRIMARY KEY, Cellula TEXT(20), CO TEXT(2), Dat DATETIME, "
        "Diffusore TEXT(30), InizSed TEXT(20), Mese TEXT(3), Sett LONG)")
    cur.execute(
        "CREATE TABLE [ElencoFabbriche] ("
        "[Fabbrica] TEXT(30), [Gruppo] TEXT(20), [Indirizzo] TEXT(50), "
        "[Note] TEXT(50), [TipoFabb] TEXT(1))")
    cur.execute(
        "CREATE TABLE [DoppieQuote] ("
        "ID COUNTER PRIMARY KEY, CanaleDQ TEXT(12), IDCanale LONG, Dat DATETIME, "
        "Diffusore TEXT(30), Mese TEXT(3), Sett LONG, Cellula TEXT(20))")
    cur.execute(
        "CREATE TABLE [Calendario] (Data DATETIME, Mese TEXT(3), Sett LONG)")


def _insert(cur, table, data):
    cols = list(data)
    sql = (
        "INSERT INTO [%s] (%s) VALUES (%s)" % (
            table,
            ", ".join("[%s]" % c for c in cols),
            ", ".join("?" for _ in cols),
        )
    )
    cur.execute(sql, [data[c] for c in cols])


def _casa(**kw):
    base = dict(CanaleAtt="Sost", Cellula="C1", CO="-", Dat=datetime(2026, 9, 15),
                Diffusore="Casa", IDcns=1, IDdif=10, Iniz="I1", Mese="SET",
                Mh=5, Proposte=2, Quartiere="Q1", Sett=3, Tocc=0, Trov=0,
                Zona="Z1")
    base.update(kw)
    return base


def _fab(**kw):
    base = dict(Cellula="F1", CO="-", Dat=datetime(2026, 10, 5),
                Diffusore="Fabbrica", Fabbrica="Fabb", InizFa="IF1",
                Mese="OTT", Sett=2, Tipo=0)
    base.update(kw)
    return base


def _scu(**kw):
    base = dict(Cellula="S1", CO="-", Dat=datetime(2026, 9, 1),
                Diffusore="Scuola", InizSc="IS1", **{"Med/Unv": "U"},
                Mese="SET", Sett=1, Scuola="Scuola Uno")
    base.update(kw)
    return base


def _sede(**kw):
    base = dict(Cellula="D1", CO="-", Dat=datetime(2026, 9, 30),
                Diffusore="Sede", InizSed="ID1", Mese="OTT", Sett=1)
    base.update(kw)
    return base


def _dq(**kw):
    base = dict(CanaleDQ="Sost", IDCanale=1, Dat=datetime(2026, 12, 27),
                Diffusore="DQ", Mese="DIC", Sett=4, Cellula="C1")
    base.update(kw)
    return base


def create_fixture(path):
    """Crea tabelle, casi limite e calendario di riferimento (dati inventati)."""
    import pyodbc

    _create_empty_accdb(path)
    cn = pyodbc.connect(
        "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + path + ";",
        autocommit=True)
    cur = cn.cursor()
    _create_tables(cur)

    # --- A: doppio inserimento -------------------------------------------------
    casa_dup = _casa(Diffusore="Casa Duplicata", Dat=datetime(2026, 9, 15),
                     Quartiere="Q1", Tocc=10, Trov=5)
    _insert(cur, "Casa-Quartiere", dict(ID=1, **casa_dup))
    _insert(cur, "Casa-Quartiere", dict(ID=2, **casa_dup))
    _insert(cur, "Casa-Quartiere", dict(ID=3, **{**casa_dup, "Trov": 6}))

    casa_null = _casa(Diffusore="Casa Null", Dat=datetime(2026, 9, 22),
                      Mese="SET", Sett=4, Quartiere=None, Tocc=5, Trov=5)
    _insert(cur, "Casa-Quartiere", dict(ID=4, **casa_null))
    _insert(cur, "Casa-Quartiere", dict(ID=5, **casa_null))
    _insert(cur, "Casa-Quartiere", dict(ID=6, **{**casa_null, "Quartiere": "Q2"}))

    # --- B: Tocc/Trov ----------------------------------------------------------
    _insert(cur, "Casa-Quartiere", dict(ID=7, **_casa(
        Diffusore="Tocc violato", Dat=datetime(2026, 9, 8), Sett=2,
        Tocc=5, Trov=10)))
    _insert(cur, "Casa-Quartiere", dict(ID=8, **_casa(
        Diffusore="Tocc uguale", Dat=datetime(2026, 9, 8), Sett=2,
        Tocc=5, Trov=5)))
    _insert(cur, "Casa-Quartiere", dict(ID=9, **_casa(
        Diffusore="Tocc nullo", Dat=datetime(2026, 9, 8), Sett=2,
        Tocc=None, Trov=10)))
    _insert(cur, "Casa-Quartiere", dict(ID=10, **_casa(
        Diffusore="Trov nullo", Dat=datetime(2026, 9, 8), Sett=2,
        Tocc=10, Trov=None)))

    # --- C: coerenza data ------------------------------------------------------
    _insert(cur, "Casa-Quartiere", dict(ID=11, **_casa(
        Diffusore="Data valida OTT", Dat=datetime(2026, 10, 5),
        Mese="OTT", Sett=2)))
    _insert(cur, "Casa-Quartiere", dict(ID=12, **_casa(
        Diffusore="Cavallo mese valido", Dat=datetime(2026, 9, 28),
        Mese="OTT", Sett=1)))
    _insert(cur, "Casa-Quartiere", dict(ID=13, **_casa(
        Diffusore="Cavallo mese errato", Dat=datetime(2026, 9, 28),
        Mese="SET", Sett=5)))
    _insert(cur, "Casa-Quartiere", dict(ID=14, **_casa(
        Diffusore="Anticipo -1", Dat=datetime(2026, 11, 28),
        Mese="DIC", Sett=-1)))
    _insert(cur, "Casa-Quartiere", dict(ID=15, **_casa(
        Diffusore="Anticipo 0", Dat=datetime(2026, 11, 28),
        Mese="DIC", Sett=0)))
    _insert(cur, "Casa-Quartiere", dict(ID=16, **_casa(
        Diffusore="Data vuota", Dat=None, Mese="DIC", Sett=1)))
    _insert(cur, "Casa-Quartiere", dict(ID=17, **_casa(
        Diffusore="Mese vuoto", Dat=datetime(2026, 9, 15), Mese=None, Sett=3)))
    _insert(cur, "Casa-Quartiere", dict(ID=18, **_casa(
        Diffusore="Sett vuota", Dat=datetime(2026, 9, 15), Mese="SET", Sett=None)))
    _insert(cur, "Casa-Quartiere", dict(ID=19, **_casa(
        Diffusore="Mese errato", Dat=datetime(2026, 9, 15), Mese="XYZ", Sett=3)))
    _insert(cur, "Casa-Quartiere", dict(ID=20, **_casa(
        Diffusore="Fine anno valida", Dat=datetime(2026, 12, 31),
        Mese="GEN", Sett=1)))
    _insert(cur, "Casa-Quartiere", dict(ID=21, **_casa(
        Diffusore="Fine anno errata", Dat=datetime(2026, 12, 27),
        Mese="GEN", Sett=1)))
    _insert(cur, "Casa-Quartiere", dict(ID=22, **_casa(
        Diffusore="Fine anno DIC", Dat=datetime(2026, 12, 27),
        Mese="DIC", Sett=4)))
    _insert(cur, "Casa-Quartiere", dict(ID=23, **_casa(
        Diffusore="Ora ignorata", Dat=datetime(2026, 9, 15, 13, 30),
        Mese="SET", Sett=3)))

    fab_dup = _fab(Diffusore="Fabbrica Duplicata")
    _insert(cur, "Fabbrica", dict(ID=1, **fab_dup))
    _insert(cur, "Fabbrica", dict(ID=2, **fab_dup))
    _insert(cur, "Fabbrica", dict(ID=3, **{**fab_dup, "Tipo": 1}))
    _insert(cur, "Fabbrica", dict(ID=4, **_fab(
        Diffusore="Fabbrica Case", Dat=datetime(2026, 11, 29), Mese="NOV", Sett=5)))
    _insert(cur, "Fabbrica", dict(ID=5, **_fab(
        Diffusore="fabbrica case", Dat=datetime(2026, 11, 29), Mese="NOV", Sett=5)))
    _insert(cur, "Fabbrica", dict(ID=6, **_fab(
        Diffusore="Fabbrica anticipo", Dat=datetime(2026, 11, 29),
        Mese="DIC", Sett=1)))

    # --- D: Mura Massimo alle Generali tre torri ------------------------------
    _insert(cur, "Fabbrica", dict(ID=7, **_fab(
        Diffusore="Mura Massimo", Fabbrica="Generali tre torri", Tipo=1)))
    _insert(cur, "Fabbrica", dict(ID=8, **_fab(
        Diffusore="Mura Massimo", Fabbrica="Generali tre torri", Tipo=0)))
    _insert(cur, "Fabbrica", dict(ID=9, **_fab(
        Diffusore="Mura Massimo", Fabbrica="Generali tre torri", Tipo=None)))
    _insert(cur, "Fabbrica", dict(ID=10, **_fab(
        Diffusore=" mura massimo ", Fabbrica=" generali tre torri ", Tipo=0,
        Cellula="C2")))
    _insert(cur, "Fabbrica", dict(ID=11, **_fab(
        Diffusore="Mura Mario", Fabbrica="Generali tre torri", Tipo=0)))
    _insert(cur, "Fabbrica", dict(ID=12, **_fab(
        Diffusore="Mura Massimo", Fabbrica="Altra fabbrica", Tipo=0)))

    # --- E: fabbriche del sindacato -------------------------------------------
    _insert(cur, "Fabbrica", dict(ID=13, **_fab(
        Diffusore="Sindacato 1", Fabbrica="Fabbrica C", Tipo=1)))
    _insert(cur, "Fabbrica", dict(ID=14, **_fab(
        Diffusore="Sindacato 2", Fabbrica="fabbrica c", Tipo=0)))
    _insert(cur, "Fabbrica", dict(ID=15, **_fab(
        Diffusore="Sindacato 3", Fabbrica="Fabbrica C", Tipo=None)))
    _insert(cur, "Fabbrica", dict(ID=16, **_fab(
        Diffusore="Sindacato 4", Fabbrica="Fabbrica NonC", Tipo=1)))
    _insert(cur, "Fabbrica", dict(ID=17, **_fab(
        Diffusore="Sindacato 5", Fabbrica="Fabbrica Assente", Tipo=1)))
    _insert(cur, "Fabbrica", dict(ID=18, **_fab(
        Diffusore="Sindacato 6", Fabbrica="Fabbrica Csi", Tipo=1)))
    _insert(cur, "Fabbrica", dict(ID=19, **_fab(
        Diffusore="Sindacato 7", Fabbrica=" Fabbrica Spazi ", Tipo=1)))
    _insert(cur, "Fabbrica", dict(ID=20, **_fab(
        Diffusore="Sindacato 8", Fabbrica="Fabbrica C", Tipo=0)))

    for fab_row in [
        ("Fabbrica C", "G1", "Via 1", "", "C"),
        ("Fabbrica C", "G2", "Via 2", "duplicato", "N"),
        ("Fabbrica NonC", "G1", "Via 3", "", "N"),
        ("Fabbrica Csi", "G1", "Via 4", "", "c"),
        (" Fabbrica Spazi ", "G1", "Via 5", "", "C"),
        ("Fabbrica SoloN", "G1", "Via 6", "", "N"),
    ]:
        _insert(cur, "ElencoFabbriche", dict(zip(
            ["Fabbrica", "Gruppo", "Indirizzo", "Note", "TipoFabb"], fab_row)))

    scu_dup = _scu(Diffusore="Scuola Duplicata")
    _insert(cur, "Scuola", dict(ID=1, **scu_dup))
    _insert(cur, "Scuola", dict(ID=2, **scu_dup))
    _insert(cur, "Scuola", dict(ID=3, **{**scu_dup, "Scuola": "Scuola Due"}))
    _insert(cur, "Scuola", dict(ID=4, **_scu(
        Diffusore="Scuola anno", Dat=datetime(2026, 1, 1), Mese="GEN", Sett=1)))
    _insert(cur, "Scuola", dict(ID=5, **_scu(
        Diffusore="Scuola anno errata", Dat=datetime(2026, 1, 1),
        Mese="DIC", Sett=5)))

    sede_dup = _sede(Diffusore="Sede Duplicata")
    _insert(cur, "Sede", dict(ID=1, **sede_dup))
    _insert(cur, "Sede", dict(ID=2, **sede_dup))
    _insert(cur, "Sede", dict(ID=3, **{**sede_dup, "Cellula": "D2"}))
    _insert(cur, "Sede", dict(ID=4, **_sede(
        Diffusore="Sede cavallo", Dat=datetime(2026, 9, 30),
        Mese="OTT", Sett=1)))
    _insert(cur, "Sede", dict(ID=5, **_sede(
        Diffusore="Sede cavallo errata", Dat=datetime(2026, 9, 30),
        Mese="SET", Sett=4)))
    _insert(cur, "Sede", dict(ID=6, **_sede(
        Diffusore="Sede anticipo -1", Dat=datetime(2026, 11, 28),
        Mese="DIC", Sett=-1)))
    _insert(cur, "Sede", dict(ID=7, **_sede(
        Diffusore="Sede anticipo 0", Dat=datetime(2026, 11, 28),
        Mese="DIC", Sett=0)))

    dq_dup = _dq(Diffusore="DQ Duplicata")
    _insert(cur, "DoppieQuote", dict(ID=1, **dq_dup))
    _insert(cur, "DoppieQuote", dict(ID=2, **dq_dup))
    _insert(cur, "DoppieQuote", dict(ID=3, **{**dq_dup, "IDCanale": 2}))
    _insert(cur, "DoppieQuote", dict(ID=4, **_dq(
        Diffusore="DQ anno", Dat=datetime(2026, 12, 31), Mese="GEN", Sett=1)))
    _insert(cur, "DoppieQuote", dict(ID=5, **_dq(
        Diffusore="DQ anno errata", Dat=datetime(2026, 12, 31),
        Mese="DIC", Sett=5)))
    _insert(cur, "DoppieQuote", dict(ID=6, **_dq(
        Diffusore="DQ anticipo", Dat=datetime(2026, 11, 28),
        Mese="DIC", Sett=-1)))

    # --- Calendario di riferimento per l'oracolo C ----------------------------
    day = date(2025, 8, 1)
    end = date(2027, 2, 28)
    while day <= end:
        month, week = expected_week(day)
        cur.execute("INSERT INTO [Calendario] (Data, Mese, Sett) VALUES (?, ?, ?)",
                    datetime(day.year, day.month, day.day), month, week)
        day += timedelta(days=1)

    cn.close()


# --------------------------------------------------------------------------- #
# Oracoli SQL indipendenti
# --------------------------------------------------------------------------- #

def oracle_duplicates(cur, table, columns):
    equal = " AND ".join(
        f"(a.[{c}] = b.[{c}] OR (a.[{c}] IS NULL AND b.[{c}] IS NULL))"
        for c in columns)
    sql = (
        f"SELECT a.[ID] FROM [{table}] AS a WHERE EXISTS ("
        f"SELECT 1 FROM [{table}] AS b "
        f"WHERE b.[ID] <> a.[ID] AND {equal})"
    )
    return {row[0] for row in cur.execute(sql).fetchall()}


def oracle_tocc(cur):
    sql = (
        "SELECT [ID] FROM [Casa-Quartiere] "
        "WHERE [Tocc] IS NOT NULL AND [Trov] IS NOT NULL AND [Tocc] < [Trov]"
    )
    return {row[0] for row in cur.execute(sql).fetchall()}


def oracle_mura(cur):
    sql = (
        "SELECT [ID] FROM [Fabbrica] "
        "WHERE UCase(Trim([Diffusore])) = 'MURA MASSIMO' "
        "AND UCase(Trim([Fabbrica])) = 'GENERALI TRE TORRI' "
        "AND ([Tipo] <> 1 OR [Tipo] IS NULL)"
    )
    return {row[0] for row in cur.execute(sql).fetchall()}


def oracle_sindacato(cur):
    sql = (
        "SELECT f.[ID] FROM [Fabbrica] AS f WHERE "
        "(f.[Tipo] <> 0 OR f.[Tipo] IS NULL) AND EXISTS ("
        "SELECT 1 FROM [ElencoFabbriche] AS e "
        "WHERE UCase(Trim(e.[Fabbrica])) = UCase(Trim(f.[Fabbrica])) "
        "AND UCase(Trim(e.[TipoFabb])) = 'C')"
    )
    return {row[0] for row in cur.execute(sql).fetchall()}


def oracle_calendar(cur, table):
    months = ", ".join("'%s'" % m for m in MONTHS)
    sql = (
        f"SELECT t.[ID] FROM [{table}] AS t "
        f"LEFT JOIN [Calendario] AS c ON c.[Data] = Int(t.[Dat]) "
        f"WHERE t.[Dat] Is Null OR t.[Mese] Is Null OR t.[Sett] Is Null "
        f"OR t.[Mese] Not In ({months}) "
        f"OR (t.[Sett] > 0 AND (t.[Mese] <> c.[Mese] OR t.[Sett] <> c.[Sett]))"
    )
    return {row[0] for row in cur.execute(sql).fetchall()}


# --------------------------------------------------------------------------- #
# Esecuzione e confronto
# --------------------------------------------------------------------------- #

def _ids_from_result(result):
    cols = [str(c).lower() for c in result.get("columns", [])]
    if "id" not in cols:
        return set()
    idx = cols.index("id")
    return {row[idx] for row in result.get("rows", [])}


def run_and_compare(path):
    db = DatabaseManager()
    db.connect(path)
    executor = ConditionExecutor(db)
    import pyodbc
    raw = pyodbc.connect(
        "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + path +
        ";ReadOnly=True", autocommit=True)
    cur = raw.cursor()
    report = []
    try:
        duplicates = build_duplicate_conditions()
        for cond in duplicates:
            table = cond["table"]
            result = executor.run(cond)
            if result.get("is_error"):
                raise RuntimeError(f"{cond['name']}: {result.get('description')}")
            engine_ids = _ids_from_result(result)
            oracle_ids = oracle_duplicates(cur, table, TABLE_COLUMNS[table])
            report.append((cond["name"], engine_ids, oracle_ids))
            assert engine_ids == oracle_ids, (
                f"{cond['name']}: motore {sorted(engine_ids)} != "
                f"oracolo {sorted(oracle_ids)}")

        tocc = build_tocc_conditions()[0]
        result = executor.run(tocc)
        if result.get("is_error"):
            raise RuntimeError(f"{tocc['name']}: {result.get('description')}")
        engine_ids = _ids_from_result(result)
        oracle_ids = oracle_tocc(cur)
        report.append((tocc["name"], engine_ids, oracle_ids))
        assert engine_ids == oracle_ids, (
            f"{tocc['name']}: motore {sorted(engine_ids)} != "
            f"oracolo {sorted(oracle_ids)}")
        assert 7 in engine_ids and 9 not in engine_ids and 10 not in engine_ids

        calendars = build_calendar_conditions()
        for cond in calendars:
            table = cond["table"]
            result = executor.run(cond)
            if result.get("is_error"):
                raise RuntimeError(f"{cond['name']}: {result.get('description')}")
            engine_ids = _ids_from_result(result)
            oracle_ids = oracle_calendar(cur, table)
            report.append((cond["name"], engine_ids, oracle_ids))
            assert engine_ids == oracle_ids, (
                f"{cond['name']}: motore {sorted(engine_ids)} != "
                f"oracolo {sorted(oracle_ids)}")

        mura = build_mura_conditions()[0]
        result = executor.run(mura)
        if result.get("is_error"):
            raise RuntimeError(f"{mura['name']}: {result.get('description')}")
        engine_ids = _ids_from_result(result)
        oracle_ids = oracle_mura(cur)
        report.append((mura["name"], engine_ids, oracle_ids))
        assert engine_ids == oracle_ids, (
            f"{mura['name']}: motore {sorted(engine_ids)} != "
            f"oracolo {sorted(oracle_ids)}")
        assert engine_ids == {8, 9, 10}, engine_ids
        # Non devono scattare: interno corretto, altro Mura, altra fabbrica.
        assert 7 not in engine_ids and 11 not in engine_ids and 12 not in engine_ids

        sindacato = build_sindacato_conditions()[0]
        result = executor.run(sindacato)
        if result.get("is_error"):
            raise RuntimeError(f"{sindacato['name']}: {result.get('description')}")
        engine_ids = _ids_from_result(result)
        oracle_ids = oracle_sindacato(cur)
        report.append((sindacato["name"], engine_ids, oracle_ids))
        assert engine_ids == oracle_ids, (
            f"{sindacato['name']}: motore {sorted(engine_ids)} != "
            f"oracolo {sorted(oracle_ids)}")
        assert engine_ids == {13, 15, 18, 19}, engine_ids
    finally:
        raw.close()
        db.disconnect()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-dir", help="scrive i preset nella cartella indicata")
    parser.add_argument("--keep", action="store_true", help="non elimina la fixture")
    args = parser.parse_args(argv)

    if args.export_dir:
        out_dir = os.path.abspath(args.export_dir)
        os.makedirs(out_dir, exist_ok=True)
        for name, conditions in all_condition_sets().items():
            path = os.path.join(out_dir, name + ".json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(conditions, fh, indent=2, ensure_ascii=False)
            print(f"Preset scritto: {path} ({len(conditions)} condizioni)")

    # Controllo di riferimento (indipendente dal database).
    assert expected_week(date(2026, 8, 31)) == ("SET", 1)
    assert expected_week(date(2026, 9, 28)) == ("OTT", 1)
    assert expected_week(date(2026, 9, 27)) == ("SET", 4)
    assert expected_week(date(2026, 12, 31)) == ("GEN", 1)
    assert expected_week(date(2026, 12, 27)) == ("DIC", 4)

    path = os.path.join(tempfile.gettempdir(), "accessdbtool_qualita.accdb")
    create_fixture(path)
    try:
        report = run_and_compare(path)
        print(f"\nFixture: {path}")
        for name, engine_ids, oracle_ids in report:
            print(f"{name:45s} motore={len(engine_ids):3d} oracolo={len(oracle_ids):3d} "
                  f"ID={sorted(engine_ids)}")
        print("\nFixture sintetica: OK (motore = oracolo su tutti i controlli)")
    finally:
        if not args.keep and os.path.exists(path):
            os.remove(path)


if __name__ == "__main__":
    main()

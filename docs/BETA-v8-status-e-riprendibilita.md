# AccessDBTool v8.0 Beta — Stato e Riprendibilità

**Ultimo aggiornamento:** 2026-08-26
**Ramo attivo:** `beta` — HEAD con gruppi/parentesi nelle condizioni
**Versione stabile:** `main` (7.4 + bugfix) — commit `63332c6`

---

## ⚠️ COME RIPRENDERE (dalla prossima sessione)

```bash
cd C:\Users\CO\AccessDBTool
git checkout beta          # la cartella locale potrebbe essere su un altro ramo
git fetch origin && git pull origin beta
```

Lancia: doppio clic su **`Avvia_Tool.vbs`** (usa `pythonw.exe` della venv hermes).
Se serve la console per i log: `"C:\Users\CO\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe" access_db_tool.pyw`

**Dipendenza importante:** la venv hermes deve avere `ttkbootstrap` e `pyodbc`
(installati già: ttkbootstrap 2.2.0, pyodbc). Se mancano:
`pip install ttkbootstrap pyodbc`

---

## 📌 PROSSIMI PASSI (cosa resta da fare)

1. **Proseguire il test su DB Access reale** (iniziato dall'utente, primo
   feedback positivo: SQL, esclusioni e la nuova anteprima/gruppi sembrano
   funzionare):
   - esecuzione SQL di ogni tipo di controllo
   - esclusioni (similarità + non-fuzzy) con conteggi veri
   - modifica record / sostituzione massiva su dati reali
   - batch multi-DB
   - monitor su DB vero
2. **Provare la portable su un altro PC** (driver ODBC Access richiesto):
   la build aggiornata è in `dist/` e sul Desktop dell'utente.
3. (opzionale) UI feedback dopo più sessioni di uso reale.

---

## ✅ FATTO (cronologia su `beta`)

| Commit | Cosa |
|---|---|
| *(sessione 2026-12-10, feat/dq-iniziative)* | **Controlli qualità iniziative**: 5 preset (doppio inserimento a riga intera, Tocc>=Trov, coerenza Mese/Sett con Dat, Mura Massimo/Generali, fabbriche del sindacato), `duplicate_check` esteso con `compare_all_columns`, UI `DuplicateBuilder` con "Confronta tutta la riga", formule Access per data e regole Fabbrica, fixture sintetica con oracoli SQL. Dettagli: `docs/VERIFICA_QUALITA_INIZIATIVE.md` |
| *(sessione 2026-12-10)* | **Debug + verifica IDCanale DQ**: baseline test (122 unit + 24 smoke), avvio app pulito, fix `ConditionSaveDialog` (wait_window) con test di regressione, `CrossTableBuilder` ora usa l'editor a gruppi (OR/parentesi) come gli altri builder — prima i filtri OR venivano appiattiti a AND e i gruppi persi al reload. Nuove 5 condizioni in `presets/verifica_dq_iniziative.json` (4 famiglie + 0/NULL) e `tests/verify_dq_iniziative.py` con fixture sintetica e oracolo SQL indipendente. Dettagli: `docs/VERIFICA_DQ_INIZIATIVE.md` |
| `6acdf26` | **Gruppi/parentesi + anteprima live**: `MultiConditionBuilder` con gruppi espliciti (connettore AND/OR tra gruppi) e anteprima della formula con le parentesi reali; formato condizioni nidificato `{"logic", "conditions"}` supportato da SQL, filtro Python, descrizioni, sostituzione massiva e colonne; flat = un solo gruppo (retrocompatibile). Nuovo modulo condiviso `condition_logic.py`. 141 test OK |
| *(sessione 2026-08-26)* | **Build portable rigenerata e collaudata** (exe avviato/chiuso pulito, ttkbootstrap+asset inclusi) e copiata sul Desktop; **prima sessione su DB reale**: l'utente ha trovato un caso di precedenza AND/OR (SE A=X OR A=Y OR A=Z AND B=1 → B=0 inclusi) che ha motivato gruppi+anteprima; primo feedback: funziona |
| `bb8df23` | **Avvio su PC con ttkbootstrap 1.20.x** — `LabelFrame→Labelframe` + requirements pinnato `~=2.2.0` |
| `babe0b8` | docs(beta): documento di stato e riprendibilità v8.0 |
| `751c044` | **Redesign usabilità v8.0**: sidebar con etichette, Controlli con sezioni numerate sempre visibili, risultati incorporati, niente salto di tab automatico |
| `078a675` | **Debug session**: fix avvio (`ttkbootstrap as ttk`, `Panedwindow`), fix critico builder (pack parent TclError), test smoke multi-root |
| `4215b5a` | **Esclusioni verificate** (17 test): 4 modalità similarità + NOT(...) per tutti i tipi, flusso da Dashboard |
| `ce5517d` | Fix **esclusioni da Dashboard**: `_condition_type` allegato al risultato |
| `7c2d00f` | **Monitor**: errori non più mostrati come OK (marker `is_error`), stop al cambio DB, indicatore ON/OFF, intervallo configurabile, cronologia con ora reale |
| `9b953a9` | Fix **Gestione Condizioni** Esporta/Importa (erano inerti) + `build_portable.py` con `--collect-all ttkbootstrap` |
| `41af4d8` / `2ecd453` | Rimozione **codice morto** (ping, row_count, ui_helpers, NotificationPopup, MONITOR_COLORS) |
| `a9b678a` | **Bug filtri**: rimossa sezione "Filtri" duplicata (doppia fonte di verità persa), filtri inline in ConcatSimilarityBuilder, `_switch_tab` deduplicato, rimossi metodi morti |

---

## 🧪 STATO DEI TEST

- **`tests/test_logic_verification.py`: 131 test, tutti OK**
  (sessione 2026-12-10, Python 3.14 + pyodbc 5.3).
- **`tests/smoke_qa.py`: 27/27 OK** (richiede la root persistente di modulo già in place).
- **`tests/verify_dq_iniziative.py`**: fixture sintetica OK (4 orfani per
  famiglia, 2 casi 0/NULL, 1 caso nascosto dall'unione).
- **E2E manuale (finestra nascosta): 13/13 OK** — 15/15 builder creati con
  parent corretto, tab, risultati, filtri inline concat, indicatore monitor.
- Comando: `python -m unittest tests.test_logic_verification tests.smoke_qa`

---

## 📐 STRUTTURA INTERFACCIA BETA

**Sidebar sinistra:** Database · Controlli · Dashboard · Monitor
**Tab Controlli (flusso lineare):**
1. Configurazione del controllo (filtri/esclusioni INLINE nel builder)
2. Colonne da mostrare nel report
3. Promemoria di aggiornamento (facoltativo)
＋ Risultati incorporati sotto il modulo ＋ Libreria ＋ barra azioni (Esegui Alt+R)
**Visibilità DB:** header sempre visibile (titolo pagina + database attivo).

---

## 🔧 PUNTI DI ATTENZIONE (per la prossima sessione)

- **Formato condizioni**: piatto (`[{"column",...}]`) o a gruppi
  (`[{"logic", "conditions": [...]}]`). Un elenco piatto equivale a UN solo
  gruppo. La semantica è SEMPRE precedenza SQL (AND prima di OR). `condition_logic.py`
  è la fonte unica di verità (SQL, filtro Python, anteprime, descrizioni, colonne).
- **Anteprima live**: `_ConditionGroupEditor` mostra sotto le righe la formula
  con le parentesi reali — se un utente vede un raggruppamento inatteso, è il
  momento di usare "+ Aggiungi gruppo (parentesi)".
- **Import modulo**: i file usano `import ttkbootstrap as ttk` (NON `from tkinter import ttk`): l'app non parte con `tkinter.ttk` (bootstyle).
- **`ttk.LabelFrame` NON esiste in modo affidabile**: in ttkbootstrap 1.20.x `ttk.LabelFrame` è un widget Tk (`tkinter.LabelFrame`) che non accetta `-padding` → TclError all'avvio; in 2.x è un alias ttk di `Labelframe`. Usare **sempre `ttk.Labelframe`** (esiste in entrambe, accetta `padding` e `bootstyle`). `requirements.txt` è pinnato a `ttkbootstrap~=2.2.0` per uniformare i PC.
- **ttkbootstrap 2.x**: widget esportati direttamente (`ttk.Frame`... ma `Panedwindow`, non `PanedWindow`); una sola root viva per processo (Style singleton) — i test creano una root persistente di modulo.
- **Pack dei builder**: mai `pack(in_=...)` su widget creato con altro parent (TclError) — creare nel parent finale.
- **Marker d'errore**: `ConditionExecutor._error()` aggiunge `"is_error": True`; monitor/dashboard lo usano per non mostrare un errore come "OK".
- **Cambio DB**: ferma il monitor (`DBController.set_active_db_switched_callback`).
- **Skill in `.pi/skills/learned/`**: leggi `tkinter-pack-parent-mismatch`, `access-odbc-identifier-quoting` prima di toccare layout/queries.

---

## 🖥 AMBIENTE LOCALE (PC Lenovo, 2026-12-10)

- La venv hermes **non ha pyodbc**: non usarla per l'app.
- Python corretto: `C:\Users\Lenovo\AppData\Local\Python\bin\python.exe`
  (3.14.7, pyodbc 5.3.0, ttkbootstrap 2.2.7, rapidfuzz 3.14.6).
- Avvio sorgente: `python access_db_tool.pyw`; test: `python -m pytest tests/`.
- La cartella non e' `C:\Users\CO\AccessDBTool`: i percorsi nel resto del
  documento vanno riletti su questo PC.

---

## 🏷 VERSIONI SU GITHUB
- `origin/main` → v7.4 stabile + bugfix (avviabile, 107 test OK)
- `origin/beta` → v8.0-beta (questo lavoro, con gruppi/parentesi e anteprima live)

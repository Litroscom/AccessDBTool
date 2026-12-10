# Controlli qualità sulle iniziative

Condizioni pronte per il Datico, costruite con i tipi di condizione esistenti e
verificate su una fixture `.accdb` sintetica (nessun dato reale). Ogni controllo
ha un preset in `presets/` e uno o più casi limite nella fixture
`tests/verify_qualita_iniziative.py`, con confronto fra motore e oracolo SQL
indipendente.

## A) Doppio inserimento (riga intera)

Preset: `presets/doppio_inserimento.json` (Casa-Quartiere, Fabbrica, Scuola,
Sede, DoppieQuote).

Una riga è segnalata quando esiste almeno un'altra riga **identica su tutti i
campi tranne l'ID**. Nel report compaiono entrambe (o tutte) le righe del
gruppo, con un numero di gruppo e l'ID: si vede subito quale cancellare.

Scelte:

- **Colonne escluse**: solo `ID` (autoincrement). Non ci sono altre colonne
  identity nelle tabelle interessate.
- **NULL**: due NULL sono considerati **uguali**. Se entrambe le righe hanno lo
  stesso campo vuoto, quel campo non le distingue; devono comunque coincidere
  tutti gli altri. NULL e stringa vuota restano diversi.
- **Confronto**: senza distinzione tra maiuscole/minuscole e ignorando gli spazi
  ai bordi, come il controllo duplicati a colonna singola già presente. La data
  viene confrontata per intero (se due righe hanno ore diverse non sono
  duplicate).
- **DoppieQuote**: inclusa. Più DQ sulla stessa riga ordinaria possono essere
  legittime, ma due DQ identiche in tutti i campi sono un doppio inserimento.
- Il report mostra `Gruppo`, `ID` e un set di colonne utili per il contesto
  (`Diffusore`, `Dat`, `Mese`, `Sett`, canale, cellula, luogo, Tocc/Trov per le
  Case).

Il motore usa `duplicate_check` con `compare_all_columns: true`: il confronto
avviene su tutte le colonne restituite da `SELECT *`, quindi si adatta alla
struttura del database senza elenchi hardcoded.

## B) Tocc non inferiore a Trov

Preset: `presets/tocc_trov.json` (Casa-Quartiere).

Regola: `Tocc >= Trov`. Il controllo segnala le righe con `Trov > Tocc`
(equivalentemente `Tocc < Trov`).

- **Tabelle**: dallo schema export solo `Casa-Quartiere` ha entrambe le colonne
  (`Tocc`, `Trov`); le altre tabelle iniziative non le hanno. Per questo c'è una
  sola condizione.
- **NULL**: se `Tocc` o `Trov` è vuoto la riga **non** viene segnalata: senza
  entrambi i valori non c'è una violazione dimostrabile. È il comportamento di
  `row_cross_column_check` con `ignore_nulls: true`.
- Il report mostra ID, diffusore, data, mese/settimana, canale, cellula e i due
  valori, così la correzione in Access è immediata.

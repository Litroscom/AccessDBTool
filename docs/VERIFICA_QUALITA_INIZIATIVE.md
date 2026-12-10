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
- Il campo **Eccezioni** del builder, in modalità riga intera, confronta l'ID
  (la chiave): un ID elencato lì non viene segnalato.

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

## C) Coerenza Mese/Sett con Dat

Preset: `presets/coerenza_data.json` (Casa-Quartiere, Fabbrica, Scuola, Sede,
DoppieQuote). Tipo: `formula_condition` con formula in dialetto Access.

Regola: la **settimana 1 è quella che contiene il giorno 1 del mese**; le
settimane iniziano di lunedì. Quindi il mese di una data è il mese della
domenica della sua settimana (se la settimana contiene il giorno 1, la domenica
cade nel mese nuovo) e il numero è la distanza in settimane dal lunedì della
settimana che contiene il giorno 1 di quel mese.

Esempi validi: 15/09/2026 → SET 3; 28/09/2026 → OTT 1 (cavallo di mese);
27/09/2026 → SET 4; 31/12/2026 → GEN 1; 27/12/2026 → DIC 4.

Segnala:

- `Dat` vuota;
- `Mese` o `Sett` vuoti;
- `Mese` non tra GEN…DIC;
- con `Sett > 0`: `Mese` diverso da quello calcolato, oppure `Sett` diversa da
  quella calcolata.

**Anticipi**: `Sett <= 0` è un anticipo legittimo (le righe di fine novembre
registrate a dicembre). Per queste righe il confronto Mese/Sett con la data non
si applica e non vengono segnalate; restano segnalati `Dat` vuota e `Mese` fuori
elenco. Questa è la scelta esplicita: non si tenta di indovinare se un anticipo
sia "giusto" senza il calendario della stagione.

**Ora della data**: la formula usa `DateValue([Dat])`, quindi l'eventuale ora
non sposta la settimana. La fixture include una riga alle 13:30 per verificare
che non venga segnalata.

La formula usa solo funzioni Access disponibili via ODBC (`DateValue`, `IIf`,
`Weekday`, `DateAdd`, `DateSerial`, `DateDiff`, `Choose`, `Int`, `Not In`) e
**apici singoli** per le stringhe: i doppi apici nel dialetto ODBC del driver
Access vengono interpretati come parametri e fanno fallire la query.

## D) Mura Massimo alle Generali tre torri deve essere interna

Preset: `presets/mura_generali.json` (Fabbrica). Tipo: `formula_condition`.

Regola: se `Diffusore` è **esattamente** `Mura Massimo` e `Fabbrica` è
**esattamente** `Generali tre torri`, allora `Tipo` deve essere `1` (interna).
Sono segnalate le righe con `Tipo` diverso da 1 **o NULL**.

- **Confronto testo**: `UCase(Trim(...))`, quindi senza distinzione tra
  maiuscole/minuscole e senza spazi ai bordi (es. `" mura massimo "`
  corrisponde).
- **Altre persone**: `Mura Mario` non è `Mura Massimo` e non viene segnalato;
  la regola è volutamente sul singolo diffusore.
- **Altre fabbriche**: `Mura Massimo` in una fabbrica diversa da
  `Generali tre torri` non viene segnalato.
- **Limite noto**: l'uguaglianza è esatta sul contenuto del campo (a meno di
  maiuscole e spazi ai bordi). Varianti con accenti, doppi spazi interni o
  testo aggiuntivo non corrispondono.
- Il controllo non guarda `ElencoFabbriche`: la regola vale per nome e
  diffusore, indipendentemente dalla presenza in elenco.
- Perché non `dependent_condition_check`: quel tipo costruisce
  `SE ... AND NOT (...)`; con `Tipo` NULL il conseguente è NULL e la negazione
  resta NULL, quindi la riga non verrebbe segnalata. La formula con
  `[Tipo] <> 1 OR [Tipo] Is Null` copre esplicitamente il caso richiesto.

## E) Fabbriche del sindacato devono essere esterne

Preset: `presets/fabbriche_sindacato.json` (Fabbrica). Tipo: `formula_condition`.

Regola: ogni riga di `Fabbrica` il cui nome compare in `ElencoFabbriche` con
`TipoFabb = 'C'` deve avere `Tipo = 0` (esterna). Sono segnalate le righe con
`Tipo` diverso da 0 **o NULL**.

Scelte:

- **Confronto nomi**: `UCase(Trim(...))` su entrambi i lati del collegamento
  `Fabbrica.Fabbrica = ElencoFabbriche.Fabbrica`; quindi maiuscole/minuscole e
  spazi ai bordi non contano.
- **TipoFabb**: confronto con `UCase(Trim(e.TipoFabb)) = 'C'`; anche `'c'`
  minuscolo corrisponde.
- **Duplicati in ElencoFabbriche**: se lo stesso nome compare più volte, basta
  una riga con `TipoFabb = 'C'` perché la fabbrica sia sindacale. Una riga
  duplicata con tipo diverso non la nasconde.
- **Fabbrica assente dall'elenco**: non viene segnalata (non c'è prova che sia
  del sindacato).
- **Tipo NULL**: segnalato, perché la regola richiede esplicitamente 0.

Perché una formula e non `cross_table_existence`: quel tipo sa selezionare le
righe che hanno una corrispondenza (`dest_logic = NESSUNA`), ma **non** filtra
la tabella di destinazione su `TipoFabb` e non normalizza il testo del
collegamento. `linked_table_intersection` ha i filtri di destinazione ma il join
è un `=` secco, senza `Trim`. La formula risolve entrambe le cose senza
modificare un tipo condiviso e senza toccare i suoi test. Se in futuro servirà
un controllo visuale dedicato, la formula è il riferimento esatto della regola.

Limite noto: il collegamento è per nome esatto (a meno di maiuscole/spazi). Se
in `ElencoFabbriche` il nome è abbreviato o diverso, la fabbrica non viene
riconosciuta e non scatta; non è un falso positivo, ma un caso da verificare a
mano.

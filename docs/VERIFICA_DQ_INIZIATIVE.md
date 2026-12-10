# Verifica IDCanale delle DoppieQuote

Controllo che ogni riga di `DoppieQuote` punti a una iniziativa reale della
propria famiglia. Se `IDCanale` non esiste nella tabella giusta, la riga viene
mostrata nel report con `ID`, `CanaleDQ`, `IDCanale`, `Dat`, `Diffusore`.

## Regola dati

`IDCanale` = `ID` della riga ordinaria; la tabella dipende da `CanaleDQ`:

| CanaleDQ | Tabella |
|---|---|
| Sost, MSzo, MSfz, Quart | Casa-Quartiere |
| Fabbr, FabbrMS, FabbrAO | Fabbrica |
| Scuola | Scuola |
| SedeSimp, SedeMC, SedeMassa | Sede |

## Perché 4 condizioni e non una

Gli `ID` delle quattro tabelle si sovrappongono (es. Casa-Quartiere 1..N,
Fabbrica 1..M, Sede 1..K). Un unico controllo contro **l'unione** delle
quattro tabelle accetterebbe un `IDCanale` presente solo nella tabella
sbagliata per quella famiglia. Per questo il controllo e' una condizione
`cross_table_existence` per famiglia (destinazione = solo la tabella giusta,
`dest_logic = ALMENO_UNA`) piu' una condizione separata per `IDCanale` 0/NULL.

| Condizione | Tipo | Cosa segnala |
|---|---|---|
| DQ - Casa-Quartiere: IDCanale orfano | cross_table_existence | Sost/MSzo/MSfz/Quart assenti da Casa-Quartiere.ID |
| DQ - Fabbrica: IDCanale orfano | cross_table_existence | Fabbr/FabbrMS/FabbrAO assenti da Fabbrica.ID |
| DQ - Scuola: IDCanale orfano | cross_table_existence | Scuola assenti da Scuola.ID |
| DQ - Sede: IDCanale orfano | cross_table_existence | SedeSimp/SedeMC/SedeMassa assenti da Sede.ID |
| DQ - IDCanale 0 o vuoto | value_comparison | `IDCanale = 0` oppure `IS NULL` |

Le condizioni per famiglia usano un filtro `CanaleDQ` con connettori OR
(es. `Sost OR MSzo OR MSfz OR Quart`). Il builder "Esistenza cross-tabella"
ora usa lo stesso editor a gruppi degli altri controlli, quindi i filtri OR
si vedono e si modificano senza perdere il raggruppamento.

Il caso `IDCanale = 0/NULL` compare anche nel controllo della famiglia (il
`NOT EXISTS` lo rileva), ma la condizione dedicata lo isola.

Nota: un valore di `CanaleDQ` fuori dall'elenco (refuso o famiglia nuova) non
rientra in nessuna delle quattro condizioni. Se serve, si copre con il tipo
"Dizionario Obbligato (Lookup)" sull'elenco dei valori ammessi.

## Uso nell'app

1. Gestione Condizioni -> Importa -> `presets/verifica_dq_iniziative.json`.
2. Selezionare il database, poi eseguire le cinque condizioni.

In alternativa, le condizioni sono gia' presenti nella libreria locale quando
si avvia il tool da questa cartella (`saved_conditions.json`).

## Verifica automatica (solo fixture sintetica)

`tests/verify_dq_iniziative.py` crea un `.accdb` inventato in Temp con le
cinque tabelle e questi casi:

- 11 righe valide (una per ogni valore di `CanaleDQ`);
- orfana con `IDCanale` inesistente;
- orfana con `IDCanale = 0`;
- orfana con `IDCanale = NULL`;
- orfana con un `ID` che esiste **solo in un'altra tabella** (quella sbagliata
  per la famiglia): il controllo per famiglia la vede, quello contro l'unione
  no.

Esegue le condizioni con lo stesso motore dell'app e confronta i conteggi con
un oracolo SQL scritto a mano (`NOT EXISTS`), poi controlla che il caso
"tabella sbagliata" sia visibile solo con il controllo per famiglia.

```bat
python tests/verify_dq_iniziative.py
python tests/verify_dq_iniziative.py --export presets/verifica_dq_iniziative.json
```

Il secondo comando rigenera il preset. Nessun database reale viene aperto o
copiato dallo script: la fixture e' costruita da zero con dati inventati.

Per provare le stesse condizioni su un database indicato dall'utente:

```bat
python tests/verify_dq_iniziative.py --db "C:\percorso\copia.accdb"
```

## Test di regressione

```bat
python -m unittest tests.test_logic_verification tests.smoke_qa
```

Coprono:

- SQL del filtro OR per famiglia e destinazione della sola famiglia;
- round-trip dei filtri a gruppi nel `CrossTableBuilder`;
- caricamento del preset nei builder;
- modale di salvataggio condizione che attende la decisione dell'utente.

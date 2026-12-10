"""Logica condivisa AND/OR per le condizioni (anche raggruppate con "parentesi").

Formati supportati per una lista di condizioni:

1. Piatto (formato storico)::

       [{"column": "A", "operator": "=", "value": "X", "logic": "AND"}, ...]

   Il campo ``logic`` della riga *i* descrive come unire la riga *i* alla
   precedente (quello della prima riga è ignorato).

2. Raggruppato (introdotto con i gruppi/parentesi nel builder)::

       [
         {"logic": "AND", "conditions": [ {...flat...}, ... ]},
         {"logic": "AND", "conditions": [ {...flat...}, ... ]},
       ]

   Il campo ``logic`` del gruppo *i* descrive come unire il gruppo *i* al
   precedente (quello del primo gruppo è ignorato).

Semantica: precedenza SQL standard — AND lega più stretto di OR. Le catene
di AND diventano gruppi impliciti e i gruppi sono uniti con OR. Lo stesso
algoritmo è usato dalla SQL, dal filtro Python e dal testo di anteprima, così
ciò che vedi nel builder è esattamente ciò che viene eseguito.
"""


def is_group(item):
    """True se l'elemento è un gruppo (dizionario con 'conditions')."""
    return isinstance(item, dict) and "conditions" in item and "column" not in item


def normalize_groups(conditions):
    """Converte flat/misto in lista di gruppi [{"logic", "conditions"}, ...].

    Un elenco piatto diventa un singolo gruppo; un elenco di gruppi resta
    com'è (con i connettori normalizzati). Liste miste (difensive) trattano
    le righe flat consecutive come un gruppo.
    """
    groups = []
    pending = []
    for item in conditions or []:
        if is_group(item):
            if pending:
                groups.append({"logic": "AND", "conditions": pending})
                pending = []
            groups.append({
                "logic": str(item.get("logic", "AND") or "AND").upper(),
                "conditions": list(item.get("conditions") or []),
            })
        else:
            pending.append(item)
    if pending:
        groups.append({"logic": "AND", "conditions": pending})
    return groups


def iter_flat(conditions):
    """Itera le singole condizioni, scendendo dentro i gruppi."""
    for item in conditions or []:
        if is_group(item):
            yield from iter_flat(item.get("conditions") or [])
        else:
            yield item


def split_or_chains(items):
    """Raggruppa ``[(payload, logic), ...]`` in catene di AND.

    ``logic`` dell'elemento *i* unisce l'elemento *i* al precedente (quello
    del primo è ignorato). Ritorna una lista di catene: dentro ogni catena i
    payload sono in AND, le catene si uniscono in OR.
    """
    chains, current = [], []
    for i, (payload, logic) in enumerate(items):
        if i > 0 and str(logic or "AND").upper() == "OR":
            chains.append(current)
            current = [payload]
        else:
            current.append(payload)
    if current:
        chains.append(current)
    return chains


def condition_columns(conditions):
    """Colonne coinvolte dalle condizioni (nidificate), in ordine, uniche."""
    cols, seen = [], set()
    for cond in iter_flat(conditions):
        col = cond.get("column") if isinstance(cond, dict) else None
        if col and col not in seen:
            seen.add(col)
            cols.append(col)
    return cols


def has_any_or(conditions):
    """True se da qualche parte (righe o connettori tra gruppi) c'è un OR."""
    for item in conditions or []:
        if is_group(item):
            if has_any_or(item.get("conditions") or []):
                return True
        elif str(item.get("logic", "AND") or "AND").upper() == "OR":
            return True
    groups = normalize_groups(conditions)
    for group in groups[1:]:
        if str(group.get("logic", "AND") or "AND").upper() == "OR":
            return True
    return False


def describe_conditions(conditions):
    """Riepilogo leggibile con gli stessi raggruppamenti della WHERE.

    Esempio (flat): ``([A] = X) OR ([B] = 1 AND [C] = 2)``.
    Esempio (gruppi): ``(([A] = X) OR ([A] = Y)) AND ([B] = 1)``.
    """
    groups = normalize_groups(conditions)
    pairs = []
    for group in groups:
        chains = split_or_chains([(c, c.get("logic", "AND")) for c in group["conditions"]])
        if not chains or not any(chains):
            continue
        rendered = []
        for chain in chains:
            parts = []
            for cond in chain:
                col, op = cond.get("column", ""), cond.get("operator", "")
                val = str(cond.get("value", ""))
                if op in ("IS NULL", "IS NOT NULL"):
                    parts.append("[" + col + "] " + op)
                else:
                    parts.append("[" + col + "] " + op + " " + val)
            rendered.append("(" + " AND ".join(parts) + ")")
        if len(rendered) > 1:
            pairs.append((group, "(" + " OR ".join(rendered) + ")"))
        else:
            pairs.append((group, rendered[0]))
    if not pairs:
        return ""
    if len(pairs) == 1:
        return pairs[0][1]
    # Più gruppi: avvolgiamo ogni espressione di gruppo tra parentesi e
    # uniamo con la stessa precedenza SQL (catene AND unite con OR) così il
    # testo non è ambiguo e coincide con ciò che viene eseguito.
    items = [(expr, group.get("logic", "AND")) for group, expr in pairs]
    chains = split_or_chains(items)
    rendered = ["(" + " AND ".join(chain) + ")" for chain in chains]
    return " OR ".join(rendered)

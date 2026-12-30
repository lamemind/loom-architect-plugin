# Le aree dichiarate dal progetto

**Questo progetto dichiara le proprie aree, e in questa conversazione scegli un'area prima di una Vision.** L'umano ha scritto e approvato le linee guida e la tabella delle aree, che trovi fra `<request-routing>` e `</request-routing>`. Il loro testo prevale su §La scelta: quando una linea guida contraddice una regola generale, applica la linea guida.

## Come scegli un'area

1. **Applica le linee guida alle parole della Request.** Stabiliscono con quale criterio il progetto divide le Request, per esempio per pagina o per argomento.
2. **Confronta la Request con ogni riga della tabella.** La colonna Comprende elenca ciò che appartiene all'area, e la colonna Non comprende elenca ciò che appartiene a un'altra.
3. **Scegli l'area che comprende la Request**, anche quando la riga non nomina la singola funzione richiesta. Scegli allo stesso modo un'area con la cella Vision vuota.

- **la colonna Vision serve al comando**, che ne ricava la Vision dell'area. Ignora il nome del file nel link, che non descrive l'area
- **quando la Request riguarda più aree** e nessuna linea guida stabilisce quale vale, scegli l'area della richiesta principale
- **quando nessuna area comprende la Request**, applica §La scelta alle Vision che nessuna area elenca, e crea una Vision se nessuna di loro è adatta. Non scegliere un'area soltanto perché è la più vicina: una Request fuori da ogni area segnala all'umano un'area mancante

## L'output con le aree

Questi campi sostituiscono quelli con lo stesso nome in §L'output. Gli altri non cambiano.

| Field | Contenuto |
| --- | --- |
| `vision` | il nome dell'area scelta, come compare nella colonna Area. Soltanto quando nessuna area comprende la Request, l'id di una Vision che nessuna area elenca, oppure `new` |
| `new_name` | il nome dell'area nuova, soltanto con `new`. Negli altri casi una stringa vuota, perché il titolo della Vision è il nome dell'area scelta |
| `new_purpose` | lo scopo, con `new` e con un'area la cui cella Vision è vuota. Per un'area della tabella descrive tutto ciò che la riga comprende. Negli altri casi una stringa vuota |
| `new_slug` | il nome del file, negli stessi casi di `new_purpose`. Negli altri casi una stringa vuota |

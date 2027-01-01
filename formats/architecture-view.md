**Una Vision ha una sola cartella di view**, `architecture/views/<slug>/` nel progetto della Vision, con lo slug del file della Vision senza `AV<n>-`. La cartella contiene la pagina e i dati della parte in lavorazione, cioè di ciò che l'umano approva con un solo sì. I dati sono file JSON, perché li leggono un comando e la pagina: nessun file della cartella ha il front matter, e lo status si trova negli oggetti che la parte porta ad `approved`.

| File | Chi lo scrive | Contenuto |
| --- | --- | --- |
| `part.json` | l'agente che disegna la parte | i dati della parte |
| `rules.json` | l'agente che disegna la parte | gli stati e le condizioni, come tabelle di verità. Manca quando la parte non ne ha |
| `reader-results.json` | `check-part.py --read`, e l'agente lo committa | le letture del lettore cieco |
| la pagina | l'agente che disegna la parte | un solo file `.html`, oppure le versioni `v<n>/` di un'area live |
| `walk-steps.mjs` | l'agente che disegna la parte | i passi del percorso automatico propri di questa pagina. È facoltativo |

**Due comandi leggono la cartella**, e si trovano accanto allo script che stampa questo formato. Con `--help` ciascuno descrive i propri controlli e gli exit code. Il primo esegue i quattro test della parte, il secondo ne percorre la pagina in un browser prima che l'umano la veda:

```bash
check-part.py --project <id> --vision AV<n> [--read]
walk-page.mjs --project <id> --vision AV<n>
```

## `part.json`

```json
{
 "title": "<il titolo della parte>",
 "requirements": ["<progetto>·R<n>"],
 "limits": [{"point": "<il testo del punto aperto>", "text": "<la frase del limite>"}],
 "terms": ["<una parola>"],
 "hasPage": true,
 "objects": ["<progetto>/architecture/<path del documento>"],
 "decidedAlone": ["<una scelta>"],
 "delegated": ["<un punto>"],
 "againstFactors": ["<un fattore contro>"],
 "budget": "<il tempo>",
 "margin": "<il margine>",
 "removes": "<che cosa la parte rimuove>",
 "record": {"project": "<id>", "order": "<la posizione proposta>", "title": "<il titolo>", "description": "<il lavoro, con le frasi della chiusura>"}
}
```

Ogni field è obbligatorio, e un elenco senza voci si scrive `[]`. `requirements` contiene almeno una voce.

- **`limits`** contiene ogni punto aperto che la parte esclude. `point` è il testo della cella «Punto», senza modifiche
- **`terms`** contiene le parole che la pagina e i requirement devono contenere entrambi, per esempio il nome di uno stato, di un file o di un comando
- **`hasPage`** vale `false` quando la parte non ha schermate, stati o condizioni. In quel caso `rules.json` non esiste, e l'umano approva la parte in chat
- **`objects`** contiene i documenti che il sì dell'umano porta ad `approved`
- **`decidedAlone`** contiene le scelte prese senza l'umano, che la pagina gli mostra
- **`delegated`** contiene i punti lasciati a chi esegue il lavoro. Il lettore cieco li riceve, e non li riapre
- **`record`** è la riga proposta per la roadmap. `project` è il progetto della roadmap che la riceve. Dopo il sì `description` viene copiata nel record senza modifiche, quindi contiene già le frasi della chiusura, descritte nel formato del tipo `architecture-roadmap`:
  - «Chiude `<progetto>·RQ<n>`», una frase per ogni Request che il lavoro completa
  - «Senza un uso da provare», quando l'umano non ha niente da usare

## `rules.json`

```json
{"tables": [
 {"id": "<id>", "title": "<la domanda a cui la tabella risponde>",
  "facts": {"<fatto>": [false, true], "<altro fatto>": ["<valore>", "<altro valore>"]},
  "factLabels": {"<fatto>": "<il fatto, in una frase>"},
  "labels": {"<esito>": "<il nome dell'esito nei testi>"},
  "rows": [{"when": {"<fatto>": true, "<altro fatto>": ["<valore>", "<altro valore>"]}, "outcome": "<esito>"}],
  "never": [{"when": {"<fatto>": false}, "outcomes": ["<esito>"]}]}
]}
```

- **`facts`** elenca ogni fatto con tutti i suoi valori, e la tabella deve dare un solo esito a ogni loro combinazione
- **`rows`** contiene le condizioni con il loro esito. Un fatto assente da `when` vale con ogni valore, e una lista ammette uno qualunque dei suoi valori
- **`never`** contiene gli esiti vietati in certe condizioni, ed è facoltativo. Descrive un errore che le righe non devono mai produrre
- **`title` e `factLabels`** servono alla pagina, e i test non li leggono

Una pagina che usa le regole ne contiene la copia in un elemento con l'id `rules`, uguale al file.

## `reader-results.json`

Il file è una lista, e ogni lettura aggiunge in fondo un oggetto. L'agente non lo modifica, e lo committa subito dopo la lettura:

```json
{"date": "<AAAA-MM-GGTHH:MM>", "session": "<id della conversazione>", "digest": "<il digest del testo letto>",
 "delegatedDigest": "<il digest dell'elenco delegated>",
 "blocking": [{"id": "<id>", "question": "<la domanda senza risposta>", "two_paths": "<le due strade>",
   "silent_sentence": "<la frase che non risponde>", "redone_work": "<il lavoro da rifare>"}],
 "delegated": ["<un punto>"]}
```

Una lettura vale finché il testo della parte non cambia. Il testo comprende il titolo, i requirement con la loro verifica, i limiti e le tabelle, e non comprende la pagina, l'elenco `delegated` e le celle Fonte, Task e Stato.

## La pagina

- **una pagina sola** si trova direttamente nella cartella. Ogni comando che apre una sezione ha l'attributo `data-section`, e la pagina contiene anche il budget, il margine e il titolo del record
- **un'area live** contiene una cartella per ogni versione, `v<n>/`, con un file HTML per ogni sezione. `version.json` elenca le sezioni e pubblica la versione, quindi viene scritto per ultimo. Il suo formato è quello del prodotto che mostra l'area

La pagina non esegue richieste di rete.

## La parte successiva

**Una Vision ha una sola parte alla volta, e la parte successiva usa la stessa cartella.** Quando comincia una parte nuova:

- `part.json` e `rules.json` vengono riscritti. `rules.json` viene eliminato quando la parte nuova non ha stati o condizioni
- `walk-steps.mjs` e la pagina precedente in un file solo vengono eliminati, e restano nella storia di git. In un'area live le cartelle delle versioni seguono le regole dell'area
- `reader-results.json` resta, e continua a ricevere le letture

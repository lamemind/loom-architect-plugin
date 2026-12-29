**Il progetto ha un solo file per tutte le proprie Request**, `architecture/architecture-work-requests.md`, che contiene una riga per ogni idea che l'umano non esegue subito.

```markdown
---
type: request-for-architecture-work
id: architecture-work-requests
status: recorded
togaf: C220-Part4e §4.2.17 Request for Architecture Work
---

# Architecture work requests

| Id | Data | Request | Stato | Esito |
| --- | --- | --- | --- | --- |
| RQ1 | <AAAA-MM-GG> | «<le parole dell'umano>» | open | |
```

**La riga viene scritta dall'agente, in ogni chat, quando l'umano gli affida un'idea.** La richiesta dell'umano vale come direttiva, e il deposito non richiede un ADR.

- **chi deposita non valuta niente**: non chiedere all'umano la dimensione, la priorità, i requirement o il progetto, che vengono stabiliti dopo il deposito
- **le parole dell'umano sono riportate alla lettera**, su una riga sola, e un carattere `|` viene scritto `\|`. Se da sole non bastano a capire l'idea, aggiungi dopo la citazione una frase con il contesto
- **scegli tu il progetto** che l'idea riguarda, oppure il progetto degli oggetti comuni quando i progetti sono più di uno o nel dubbio. Un'idea sul lavoro di un cliente resta nel progetto di quel cliente
- **il numero** è il più alto già usato nel file più uno, e una riga non viene mai eliminata

**Lo Stato ha cinque valori**, e l'umano risponde soltanto alla proposta di uno scarto:

| Stato | Quando | Esito |
| --- | --- | --- |
| `open` | la Request aspetta di ricevere una Vision | vuoto |
| `proposed` | un agente propone di scartare la Request, e la proposta aspetta la risposta dell'umano | il testo che la cella ha già |
| `taken` | la Request appartiene a una Vision | il link alla Vision, e ciò che si aggiunge durante il lavoro |
| `closed` | una Request piccola è stata consegnata, oppure l'umano ha usato il risultato delle altre per un lavoro vero | il testo che la cella ha già |
| `discarded` | l'umano ha confermato lo scarto | il testo che la cella ha già, e il motivo |

**La cella Esito comincia con il link alla Vision, e lo conserva in ogni stato.** Ogni voce nuova viene aggiunta in fondo, separata da « · », e chi cambia lo stato non riscrive le voci precedenti. Una voce è il link a un requirement oppure un'action con la sua data, che può riportare anche la regola che la autorizza:

```markdown
| RQ1 | <AAAA-MM-GG> | «<le parole dell'umano>» | closed | [AV<n>](architecture-visions/AV<n>-<slug>.md) · [R<n>](requirements/<feature>.md#R<n>) · approve <AAAA-MM-GG>, <la regola> · delivered <AAAA-MM-GG> |
```

- **`discard rejected <AAAA-MM-GG>`** è l'action di uno scarto respinto: la Request torna `taken` nella sua Vision, e l'umano la vuole conservare. Uno scarto respinto senza una Vision torna `open`
- **`delivered <AAAA-MM-GG>`** è l'action di una Request piccola consegnata, e la riga passa a `closed`
- **`approval withdrawn <AAAA-MM-GG>`** è l'action di una Request che ha perso l'approvazione durante il lavoro. La riga resta `taken`, e la sezione della Request riporta il motivo
- **`rejected <AAAA-MM-GG>`** è l'action di una Request piccola che l'umano ha respinto, dopo la consegna o prima. La riga torna `taken`, e lo stato del requirement torna `non soddisfatto` con le parole dell'umano
- **una riga conclusa prima di queste regole** conserva il proprio link, anche quando non porta a una Vision

**Un'idea non diventa direttamente una task**: il triage la assegna a una Vision, chi progetta ne ricava un oggetto di `architecture/`, e la preparazione del work package che realizza l'oggetto crea la task.

**Una Request piccola resta `taken` fino alla consegna**, e la cella Esito riporta il link al requirement e l'action `approve <AAAA-MM-GG>` con la regola che la autorizza. L'approvazione vale finché l'ultima action della cella è `approve` oppure `delivered`: chi la revoca aggiunge un'action, e non cancella la precedente. Un requirement di un altro progetto è scritto `[<progetto>·R<n>](…)`.

**La proposta di uno scarto è una sezione sotto la tabella**, che un comando scrive insieme allo stato `proposed` e rimuove dopo la risposta dell'umano. Non scriverla e non modificarla a mano.

```markdown
## RQ1

**Esito**: `discard`

**Conversazione**: `<id della conversazione che propone lo scarto>`

**Sintesi**: <perché la Request non serve, oppure dove è già soddisfatta>

**Soluzione**:

<il motivo, pronto da copiare nella cella Esito>
```

Una sezione con un altro esito è una proposta scritta prima di queste regole: resta nel file come materiale per chi progetta la Vision.

**Il giudizio di una Request è un blocco in testa alla sua sezione**, che un comando scrive e che il giudizio successivo sostituisce. La proposta precedente del triage resta sotto il blocco, con un proprio titolo. Non scrivere e non modificare il blocco a mano.

```markdown
## RQ1

### Giudizio

- **Data**: <AAAA-MM-GG>
- **Esito del giudizio**: piccola, con il requirement <link>, oppure non piccola
- **Conversazioni**: vision architect `<id>`, lettore cieco `<id>`
- **Condizioni false**:
  - <la condizione>: <il motivo>
- **Condizioni non verificate**:
  - <la condizione che nessuno ha controllato, perché un'altra era già falsa>
- **Punti `blocking`**:
  - «<la domanda dell'ultima lettura>», con le due strade, la frase che non risponde e il lavoro da rifare
- **Punti delegati**:
  - «<una scelta che spetta a chi realizza il requirement>»
- **Oggetti dichiarati**:
  - `<path>` di <progetto>, tipo `<tipo della modifica>`: <che cosa cambia>

### Proposta precedente del triage
```

Un elenco vuoto non compare. Le parole del lettore cieco sono fra «», e i punti `blocking` sono anche punti aperti della Vision.

**Il lavoro che si ferma è un blocco sotto quello del giudizio**, che un comando scrive quando ritira l'approvazione e che l'arresto successivo sostituisce. Non scrivere e non modificare il blocco a mano.

```markdown
### Lavoro

- **Data**: <AAAA-MM-GG>
- **Esito del lavoro**: approvazione ritirata
- **Conversazione**: `<id>`
- **Motivo**: «<perché il lavoro non è proseguito>»
- **Punti aggiunti alla Vision**:
  - «<la domanda a cui il requirement non risponde>», perché «<che cosa ha trovato chi realizzava il requirement>»
- **Commit che restano nel progetto**:
  - `<hash>`
```

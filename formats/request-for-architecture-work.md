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

**Lo Stato ha cinque valori**, e l'umano conferma ogni esito:

| Stato | Quando | Esito |
| --- | --- | --- |
| `open` | la Request aspetta una valutazione | vuoto |
| `proposed` | il triage ha proposto un esito, che aspetta la risposta dell'umano | vuoto |
| `taken` | l'umano ha confermato l'esito, e gli oggetti sono scritti | il link all'oggetto: il requirement, la Vision, la open question o l'ADR |
| `closed` | l'umano ha usato il risultato per un lavoro vero | lo stesso link |
| `discarded` | l'umano ha scartato l'idea | il motivo |

**Un'idea non diventa direttamente una task**: diventa un oggetto di `architecture/`, e la task nasce dalla preparazione del work package che lo realizza.

**La proposta del triage su una Request è una sezione sotto la tabella**, che il comando del triage scrive insieme allo stato `proposed` e rimuove dopo la risposta dell'umano. Non scriverla e non modificarla a mano.

```markdown
## RQ1

**Esito**: `<absorb, requirement, vision, question, decision oppure discard>`

**Tema**: `<progetto>/<feature>`, oppure `none`

**Momento**: `<now, before-launch con i work package che nomina, next-work oppure human-choice>`

**Confidenza**: <un numero da 0 a 1>

**Conversazione**: `<id della conversazione di triage>`

**Sintesi**: <che cosa cambia, e perché>

**Soluzione**:

<i passi da eseguire dopo la conferma>

**Testi da scrivere**:

<i testi pronti da copiare. La voce manca quando non c'è niente da scrivere>
```

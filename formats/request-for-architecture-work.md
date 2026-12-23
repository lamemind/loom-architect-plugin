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

**Lo Stato ha quattro valori**, e l'umano conferma ogni esito:

| Stato | Quando | Esito |
| --- | --- | --- |
| `open` | la Request aspetta una valutazione | vuoto |
| `taken` | la valutazione è confermata | il link alla Vision, alla open question o all'ADR, oppure l'id della task |
| `closed` | l'umano ha usato il risultato per un lavoro vero | lo stesso link |
| `discarded` | l'umano ha scartato l'idea | il motivo |

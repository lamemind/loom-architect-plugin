**Ogni Vision ha un solo Definition Document**, `architecture/architecture-definition-documents/ADD<n>-<slug>.md`, che ha lo stesso numero e lo stesso slug della sua Vision. Il documento comincia quando la Vision ha una parte in lavorazione, e l'umano lo approva con il sì a quella parte.

```markdown
---
type: architecture-definition-document
id: ADD<n>
status: draft
vision: AV<n>
session: <id della session>
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §4.2.3 Architecture Definition Document
---

# ADD<n> — <il cambiamento, in una frase>

<il link alla Vision, e che cosa resta fuori>

## Oggi

## Atteso

## Distanza

| Che cosa manca | Oggi | Atteso | Work package |
| --- | --- | --- | --- |
| <la differenza> | <com'è> | <come sarà> | <il record della roadmap, oppure vuoto> |
```

- **Oggi** è la baseline della sola parte che cambia. Una descrizione dell'intero sistema ripeterebbe il codice
- **Atteso** è la target. Un processo, una capability o un requirement resta nella propria cartella, e il documento lo cita senza ripeterlo
- **Distanza** è la Gap analysis, cioè il confronto fra le due sezioni precedenti. Comprende anche ciò che esiste oggi e che la target rimuove. Le righe di una parte formano un solo work package, e la colonna Work package riceve il numero del record dopo il sì
- **ogni requirement della parte in lavorazione** viene nominato nel documento, e il comando dei test lo controlla
- **un punto non deciso** diventa una open question, che il documento cita

**Il documento descrive un cambiamento non ancora avvenuto, quindi a lavoro concluso viene eliminato.** Prima dell'eliminazione la target viene trasferita in `landscape/`, `capabilities/` e `requirements/`, e la Vision riceve i link agli oggetti aggiornati. Il testo resta nella storia di git.

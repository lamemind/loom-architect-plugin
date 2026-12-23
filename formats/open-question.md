**Ogni cosa da decidere ha un proprio file**, `architecture/open-questions/OQ<n>-<slug>.md`, e il suo numero è il più alto già usato nel progetto più uno.

```markdown
---
type: open-question
id: OQ<n>
status: open
date: <AAAA-MM-GG>
session: <id della session>
closed_by:
---

# OQ<n> — <la question>

## Contesto

## Alternative

## Default
```

- **`status`** vale `open`, poi `closed`. Una open question decisa viene chiusa con un ADR, che compare in `closed_by`
- **le Alternative** hanno una sigla ciascuna, `A1`, `A2`, con i costi e i vantaggi, così che l'umano risponda con la sigla
- **il Default** stabilisce che cosa accade finché nessuno risponde, e riporta la raccomandazione dell'agente
- **il field `togaf` è assente**, perché TOGAF non ha questo oggetto

**Ogni decision ha un proprio file**, `architecture/decisions/ADR<n>-<slug>.md`, e il suo numero è il più alto già usato nel progetto più uno.

```markdown
---
type: architecture-decision
id: ADR<n>
status: accepted
date: <AAAA-MM-GG>
session: <id della session>
togaf: C220-Part4e §7.5 Governance Repository
---

# ADR<n> — <la decision in una frase>

<i legami con altri oggetti, un link per ciascuno>

## Contesto

## Decisione

## Conseguenze
```

- **`status`** vale `accepted`, poi `superseded` quando un altro ADR lo sostituisce
- **i legami** `closes`, `amends` e `supersedes` si aggiungono al front matter dopo `session`
- **la Decisione** riporta anche le alternative scartate con il motivo, e le parole dell'umano alla lettera quando la decision è sua
- **le Conseguenze** elencano i requirement generati o modificati, anche quando appartengono a un altro progetto, e gli oggetti aggiornati
- **un ADR contiene il perché**, e un oggetto permanente descrive com'è adesso. Lo stesso commit aggiorna quell'oggetto
- **più decision prese insieme sullo stesso tema** vengono scritte in un solo ADR

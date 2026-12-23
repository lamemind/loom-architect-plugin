**Ogni principle ha un proprio file**, `architecture/principles/<slug>.md`, che chi progetta legge prima di scegliere.

```markdown
---
type: architecture-principle
id: <slug>
status: draft
lessons: [<id di una lesson learned>]
togaf: C220-Part2e §2.3 Components of Architecture Principles, Table 2-1
declared: <AAAA-MM-GG>
revised: <AAAA-MM-GG>
---

# <il principle in una frase>

## Statement

## Rationale

## Implications
```

- **i titoli Statement, Rationale e Implications** restano in inglese, perché sono i nomi di TOGAF
- **`lessons`** elenca gli id delle lesson learned da cui il principle deriva, e il field `principles` di ciascuna riporta il legame inverso
- **un business principle è un'altra cosa**: occupa una riga nel file dell'identità, `business-principles-goals-drivers.md`, e riceve un file in `principles/` solo quando richiede Rationale e Implications

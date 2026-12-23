**Ogni capability ha un proprio file**, `architecture/capabilities/<capability>.md`, che è anche la sua Capability Architecture (C220-Part3e §3.2).

```markdown
---
type: business-capability
id: <capability>
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part0e §4.28 Business Capability
---

# <la capability>

<l'abilità e il suo destinatario>

## Oggi

## Target

## Gli increment

| Increment | Che cosa consegna | Stato | Task | Fonte |
| --- | --- | --- | --- | --- |
| 1 | <il valore che l'increment consegna, verificabile> | in uso | T12 | <l'ADR, la spec o il documento> |
```

- **Oggi** descrive come l'abilità viene realizzata ora, con i puntatori ai requirement, alle spec e ai componenti, e Target lo stato a cui tende
- **lo Stato di un increment** vale `in uso`, `in corso` o `target`
- **la colonna Task** contiene gli id delle task che realizzano l'increment, `T<n>` oppure `<progetto>·T<n>`, separati da una virgola, oppure è vuota. L'id resta dopo la chiusura della task

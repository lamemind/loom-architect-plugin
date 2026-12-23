**Ogni target ha una propria Vision**, `architecture/architecture-visions/AV<n>-<slug>.md`, e il suo numero è il più alto già usato nel progetto più uno.

```markdown
---
type: architecture-vision
id: AV<n>
status: draft
requests: [RQ<n>]
session: <id della session>
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §4.2.8 Architecture Vision
---

# AV<n> — <il risultato atteso, in una frase>

## Le Request

## Target

## Valore

## Che cosa resta da decidere
```

- **le Request** da cui la Vision deriva sono elencate con l'id e con una frase ciascuna. Più Request possono avere la stessa Vision, e la riga di ciascuna passa a `taken` con il link alla Vision
- **la Target** descrive in sintesi come sarà il risultato, con i vincoli che lo delimitano. Il dettaglio appartiene al Definition Document
- **il Valore** dichiara che cosa cambia, e per quale stakeholder
- **che cosa resta da decidere** cita le open question. Un punto non deciso diventa una open question, e non resta soltanto nella Vision
- **l'umano approva la Vision prima che cominci il Definition Document**
- **a lavoro concluso la Vision resta**, e riceve la sezione `## Gli oggetti aggiornati`, con i link agli oggetti in cui la target è stata trasferita

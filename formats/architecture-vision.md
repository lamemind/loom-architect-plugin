**Una Vision descrive un'area del prodotto, con uno scopo per chi lo usa.** Il suo file è `architecture/architecture-visions/AV<n>-<slug>.md`, e il numero è il più alto già usato nel progetto più uno.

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

# AV<n> — <il nome dell'area, oppure il risultato atteso in una frase>

## Scopo

## Le Request

## Target

## Valore

## I punti

| Punto | Oggetto | Serve a | Coperto da |
| --- | --- | --- | --- |

## Che cosa resta da decidere
```

- **lo Scopo** dice in una frase a che cosa serve l'area, e per chi. Il triage sceglie la Vision di una Request dal nome e dallo scopo
- **le Request** della Vision sono elencate con l'id e con una frase ciascuna, e il field `requests` ne riporta gli id. Ogni Request appartiene a una sola Vision, e più Request possono avere la stessa
- **la Target** descrive in sintesi come sarà il risultato, con i vincoli che lo delimitano. Il dettaglio appartiene al Definition Document
- **il Valore** dichiara che cosa cambia, e per quale stakeholder
- **i punti** sono le domande a cui il disegno deve rispondere, una per riga
- **che cosa resta da decidere** cita le open question, cioè le scelte che aspettano l'umano. Una scelta dell'umano diventa una open question, e non resta soltanto nella Vision
- **l'umano approva la Vision insieme alla sua prima parte**, con un solo sì che vale anche per i documenti e per il record della roadmap. Fino ad allora la Vision resta `draft`. Con le parti successive una Vision `approved` resta tale
- **a lavoro concluso la Vision resta**, e riceve la sezione `## Gli oggetti aggiornati`, con i link agli oggetti in cui la target è stata trasferita

**La Vision creata dal triage è una `draft`** con il nome dell'area, lo Scopo, le Request e la tabella dei punti vuota. Chi progetta aggiunge le altre sezioni.

**La tabella dei punti ha quattro colonne:**

| Colonna | Contenuto |
| --- | --- |
| Punto | ciò che il disegno deve stabilire, in forma di domanda |
| Oggetto | il path dell'oggetto di `architecture/` che la risposta cambia |
| Serve a | gli id delle Request e dei requirement che ne hanno bisogno, scritti uno per uno. Un id di un altro progetto comprende il progetto, come `<progetto>·RQ<n>`, anche nel testo di un link |
| Coperto da | il link all'oggetto e alla decision che rispondono. La cella resta vuota finché il punto è aperto |

- **prima di aggiungere un punto leggi quelli già aperti nel progetto**, che `open-points.py --project <id>` stampa. Il comando si trova accanto a `framework.py`. Quando la domanda esiste già, aggiungi il tuo id a «Serve a» e non scrivere un secondo punto
- **una Vision senza la sezione conserva le proprie regole.** Chi progetta aggiunge la tabella insieme al suo primo punto
- **una Vision `draft` con la tabella non aspetta l'umano finché non ha una pagina da approvare**, cioè un file `.html` nella cartella `architecture/views/<slug>/`, dove lo slug è quello del file della Vision, senza `AV<n>-`

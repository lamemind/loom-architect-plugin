**Ogni processo ha un proprio file**, `architecture/landscape/<processo>.md`, che ne descrive tutte le fasi, dall'evento che lo avvia fino alla sua conclusione.

```markdown
---
type: architecture-artifact
id: <processo>
status: draft
state: target
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §7.2 Architecture Landscape
---

# <il processo>

<che cosa accade, da quale evento comincia e quando finisce>

## <una sezione per fase>
```

- **ogni fase** riporta l'evento che la avvia, i controlli, gli esiti e gli strumenti

**Il field `state` indica se il processo è in uso.** Vale `baseline` per un processo in uso e `target` per un processo atteso. Un file senza il field vale `baseline`.

- **un processo atteso indica per ogni fase se è in uso**, per esempio nella colonna Oggi di una tabella che riassume le fasi
- **`target` diventa `baseline`** nello stesso lavoro che completa l'ultima fase, e il file resta al suo posto
- **`status` ha un altro significato**: riporta l'approvazione del testo, quindi una target può essere `approved` e non ancora realizzata

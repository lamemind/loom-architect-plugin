**Ogni lesson learned ha un proprio file**, `architecture/lessons-learned/<AAAA-MM-GG>-<slug>.md`, e la data del nome è il giorno in cui l'errore è stato riconosciuto.

```markdown
---
type: lesson-learned
id: <slug, senza la data>
status: recorded
principles: [<id di un principle>]
togaf: C220-Part1e §10.3.7 Complete the Architecture Development Cycle and Document Lessons Learned
---

# <l'errore, in poche parole>

## Segnale

## Correzione
```

- **la data** si trova soltanto nel nome del file, e non cambia
- **il Segnale** riporta i fatti con cui l'errore è stato riconosciuto, e la Correzione ciò che si fa da allora in poi
- **`principles`** elenca i principle che ne derivano. Un principle nuovo viene scritto con un ADR, senza una seconda change request

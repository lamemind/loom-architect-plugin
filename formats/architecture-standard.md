**Ogni argomento ha un proprio file**, `architecture/standards-library/<argomento>.md`, che contiene le regole rispettate da chi esegue il lavoro.

```markdown
---
type: architecture-standard
id: <argomento>
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §7.4 Standards Library
---

# <l'argomento>

**<a quale lavoro si applicano le regole, e che cosa resta fuori>**

1. **<la regola>**: <come si applica>
```

- **ogni regola è numerata**, così che un altro testo la possa citare
- **un testo che precisa uno standard più generale** lo dichiara, e in caso di conflitto prevale

**Uno standard viene importato soltanto se vincola il lavoro di ogni session**, e dopo l'approvazione dell'umano. Quando nessuna session ne ha sempre bisogno, il testo resta da leggere su richiesta.

- **uno standard di un solo progetto** viene importato dall'`architecture/INDEX.md` del progetto
- **uno standard di tutti i progetti** viene scritto nel progetto degli oggetti comuni e importato dal `CLAUDE.md` dell'utente, così che ogni session lo riceva una volta sola

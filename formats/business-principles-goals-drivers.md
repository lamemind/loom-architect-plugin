**Il progetto ha un solo file per la propria identità**, `architecture/business-principles-goals-drivers.md`, che contiene al massimo 400 parole, front matter escluso, perché raggiunge ogni session del progetto.

```markdown
---
type: business-principles-goals-drivers
id: business-principles-goals-drivers
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §4.2.9 Business Principles, Business Goals, and Business Drivers
---

# L'identità di <progetto>

**<che cos'è il progetto, e per chi>**

## Business Drivers

- **D1, <la condizione>**: <il fatto, interno o esterno, da cui derivano i goal>

## Business Goals

- **G1, <la direzione>** (D1). Objective: <un esito misurabile>

## Business Principles

- **<il principle>**: <che cosa comporta, in una riga>
```

- **ogni goal cita i propri driver** e ha almeno un objective misurabile. La scadenza di un objective viene scritta solo quando l'umano la fissa
- **un business principle occupa una riga.** Un principle che richiede Rationale e Implications riceve un file in `principles/`
- **l'`architecture/INDEX.md` del progetto importa il file** in §Questo progetto, solo dopo l'approvazione dell'umano
- **non è un'Architecture Vision**, che descrive il risultato atteso di un singolo cambiamento

**Il progetto ha una sola roadmap**, `architecture/roadmap.md`, che viene creata con il primo work package confermato dall'umano. Il progetto degli oggetti comuni contiene la roadmap della famiglia loom e dei lavori su più progetti, e ogni progetto fuori dalla famiglia loom contiene la propria, che è la roadmap della sua Segment Architecture.

```markdown
---
type: architecture-roadmap
id: roadmap
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §4.2.7 Architecture Roadmap
---

# Roadmap

## Work package aperti

| Ordine | Work package | Task | Budget e margine | Che cosa rimuove |
| --- | --- | --- | --- | --- |
| 1 | **<il risultato>**: <che cosa comprende> | T12, <progetto>·T34 | 3 giornate, con 1,5 di margine | <il testo, il codice o il processo che il work package elimina> |

## Work package in attesa

| Work package | Task e requirement | Condizione | Note |
| --- | --- | --- | --- |
| **<il risultato>** | nessuna task; R12 | <il fatto osservabile che lo rende proponibile> | |
```

**Una riga nuova richiede la conferma dell'umano, dopo che ha visto i fattori contro**: quanti work package sono già aperti, quanti sulla stessa area, quante domande aspettano una risposta e quali riguardano questo lavoro.

- **un work package in attesa** diventa aperto solo con la conferma dell'umano. La condizione che si verifica lo rende proponibile, e non lo avvia
- **l'ordine dei work package aperti** è deciso dall'umano. Quando la riga di un work package finito viene rimossa, gli altri conservano il proprio numero
- **un work package è finito quando l'umano usa il risultato per un lavoro vero**, e a quel punto la riga viene rimossa
- **il titolo della colonna delle task comincia con `Task`**, e una cella contiene gli id: la skill `state-analysis` ne ricava la posizione di ogni task
- **la roadmap non viene importata nel contesto di ogni session**: va letta prima di proporre o di cominciare un lavoro

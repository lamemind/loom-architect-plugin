**Il progetto ha una sola roadmap**, `architecture/roadmap.md`, che viene creata con il primo work package approvato dall'umano. Il progetto degli oggetti comuni contiene la roadmap della famiglia loom e dei lavori su più progetti, e ogni progetto fuori dalla famiglia loom contiene la propria, che è la roadmap della sua Segment Architecture.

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

| Ordine | Work package | Task | Budget e margine | Che cosa rimuove | Assessment |
| --- | --- | --- | --- | --- | --- |
| 1 | **<il risultato>**: <che cosa comprende, con le frasi della chiusura> | T12, <progetto>·T34 | 3 giornate, con 1,5 di margine | <il testo, il codice o il processo che il work package elimina> | |

## Work package in attesa

| Work package | Task e requirement | Condizione | Note |
| --- | --- | --- | --- |
| **<il risultato>** | nessuna task; R12 | <il fatto osservabile che lo rende proponibile> | |
```

**Il record di un work package aperto nasce dal sì dell'umano a una parte di una Vision, che approva insieme il disegno e il record.** Prima del sì il record si trova soltanto nei dati della parte, nel field `record` di `part.json`. L'umano lo vede insieme ai fattori contro: quanti work package sono già aperti, quanti sulla stessa area, quante domande aspettano una risposta e quali riguardano questo lavoro.

- **il numero di un record nuovo** è il primo mai usato, anche dai record già rimossi
- **un work package in attesa** diventa aperto solo con il sì dell'umano alla parte che lo descrive. La condizione che si verifica lo rende proponibile, e non lo avvia
- **l'ordine dei work package aperti** è deciso dall'umano. Quando la riga di un work package finito viene rimossa, gli altri conservano il proprio numero
- **un work package è finito quando l'umano usa il risultato per un lavoro vero** e risponde «Funziona», oppure, senza un uso da provare, quando supera l'Assessment. A quel punto un comando rimuove la riga
- **il titolo della colonna delle task comincia con `Task`**, e una cella contiene gli id: la skill `state-analysis` ne ricava la posizione di ogni task
- **la roadmap non viene importata nel contesto di ogni session**: va letta prima di proporre o di cominciare un lavoro

## Le frasi della chiusura

**Due frasi nella cella Work package stabiliscono come viene concluso il lavoro**, e l'umano le approva insieme al resto del testo. I comandi le riconoscono soltanto in questa forma:

- **«Chiude `<progetto>·RQ<n>`»**, una frase per ogni Request che il lavoro completa. Alla chiusura del lavoro il comando scrive `closed` nella riga della Request. Una Request che richiede altre parti della Vision non viene nominata
- **«Senza un uso da provare»**, quando l'umano non ha niente da usare, per esempio dopo un refactoring. Il lavoro si chiude dopo l'Assessment, senza una risposta dell'umano, a meno che un requirement resti «Da provare»

Senza le due frasi l'umano usa il risultato prima della chiusura, e lo stato delle Request non cambia. Le frasi non vengono aggiunte a un record già aperto.

## La colonna Assessment

**La cella Assessment contiene l'ultimo fatto sul risultato del lavoro, e soltanto i comandi la scrivono**, nella forma `<esito> · <istante> · <task> · <testo>`. In un record nuovo la cella è vuota.

- **la colonna è l'ultima della tabella.** Il comando che scrive il primo fatto aggiunge la colonna a una roadmap che ne è priva
- **i requirement e le task nominati nella cella** appartengono al fatto, e non al record

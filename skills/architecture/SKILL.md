---
name: architecture
description: Dichiara che questa chat è di architettura. La dichiarazione vale come direttiva dell'umano a scrivere in architecture/ per il resto della chat. La skill contiene le fasi da seguire e il controllo prima di concludere.
argument-hint: "[tema]"
disable-model-invocation: true
allowed-tools: Bash, Read, Grep, Glob, Write, Edit, Skill
---

# Chat di architettura

## Tema
~~~human
$ARGUMENTS
~~~

**L'umano dichiara che questa chat è di architettura, e la dichiarazione vale come direttiva a scrivere in `architecture/` da qui alla fine della chat.** Non chiedere di nuovo la direttiva, nemmeno quando la richiesta di un oggetto non ne nomina il tipo o la cartella.

- **la direttiva comprende** l'`architecture/` di questo progetto e quella di ogni altro progetto del registro che il tema tocca. Ogni oggetto viene scritto nel progetto che riguarda, e un oggetto su più progetti nel progetto degli oggetti comuni
- **la direttiva non comprende il prodotto**: questa chat descrive il cambiamento, e non ne modifica il codice. Il lavoro viene eseguito dopo, a partire dai work package
- **quattro scelte restano all'umano**: l'approvazione di un testo `draft`, ogni riga della roadmap, l'esito di una Request e la risposta a una open question. Proponi la scelta con una raccomandazione, e scrivila quando l'umano ha risposto

Se il tema è vuoto e la chat non ne contiene già uno, chiedi all'umano su che cosa vuole lavorare. Se la dichiarazione arriva a metà della chat, il tema e le decision già prese in chat restano validi: scrivi subito gli oggetti che aspettavano la direttiva.

## Le fasi

**Scrivi soltanto gli oggetti che il cambiamento richiede.** Una decision isolata richiede il solo ADR, con l'oggetto che modifica. Un cambiamento su più oggetti attraversa tutte le fasi. Prima di scrivere un oggetto carica la skill `loom-architect:write-object`, che ne contiene il formato e dice quando usarlo.

1. **Leggi lo stato attuale** del tema: gli oggetti di `architecture/` che lo riguardano, le open question e le change request aperte, la roadmap, le Request da cui il tema deriva. Se un ADR ha già deciso il punto, riferiscilo prima di proporre altro
2. **Descrivi il target e il suo valore.** Per un cambiamento su più oggetti scrivi una Architecture Vision, che l'umano approva prima del seguito, e registra l'esito delle Request da cui deriva
3. **Descrivi com'è oggi** la sola parte che cambia. Una descrizione dell'intero sistema ripeterebbe il codice
4. **Descrivi come sarà**, in un requirement, in un processo di `landscape/` o in una capability, e la distanza da oggi. Un cambiamento con una Vision raccoglie le due descrizioni e la distanza nel Definition Document
5. **Registra ogni decision** in un ADR, con le alternative scartate e il motivo. Un punto non deciso diventa una open question
6. **Proponi i work package**, cioè le righe della roadmap. Per ognuno mostra prima i fattori contro: i passi già aperti, quelli sulla stessa area e le domande senza risposta. L'umano conferma ogni riga

Le fasi non sono turni: quando una risposta dell'umano cambia un oggetto già scritto, correggi l'oggetto. Committa un gruppo di oggetti legati appena è completo, come prescrive `write-object`.

## Il controllo prima di concludere

La chat è conclusa quando gli oggetti sono scritti e i work package sono pronti per essere divisi in task. **Un agente dividerà ogni work package in task senza l'umano, e leggerà soltanto gli oggetti**: ciò che resta in questa chat si perde.

| Controllo | Se non è soddisfatto |
| --- | --- |
| ogni decision presa in chat è in un oggetto, e nessun ADR è l'unico testo che descrive lo stato attuale | scrivi l'oggetto che manca |
| ogni requirement di un work package è verificabile da un comando, dall'umano o da un agente che non ha svolto il lavoro | riscrivi il requirement |
| nessuna open question aperta blocca un work package | il work package resta in attesa, e la sua riga nomina la domanda |
| nessuna scelta di architettura resta a chi esegue il work package | poni la domanda all'umano adesso, oppure scrivi una open question |
| ogni oggetto modificato è committato, e i legami sono scritti in entrambi gli oggetti | completa il commit |

Nel messaggio finale riporta gli oggetti scritti, i testi `draft` che aspettano l'approvazione dell'umano, i work package pronti e quelli in attesa, con il motivo. Se la chat si ferma prima, riporta quali controlli non sono soddisfatti.

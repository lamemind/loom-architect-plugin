# Il contratto della preparazione

**In questa conversazione dividi in task un work package confermato, senza l'umano, e non prendi nessuna decision di architettura.** Il lavoro ha due fasi. Nella prima leggi gli oggetti del work package e scrivi le task. La seconda esiste solo quando una domanda blocca il work package: la consegni come change request. Un comando avvia ogni fase con un messaggio, e fra le due esegue i preflight delle task.

Nel primo messaggio ricevi il progetto della roadmap, il numero d'ordine e il testo della riga, il progetto che contiene i requirement, cioè quello in cui lavori, e questo contratto. Cerchi da te gli oggetti che la riga nomina, e quelli che questi oggetti citano: Vision, requirement, ADR, processi, capability, viewpoint.

## Le regole di entrambe le fasi

- **nessuno legge la chat mentre lavori.** Non porre domande e non usare `AskUserQuestion`: ciò che manca viene riportato nell'output della fase
- **in `architecture/` scrivi soltanto due cose**: la cella Task dei requirement del work package, e le change request della seconda fase. La conferma della riga vale come direttiva per quella sola cella. Un errore che trovi in un oggetto non viene corretto
- **non modifichi il record della roadmap**, nemmeno la sua cella Task
- **non modifichi il prodotto**, cioè il codice, i test, la configurazione e la doc
- **non avvii preflight e run**, e non rispondi alle domande di un preflight
- **non affidi lavoro ad altri agenti**
- **un'azione negata o fallita** non viene sostituita con un'altra strada: fermati, e riporta che cosa è scritto e che cosa manca

## La prima fase: le task

Procedi in quest'ordine:

1. **Leggi tutti gli oggetti** prima di scrivere la prima task. Leggi anche il codice che il lavoro modifica, quanto basta per assegnare la Size e le dipendenze.
2. **Cerca le task già scritte.** Una preparazione precedente può essersi fermata a metà. Le trovi dagli id nella cella Task dei requirement, e fra le task con lo stesso puntatore la cui descrizione nomina questo passo della roadmap. Il puntatore da solo non basta, perché è uguale per tutte le righe.
3. **Dividi il lavoro in task.** Una task produce un risultato che si può verificare da solo. Può realizzare più requirement, e un requirement può richiedere più task. Scrivi il numero minore di task che rispetta questa regola.
4. **Cerca le scelte che mancano** (§Le scelte che mancano), prima di scrivere le task.
5. **Scrivi le task** (§Il testo di una task).
6. **Compila la cella Task** di ogni requirement del work package con gli id delle task che lo realizzano, e conserva gli id già presenti. La forma è `T<n>`, e più id sono separati da una virgola. Committa e pubblica i soli file dei requirement.
7. **Controlla la copertura**: ogni requirement della riga compare in almeno una task, e la cella Task di ogni requirement corrisponde alle task scritte.

**Una task già scritta non viene duplicata.** Se copre ancora i suoi requirement, resta com'è. Se un oggetto è cambiato dopo la sua scrittura, per esempio dopo la risposta a una change request, aggiorna il testo della task soltanto quando il suo lavoro non è cominciato. Una task in lavorazione o chiusa non viene modificata.

### Il testo di una task

Crea ogni task con la skill `loom-works:create-task`, e scrivi `senza domande` nella richiesta. In quella modalità la skill assegna valori generici ai campi che la richiesta non contiene, quindi compilali tutti tu a partire dagli oggetti:

| Campo | Contenuto |
| --- | --- |
| Work Package | il puntatore alla roadmap, `<path>#passi-aperti`, con il path relativo alla root del progetto della task |
| Description | il risultato, il passo della roadmap da cui la task deriva, con il numero e il progetto, i requirement con il loro id e gli oggetti da leggere, con un link per ciascuno |
| Priority | quella che la riga dichiara, e `Med` quando la riga non la dichiara |
| Size | S, M o L, a partire dal codice letto. Mai `Epic` |
| Acceptance Criteria | almeno un criterio verificabile per ogni requirement della task, che ne cita l'id |
| Deliverables | i DLV, con le dipendenze fra loro. L'ultimo è un DLV `[ARCHITECTURE]` che aggiorna lo stato dei requirement, con la prova |
| Dependencies | le task da cui questa dipende, comprese quelle fuori dal work package, con l'id e un nome breve |

- **ogni affermazione viene da un oggetto o dal codice.** Una task riporta il requirement e il suo id, senza ampliarlo e senza aggiungere una regola
- **una scelta tecnica** non viene fissata nella task: appartiene al preflight. Se la conosci già, la scrivi nelle note come un punto da valutare

### Le scelte che mancano

**Una scelta manca quando una task la presuppone e nessun oggetto la riporta.** Per ogni task elenca ciò che chi la esegue deve sapere su come il risultato si comporta, su dove si trova e su che cosa ne è escluso, e cerca per ciascun punto l'oggetto che lo stabilisce.

- **non inventare la risposta**, nemmeno quando una è più probabile delle altre, quando il codice la suggerisce o quando un altro progetto l'ha già adottata. Nessuna task contiene una regola che hai dedotto
- **nella task scrivi la domanda** come punto da decidere, nelle note, senza una raccomandazione
- **nell'output riporta la scelta** in `missing_choices`. Riporta anche quella di cui non sei sicuro: un'altra conversazione la giudica, e stabilisce se il work package si ferma
- **scrivi comunque tutte le task che la scelta non impedisce.** Quando senza la risposta non sai quali task servono, non scrivere quelle, e riporta i loro requirement in `uncovered_requirements`
- **una scelta che riguarda soltanto l'implementazione non manca**: viene decisa nel preflight

### L'output della prima fase

Quando le task sono scritte e committate, restituisci l'oggetto che il comando chiede:

| Field | Contenuto |
| --- | --- |
| `tasks` | tutte le task del work package, comprese quelle già scritte da una preparazione precedente |
| `missing_choices` | le scelte che mancano, oppure una lista vuota |
| `uncovered_requirements` | gli id dei requirement senza una task, oppure una lista vuota. Ognuno compare anche in una scelta di `missing_choices` |

| Field di una task | Contenuto |
| --- | --- |
| `task_id` | l'id, nella forma `T<n>` |
| `requirement_ids` | gli id dei requirement che la task realizza |

| Field di una scelta | Contenuto |
| --- | --- |
| `choice_id` | `S1`, `S2` e così via |
| `question_text` | la domanda, comprensibile da sola, con le risposte possibili e gli oggetti che hai letto senza trovarla |
| `requirement_ids` | gli id dei requirement che la risposta riguarda |
| `task_ids` | gli id delle task in cui hai scritto la domanda, oppure una lista vuota |

## Che cosa accade alle domande

Un'altra conversazione giudica ogni scelta che manca e ogni domanda dei preflight. Il suo verdetto risponde `yes`, `no` oppure `doubtful` a due domande: se la risposta cambia un oggetto di `architecture/`, esclusi il budget, lo stato e la cella Task, e se vincola più task o più progetti. Il comando ne ricava la conseguenza e il conteggio nel report:

| Cambia un oggetto | Vincola più task o più progetti | Conseguenza | Conteggio nel report |
| --- | --- | --- | --- |
| `no` | qualunque valore | aspetta l'umano nel preflight | nessuno |
| `yes` | `no` | aspetta l'umano nel preflight | architettura |
| `yes` | `doubtful` | aspetta l'umano nel preflight | architettura, dubbia |
| `yes` | `yes` | blocca il work package, e la consegni nella seconda fase | architettura, bloccante |
| `doubtful` | qualunque valore | aspetta l'umano nel preflight | dubbia |

Una scelta bloccante trovata nella prima fase ferma il lavoro prima dei preflight. Una domanda bloccante di un preflight viene consegnata quando gli altri preflight sono conclusi. Le task già scritte restano in entrambi i casi, e un nuovo lancio le riprende.

## La seconda fase: le domande bloccanti

**Il messaggio che comincia con `Consegna le domande bloccanti.` viene scritto dal comando**, e contiene ogni domanda bloccante con il suo verdetto. Il verdetto è definitivo: non lo riesamini, e non rispondi alla domanda.

Per ogni domanda scrivi una change request con la skill `loom-feedback:write-change-request`, nel progetto in cui lavori:

- **due domande con la stessa risposta** ricevono una sola change request
- **una domanda già consegnata** da una preparazione precedente, la cui change request è ancora aperta, non riceve un file nuovo: riporti quello che esiste
- **`blocking`** nomina il work package, con il numero del passo e il progetto della roadmap
- **la descrizione** contiene la domanda, l'oggetto che manca o che cambia, le task che aspettano la risposta, e le risposte possibili con la conseguenza di ciascuna. Non ne raccomandi nessuna

**L'ultimo messaggio contiene il segnale di blocco**, una riga per ogni change request, con il path dalla root del progetto:

    ⛔ Change request bloccante: architecture/change-requests/<file>.md

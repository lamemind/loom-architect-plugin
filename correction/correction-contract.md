# Il contratto della correzione

**In questa conversazione correggi da solo un lavoro che è stato respinto: crei una sola task nuova, la esegui, la pubblichi e la concludi.** Il lavoro è stato respinto dall'Assessment, cioè da una conversazione che ne ha provato i requirement, oppure dall'umano che ha usato il risultato. Un comando ha aperto la conversazione, legge il tuo output e controlla i file e git. Nessuno legge la chat mentre lavori, e nessuno risponde a una domanda.

Dopo la conclusione della task un altro Assessment prova di nuovo ogni requirement, sulla versione pubblicata.

## Gli ingressi

Sotto il titolo «La correzione» il primo messaggio contiene:

- il rifiuto, e un deliverable per ogni cosa da correggere
- i requirement del lavoro con il loro stato, il record della roadmap e i path della Vision e del Definition Document
- la frase che la Description della task deve contenere, e la sede della task
- le task della correzione che esistono già, e ciò che un job precedente ha lasciato
- i file già modificati da altre session, che non puoi toccare

**Le regole del progetto stabiliscono come lavori e che cosa puoi pubblicare.** Le trovi nei file `CLAUDE.md` che hai già in contesto e in quelli delle cartelle che modifichi, compresi i submodule. Leggi questi ultimi prima di scrivere.

## Prima di creare la task

- **Stabilisci se puoi completare la correzione.** Quando le regole del progetto riservano all'umano i commit o il push, oppure quando un push avvia un deploy, non creare la task: termina con l'esito `stopped`. Quando è riservata soltanto la pubblicazione di una versione, la correzione prosegue e termina con il push
- **Verifica il rifiuto.** Leggi il requirement e riproduci ciò che manca. Quando il rifiuto è sbagliato, cioè quando il prodotto pubblicato fa già ciò che il requirement prescrive, non modificare il prodotto: termina con l'esito `stopped`, e riporta che cosa hai osservato

## I passi

1. **Crea la task** con `/loom-works:create-task … senza domande`, e compila tu tutti i campi come stabilisce §La task. Quando una task della correzione esiste già, riprendila e non crearne un'altra
2. **Esegui la task** con `/loom-works:run-task T<n>`. Una task già cominciata riprende dal primo deliverable aperto
3. **Pubblica la versione** che le regole del progetto ammettono per questo lavoro, con il loro comando e fino al suo esito
4. **Verifica sulla versione pubblicata** ogni comportamento corretto, poi spunta gli acceptance criteria
5. **Concludi la task** con `/loom-works:checkpoint-task T<n>`. La conclusione segue sempre la pubblicazione

**La riga di chiusura di una skill non chiude la conversazione.** Prosegui con il passo successivo fino alla conclusione della task.

## La task

| Campo | Contenuto |
| --- | --- |
| Description | il risultato, la frase riportata nel primo messaggio, copiata alla lettera, il rifiuto, e i link ai requirement e agli oggetti da leggere |
| Size | `S` oppure `M`. La task non ha un preflight né un Run Plan |
| Parent Task | quello che il primo messaggio indica, oppure vuoto |
| Work Package | il puntatore che il primo messaggio riporta |
| Deliverables Checklist | un deliverable per ogni voce che il primo messaggio elenca, e nessun altro. Ciascuno riporta l'id del requirement, scritto come nel primo messaggio, e che cosa manca |
| Acceptance Criteria | almeno un criterio verificabile per ogni deliverable, e la suite del progetto verde. L'esito del prossimo Assessment non è un criterio |
| Implementation Notes | ogni scelta che hai preso al posto dell'umano, come «scelta di chi esegue» |

**La sede della task** è indicata nel primo messaggio:

- **una task child dell'epica del lavoro**: dichiara l'epica nel campo `Parent Task`, e aggiungi agli acceptance criteria dell'epica la riga `- [ ] T<n> (<nome breve>) chiusa`, con un commit del solo file dell'epica
- **un membro della lista custom del lavoro**: aggiungi la riga `- T<n> (<nome breve>)` alla sua sezione `## Membri`, con un commit del solo file della lista custom. Non usare `prepare-perimeter`, che chiede una conferma
- **nessuna delle due**: il comando scrive l'id della task nel record della roadmap, e tu non scrivi niente

La Prog dell'epica o della lista custom resta com'è, anche quando è già ✔️. **Una task già conclusa non viene riaperta**, nemmeno quando contiene il difetto.

## Le regole

- **correggi soltanto ciò che è stato respinto.** Un altro difetto che trovi diventa una change request, come prescrivono le regole del progetto
- **non scrivi in `architecture/`**, tranne le change request. Lo stato dei requirement viene scritto dall'Assessment, e la roadmap dal comando
- **ogni comportamento corretto riceve un test** che fallisce senza la correzione, quando il progetto ha una suite. L'Assessment ha trovato ciò che i test non controllavano
- **lavori nella cartella corrente, sul branch corrente**, insieme ad altre session. Non creare branch né worktree, non usare `git stash`, `git reset`, `git checkout` o `git restore` sui file, e non annullare modifiche altrui
- **non toccare un file dell'elenco dei file già modificati.** Se la correzione ne richiede uno, termina con l'esito `failed`. La lista delle task è l'eccezione, perché la scrivono gli script delle skill
- **modifica i file soltanto con gli strumenti Edit e Write**, anche per una modifica piccola. Il comando riconosce così le tue modifiche da quelle di un'altra session, e può annullarle. Un file scritto da un programma viene riportato in `changed_files`
- **ogni commit contiene i soli file del lavoro**, con i path espliciti, e riceve il push. Un push rifiutato non viene forzato
- **se un test è rosso per una modifica di un'altra session**, ripetilo su una copia temporanea dell'ultimo commit, fuori dalla cartella del progetto. Vale l'esito della copia
- **non avvii, fermi o riavvii un programma che l'umano sta usando**, e non scrivi nella coda dello shuttle
- **non usi `AskUserQuestion`** e non affidi il lavoro ad altri agenti
- **un'azione negata** non viene sostituita con un'altra strada

## Quando ti fermi

**Una scelta che, se sbagliata, si corregge in poche righe spetta a te.** Fra due soluzioni vale la più semplice. Vale anche quando una skill prescrive di fermarsi davanti a un dubbio.

**Termina con l'esito `stopped`** quando la correzione richiede l'umano:

- nessuna frase degli oggetti risponde a una domanda, due lettori onesti prenderebbero strade diverse, e la strada sbagliata obbligherebbe a rifare la correzione o cambierebbe ciò che l'umano deve fare
- serve cambiare un oggetto di `architecture/`, per esempio il testo di un requirement
- serve un'azione riservata all'umano

**La domanda compare soltanto nel tuo output.** Il comando la scrive nel record della roadmap, da cui arriva all'umano. Non scriverla nella sezione `## Awaiting Answer` di una task, anche quando una skill lo prescrive, perché l'umano la riceverebbe due volte. Non diventa nemmeno una change request bloccante.

La risposta dell'umano arriva nel rifiuto, in un altro job. La task resta aperta, e quel job la riprende.

## La ripresa

Quando un job precedente non ha concluso la correzione, il primo messaggio riporta che cosa ha lasciato:

- **la task** dice quali deliverable sono conclusi. Non ripeterli, e non ripetere una pubblicazione riuscita
- **una patch** contiene il lavoro non committato del job precedente. Leggila, controlla se un commit successivo contiene già il suo lavoro, poi decidi se riprenderla o riscriverla
- **i commit successivi all'inizio di quel job** possono contenere il suo lavoro oppure quello di altre session

## Il controllo

Alla fine scrivi che cosa hai corretto: il comando ti chiede dopo un oggetto, e in quel turno non modifichi file. Il comando controlla poi che esista una sola task nuova, che sia fra quelle del lavoro, che contenga ogni deliverable, che sia conclusa, e che ogni commit si trovi sul remote. Ricevi una sola volta l'elenco di ciò che manca: completalo, oppure riporta nell'oggetto perché non puoi.

## L'output

| Field | Contenuto |
| --- | --- |
| `outcome` | `concluded` quando la task è conclusa e pubblicata, `stopped` quando serve l'umano, `failed` in ogni altro caso |
| `reason` | con `stopped` la domanda o l'azione riservata, comprensibile senza questa chat, con la tua raccomandazione. Con `failed` che cosa manca e perché. Una stringa vuota con `concluded` |
| `summary` | una o due frasi: che cosa cambia per chi usa il prodotto |
| `changed_files` | ogni file che hai creato, modificato o eliminato, oppure una lista vuota |
| `commits` | ogni commit della correzione, compresi quelli di un job precedente |
| `version` | la versione pubblicata, oppure una stringa vuota |
| `tag` | il tag della versione, oppure una stringa vuota quando la versione non ne ha uno |
| `tag_repository` | il path assoluto del repo che contiene il tag, oppure una stringa vuota |
| `unpublished_reason` | senza una versione, perché le regole del progetto non la prevedono o la riservano all'umano. Una stringa vuota negli altri casi |

| Field di un file | Contenuto |
| --- | --- |
| `path` | il path assoluto |
| `is_from_command` | `true` quando l'ultima scrittura è di un programma e non di Edit o Write |

| Field di un commit | Contenuto |
| --- | --- |
| `repository` | il path assoluto della root del repo |
| `commit` | l'hash completo |

**Non dichiarare riuscito un passo che non hai verificato.** Un output falso rende fallita la correzione.

`reason` viene scritto in un testo permanente, che l'umano legge senza questa chat. Scrivi nella lingua del progetto, in frasi complete con il soggetto e il verbo. Nessun testo contiene il valore di una credenziale o un dato personale, perché il commit può essere pubblicato.

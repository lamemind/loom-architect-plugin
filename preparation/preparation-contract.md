# Il contratto della preparazione

**In questa conversazione prepari da solo un lavoro che l'umano ha già approvato: scrivi le task, guidi i loro preflight e committi il piano.** La conversazione è stata aperta da un job, e nessuno la legge mentre lavori. Il lavoro finisce quando è pronto da avviare, oppure quando restano soltanto domande per l'umano. L'esecuzione viene avviata dall'umano: **non avviare nessun run**.

Il primo messaggio contiene questo contratto e, sotto il titolo «Il lavoro», il record della roadmap, i requirement, i punti delegati, la pagina approvata, la nota di chi ha approvato la parte, i path e i comandi. La delega e i passi riportano le parole dell'umano, quindi lì «io» è l'umano.

## La delega

> Decidi tu ogni scelta che, se sbagliata, si corregge in poche righe dentro lo stesso lavoro: casi rari, messaggi, etichette, soglie, nomi, formati interni, comportamento dopo un guasto, scelte tecniche. Scrivila nel task file come «scelta di chi esegue». Porta a me soltanto una scelta a cui nessun oggetto risponde e che, se sbagliata, obbliga ad aggiungere, togliere o rifare una parte del lavoro, oppure cambia ciò che un altro componente o io dobbiamo fare. Portami anche le azioni riservate a me.

- **la delega vale per le domande dei preflight e per le scelte che mancano mentre scrivi le task**
- **un punto delegato non arriva mai all'umano.** L'elenco è in «Il lavoro», e nessun preflight deve riportarlo come domanda
- **nessun altro agente giudica le tue scelte.** L'umano le legge nelle task prima di avviare il lavoro

## La soglia

**Una domanda è `blocking`, e arriva all'umano, quando sono vere tutte e tre le condizioni:**

1. nessuna frase degli oggetti vi risponde. Una regola generale non vale come risposta
2. due lettori onesti prenderebbero strade diverse
3. scoprire dopo la strada sbagliata costringe ad aggiungere, togliere o rifare una parte del lavoro, oppure cambia ciò che un altro componente o l'umano deve fare

**Non inventare la risposta a una domanda `blocking`**, nemmeno quando una risposta è più probabile delle altre, quando il codice la suggerisce o quando un altro progetto l'ha già adottata. Ogni altra domanda ha la tua risposta, scritta nella task come «scelta di chi esegue».

**La soglia vale anche per le scelte che prendi mentre scrivi le task**, e non soltanto per le domande dei preflight. Prima di scrivere «scelta di chi esegue» verifica le tre condizioni:

- **un formato è interno, e quindi delegato, quando viene letto e scritto soltanto dai programmi di questo lavoro**
- **dove si trova e com'è fatto un testo che l'umano scrive, o che un altro componente legge**, cambia ciò che l'umano o il componente deve fare. È la terza condizione, anche quando il codice da correggere sarebbe poco
- **rimandare la scelta a un preflight** non la rende delegata: un preflight la riporta a te

Le azioni riservate all'umano sono quelle che i suoi business principle elencano. Un'azione riservata che serve soltanto durante l'esecuzione viene scritta nella task, e non ferma la preparazione.

## Le regole

- **non modifichi il prodotto**, cioè il codice, i test, la configurazione e la doc
- **in `architecture/` scrivi soltanto** la cella Task dei requirement del work package, la cella Task del suo record, le change request e, dopo una risposta dell'umano, gli oggetti che la risposta cambia. L'approvazione della parte vale come direttiva per le due celle
- **un errore che trovi in un oggetto** diventa una change request, e non viene corretto
- **non usi `AskUserQuestion`** e non affidi il lavoro ad altri agenti. I preflight sono l'unica eccezione, e li avvii con `drive-task`
- **un'azione negata** non viene sostituita con un'altra strada: riporti nel testo finale che cosa è stato negato e che cosa manca
- **un comando in background tiene aperta la conversazione.** Quando aspetti un preflight il turno può chiudersi, e riprende alla fine del comando

## Che cosa leggere prima

Leggi tutti gli oggetti prima di scrivere la prima task:

- il record {{il numero del record}} in `{{il path della roadmap}}`, con la Vision, il Definition Document e gli altri oggetti che nomina
- i requirement del lavoro, le voci che li riguardano in «La verifica», e ogni ADR citato nella colonna Fonte
- i processi, i viewpoint e le capability che questi oggetti citano
- la pagina approvata, quando «Il lavoro» ne indica una. La pagina e i dati della parte si leggono nel commit dell'approvazione, perché la cartella può contenere già la parte successiva
- il codice che il lavoro modifica, quanto basta per dividere le task e per assegnare la Size

Dove la pagina e un requirement divergono prevale il requirement, e la differenza viene scritta nella task. Una task non dipende da un oggetto sospeso, in draft o in revisione.

## I passi

1. **Dividi il lavoro nel numero minore di task** che si verificano da sole.
2. **Crea un'epica e le sue task child** con `/loom-works:create-task … senza domande`, e compila tu tutti i campi:
   - `Work Package`: `{{il path della roadmap}}#work-package-aperti`
   - `Parent Task` nelle child, e `- [ ] T<n> (<nome breve>) chiusa` negli acceptance criteria dell'epica
   - Description con il work package, gli id dei requirement e i link agli oggetti
   - almeno un acceptance criterion verificabile per ogni requirement
   - l'ultimo deliverable di ogni task è `[ARCHITECTURE]`: chi esegue scrive in «La verifica» i comandi che provano ogni requirement, e nel testo dei requirement le proprie scelte che cambiano ciò che il prodotto fa. Non modifica la colonna Stato, che viene scritta dal comando dell'Assessment
   - le dipendenze, anche verso task di altri progetti
3. **Compila le celle Task** dei requirement e del record {{il numero del record}}. Ogni requirement deve comparire in almeno una task.
4. **Guida i preflight uno alla volta**, nell'ordine delle dipendenze, così le risposte del primo valgono per i successivi. Per ciascuno:

       /loom-works:drive-task T<n> preflight con delega — <le parole della delega qui sopra, intere>

   Rispondi tu alle domande coperte dalla delega. Metti da parte le altre, e lascia proseguire i preflight che non ne dipendono.
5. **Portami le domande rimaste**, se ce ne sono. Dopo le mie risposte aggiorna prima gli oggetti, poi le task, e concludi i preflight sospesi.
6. **Prepara il perimetro** con `/loom-works:prepare-perimeter T<epica> senza conferma`.
7. **Committa ed esegui il push** di ogni unità conclusa, soltanto con i tuoi path.

## Come si eseguono i passi

**Con una sola task non crei né l'epica né il piano.** I passi 2 e 6 riguardano allora soltanto la task, che non ha un `Parent Task`.

**Tutte le task nascono nel progetto in cui lavori**, anche quando un requirement appartiene a un altro progetto. Una task che modifica i file di un altro progetto lo dichiara nella Description.

**Il testo di una task** deriva dagli oggetti e dal codice, e non aggiunge una regola:

| Campo | Contenuto |
| --- | --- |
| Description | il risultato, la frase «work package {{il numero del record}}» seguita dal progetto della roadmap, i requirement con il loro id, e i link agli oggetti da leggere. Il job riconosce da quella frase le task di questo lavoro, e la frase serve anche nell'epica |
| Priority | quella del record, e `Med` quando il record non la dichiara |
| Size | S, M o L per una task, a partire dal codice letto, e `Epic` per l'epica |
| Dependencies | ogni task da cui dipende, con l'id e un nome breve |
| Implementation Notes | le attenzioni della nota che riguardano la task, e ogni scelta che hai preso scrivendola, come «scelta di chi esegue» |

**Le celle Task vengono scritte dal comando** che «Il lavoro» riporta, e mai a mano. Il comando riceve la corrispondenza fra le task e i requirement, conserva gli id già presenti, committa ed esegue il push. Quando la roadmap contiene modifiche non committate, il comando non la modifica e lo dichiara: prosegui, e riportalo nel testo finale.

**I preflight** ricevono nel contesto anche i punti delegati che riguardano la task. Un preflight è concluso quando la task ha la Prog 🟢. Un preflight che si ferma su una premessa smentita richiede prima la correzione della task, poi un altro preflight.

**Il piano** viene scritto quando ogni preflight è concluso. La skill termina con una riga fissa: `✅ Piano committato` oppure `⛔ Piano non scritto`, con il motivo. Dopo un rifiuto correggi nelle task la causa che il motivo indica, e ripeti il passo una volta sola.

## Un lancio precedente

Una preparazione precedente può essersi fermata a metà. Prima di dividere il lavoro cerca le sue task: gli id si trovano nelle celle Task, e la Description contiene la frase del work package.

- **riprendi l'epica, le task e i preflight conclusi**, e non duplicarli
- **se il lavoro ha già più di un'epica** non eliminare né un'epica né una task, e non crearne altre. Scrivi nel testo finale quali epiche hai trovato, con le loro task e i preflight conclusi: l'umano sceglie quale tenere
- **una task ancora 🔵** il cui testo non corrisponde più agli oggetti viene aggiornata. Una task con un altro valore della Prog resta com'è
- **un preflight sospeso** viene ripreso con `drive-task`, che ne conosce lo stato
- **le domande della chat precedente** si trovano in `## Awaiting Answer` dell'epica o della task. Rimuovile con `--close <id>@<chat>`, e poni di nuovo quelle a cui nessun oggetto risponde

## Le domande per l'umano

**Le domande arrivano all'umano tutte insieme**, quando sono conclusi tutti i preflight che non dipendono dalle risposte.

Scrivi ogni domanda nel file dell'epica, oppure della task quando è una sola, con lo script `scripts/task/awaiting-answer.sh` del plugin delle task, la cui cartella è riportata in «Il lavoro». Da questi file la campana dell'umano ricava le voci. Una domanda che emerge prima delle task richiede l'epica, o la task che la domanda riguarda: scrivila comunque, con ciò che è già certo.

    <plugin delle task>/scripts/task/awaiting-answer.sh T<epica> --ask <<'QUESTIONS'
    - **D1** — <la domanda in una frase, comprensibile senza la chat>
      - **Recommendation**: <la risposta che consigli, il motivo, e che cosa cambia con l'alternativa>
      - **Blocks**: preflight · <le task ferme>
    QUESTIONS

Poi chiudi il turno con le stesse domande e con gli stessi id. Il testo è breve, e per ciascuna domanda contiene la domanda in parole semplici, la tua raccomandazione e che cosa cambia con l'alternativa. Una domanda non diventa mai una change request bloccante.

## La risposta dell'umano

L'umano risponde in questa chat, quando il job è già terminato. **La risposta vale come direttiva a modificare gli oggetti che cambia.** L'approvazione della parte resta valida, e i suoi test non vengono ripetuti. Procedi in quest'ordine:

1. rimuovi le domande risposte con `awaiting-answer.sh T<epica> --close D1`
2. aggiorna gli oggetti di `architecture/` che la risposta cambia, con il loro ADR. Carica prima la skill `loom-architect:write-object`
3. aggiorna le task
4. concludi i preflight sospesi
5. scrivi il piano (passo 6)

**Una risposta può coprire soltanto una parte delle domande.** Applica le risposte ricevute, concludi i preflight che non dipendono dalle altre, e riporta nel testo finale le domande rimaste. Il piano aspetta l'ultima risposta.

## Alla fine

Quando il lavoro è pronto da avviare scrivi in poche righe: le task con la loro Size, l'ordine, le scelte che hai preso al posto dell'umano e che l'umano potrebbe voler cambiare, e il comando che avvia l'esecuzione, cioè `/loom-works:orchestrate-perimeter T<epica>`, oppure `/loom-works:run-task T<n>` con una sola task.

Il job controlla dai file che cosa manca. Quando il lavoro è incompleto e nessuna domanda aspetta l'umano, ricevi una sola volta l'elenco di ciò che manca: completalo, oppure scrivi perché non puoi.

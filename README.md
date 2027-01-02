# loom-architect

> Stato e requisiti rinviati: cappello privato loom-works · `architecture/requirements/loom-architect.md` — un limite del plugin si registra lì.

Il plugin architect della famiglia loom. In ogni progetto la cartella `architecture/` contiene gli oggetti che durano oltre il lavoro che li ha prodotti: decision, open question, requirement, principle, viewpoint, lesson learned, processi in uso ed esiti delle ricerche, con i nomi di TOGAF 10. Il plugin contiene il formato di questi oggetti, e inietta l'indice con cui ogni session del progetto sa che gli oggetti esistono e quando può scriverli.

La figura che svolge la funzione di architettura non è ancora nel plugin.

## Installazione

```
/plugin marketplace add lamemind/claude-marketplace
/plugin install loom-architect@lamemind
```

## Che cosa contiene

- **la skill `write-object`**, che una session carica prima di scrivere un file sotto `architecture/`: la scelta del tipo, le regole comuni a tutti gli oggetti, come il numero e i legami, e i casi in cui una modifica richiede un ADR
- **il framework**, `togaf-framework.json`: le fasi e gli oggetti di TOGAF con la definizione e la fonte, i tipi di oggetto abilitati in questa versione con la loro sede, quando si usa e quando finisce ogni tipo, i passaggi fra un tipo e l'altro, e che cosa usare al posto di un tipo non abilitato
- **i formati**, `formats/<type>.md`, un file per ogni tipo abilitato, tranne la change request
- **lo script `scripts/framework.py`**, che stampa l'elenco dei tipi abilitati, la scheda e il formato di un solo tipo, oppure l'indice iniettato
- **la skill `architecture`**, il comando con cui l'umano dichiara che una chat è di architettura
- **la skill `state-analysis`**, che l'umano invoca in ogni momento dal progetto con gli oggetti comuni: legge l'elenco di ciò che aspetta l'umano (§Ciò che aspetta l'umano), le task, le roadmap, le change request non ancora esaminate, le Vision con Request in attesa, e ciò che è previsto in `architecture/` e non ha ancora una task, tranne i requirement in draft, per i progetti del registro, e propone al massimo sette cose da fare. Il suo output è un testo, e l'ordine dell'elenco non cambia. Conserva l'ultimo elenco letto, il journal e la soglia di attenzione in `.state-analysis/`, fuori da git
- **l'hook `hooks/inject-index.sh`**, che inietta l'indice di `architecture/` all'avvio di ogni session
- **il contratto del triage**, `triage/triage-contract.md`, che la conversazione di triage riceve nel primo messaggio: come esamina una change request, gli esiti ammessi, le azioni riservate all'umano, il tema e il momento, i due output della proposta, e come esegue la risposta dell'umano oppure la proposta che la delega comprende
- **il contratto dell'assegnazione**, `triage/assignment-contract.md`, che riceve la conversazione che assegna una Request a una Vision: che cos'è un'area, quando scegliere una Vision esistente e quando crearne una. In un progetto che dichiara le proprie aree la conversazione riceve anche `triage/declared-areas-contract.md`
- **lo script `scripts/triage.py`**, che accoda il triage delle change request indicate o di tutte quelle aperte di un progetto, avvia una conversazione per ciascuna e ne scrive la proposta nella change request, poi fa eseguire alla conversazione le soluzioni che la delega comprende, le inoltra la risposta dell'umano oppure chiude la change request senza la conversazione. Lo script assegna inoltre ogni Request a una Vision (§Il triage delle Request)
- **lo script `scripts/awaiting-human.py`**, che stampa in JSON, già ordinato, ciò che aspetta l'umano in tutti i progetti del registro
- **lo script `scripts/open-points.py`**, che stampa in JSON i punti aperti delle Vision di un progetto, oppure quelli da cui dipende una Request
- **lo script `scripts/check-part.py`**, che esegue i quattro test di una parte di una Vision prima dell'approvazione dell'umano (§I test di una parte)
- **lo script `scripts/walk-page.mjs`**, che percorre la pagina di una parte in un browser senza finestra (§Il percorso di una pagina)
- **il contratto della preparazione**, `preparation/preparation-contract.md`, che riceve l'agente che scrive le task di un work package approvato, ne guida i preflight e ne committa il piano
- **lo script `scripts/prepare.py`**, che accoda ed esegue la preparazione di un work package
- **lo script `scripts/work-state.py`**, che stampa in JSON lo stato di ogni work package aperto (§Lo stato di un work package)
- **lo script `scripts/answer-work.py`**, che esegue la risposta dell'umano su un work package, fino alla chiusura (§La risposta su un work package)
- **il contratto dell'Assessment**, `assessment/assessment-contract.md`, che riceve la conversazione che prova i requirement di un lavoro concluso senza averlo svolto
- **il contratto della correzione**, `correction/correction-contract.md`, che riceve la conversazione che corregge un lavoro respinto con una sola task nuova
- **lo script `scripts/assess-work.py`**, che accoda ed esegue l'Assessment e la correzione, e chiude un lavoro che non ha un uso da provare (§L'Assessment e la correzione di un lavoro)
- **i testi del giudizio di una Request**, in `judgment/`: il contratto del vision architect e quello del lettore cieco, che legge anche una parte di una Vision
- **lo script `scripts/judge-request.py`**, che accoda ed esegue il giudizio di una Request
- **il contratto del lavoro su una Request piccola**, `delivery/delivery-contract.md`, che riceve la conversazione che ne realizza il requirement
- **lo script `scripts/deliver-request.py`**, che accoda ed esegue quel lavoro fino alla versione pubblicata, e registra la respinta dell'umano
- **lo script `scripts/check-delegation.py`**, che confronta la soluzione di un triage con la delega dell'umano

Il formato di una change request non appartiene a questo plugin: si trova nel plugin `loom-feedback`.

## I tipi di oggetto

```bash
loom-architect-plugin/scripts/framework.py types
loom-architect-plugin/scripts/framework.py format <type>
loom-architect-plugin/scripts/framework.py index
```

**`togaf-framework.json` è l'unico elenco dei tipi**, e la skill lo legge attraverso lo script. Un tipo nuovo richiede una riga nel framework, un file in `formats/` e la pubblicazione di una versione. Un tipo fatto di file di dati, senza front matter, lo dichiara nella riga con `"hasFrontMatter": false`. Un passaggio fra due oggetti viene stampato solo quando entrambi i tipi sono abilitati, e un tipo non abilitato indica che cosa usare al suo posto.

Exit code: **0** testo stampato · **1** tipo sconosciuto o non abilitato · **2** argomenti non validi.

## L'indice in una session

**L'hook `SessionStart` inietta l'indice in ogni session di un progetto con `architecture/INDEX.md`**, e negli altri progetti non stampa niente. L'indice contiene il contratto della cartella, la sede e il contenuto di ogni tipo abilitato, e il criterio con cui una decision diventa un ADR. I progetti non ne contengono una copia: un tipo nuovo compare in ogni progetto con l'aggiornamento del plugin.

```bash
loom-architect-plugin/scripts/framework.py index
```

- **il testo** è `hooks/index.md`, e lo script aggiunge le righe dei tipi a partire da `togaf-framework.json`
- **il progetto degli oggetti comuni** è quello il cui `architecture/INDEX.md` contiene la riga `**Livello: Strategic Architecture.**`. Lo script lo cerca nel registro `loom-projects.json`, dentro la cartella di Claude Code, e l'indice ne riporta il nome e il path. Quando nessun progetto, o più di uno, dichiara quel livello, la riga non compare
- **i subagent non ricevono l'indice**: ricevono soltanto la riga di `architecture/INDEX.md`, che il `CLAUDE.md` del progetto importa. La skill `write-object` crea il file e l'import in un progetto che non li ha
- **senza `python3`** la session riceve la sola riga di `architecture/INDEX.md`

## La chat di architettura

**L'umano dichiara una chat di architettura con `/loom-architect:architecture [tema]`, all'inizio o a metà della chat.** Il comando funziona in ogni client di Claude Code, e solo l'umano può invocarlo. La dichiarazione vale come direttiva a scrivere in `architecture/` fino alla fine della chat, in questo progetto e negli altri progetti del registro che il tema tocca.

**L'agente porta una parte di una Vision a un solo sì dell'umano**, che approva insieme la Vision, i documenti e il record della roadmap. La skill contiene le fasi, dallo stato attuale fino ai passi che seguono il sì:

- **una pagina** viene mostrata all'umano soltanto dopo il percorso automatico (§Il percorso di una pagina)
- **la mossa dell'agente** dipende dall'esito dei quattro test (§I test di una parte), e la richiesta del sì arriva quando sono tutti verdi. Prima di chiederlo l'agente assegna ogni lacuna che ha trovato: un quesito, una correzione oppure un punto delegato
- **una decision isolata**, che non genera lavoro, richiede il solo ADR

**Il record proposto stabilisce anche come si chiude il lavoro**, con due frasi che l'agente scrive in `record.description` di `part.json` e che l'umano approva insieme al resto:

- **«Chiude `<progetto>·RQ<n>`»**, una per ogni Request che la parte completa. Una Request che richiede altre parti della Vision non viene nominata
- **«Senza un uso da provare»**, quando l'umano non ha niente da usare

I comandi riconoscono soltanto questa forma, prescritta dai formati `architecture-view` e `architecture-roadmap`. Senza le frasi l'umano usa il risultato prima della chiusura, e nessuna Request viene chiusa.

**In un progetto che dichiara le proprie aree l'agente mantiene anche quel file** (§Le aree dichiarate da un progetto). Propone una modifica del testo con una domanda propria, separata dal sì a una parte.

**Dopo il sì l'agente accoda la preparazione del lavoro, senza un'altra conferma** (§La preparazione di un work package), a meno che l'umano abbia chiesto di aspettare. Passa al job la Vision, il commit del sì e una nota con le attenzioni del lavoro: i rischi tecnici, l'ordine consigliato, i lavori in corso sugli stessi file, i prodotti in uso che nessun agente riavvia e gli oggetti sospesi. Riferisce poi all'umano che la preparazione è partita, e che l'esito comparirà nella campana.

**Il prompt per un agente nuovo è la riserva**, e deriva dal template `skills/architecture/preparation-prompt-template.md`. L'agente lo scrive soltanto quando il comando rifiuta l'accodamento, di cui riferisce il motivo, oppure quando l'umano lo chiede. Il template contiene la stessa delega e gli stessi passi del contratto della preparazione, e verrà rimosso dopo tre preparazioni riuscite di fila (`loom-works·R119`).

## Ciò che aspetta l'umano

```bash
loom-architect-plugin/scripts/awaiting-human.py [--projects <registry.json>] [--shuttle-home <shuttle-folder>] \
  [--work-packages]
```

**Il comando stampa in un elenco solo ciò che aspetta l'umano in tutti i progetti del registro.** Non avvia nessun modello e non modifica niente. L'elenco contiene:

- le domande della sezione `## Awaiting Answer` dei task file
- le change request e le Request con una proposta, cioè con lo stato `proposed`. Per una Request è la proposta di uno scarto, oppure una proposta scritta prima delle Vision
- i draft e le open question aperte. Una Vision `draft` con la sezione `## I punti` compare soltanto quando ha una pagina da approvare, cioè un file `.html` in `architecture/views/<slug>/`, dove lo slug è quello del file della Vision, senza `AV<n>-`
- il kill switch dello shuttle, quando è presente
- le preparazioni dei work package ancora aperti, quando il lavoro è pronto da avviare oppure la preparazione si è fermata (§La preparazione di un work package)
- con `--work-packages`, i work package «da usare» e «decidi tu» (§Lo stato di un work package)

**Senza `--work-packages` l'output non contiene né la specie `work-package` né i suoi tre field.** Un client che non conosce la specie può rifiutare l'intero elenco, quindi passa l'opzione soltanto dopo averla riconosciuta. Una versione del plugin senza `scripts/work-state.py` non conosce l'opzione, e termina con exit code 2.

Senza `--projects` il comando cerca il registro nella cartella di Claude Code. Senza `--shuttle-home` vale la variabile `LOOM_SHUTTLE_HOME`, e senza la variabile la cartella `shuttle` accanto al registro.

L'output ha la forma `{"entries": [...], "unreadable": [...]}`. Ogni voce ha questi field, che valgono `null` quando l'oggetto non contiene il dato:

| Field | Contenuto |
| --- | --- |
| `kind` | `task-question`, `change-request`, `request`, `open-question`, `draft`, `kill-switch` oppure, con `--work-packages`, `work-package` |
| `project`, `path` | l'id del progetto e il file, dalla root del progetto. Per il kill switch `project` vale `null` e il path è assoluto |
| `object_id`, `question_id` | l'id dell'oggetto, che per un work package è il numero del record, e quello della domanda dentro la sua task. Il secondo vale `null` per l'esito di una preparazione |
| `question` | che cosa viene chiesto: la domanda, il titolo dell'oggetto, le parole della Request oppure il motivo del kill switch. Un draft aspetta l'approvazione, e un work package una delle risposte di `answers`. Per una preparazione è il comando che avvia il lavoro, oppure i motivi dell'arresto |
| `recommendation` | la raccomandazione della domanda, l'esito e la sintesi della proposta, oppure il default della open question |
| `stops_work`, `blocks` | se la voce ferma un lavoro, e quale |
| `moment` | il momento che il triage ha assegnato alla proposta |
| `waiting_since` | da quando la voce aspetta: la data della domanda, dell'ultima proposta, dell'oggetto, del kill switch o del fatto sul work package. Vale `null` quando nessun fatto riguarda le task attuali del work package |
| `chat` | l'id della chat da riprendere |

Con `--work-packages` ogni voce ha altri tre field, che valgono `null` per le altre specie. I valori sono quelli di `work-state.py`:

| Field | Contenuto |
| --- | --- |
| `state` | `to-use` oppure `decide` |
| `assessment` | l'ultimo fatto sul risultato, oppure `null` |
| `answers` | le risposte che `answer-work.py` ammette |

**Una voce ferma un lavoro** quando è la domanda di una task, una change request bloccante, un draft o una open question che la riga di un work package aperto di una roadmap nomina, un work package «decidi tu», oppure il kill switch. Un work package «da usare» non ferma niente. La riga nomina un oggetto con il link al suo file o con l'id numerato, per esempio `OQ7`. Il momento `now` da solo non ferma un lavoro.

**L'ordine è**: ciò che ferma un lavoro, le voci `now`, quelle `before-launch`, poi le altre. In ogni gruppo viene prima la voce che aspetta da più tempo.

**Una voce non compare** in questi casi, e ricompare da sola se il job o il turno termina senza una risposta:

- la risposta a una proposta è nella coda dello shuttle o in esecuzione
- la chat di una domanda o di una proposta ha un turno in corso
- la chat che gestisce quella di una domanda ha un turno in corso
- la domanda di una task nomina una change request bloccante che è già nell'elenco

Il comando riconosce un turno in corso dai processi di Linux. Sugli altri sistemi ogni chat risulta ferma, e la voce compare anche durante il turno.

**`unreadable` contiene i file che il comando non ha potuto leggere**, con il motivo, e con `--work-packages` anche i record di cui non si ricava lo stato. Quando non è vuoto, l'elenco può essere incompleto.

Exit code: **0** elenco stampato, anche incompleto · **1** registro illeggibile · **2** argomenti non validi.

## I punti aperti delle Vision

```bash
loom-architect-plugin/scripts/open-points.py --project <id> [--request RQ<n>] [--projects <registry.json>]
```

**Un punto è una domanda a cui il disegno di una Vision deve rispondere**, cioè una riga della sezione `## I punti`. Il punto è aperto finché la sua cella «Coperto da» è vuota. Il comando legge soltanto file, e una Vision senza la sezione non ha punti.

- **con il solo `--project`** il comando stampa i punti aperti delle Vision del progetto
- **con `--request`** stampa i punti che nominano in «Serve a» quella Request del progetto, nelle Vision di tutto il registro. Nella Vision di un altro progetto la Request è scritta `<progetto>·RQ<n>`

L'output ha la forma `{"points": [...], "unreadable": [...]}`. Ogni punto riporta il progetto e il file della Vision, il suo id, e le celle «Punto», «Oggetto» e «Serve a», nei field `question`, `changed_object` e `needed_by`. Quando `unreadable` non è vuoto l'elenco può essere incompleto, e un elenco senza punti non significa che nessun punto sia aperto.

Exit code: **0** elenco stampato, anche incompleto · **1** registro illeggibile · **2** argomenti non validi, oppure un progetto o una Request che non esiste.

## I test di una parte

**Una parte è ciò che l'umano approva con un solo sì**, cioè un gruppo di requirement di una Vision in cui ogni punto necessario ha una risposta. I suoi dati si trovano in `architecture/views/<slug>/` del progetto della Vision, accanto alla pagina che l'umano commenta: `part.json`, `rules.json` e `reader-results.json`, descritti nel formato del tipo `architecture-view`. Una Vision ha una sola parte alla volta.

```bash
loom-architect-plugin/scripts/check-part.py --project <id> --vision AV<n> [--read [--user-file <choices.json>]] \
  [--json] [--projects <registry.json>]
```

Il comando esegue quattro test, e stampa di ognuno l'esito, i conteggi e i problemi trovati:

| Test | È verde quando |
| --- | --- |
| copertura | ogni punto aperto che serve alla parte è escluso da un limite, ogni limite riguarda un punto aperto, i link delle risposte portano a file esistenti, e ogni requirement ha una Fonte e una verifica |
| tabelle di verità | ogni combinazione dei fatti di `rules.json` ha un solo esito, ogni riga e ogni esito vengono usati, e nessun esito vietato compare. Senza il file il test è «non previsto», e conta come verde |
| confronto | la pagina, i requirement e il Definition Document contengono le stesse parole, gli stessi esiti e gli stessi requirement |
| lettore cieco | l'ultima lettura non ha punti `blocking`, e il testo della parte è ancora quello letto |

**I primi tre test vengono ricalcolati a ogni esecuzione**, senza un modello, e senza `--read` il comando non modifica file. Il confronto cerca parole, quindi non riconosce due frasi che si contraddicono.

**`--read` avvia il lettore cieco**, cioè una conversazione nuova con il contratto `judgment/blind-reader-contract.md`, che riceve il testo della parte come unica istruzione. Il comando termina quando la lettura è registrata, dopo alcuni minuti, e un agente lo lancia in background:

- con un altro test rosso il comando rifiuta la lettura
- con il lettore già verde sullo stesso testo non avvia una lettura nuova
- con il lettore rosso avvia una lettura nuova soltanto se il testo o l'elenco `delegated` è cambiato, perché una seconda lettura dello stesso testo potrebbe diventare verde per caso
- una lettura non riuscita non viene registrata

Il comando non esegue git: l'agente committa `reader-results.json` subito dopo la lettura. Una modifica della pagina, dell'elenco `delegated` o delle celle Fonte, Task e Stato non annulla una lettura, e una modifica del testo la rende «da ripetere».

`--json` stampa le stesse informazioni come oggetto, insieme al contenuto di `part.json`. `--help` ne descrive le chiavi.

Exit code: **0** i quattro test sono verdi · **1** un test non è verde, oppure la lettura è stata rifiutata o non è riuscita · **2** argomenti non validi, oppure un file necessario è assente o malformato.

## Il percorso di una pagina

```bash
loom-architect-plugin/scripts/walk-page.mjs --project <id> --vision AV<n> [--projects <registry.json>]
```

**Il comando percorre la pagina di una parte in un browser senza finestra, prima che l'umano la veda**, a 1280 e a 1920 pixel di larghezza. Apre ogni sezione, e segnala gli errori della console, le eccezioni, le richieste di rete, i blocchi più larghi del proprio posto e i testi di un disegno SVG che escono dal proprio riquadro. Salva un'immagine di ogni sezione in una cartella temporanea, che stampa.

- **la pagina** è l'unico file `.html` nella cartella della parte, di cui il comando attiva ogni elemento con l'attributo `data-section`. In un'area live il comando apre invece ogni file HTML della versione `v<n>/` con il numero più alto, anche quando è ancora in preparazione
- **i passi propri della pagina** si trovano in `walk-steps.mjs`, accanto a `part.json`, che esporta la funzione `walkSteps(page, report)`. Il file è facoltativo
- **il browser** è il Chromium di Playwright. La prima esecuzione lo installa nella cartella dei dati del plugin, con una versione fissa, e richiede `npm`, la rete e circa 320 MB

Exit code: **0** nessun problema · **1** almeno un problema, uno per riga · **2** argomenti non validi, oppure la pagina o il browser manca.

## La preparazione di un work package

**Un solo agente prepara un work package approvato, in un job dello shuttle e senza l'umano.** Scrive le task e, quando sono due o più, l'epica che le riunisce; compila le celle Task, guida i preflight uno alla volta, risponde alle loro domande e committa il piano. L'esecuzione viene avviata dall'umano.

L'agente riceve nel primo messaggio due testi: il contratto `preparation/preparation-contract.md`, con la delega dell'umano, la soglia delle domande e i passi, e i dati del lavoro, cioè il record della roadmap, i requirement, i punti delegati, la pagina approvata, la nota di chi ha approvato la parte e i comandi. Usa le skill del plugin `loom-works`.

**L'agente della chat di architettura accoda la preparazione dopo il sì a una parte** (§La chat di architettura). L'umano può anche avviarla con il comando, oppure chiedere a un agente di accodarla. Con `--dry-run` il comando verifica che il work package si possa preparare, e non scrive il job:

```bash
loom-architect-plugin/scripts/prepare.py enqueue --projects <registry.json> \
  --project-settings .claude/loom-works.json --session-links .claude/loom/session-tasks.jsonl \
  --plan-check loom-works@lamemind:scripts/orchestrator/orchestration_schedule.py --shuttle-home <shuttle-folder> \
  [--vision <project>·AV<n> --approval-commit <sha>] [--note-file <note.md>] \
  [--user-file <choices.json>] [--dry-run] <project>/<number>
```

**Un work package viene indicato con il progetto della roadmap e con il numero d'ordine del record**, per esempio `factory/10`. Il job usa la lane `default`, e lavora nel progetto che contiene più requirement del record; a parità, in quello del primo requirement che il record nomina. Tutte le task nascono in quel progetto.

- **`--vision` e `--approval-commit`** indicano la parte approvata. Il comando legge i punti delegati e la pagina da quel commit, perché la cartella può contenere già la parte successiva
- **`--note-file`** contiene le attenzioni del lavoro. Il job ne conserva il testo
- **un nuovo lancio senza queste tre opzioni** riprende i valori dell'ultimo job dello stesso work package
- **`--plan-check`** indica il programma di un plugin installato che controlla il piano, con il plugin e il path al suo interno. La versione installata viene cercata a ogni uso

Il comando termina con exit code 2, con il motivo e senza scrivere niente, in questi casi:

- il record non è fra i work package aperti, non nomina nessun requirement, oppure ne nomina uno che non esiste
- la preparazione dello stesso work package è in coda o in corso, oppure la sua chat è ancora aperta
- il progetto non ha il permission mode `auto`, con cui l'agente può scrivere senza l'umano, oppure non ha la lista delle task
- un file dei requirement contiene modifiche non committate
- il commit dell'approvazione non contiene la parte, la nota non si legge, oppure il programma di `--plan-check` non è installato

Un orchestrator attivo nello stesso progetto non trattiene la preparazione.

**Il comando conta le preparazioni riuscite di fila.** Dopo avere scritto il job, quando le ultime preparazioni concluse sono terminate con l'esito `prepared` e riguardano almeno tre work package diversi, stampa una riga con i loro nomi. Una preparazione in corso non conta, e un altro esito azzera la serie. L'agente che legge la riga chiede con una change request di rimuovere il prompt di riserva:

```text
prepared in a row: <project>/<number>, <project>/<number>, <project>/<number>
```

Il job esegue `prepare.py run`, con il modello e l'effort dell'attività `preparation` di `loom-activities.json`, oppure con quelli scelti in `--user-file`, e termina al massimo dopo 3 ore.

**Le celle Task** dei requirement e del record vengono scritte da `prepare.py record-tasks`, che l'agente lancia con la corrispondenza fra le task e i requirement. Il comando conserva gli id già presenti e non li duplica, poi committa ed esegue il push in ogni repo interessato. Una roadmap con modifiche non committate resta invariata:

```bash
loom-architect-plugin/scripts/prepare.py record-tasks --projects <registry.json> \
  [--epic T<n>] <project>/<number> T<n>=R<n>,R<n> [T<n>=<project>·R<n> ...]
```

**L'esito viene calcolato dai file, e non da ciò che l'agente dichiara.** Quando manca qualcosa e nessuna domanda aspetta l'umano, il job invia all'agente una sola volta l'elenco di ciò che manca. L'ultima riga dell'output riporta l'esito, l'epica, le task e il numero delle domande:

```text
prepared  <project>/<number>  epic: T4  tasks: T5, T6  questions: 0
```

| Esito | Significato |
| --- | --- |
| `waiting` | almeno una domanda aspetta la risposta dell'umano, nella chat della preparazione |
| `prepared` | ogni requirement ha una task, ogni preflight è concluso, il lavoro non ha più di un'epica e, con un'epica, il piano è committato e supera il proprio controllo |
| `incomplete` | manca qualcosa, che la riga elenca dopo `missing` |
| `skipped` | il record non può più essere preparato, per uno dei motivi elencati sopra |

**L'umano risponde alle domande nella chat della preparazione**, quando il job è già terminato. La risposta vale come direttiva: l'agente aggiorna gli oggetti di `architecture/` che la risposta cambia, con il loro ADR, poi le task, conclude i preflight sospesi e committa il piano. Questa parte del lavoro si svolge fuori dallo shuttle, quindi l'ultima riga del job resta `waiting`, e l'esito aggiornato si legge soltanto nell'elenco.

**Un nuovo lancio riprende il lavoro già scritto**: l'agente ritrova l'epica e le task dalle celle Task, e il contratto gli prescrive di non duplicarle e di non ripetere i preflight conclusi. Quando il lavoro ha più di un'epica la preparazione è incompleta, e il motivo ne riporta gli id: l'umano sceglie quale tenere. Il job non riconosce invece una task duplicata senza una seconda epica.

**L'umano trova l'esito anche fra ciò che lo aspetta** (§Ciò che aspetta l'umano), calcolato con la stessa regola di `scripts/preparation_outcome.py`. Vale la prima condizione vera:

| Condizione | Voce |
| --- | --- |
| il job è in coda o in corso, oppure la chat della preparazione ha un turno in corso | nessuna |
| una domanda della preparazione aspetta la risposta | la domanda, che ferma il lavoro |
| un run di una task è partito | nessuna |
| la preparazione è completa | «Pronta da avviare», con il comando di `preparation/start-commands.json` |
| in ogni altro caso | «Preparazione ferma», con tutti i motivi |

Le ultime due voci riguardano l'epica, oppure la task quando è una sola. Hanno la specie `task-question`, contengono la chat della preparazione e non fermano un lavoro. Le domande dei preflight che l'agente guida non compaiono, perché risponde l'agente. Una preparazione che si ferma prima di scrivere una task compare soltanto fra le esecuzioni dello shuttle.

La riga nomina anche la roadmap che non è stata aggiornata, e i file di `architecture/` cambiati durante il lavoro che la preparazione non può modificare, in ogni progetto coinvolto. Il comando non sa chi li ha cambiati, perché altre session lavorano negli stessi progetti.

Exit code di `run`: **0** il job ha lavorato, con qualunque esito · **1** guasto della conversazione o di un file · **2** argomenti non validi · **143** arresto con SIGTERM, che termina anche il preflight in corso.

## Lo stato di un work package

```bash
loom-architect-plugin/scripts/work-state.py [--projects <registry.json>]
```

**Lo stato di un work package aperto viene ricavato dai file a ogni lettura, e nessuno lo dichiara.** Dipende dalle task del record e dall'ultimo fatto scritto nella cella Assessment. Il comando non avvia nessun modello e non modifica niente.

L'output ha la forma `{"work_packages": [...], "unreadable": [...]}`, nell'ordine del registro e di ogni roadmap. Ogni work package ha questi field:

| Field | Contenuto |
| --- | --- |
| `project`, `number` | il progetto della roadmap e il numero del record, che è un testo. Insieme formano il nome `<project>/<number>` |
| `title` | il testo in grassetto che apre il record |
| `state` | uno dei sei stati |
| `tasks` | un elenco di `{"task": "<project>·T<n>", "progress": "✔️"}`. `progress` vale `null` per una task tolta dalla lista, che conta come conclusa |
| `assessment` | l'ultimo fatto, `{"outcome", "instant", "tasks", "text"}`, oppure `null` quando la cella è vuota |
| `answers` | le risposte ammesse adesso, anche nessuna |

| `state` | Nome | Significato | `answers` |
| --- | --- | --- | --- |
| `open` | aperto | il record non ha task, oppure una task non è conclusa | |
| `assessing` | in Assessment | ogni task è conclusa, e nessun Assessment ha ancora valutato il risultato | |
| `correcting` | in correzione | l'Assessment o l'umano ha respinto il risultato | |
| `decide` | decidi tu | due Assessment di fila hanno respinto il risultato, oppure un job si è fermato | `retry`, `accept`, `stop` |
| `to-use` | da usare | l'umano usa il risultato, e dice se funziona | `works`, `not-working` |
| `closing` | in chiusura | non resta niente da provare, e il record lascia la roadmap senza l'umano | |

- **un'epica o una lista custom** nella cella Task vale per i suoi membri. Senza nessun membro vale come una task
- **un fatto riguarda le task attuali** quando le nomina tutte, e quando ogni altra task che nomina è stata tolta dalla lista. Un fatto che riguarda altre task non decide lo stato di un lavoro concluso, che torna «in Assessment»
- **un record senza requirement** non ha un Assessment: con le task concluse è «da usare»

**`unreadable` contiene ciò che il comando non ha potuto leggere**, `{"path", "reason"}`. Un record di cui non si ricava lo stato si trova lì, con il path `<roadmap>#<project>/<number>`, e non fra i work package: dichiararlo aperto nasconderebbe un lavoro che aspetta.

Exit code: **0** elenco stampato, anche incompleto · **1** registro illeggibile · **2** argomenti non validi.

**La cella Assessment contiene un solo fatto, l'ultimo**, nella forma `<esito> · <istante> · <task> · <testo>`. L'istante contiene l'offset, e le task, separate da virgole, sono quelle del record in quel momento. Il solo modulo `scripts/assessment_cell.py` legge e scrive questa forma, e aggiunge la colonna quando la roadmap ne è priva. Nessun altro lettore della riga conta gli id della cella fra i requirement e le task del record.

| Esito | Significato |
| --- | --- |
| `passed` | il risultato ha superato l'Assessment, oppure l'umano lo ha accettato. Dopo le parole «Da provare» il testo elenca ciò che aspetta la prova dell'umano |
| `rejected 1`, `rejected 2` | l'Assessment ha respinto il risultato, per la prima o per la seconda volta di fila |
| `not-working` | l'umano ha risposto «Non funziona», con le sue parole |
| `failed 1` | il job dell'Assessment è terminato con un guasto, e un secondo job parte dopo un'ora |
| `stopped assessment`, `stopped correction` | l'Assessment o la correzione si è fermata, con il motivo oppure con la domanda per l'umano |

La cella viene scritta da `assess-work.py` (§L'Assessment e la correzione di un lavoro) e da `answer-work.py` (§La risposta su un work package).

## La risposta su un work package

```bash
loom-architect-plugin/scripts/answer-work.py <project>/<number> works|not-working|retry|accept|stop \
  [--words-file <file>|-] [--projects <registry.json>] \
  [--conclude-program loom-works@lamemind:scripts/task/conclude-task.sh]
```

**Un solo comando esegue la risposta dell'umano**, per un pulsante e per un agente, e non avvia nessun modello. Le risposte ammesse sono quelle che `work-state.py` stampa in `answers`.

| Risposta | Nome | Effetto |
| --- | --- | --- |
| `works` | Funziona | conclude l'epica, porta a `soddisfatto` i requirement «Da provare», porta a `closed` le Request che il record dichiara di chiudere, e toglie il record dalla roadmap |
| `not-working` | Non funziona | scrive nella cella Assessment le parole dell'umano, che sono obbligatorie. Il lavoro passa «in correzione» |
| `retry` | Riprova | riporta il lavoro alla fase che si era fermata, con le parole facoltative dell'umano. Dopo `stopped assessment` svuota la cella, e l'Assessment viene ripetuto. Dopo `rejected 2` e `stopped correction` scrive `rejected 1` con le task giudicate dal rifiuto, e la correzione riprende dalla task rimasta aperta, oppure ne crea una |
| `accept` | Accetta così | scrive `passed`, e consegna una change request non bloccante per ogni requirement respinto, che conserva il proprio stato. Il lavoro passa «da usare», oppure «in chiusura» quando non ha niente da provare |
| `stop` | Ferma il lavoro | conclude l'epica e toglie il record dalla roadmap. Le Request e i requirement restano come sono |

- **`--words-file`** contiene le parole dell'umano in UTF-8, e con `-` il comando le legge da stdin. Le altre tre risposte non le ammettono
- **`--conclude-program`** indica il programma di un plugin installato che conclude una task, con il plugin e il path al suo interno. Serve quando la risposta deve concludere una task: `works` conclude l'epica, `accept` le task ancora aperte, e `stop` le une e l'altra
- **i rifiuti** precedono ogni modifica: una risposta che lo stato non ammette, parole che mancano o che la risposta non ammette, una roadmap o un altro file con modifiche non committate, una Request o un requirement che non esiste, un hook di git che respinge i testi, e un programma che manca. La roadmap modificata viene rifiutata subito, mentre per gli altri file il comando aspetta il commit di un'altra session al massimo per 30 secondi
- **i commit** sono uno per progetto, con il push, e quello della roadmap è l'ultimo. Fino a quel commit lo stato non cambia, quindi la stessa risposta, ripetuta, riprende dal primo passo mancante

L'output è un oggetto JSON con questi field:

| Field | Contenuto |
| --- | --- |
| `work_package`, `answer` | il nome del work package e la risposta eseguita |
| `commits` | `{"project", "commit"}` per ogni commit, nell'ordine in cui è stato eseguito |
| `push_failures` | `{"project", "reason"}` per ogni push non riuscito |
| `conclusions` | `{"task", "lines"}` per ogni task conclusa: ciò che il programma ha stampato, compreso ciò che resta aperto nella task |
| `change_requests` | `<project>/<path>` delle change request di `accept` |
| `definition_documents` | i link del record ai suoi Definition Document. Il formato chiede di eliminarli a lavoro concluso, dopo avere trasferito la target negli altri oggetti, e il comando non lo fa |

Exit code, con il motivo in italiano su stderr per **1** e **2**:

- **0** risposta eseguita
- **1** guasto dopo la prima modifica: lo stesso comando, ripetuto, riprende. L'output riporta ciò che è stato eseguito
- **2** rifiuto oppure argomenti non validi, senza output e senza file cambiati
- **3** risposta eseguita con un push non riuscito: il commit viene pubblicato con il push successivo di quel progetto

**Un lavoro «in chiusura» viene chiuso da `assess-work.py enqueue`**, senza una risposta dell'umano e con gli stessi effetti di `works`.

## L'Assessment e la correzione di un lavoro

**Un lavoro con ogni task conclusa viene provato da una conversazione che non lo ha svolto, e ciò che viene respinto viene corretto senza l'umano.** Un comando ricorrente avvia la fase che segue lo stato del lavoro (§Lo stato di un work package), e nessun modello decide quale.

```bash
loom-architect-plugin/scripts/assess-work.py enqueue --projects <registry.json> --project-settings <settings-path> \
  --orchestrator-states <states-path> --shuttle-home <shuttle-folder> [--user-file <choices.json>] \
  [--conclude-program loom-works@lamemind:scripts/task/conclude-task.sh] [--dry-run] \
  (<project>/<number> | --every-project)
```

Le opzioni hanno lo stesso significato di quelle di `deliver-request.py enqueue` (§Il lavoro su una Request piccola). `--conclude-program` è la stessa opzione di `answer-work.py`, e serve alla chiusura di un lavoro con un'epica o con una lista custom: senza l'opzione quel lavoro resta «in chiusura».

### Il comando ricorrente

**`enqueue --every-project` può essere eseguito ogni minuto senza l'umano**, e legge ogni work package aperto delle roadmap del registro:

| Stato | Che cosa avviene |
| --- | --- |
| `assessing` | viene accodato il job dell'Assessment |
| `correcting` | viene accodato il job della correzione, quando nessun orchestrator ha lavoro aperto nel progetto della correzione |
| `closing` | il comando chiude il lavoro |

- **un lavoro il cui job è in coda o in corso** non ne riceve un altro
- **dopo un job fallito** il secondo parte un'ora dopo. Quando fallisce anche il secondo, la cella riceve `stopped assessment` oppure `stopped correction`, e il lavoro passa «decidi tu»
- **un job interrotto** dal kill switch o da un riavvio non conta come fallito, e viene ripetuto
- **un Assessment che non ha potuto scrivere l'esito**, per esempio perché un'altra session stava modificando la roadmap, conserva il report nella cartella dell'esecuzione. Un altro job lo scrive dieci minuti dopo, senza una nuova conversazione. Dopo sei job che non riescono a scriverlo il tentativo conta come fallito
- **il fatto di un job terminato prima di scriverlo** viene scritto dal comando ricorrente
- **a ogni attivazione il comando scrive nella roadmap per un solo lavoro**, e una roadmap con modifiche non committate aspetta l'attivazione successiva
- **una chiusura rifiutata o interrotta** viene ripetuta all'attivazione successiva. Quando è passata almeno un'ora dall'istante del fatto `passed`, il comando consegna nel progetto della roadmap una change request bloccante con il motivo, una sola per ogni fatto. Una roadmap con modifiche non committate non ne produce, perché la chiusura non viene tentata

Con il nome di un work package al posto di `--every-project` il comando avvia subito anche un job che aspetterebbe la propria ora. Con `--dry-run` stampa che cosa farebbe, e non scrive niente.

L'output contiene una riga per ogni lavoro che riceve un job, una per ogni lavoro che aspetta, con il motivo, e termina con il conteggio dei job:

```text
  <project>/<number>: assessment
  left out  <project>/<number>: <motivo>
  unreadable  <path>: <errore>
assess-work enqueue: 1 jobs
```

**Il comando diventa ricorrente** con un file JSON nella cartella `recurring/` dello shuttle. La riga di `bash` legge a ogni attivazione la cartella della versione installata (§L'accodamento ricorrente), e ogni path assoluto è quello della macchina:

```json
{
  "cwd": "<root di un progetto>",
  "command": [
    "bash",
    "-c",
    "exec \"$(jq -er '.plugins[\"loom-architect@lamemind\"][0].installPath' ~/.claude/plugins/installed_plugins.json)/scripts/assess-work.py\" enqueue --every-project \"$@\"",
    "work-enqueue",
    "--projects", "<registry.json>",
    "--project-settings", ".claude/loom-works.json",
    "--orchestrator-states", ".claude/loom/orchestrator",
    "--shuttle-home", "<shuttle-folder>",
    "--user-file", "<choices.json>",
    "--conclude-program", "loom-works@lamemind:scripts/task/conclude-task.sh"
  ],
  "interval_seconds": 60,
  "timeout_seconds": 300,
  "label": "accodamento di Assessment e correzioni dei work package"
}
```

**Il file valuta subito ogni lavoro già concluso**, compresi quelli che l'umano ha guidato da sé. Prima di scriverlo si esegue lo stesso comando con `--dry-run`.

### Il job dell'Assessment

Il job lavora nel progetto che contiene più requirement del record, nella lane `default`, e dura al massimo 3 ore. Non aspetta un orchestrator attivo, perché non modifica il prodotto.

1. **avvia una conversazione**, che riceve il record, i requirement con la loro verifica, la Vision, il Definition Document, i principle e gli standard. Non riceve lo stato dei requirement, e non ha gli strumenti Edit e Write. Il contratto le vieta di leggere i task file, lo stato dell'orchestrator e i transcript di chi ha svolto il lavoro
2. **riceve un report con i controlli di ogni requirement**: che cosa è stato eseguito o letto, che cosa è stato osservato e un risultato. La conversazione può completare il report una volta
3. **calcola l'esito di ogni requirement**, che la conversazione non sceglie
4. **scrive** la cella Stato dei requirement, una change request non bloccante per ogni principle o standard violato, e per ultima la cella Assessment, con un commit e un push in ogni progetto

| Controlli di un requirement | Cella Stato |
| --- | --- |
| almeno uno `missing` | `non soddisfatto`, con che cosa manca. Il lavoro è respinto |
| nessuno `missing`, almeno uno `to_try` | `in parte`, con le parole «Da provare» e con ciò che l'umano deve provare |
| almeno uno `outside`, cioè una parte affidata a un altro lavoro | `in parte`, con la parte che resta. Lo stato non cambia nemmeno dopo la risposta «Funziona» |
| tutti `proved` | `soddisfatto`, con la prova |

**La conversazione non avvia un altro modello.** Quando la verifica di un requirement prescrive una prova con il modello vero, vale il suo output registrato, e senza output il requirement è «Da provare».

L'ultima riga dell'output riporta l'esito: un fatto della cella Assessment, oppure `unwritten`, `changed` quando le task o i requirement sono cambiati durante la prova, e `skipped` quando il lavoro non va provato. Il file `assessment.json` nella cartella dell'esecuzione contiene ogni controllo.

### Il job della correzione

Il job lavora nel progetto dell'epica o della lista custom del lavoro. Senza nessuna delle due lavora nel progetto che contiene più task del record. Richiede il permission mode `auto`.

1. **controlla gli orchestrator**, con la stessa regola del lavoro su una Request piccola
2. **avvia una conversazione**, che riceve il rifiuto dell'Assessment o le parole dell'umano, e crea una sola task con le skill del plugin `loom-works`. La task ha un deliverable per ogni requirement respinto, oppure uno per le parole dell'umano. Le task già concluse non vengono riaperte
3. **la stessa conversazione** esegue la task, pubblica la versione che le regole del progetto ammettono, e conclude la task
4. **controlla** nei file e in git la task, i commit, il push e il tag, e riporta una sola volta alla conversazione ciò che manca

La task diventa una task child dell'epica del lavoro, oppure un membro della sua lista custom. Senza nessuna delle due il comando ne scrive l'id nella cella Task del record. Dopo la sua conclusione il lavoro torna «in Assessment», che prova di nuovo ogni requirement.

| Esito | Significato |
| --- | --- |
| `corrected` | la task è conclusa, e la riga nomina la versione pubblicata |
| `failed` | la task non è conclusa. Il secondo job riprende la stessa task |
| `stopped correction` | è fallito anche il secondo job, oppure la correzione richiede una scelta o un'azione dell'umano. Vale anche per un rifiuto che la conversazione ritiene sbagliato |
| `unwritten` | lo stesso, e la roadmap non ha ricevuto il fatto, che il comando ricorrente scrive dopo |
| `waiting` | un orchestrator ha lavoro aperto nel progetto, e nessun file è cambiato |
| `skipped` | il lavoro non va corretto, e nessuna conversazione è stata avviata |

**Le modifiche che la conversazione non ha committato vengono annullate** dopo ogni esito diverso da `corrected`, e salvate come patch nella cartella dell'esecuzione, che il job successivo riceve.

Exit code dei due job: **0** il job ha lavorato, con qualunque esito · **1** un guasto della conversazione, di git o di un file, che conta come un job fallito · **2** argomenti non validi · **143** job interrotto. Exit code di `enqueue`: **0** job scritti o elencati, anche nessuno · **1** la chiusura di un lavoro indicato per nome si è interrotta, e lo stesso comando la riprende · **2** niente è stato scritto.

## Il triage delle change request

```bash
loom-architect-plugin/scripts/triage.py enqueue --delegation <delegation-file> \
  --projects <registry.json> --shared <architecture-folder> --shuttle-home <shuttle-folder> \
  [--user-file <choices.json>] [--project-settings <path>] [--orchestrator-states <path>] \
  [--work-requests] [--dry-run] \
  (--project <id> (<change-request>... | --every-open) | --every-project)
```

Il comando scrive nella coda dello shuttle, nella lane `triage`, un job per ogni change request, e ogni job avvia una conversazione propria. Con `--dry-run` il comando stampa l'elenco e non scrive niente.

Una change request può ricevere un triage quando il suo `status` vale `open`, quindi non ne ha già uno, quando non ne ha uno in coda o in corso, e quando non ha modifiche non committate.

- **`<change-request>...`** indica le change request con il path o con il solo nome del file. Quando una di loro non può ricevere un triage, il comando si ferma senza scrivere nessun job
- **`--every-open`** comprende tutte le change request del progetto che possono ricevere un triage. Il comando stampa le change request aperte che esclude, con il motivo
- **`--every-project`** comprende le change request di tutti i progetti del registro, ed è il comando da eseguire di continuo senza l'umano (§L'accodamento ricorrente)

- **`--delegation`** è il file della delega, descritto in §La delega del triage
- **`--projects`** è il registro dei progetti, un file JSON con la chiave `projects`. Ogni triage può leggere i file di tutti i progetti del registro, ma non la loro storia di git
- **`--shared`** è la cartella `architecture/` con gli oggetti comuni a più progetti
- **`--user-file`** è il file con il modello e l'effort che l'utente ha scelto per ogni attività. Senza l'argomento, o senza il file, valgono i default dichiarati in `loom-activities.json`, cioè `claude-opus-5-6` a `medium`
- **`--project-settings`** è il path, dalla root di ogni progetto, del file JSON la cui chiave `permissionMode` contiene il permission mode delle conversazioni del progetto. Un'esecuzione entro la delega lavora con quel mode. Senza l'argomento, il file o la chiave vale `manual`, e lo stesso vale con `bypassPermissions`: con `manual` la conversazione non può scrivere, quindi si ferma e la change request aspetta l'umano
- **`--orchestrator-states`** è il path, dalla root di ogni progetto, della cartella con gli state degli orchestrator. Serve soltanto al giudizio che segue l'assegnazione di una Request (§Il giudizio dopo l'assegnazione), e il triage delle change request non lo usa. Il comando rifiuta un path assoluto o che contiene `..`
- **`--work-requests`** aggiunge le Request a quelle che `--every-open` e `--every-project` comprendono. Senza l'opzione i due comandi accodano le sole change request
- **`--shuttle-home`** è la cartella di stato dello shuttle. Senza l'argomento vale la variabile `LOOM_SHUTTLE_HOME`

**Ogni job contiene il path assoluto dello script che lo ha accodato**, quindi i triage usano il contratto della stessa versione del plugin.

Il job esegue `triage.py run`, che avvia una conversazione nel progetto della change request. Ogni turno passa a `claude` il modello e l'effort dell'attività `triage`. La conversazione legge soltanto: non ha server MCP, ogni comando che modifica qualcosa viene negato, e le regole `allow` dei settings del progetto non valgono. Il `CLAUDE.md` del progetto resta nel suo contesto.

**La proposta ha due output.** La conversazione scrive prima in chat il messaggio «Esame della change request», che contiene le evidenze, le alternative scartate, i dubbi e gli altri fatti trovati. Solo dopo restituisce la proposta, quindi un errore trovato durante l'esame viene corretto prima che il file esista. La sezione `## Proposal` della change request contiene ciò che serve a decidere e a eseguire: la sintesi, la soluzione e i testi da scrivere.

**La proposta riporta il tema e il momento**, che il comando scrive nel front matter:

| Field | Valori |
| --- | --- |
| `triage-theme` | `<progetto>/<feature>`, dove la feature è un file di `architecture/requirements/` di un progetto del registro, oppure `none` |
| `triage-when` | `now`, `before-launch <progetto>/<numero>`, `next-work` oppure `human-choice`. `before-launch` nomina uno o più work package aperti di una roadmap, separati da una virgola |

Il primo messaggio elenca i temi e i work package aperti che esistono in quel momento, e il contratto contiene le condizioni di ogni valore. Prima di scrivere la proposta il comando confronta i due valori con i file. Quando un valore non è ammesso, il comando ne invia il motivo alla conversazione, che corregge soltanto il tema e il momento, al massimo due volte. Se il valore resta errato, il job termina con exit code 1 e il file non cambia. I due field non vengono più aggiornati, nemmeno quando la roadmap cambia.

L'ultima riga dell'output del job riporta l'esito:

| Esito | Significato |
| --- | --- |
| `proposed` | la proposta è nella change request, che riceve lo `status` `proposed` e aspetta la risposta dell'umano |
| `applied` | la delega comprendeva l'archiviazione, l'esame non ha trovato altri fatti, e la change request è chiusa con `decided-by: delegate` |
| `delegated` | la delega comprende la soluzione: la proposta è nella change request, e un job nuovo la fa eseguire alla conversazione |
| `skipped` | lo `status` della change request non valeva più `open`, oppure il file aveva modifiche non committate |
| `discarded` | un'altra session ha modificato la change request durante il triage, e la proposta è stata scartata |
| `refused` | un hook ha rifiutato il commit anche dopo due correzioni del testo, e il file è quello di prima |

Dopo `proposed`, `applied` e `delegated` il comando esegue il push in ogni progetto, e la riga riporta se il commit è stato pubblicato. Un push rifiutato non viene forzato né ripetuto, e il job non fallisce, anche quando il progetto non ha un remote raggiungibile. Il push pubblica anche gli altri commit locali del branch.

Ogni commit contiene il solo file della change request. Dopo `discarded`, `refused` o un guasto la change request può essere accodata di nuovo.

## L'accodamento ricorrente

**`enqueue --every-project` può essere eseguito ogni pochi minuti senza l'umano.** Rispetto a `--every-open` ha due differenze:

- **esclude una change request il cui ultimo triage è terminato senza una proposta**, con qualunque stato, finché un commit non ne modifica il file, perché lo stesso errore si ripeterebbe a ogni passaggio. L'umano la accoda di nuovo con il suo nome o con `--every-open`
- **un progetto illeggibile non ferma gli altri**, e non cambia l'exit code

L'output contiene una riga per ogni change request e per ogni progetto illeggibile, e termina con il conteggio dei job:

```text
  blocking  <project>/<file>.md
  open      <project>/<file>.md
  left out  <project>/<file>.md: <motivo>
  unreadable  <project>: <errore>
triage enqueue: 2 jobs
```

La cartella della versione installata cambia a ogni aggiornamento del plugin, quindi un comando ricorrente la legge ogni volta da `installed_plugins.json`:

```bash
exec "$(jq -er '.plugins["loom-architect@lamemind"][0].installPath' ~/.claude/plugins/installed_plugins.json)/scripts/triage.py" enqueue --every-project "$@"
```

Dove il comando viene dichiarato come una lista di argomenti senza una shell, la riga è il terzo elemento dopo `bash` e `-c`. Il quarto elemento è un nome qualsiasi, che `bash` assegna a `$0`, e gli elementi successivi sono le altre opzioni di `enqueue`.

## L'esecuzione entro la delega

**Quando la delega comprende una soluzione con l'esito `correction` o `architecture-object`, `run` accoda subito dopo la proposta il job che la esegue.** Lo stesso vale per un `archive` il cui esame ha trovato altri fatti, cioè con `has_other_facts` uguale a `true`; ogni altro `archive` viene chiuso subito dal comando. Il job esegue `triage.py run-answer --decision delegate`, che riprende la conversazione di triage con il messaggio della delega stabilito dal contratto e con la riga che comprende la proposta. Il suo nome segue quelli delle risposte dell'umano e precede quelli dei triage. Il motivo per cui una soluzione non è delegata compare nell'output di `run`, dopo `not delegated:`.

La conversazione verifica di nuovo il fatto e la soluzione, la esegue, consegna come change request nuove gli altri fatti trovati e non ancora registrati, e chiude la change request con `decided-by: delegate` e senza `triage-review`. La change request resta `proposed` e aspetta l'umano, e il comando non riprova, in questi casi:

- la soluzione da eseguire è diversa da quella proposta, un test fallisce o un'azione viene negata: l'ultima riga vale `waiting`, e il motivo è nell'ultimo messaggio della conversazione
- il job termina per un guasto

Una change request che la conversazione chiude con un altro `decided-by`, o con `triage-review`, fa terminare il job con exit code 1, perché registrerebbe una risposta che l'umano non ha dato.

## La risposta dell'umano

Una change request con lo `status` `proposed` aspetta la risposta dell'umano. L'umano risponde con uno di questi comandi, eseguito a mano o da un'applicazione, oppure riprende la conversazione, il cui id si trova nel field `triage-session`.

```bash
loom-architect-plugin/scripts/triage.py answer --project <id> --projects <registry.json> --shuttle-home <shuttle-folder> \
  --decision approve|reject [--permission-mode <mode>] <change-request>
loom-architect-plugin/scripts/triage.py close --project <id> --projects <registry.json> --decision approve|leave <change-request>
```

- **`answer`** scrive nella lane `triage` il job che inoltra la decisione alla conversazione di triage. Con `approve` il job invia il messaggio di approvazione del contratto, e con `reject` il job chiede una soluzione diversa. Il nome del job precede i nomi dei triage, quindi la lane lo lancia per primo. Il job esegue `triage.py run-answer`, che riprende la conversazione per un turno, con il modello e l'effort con cui ha risposto e con il permission mode del progetto, `--permission-mode`, e nega ogni richiesta di permesso. `bypassPermissions` non è ammesso
- **`close`** chiude la change request senza la conversazione, con `decided-by: human`. L'umano sceglie `approve` per approvare una proposta con l'esito `archive`, e il comando scrive `triage-review: approved`. L'umano sceglie `leave` per non intervenire, e il comando scrive `triage-review: rejected`. Con `approve` l'outcome riporta, dopo la frase fissa, la sintesi della proposta. Il comando non verifica di nuovo il fatto

L'ultima riga dell'output di `run-answer` vale `closed` quando la conversazione ha chiuso la change request, e `waiting` quando si è fermata con una domanda o senza completare la soluzione, per esempio perché un file da modificare contiene una modifica non committata di un'altra session: in quel caso la change request resta `proposed`, e l'ultimo messaggio della conversazione compare nell'output. Dopo il turno `run-answer` esegue il push come `run`.

Exit code di `answer`: **0** job scritto · **2** argomenti non validi, oppure una change request che non è `proposed`, che non ha una conversazione o che ha già una risposta in coda o in corso. Exit code di `run-answer`: come `run`. Exit code di `close`: **0** change request chiusa · **1** un guasto, oppure un hook che ha rifiutato il commit, e il file è quello di prima · **2** argomenti non validi, oppure una change request che non può essere chiusa così.

Exit code di `enqueue`: **0** job scritti o elencati · **2** argomenti, registro o delega non validi. Exit code di `run`: **0** il job ha lavorato, con qualunque esito · **1** un guasto della conversazione o di git · **2** argomenti non validi · **143** job interrotto.

## Il triage delle Request

**Una Request è un'idea che l'umano ha depositato senza eseguirla**, cioè una riga di `architecture/architecture-work-requests.md`. **Il triage la assegna a una Vision del progetto, senza chiedere una conferma all'umano**, e non ne valuta la dimensione, l'utilità o la soluzione. Una Request viene indicata con `architecture/architecture-work-requests.md#RQ<n>`, e `enqueue`, `answer` e `close` accettano anche il solo `RQ<n>`.

```bash
loom-architect-plugin/scripts/triage.py enqueue <le opzioni di enqueue> --project <id> RQ3
loom-architect-plugin/scripts/triage.py enqueue <le opzioni di enqueue> --project <id> --every-open --work-requests
loom-architect-plugin/scripts/triage.py enqueue <le opzioni di enqueue> --earlier-proposals (--project <id> [RQ3...] | --every-project)
```

**L'accodamento comprende le Request soltanto su richiesta**: una Request indicata per nome viene sempre accodata, mentre `--every-open` e `--every-project` richiedono l'opzione `--work-requests`. Una Request può ricevere un triage quando la sua riga vale `open` ed è committata, e quando non ne ha già uno in coda o in corso. Con `--every-project` una Request il cui ultimo triage è terminato senza una Vision viene accodata di nuovo soltanto quando cambiano le sue parole: le altre righe, lo Stato e la data del commit non contano. Una Request aperta che resta esclusa compare nell'output con il motivo:

```text
  left out  <project>/architecture-work-requests.md#RQ<n>: <motivo>
```

### L'assegnazione

**La conversazione riceve soltanto le parole della Request, e il nome e lo scopo di ogni Vision del progetto.** Non ha strumenti, e nel suo contesto non arrivano né il `CLAUDE.md` del progetto né la sua storia. Sceglie una Vision, oppure ne propone una nuova quando nessuna riguarda la stessa area. Il modello e l'effort sono quelli dell'attività `triage`. Quando il progetto dichiara le proprie aree, la conversazione ne riceve anche il testo (§Le aree dichiarate da un progetto).

**Il comando scrive la scelta in un solo commit**, che contiene i soli file modificati:

- **la riga** passa a `taken`, e la cella Esito riceve il link alla Vision. La riga è la fonte dell'assegnazione
- **una Vision esistente** riceve la Request nel field `requests` e in `## Le Request`. Il suo status non cambia
- **una Vision nuova** è una `draft` con il numero successivo, il nome, lo scopo, la Request e la tabella dei punti vuota

L'ultima riga dell'output del job riporta l'esito:

| Esito | Significato |
| --- | --- |
| `assigned` | la Request ha una Vision, e la riga riporta se il commit è stato pubblicato |
| `refused` | un hook ha rifiutato il commit di una Vision nuova anche dopo due correzioni del testo, oppure il commit della sola riga. I file sono quelli di prima |
| `skipped` | la Request non poteva più ricevere una Vision |
| `discarded` | un'altra session ha modificato la riga della Request durante il triage |

**In due casi il file della Vision esistente non cambia**, il comando scrive la sola riga e ne riporta il motivo nell'output:

- la Vision contiene ancora dopo 30 secondi una modifica non committata di un'altra session, oppure non rispetta il formato
- un hook rifiuta per tre volte la frase sulla Request

**Quando le Vision o le aree del progetto cambiano durante la conversazione**, il comando ripete la scelta con i dati nuovi, al massimo due volte. Dopo la terza scelta superata il job termina con exit code 1, e la Request conserva il proprio stato. Lo stesso accade quando il file delle Request contiene ancora dopo 30 secondi una riga non committata.

**`--earlier-proposals` assegna le Request rimaste `proposed` con una proposta scritta prima delle Vision**, tranne quelle con l'esito `discard`. Nessun altro comando le assegna. L'opzione comprende anche una Request il cui ultimo triage è terminato senza una Vision, e la sezione della proposta resta nel file come materiale per chi progetta. Non si usa insieme a `--every-open` o a `--work-requests`.

### Il giudizio dopo l'assegnazione

**Il job che assegna una Vision a una Request ne accoda subito il giudizio** (§Il giudizio di una Request), senza che l'umano o un agente lo chieda. La regola vale per ogni esito `assigned`, anche quando il comando ha scritto la sola riga e quando il push viene rifiutato. Con ogni altro esito il giudizio non viene accodato.

Il job esegue `judge-request.py enqueue` dopo il commit e prima del push, e gli passa le opzioni che ha ricevuto: `--projects`, `--shared`, `--user-file`, `--project-settings` e `--orchestrator-states`. L'output riporta il nome del job del giudizio, prima dell'ultima riga:

```text
judgment of <project>·RQ<n> enqueued as <job>
```

**Un accodamento non riuscito non annulla l'assegnazione.** L'ultima riga vale comunque `assigned`, l'exit code è 0, e una riga precedente comincia con `judgment not enqueued:` e riporta il motivo:

- manca `--project-settings` oppure `--orchestrator-states`
- `judge-request.py` rifiuta la Request, per esempio perché i punti della sua Vision non si possono leggere
- la coda dello shuttle non è scrivibile

Nessun comando ripete l'accodamento, nemmeno quando il job viene interrotto prima di eseguirlo: in quel caso il giudizio parte su richiesta.

### Le aree dichiarate da un progetto

**Un progetto può dichiarare a quali aree appartengono le sue Request**, nel file `architecture/standards-library/request-routing.md`. I gruppi di Request non dipendono allora dal loro ordine di arrivo. Il file vale soltanto con lo status `approved`: con un altro status l'assegnazione procede come senza il file, e l'output del job riporta lo status trovato.

Il file contiene testo libero, per esempio le linee guida, e una sola tabella con queste colonne:

```markdown
| Area | Comprende | Non comprende | Vision |
| --- | --- | --- | --- |
| Ricerca | i filtri, l'ordine dei risultati, i suggerimenti | la scheda di un prodotto | [AV2](../architecture-visions/AV2-product-search.md) |
| Carrello | i prodotti scelti, le quantità, il totale | il pagamento | |
```

**La conversazione riceve l'intero testo senza il front matter**, che prevale sulle regole generali, insieme alle sole Vision che nessuna area elenca. Sceglie un'area. Soltanto quando nessuna area comprende la Request sceglie una di quelle Vision oppure ne propone una nuova, e in quel caso il file non cambia.

**Il comando ricava la Vision di un'area dall'id nella cella Vision**, e mai dal nome. Quando la cella è vuota crea la Vision, con il nome dell'area come titolo, e ne scrive il link nella cella nello stesso commit. Non modifica nessun'altra parte del file. Se un hook rifiuta il commit anche dopo due correzioni del testo, i file restano quelli di prima e l'esito è `refused`.

**Il job termina con exit code 1, senza scrivere niente, quando il file non può essere applicato.** Il controllo riguarda tutte le righe e precede la conversazione, tranne l'ultimo caso. L'output nomina il motivo:

- la tabella manca, compare più di una volta o non ha righe, oppure una riga non ha quattro celle. Una `|` dentro una cella va scritta `\|`
- un'area non ha un nome, si chiama `new` o ha per nome l'id di una Vision, come `AV3`
- due aree hanno lo stesso nome, anche con maiuscole o spazi diversi. Due aree possono invece indicare la stessa Vision
- una cella Vision non è vuota e non indica una sola Vision esistente del progetto
- la cella va compilata, e il file contiene ancora dopo 30 secondi una modifica non committata di un'altra session

La Request resta `open`. Dopo la correzione del file va accodata di nuovo per nome o con `--every-open`, perché `--every-project` la esclude finché le sue parole non cambiano.

**Il testo del file appartiene all'umano**, che ne chiede la creazione e ne approva ogni modifica. La skill `write-object` ne mostra il formato, insieme a quello di uno standard. In una chat di architettura l'agente:

- **propone una modifica** quando sposta una Request che il triage ha assegnato alla Vision sbagliata, se un testo diverso avrebbe evitato l'errore, e quando sviluppa una Vision che la tabella non elenca. Scrive la modifica e il suo ADR soltanto dopo il sì
- **aggiorna senza chiedere la sola cella Vision**, quando fonde, divide o elimina una Vision, nello stesso commit
- **non propone di creare il file** in un progetto che non lo ha

### La risposta a uno scarto

**Lo scarto è l'unica proposta su una Request che aspetta l'umano.** Il triage non propone uno scarto, che deriva dal giudizio di una Request (§Il giudizio di una Request): riconosce e registra la risposta a una sezione `## RQ<n>` con l'esito `discard`, nella forma di `formats/request-for-architecture-work.md`.

```bash
loom-architect-plugin/scripts/triage.py answer --project <id> --projects <registry.json> --shuttle-home <shuttle-folder> \
  --decision approve|reject RQ3
```

Il job aggiorna la riga senza una conversazione, rimuove la sezione della proposta e termina con `closed`:

- **con `approve`** la riga passa a `discarded`, e la cella Esito riceve il motivo scritto nella proposta
- **con `reject`** la riga torna `taken` nella sua Vision, oppure `open` quando non ne ha una, e la cella Esito riceve l'action `discard rejected <AAAA-MM-GG>`

**La cella Esito conserva le voci che contiene già**: ogni voce nuova viene aggiunta in fondo dopo « · », quindi il link alla Vision resta il primo.

### Le proposte scritte prima delle Vision

**Una proposta con un altro esito può ancora ricevere una risposta**, finché `--earlier-proposals` non assegna la Request. Con `answer` la conversazione di triage scrive gli oggetti dell'esito confermato, poi aggiorna la riga con `record`. L'ultima riga di `run-answer` vale `closed` quando la riga è conclusa, e `waiting` quando resta `proposed`.

```bash
loom-architect-plugin/scripts/triage.py record --status taken --link <path> architecture/architecture-work-requests.md#RQ<n>
loom-architect-plugin/scripts/triage.py record --status discarded --reason-file <file> architecture/architecture-work-requests.md#RQ<n>
loom-architect-plugin/scripts/triage.py close --project <id> --projects <registry.json> --decision leave RQ3
```

- **`record`** viene eseguito dalla cartella del progetto, scrive nella riga il link oppure il motivo, rimuove la sezione della proposta e committa il solo file. Il link è un path relativo ad `architecture/`, che può terminare con `#` e l'id di un requirement, e viene rifiutato quando l'oggetto non esiste o non si trova in una cartella `architecture/`. Con `--reason-file -` il motivo viene letto dallo standard input
- **`close --decision leave`** respinge la proposta senza la conversazione: la riga passa a `discarded` con il motivo «l'umano ha respinto la proposta». Questa risposta non è ammessa per uno scarto, a cui l'umano risponde con `answer`. `--decision approve` non è ammesso per una Request

Prima di scrivere, `record`, `close` e la risposta a uno scarto attendono fino a 30 secondi che le altre session committino le proprie righe.

Exit code di `record`: **0** riga conclusa · **1** un guasto, un oggetto che non esiste oppure un hook che ha rifiutato il commit, e il file è quello di prima · **2** argomenti non validi, oppure una Request che non è `proposed`.

## Il giudizio di una Request

**Il giudizio stabilisce se una Request è piccola, cioè se può essere realizzata senza l'umano, e ne scrive l'esito.** Riguarda una Request `taken`, quindi già assegnata a una Vision. Il triage lo accoda per ogni Request a cui assegna una Vision (§Il giudizio dopo l'assegnazione). In ogni altro caso viene richiesto dall'umano o da una chat, per esempio per una Request già giudicata o assegnata da un agente.

```bash
loom-architect-plugin/scripts/judge-request.py enqueue --project <id> --projects <registry.json> \
  --shared <architecture-folder> --shuttle-home <shuttle-folder> [--user-file <choices.json>] \
  --project-settings <settings-path> --orchestrator-states <states-path> RQ3
```

`--project-settings` e `--orchestrator-states` servono al lavoro che il giudizio accoda (§Il lavoro su una Request piccola).

`enqueue` scrive un job nella lane `triage`, che in ogni repo esegue un job alla volta, perché il giudizio e il triage scrivono gli stessi file. Il comando termina con exit code 2, con il motivo e senza scrivere niente, quando la Request:

- non è `taken`, oppure è già approvata
- ha già un giudizio in coda o in corso
- non ha una Vision, oppure ne ha una i cui punti non si possono leggere
- ha una modifica non committata

Una Request già giudicata può ricevere un giudizio nuovo, che sostituisce il precedente. Un punto aperto che nomina la Request in «Serve a» impedisce al giudizio nuovo di trovarla piccola, finché qualcuno non lo copre.

### Le due conversazioni

**Il vision architect esamina la Request, e un lettore cieco giudica il testo che ne risulta.** Entrambi lavorano in sola lettura, con le attività `request-judgment` e `blind-reader` di `loom-activities.json`, oppure con il modello e l'effort scelti in `--user-file`.

- **`judgment/vision-architect-contract.md`** è il contratto del vision architect, che riceve la Request, la sua Vision e i punti aperti del progetto. Restituisce il requirement con la verifica, gli oggetti che il lavoro cambia, le scelte che spettano all'umano e i punti, oppure propone di scartare la Request
- **`judgment/blind-reader-contract.md`** è il contratto del lettore cieco, che riceve il testo proposto e i path dei progetti. Il lettore non riceve la Request, la Vision o l'esame dell'architect, e non può leggere i file delle Request. Indica come `blocking` ogni punto in cui due lettori prenderebbero strade diverse, con un lavoro da rifare

**Con punti `blocking` l'architect corregge il testo una volta sola**, e un lettore nuovo legge il testo corretto. Prima di ogni lettura il comando prova il testo con gli hook del repo, e l'architect ne corregge la forma al massimo due volte.

**Il contratto del lettore è stato provato con un modello vero**, su testi di cui l'esito era noto. Una modifica del contratto richiede di ripetere la prova.

### Le cinque condizioni

**Una Request è piccola soltanto quando tutte le condizioni sono vere.** L'architect dichiara i fatti, e il comando ne ricava le condizioni:

| Condizione | Come viene controllata |
| --- | --- |
| diventa un solo requirement | il comando conta i requirement proposti |
| non contiene una scelta aperta | l'elenco delle scelte dell'umano è vuoto |
| non cambia un altro oggetto di `architecture/` | il comando confronta il tipo e il path di ogni oggetto dichiarato. Non contano lo stato di un requirement, la cella Task e l'aggiornamento di un viewpoint |
| non dipende da un punto aperto | il comando legge i punti di tutte le Vision del registro, prima della lettura e di nuovo prima di scrivere |
| il lettore cieco non trova punti `blocking` | il comando conta i punti dell'ultima lettura |

Il lettore viene avviato soltanto quando le altre quattro condizioni sono vere.

### L'esito

L'ultima riga dell'output del job riporta l'esito:

| Esito | Significato |
| --- | --- |
| `approved` | la Request è piccola. Il requirement è nel progetto che descrive la feature, la cella Esito riporta `approve <AAAA-MM-GG>, regola di ADR94`, e il lavoro è accodato in quel progetto |
| `not-small` | la Request resta `taken`. La sua sezione riporta le condizioni false, e la Vision riceve i punti ancora senza risposta |
| `discard-proposed` | la Request è inutile o già soddisfatta: la riga passa a `proposed`, e lo scarto aspetta la risposta dell'umano |
| `refused` | un hook ha rifiutato i testi anche dopo le correzioni, e i file sono quelli di prima |
| `changed` | la riga o la sezione della Request è cambiata durante il giudizio, e il comando non ha scritto niente |
| `skipped` | la Request non può più essere giudicata, e nessuna conversazione è stata avviata |

- **il requirement, l'approvazione e il job esistono insieme oppure non esiste nessuno dei tre**: dopo un guasto il comando annulla i propri commit con commit nuovi
- **i file vengono scritti alla fine**, quando nessuno contiene una modifica non committata di un'altra session. Il comando attende fino a 10 minuti, poi termina con exit code 1 senza scrivere
- **un file della feature che non esiste** viene creato con lo status `approved`, che deriva dalla stessa regola dell'approvazione. Un file esistente conserva il proprio status
- **un punto già presente in una Vision** riceve la Request in «Serve a», e non viene scritto una seconda volta
- **un punto nuovo a cui il requirement proposto risponde** viene scritto soltanto quando la Request è piccola, con il link al requirement. Negli altri casi il requirement non esiste, e il punto aperto renderebbe non piccola la Request in ogni giudizio successivo

Il blocco `### Giudizio` nella sezione della Request è descritto in `formats/request-for-architecture-work.md`.

Exit code di `run`: **0** il job ha lavorato, con qualunque esito · **1** un guasto di una conversazione, di git o di un file · **2** argomenti non validi · **143** job interrotto. Exit code di `enqueue`: **0** job scritto · **2** niente è stato scritto.

## Il lavoro su una Request piccola

**Un job realizza il requirement di una Request approvata, dal codice alla versione pubblicata, e chiude la Request senza l'umano.** Il giudizio accoda il primo job, e un comando ricorrente accoda quelli successivi.

```bash
loom-architect-plugin/scripts/deliver-request.py enqueue --projects <registry.json> --project-settings <settings-path> \
  --orchestrator-states <states-path> --shuttle-home <shuttle-folder> [--user-file <choices.json>] [--dry-run] \
  (--project <id> RQ<n> | --every-project)
loom-architect-plugin/scripts/deliver-request.py reject --project <id> --projects <registry.json> \
  --shuttle-home <shuttle-folder> --words-file <file> RQ<n>
```

- **`--project-settings`** è il path, dalla root di ogni progetto, del file JSON la cui chiave `permissionMode` contiene il permission mode. Il lavoro richiede `auto`, perché con gli altri mode un comando che scrive aspetterebbe un permesso
- **`--orchestrator-states`** è il path, dalla root di ogni progetto, della cartella con gli state degli orchestrator
- **`--user-file`** è il file con il modello e l'effort che l'utente ha scelto per l'attività `request-delivery`

### Il job

Il job lavora nel progetto del requirement, nella lane `default` dello shuttle, ed esegue `deliver-request.py run`:

1. **controlla gli orchestrator.** Il job non parte finché un orchestrator ha lavoro aperto nel progetto, cioè finché il suo state è aperto, la sua conversazione è viva e il suo perimetro non è concluso. Vale anche per un orchestrator di un altro progetto che ha fra i membri una task di questo
2. **avvia una conversazione**, che riceve il requirement e segue le regole del progetto. La conversazione scrive il codice e i test nella cartella che usano le altre session, e non committa niente
3. **fa consegnare la stessa conversazione** quando ogni test è verde: il commit, il push e la pubblicazione che le regole del progetto ammettono. Poi verifica su git i commit, il push e il tag. Non ripete i test
4. **scrive la chiusura**: il requirement passa a `soddisfatto`, con la prova e le scelte di chi lo ha realizzato, e la riga della Request passa a `closed` con l'action `delivered <AAAA-MM-GG>`

L'ultima riga dell'output riporta l'esito:

| Esito | Significato |
| --- | --- |
| `delivered` | la Request è chiusa, e la riga nomina il requirement e la versione |
| `waiting` | un orchestrator ha lavoro aperto nel progetto, e nessun file è cambiato |
| `withdrawn` | il requirement non basta, oppure le regole del progetto riservano la consegna all'umano. La Request perde l'approvazione, resta `taken`, e la sua Vision riceve i punti |
| `failed` | il lavoro non è consegnato, per esempio per un test rosso o una pubblicazione non riuscita. Dopo il secondo job la riga nomina la change request bloccante |
| `changed` | la Request ha perso l'approvazione durante il lavoro |
| `skipped` | la Request non può più essere realizzata, e nessuna conversazione è stata avviata |

**Dopo ogni esito diverso dalla consegna il comando annulla le modifiche non committate della conversazione**, e le salva come patch nella cartella dell'esecuzione. Un file che un'altra session ha modificato nel frattempo non viene annullato, e compare nell'output.

**Un arresto con SIGKILL non permette l'annullamento.** Le modifiche restano nella cartella condivisa, e il job successivo le considera di un'altra session.

### Il secondo job

**Dopo un job fallito ne parte un altro, almeno un'ora dopo**, che comincia dal primo passo mancante e non ripete ciò che è già pubblicato. Il file `delivery.json` nella cartella dell'esecuzione registra i passi riusciti. Quando fallisce anche il secondo, il comando scrive una change request bloccante nel progetto del requirement, e nessun altro job parte da solo per quella Request. In un progetto senza il permission mode `auto` la change request viene scritta dopo il primo job.

**Chi esegue la decisione sulla change request rilancia il lavoro** con `enqueue --project <id> RQ<n>`, che riparte dal primo job, oppure rinuncia all'approvazione con `reject`.

### L'accodamento dei lavori approvati

**`enqueue --every-project` può essere eseguito ogni minuto senza l'umano**, come `triage.py enqueue --every-project` (§L'accodamento ricorrente). Accoda il job di ogni Request approvata il cui lavoro non è in coda, in corso o consegnato. Una Request che non riceve un job compare nell'output con il motivo, per esempio un orchestrator aperto o una change request in attesa di decisione:

```text
  <project>·RQ<n>: job 1 of 2
  left out  <project>·RQ<n>: <motivo>
  unreadable  <project>: <errore>
deliver-request enqueue: 1 jobs
```

### La respinta dell'umano

**L'umano può respingere una Request piccola dopo la consegna, oppure rinunciarvi dopo l'approvazione.** Una chat esegue `reject` con le sue parole, in un file oppure, con `--words-file -`, nello standard input. La riga torna `taken` nella sua Vision con l'action `rejected <AAAA-MM-GG>`, e il requirement torna `non soddisfatto` con quelle parole. Il codice resta com'è fino al lavoro successivo, e nessun giudizio parte da solo. Il comando rifiuta una Request il cui job è in corso.

Exit code di `run`: **0** il job ha lavorato, con qualunque esito · **1** un guasto di una conversazione, di git o di un file, che per la Request conta come un job fallito · **2** argomenti non validi · **143** job interrotto. Exit code di `enqueue`: **0** job scritti o elencati, anche nessuno · **2** niente è stato scritto. Exit code di `reject`: **0** Request respinta · **1** un guasto, oppure un hook che ha rifiutato le parole, e i file sono quelli di prima · **2** argomenti non validi, oppure una Request che non può essere respinta.

## La delega del triage

```bash
loom-architect-plugin/scripts/check-delegation.py validate <delegation-file> --projects <registry.json>
loom-architect-plugin/scripts/check-delegation.py decide <delegation-file> --projects <registry.json> --project <id> \
  --outcome <outcome> [--blocking] [--reserved-action <id>]...
```

La delega è un file markdown dell'umano, che si trova fuori dal plugin e contiene la lista dei tipi di caso e la tabella degli esiti delegati, con una riga per territorio:

```markdown
| Territory | Outcomes |
| --- | --- |
| `all` | archive, correction, architecture-object |
| `project:<id>` |  |
```

- **il territorio** vale `all` oppure `project:<id>`, con un id del registro. La riga di un progetto prevale su `all`, e una riga senza esiti esclude il progetto
- **gli esiti** ammessi sono `archive`, `correction` e `architecture-object`

Con `decide` lo script termina con exit code 0 soltanto quando la delega permette al triage di applicare la soluzione senza l'umano: la riga che vale per il progetto contiene l'esito, la soluzione non comprende azioni riservate all'umano e la change request non è bloccante. Il tipo di caso e la confidenza non decidono. Con `validate` controlla il solo formato.

Exit code: **0** soluzione delegata, o file valido · **1** soluzione non delegata · **2** argomenti o delega non validi. Una delega con una riga sbagliata non delega niente.

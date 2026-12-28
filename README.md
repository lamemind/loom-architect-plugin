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
- **la skill `state-analysis`**, che l'umano invoca in ogni momento dal progetto con gli oggetti comuni: legge l'elenco di ciò che aspetta l'umano (§Ciò che aspetta l'umano), le task, le roadmap, le change request e le Request non ancora esaminate, e ciò che è previsto in `architecture/` e non ha ancora una task, per i progetti del registro, e propone al massimo sette cose da fare. Il suo output è un testo, e l'ordine dell'elenco non cambia. Conserva l'ultimo elenco letto, il journal e la soglia di attenzione in `.state-analysis/`, fuori da git
- **l'hook `hooks/inject-index.sh`**, che inietta l'indice di `architecture/` all'avvio di ogni session
- **il contratto del triage**, `triage/triage-contract.md`, che la conversazione di triage riceve nel primo messaggio: come esamina una change request oppure una Request, gli esiti ammessi per ciascuna, le azioni riservate all'umano, il tema e il momento, i due output della proposta, e come esegue la risposta dell'umano oppure la proposta che la delega comprende
- **lo script `scripts/triage.py`**, che accoda il triage delle change request indicate o di tutte quelle aperte di un progetto, avvia una conversazione per ciascuna e ne scrive la proposta nella change request, poi fa eseguire alla conversazione le soluzioni che la delega comprende, le inoltra la risposta dell'umano oppure chiude la change request senza la conversazione. Lo script esamina allo stesso modo anche le Request (§Il triage delle Request)
- **lo script `scripts/awaiting-human.py`**, che stampa in JSON, già ordinato, ciò che aspetta l'umano in tutti i progetti del registro
- **i testi della preparazione**, in `preparation/`: il contratto della conversazione che divide in task un work package confermato, le istruzioni della conversazione che giudica le domande, e la nota che riceve ogni preflight
- **lo script `scripts/prepare.py`**, che accoda ed esegue la preparazione di un work package
- **lo script `scripts/check-delegation.py`**, che confronta la soluzione di un triage con la delega dell'umano

Il formato di una change request non appartiene a questo plugin: si trova nel plugin `loom-feedback`.

## I tipi di oggetto

```bash
loom-architect-plugin/scripts/framework.py types
loom-architect-plugin/scripts/framework.py format <type>
loom-architect-plugin/scripts/framework.py index
```

**`togaf-framework.json` è l'unico elenco dei tipi**, e la skill lo legge attraverso lo script. Un tipo nuovo richiede una riga nel framework, un file in `formats/` e la pubblicazione di una versione. Un passaggio fra due oggetti viene stampato solo quando entrambi i tipi sono abilitati, e un tipo non abilitato indica che cosa usare al suo posto.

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

**L'umano dichiara una chat di architettura con `/loom-architect:architecture [tema]`, all'inizio o a metà della chat.** Il comando funziona in ogni client di Claude Code, e solo l'umano può invocarlo. La dichiarazione vale come direttiva a scrivere in `architecture/` fino alla fine della chat, in questo progetto e negli altri progetti del registro che il tema tocca. La skill contiene le fasi, dallo stato attuale ai work package della roadmap, la domanda con cui l'umano sceglie se preparare subito un work package confermato, e il controllo prima di concludere.

## Ciò che aspetta l'umano

```bash
loom-architect-plugin/scripts/awaiting-human.py [--projects <registry.json>] [--shuttle-home <shuttle-folder>]
```

**Il comando stampa in un elenco solo ciò che aspetta l'umano in tutti i progetti del registro.** Legge soltanto file, non avvia nessun modello e non modifica niente. L'elenco contiene:

- le domande della sezione `## Awaiting Answer` dei task file
- le change request e le Request con una proposta, cioè con lo stato `proposed`
- i draft e le open question aperte
- il kill switch dello shuttle, quando è presente

Senza `--projects` il comando cerca il registro nella cartella di Claude Code. Senza `--shuttle-home` vale la variabile `LOOM_SHUTTLE_HOME`, e senza la variabile la cartella `shuttle` accanto al registro.

L'output ha la forma `{"entries": [...], "unreadable": [...]}`. Ogni voce ha questi field, che valgono `null` quando l'oggetto non contiene il dato:

| Field | Contenuto |
| --- | --- |
| `kind` | `task-question`, `change-request`, `request`, `open-question`, `draft` oppure `kill-switch` |
| `project`, `path` | l'id del progetto e il file, dalla root del progetto. Per il kill switch `project` vale `null` e il path è assoluto |
| `object_id`, `question_id` | l'id dell'oggetto, e quello della domanda dentro la sua task |
| `question` | che cosa viene chiesto: la domanda, il titolo dell'oggetto, le parole della Request oppure il motivo del kill switch. Un draft aspetta l'approvazione |
| `recommendation` | la raccomandazione della domanda, l'esito e la sintesi della proposta, oppure il default della open question |
| `stops_work`, `blocks` | se la voce ferma un lavoro, e quale |
| `moment` | il momento che il triage ha assegnato alla proposta |
| `waiting_since` | da quando la voce aspetta: la data della domanda, dell'ultima proposta, dell'oggetto o del kill switch |
| `chat` | l'id della chat da riprendere |

**Una voce ferma un lavoro** quando è la domanda di una task, una change request bloccante, un draft o una open question che la riga di un work package aperto di una roadmap nomina, oppure il kill switch. La riga nomina un oggetto con il link al suo file o con l'id numerato, per esempio `OQ7`. Il momento `now` da solo non ferma un lavoro.

**L'ordine è**: ciò che ferma un lavoro, le voci `now`, quelle `before-launch`, poi le altre. In ogni gruppo viene prima la voce che aspetta da più tempo.

**Una voce non compare** in questi casi, e ricompare da sola se il job o il turno termina senza una risposta:

- la risposta a una proposta è nella coda dello shuttle o in esecuzione
- la chat di una domanda o di una proposta ha un turno in corso
- la chat che gestisce quella di una domanda ha un turno in corso
- la domanda di una task nomina una change request bloccante che è già nell'elenco

Il comando riconosce un turno in corso dai processi di Linux. Sugli altri sistemi ogni chat risulta ferma, e la voce compare anche durante il turno.

**`unreadable` contiene i file che il comando non ha potuto leggere**, con il motivo. Quando non è vuoto, l'elenco può essere incompleto.

Exit code: **0** elenco stampato, anche incompleto · **1** registro illeggibile · **2** argomenti non validi.

## La preparazione di un work package

**La preparazione divide in task un work package confermato nella roadmap, senza l'umano, e fa eseguire il preflight di ogni task.** Lavorano due conversazioni, e ciascuna riceve il proprio testo nel primo messaggio:

- **`preparation/preparation-contract.md`** è il contratto della conversazione che scrive le task: gli ingressi, il testo di una task, le scelte che mancano, le conseguenze di ogni tipo di domanda e il segnale di blocco. La conversazione crea le task con il plugin `loom-works`, e consegna le change request con il plugin `loom-feedback`
- **`preparation/preparation-judgment.md`** contiene le istruzioni della conversazione che giudica le domande, in sola lettura. Per ogni domanda stabilisce se la risposta cambia un oggetto di `architecture/`, e se vincola più task o più progetti. Il testo non rivela le conseguenze del verdetto, che lo influenzerebbero

- **`preparation/preflight-note.md`** è la nota che ogni preflight riceve in coda al proprio comando: nessuno legge la chat mentre lavora, e il testo finale comincia con la riga che fa comparire la chat fra quelle che aspettano l'umano

La conferma di un record della roadmap vale come direttiva a compilare la sola cella Task dei suoi requirement.

**L'umano avvia ogni preparazione.** Alla conferma di una riga la skill `architecture` verifica con `--dry-run` che il work package si possa preparare, chiede se prepararlo subito, e accoda il job soltanto dopo il sì. Una riga rimandata si prepara più tardi con lo stesso comando:

```bash
loom-architect-plugin/scripts/prepare.py enqueue --projects <registry.json> \
  --project-settings .claude/loom-works.json --session-links .claude/loom/session-tasks.jsonl \
  --preflight-launcher loom-deck-headless --shuttle-home <shuttle-folder> \
  [--user-file <choices.json>] [--tasks-folder tasks] [--dry-run] <project>/<number>
```

**Un work package viene indicato con il progetto della roadmap e con il numero d'ordine della riga**, per esempio `factory/10`. Il comando scrive un job nella lane `default` dello shuttle, che lavora nel progetto dei requirement, e termina con exit code 2, con il motivo e senza scrivere niente, in questi casi:

- la riga non è fra i work package aperti, non nomina nessun requirement, oppure ne nomina in più progetti o uno che non esiste
- la preparazione dello stesso work package è già in coda o in corso
- il progetto non ha il permission mode `auto`, con cui la preparazione può scrivere senza l'umano, oppure non ha la lista delle task
- i file dei requirement contengono modifiche non committate

Il job esegue `prepare.py run`. Il modello e l'effort sono quelli delle attività `preparation` e `preparation-judgment` di `loom-activities.json`, oppure quelli scelti in `--user-file`. I preflight vengono lanciati uno alla volta da `--preflight-launcher`, e il comando registra in `--session-links` che la preparazione ne è il gestore: una chat senza un gestore non comparirebbe fra quelle che aspettano l'umano. Una nuova preparazione dello stesso work package toglie il gestore ai preflight della precedente che riguardano le stesse task.

L'ultima riga dell'output riporta l'esito, le task, e il numero delle domande di architettura, di quelle bloccanti e di quelle dubbie:

```text
prepared  <project>/<number>  tasks: T5, T6  architecture questions: 2  blocking: 0  doubtful: 1
```

| Esito | Significato |
| --- | --- |
| `prepared` | ogni requirement ha una task, e ogni preflight è terminato, con le sue domande o senza |
| `blocked` | almeno una domanda blocca il work package, e la riga nomina le change request che la contengono |
| `incomplete` | un requirement non ha una task, oppure un preflight è fallito o si è fermato senza una domanda |
| `skipped` | la riga non può più essere preparata, per uno dei motivi elencati sopra |

La riga nomina anche i file di `architecture/` cambiati durante il lavoro e che la preparazione non può modificare. Il comando non sa chi li ha cambiati, perché altre session lavorano nello stesso progetto.

Exit code di `run`: **0** il job ha lavorato, con qualunque esito · **1** guasto di una conversazione, di un preflight o di un file · **2** argomenti non validi · **143** arresto con SIGTERM, che termina anche il preflight in corso.

## Il triage delle change request

```bash
loom-architect-plugin/scripts/triage.py enqueue --delegation <delegation-file> \
  --projects <registry.json> --shared <architecture-folder> --shuttle-home <shuttle-folder> \
  [--user-file <choices.json>] [--project-settings <path>] [--work-requests] [--dry-run] \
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

Una change request con lo `status` `proposed` aspetta la risposta dell'umano. L'umano risponde dal dettaglio della change request in cockpit, che lancia uno di questi comandi, oppure riprende la conversazione, il cui id si trova nel field `triage-session`.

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

**Una Request è un'idea che l'umano ha depositato senza eseguirla**, cioè una riga di `architecture/architecture-work-requests.md`. Gli stessi comandi la esaminano, ne propongono l'esito e ne registrano la risposta. Una Request viene indicata con `architecture/architecture-work-requests.md#RQ<n>`, e `enqueue`, `answer` e `close` accettano anche il solo `RQ<n>`.

```bash
loom-architect-plugin/scripts/triage.py enqueue <le opzioni di enqueue> --project <id> RQ3
loom-architect-plugin/scripts/triage.py enqueue <le opzioni di enqueue> --project <id> --every-open --work-requests
loom-architect-plugin/scripts/triage.py answer --project <id> --projects <registry.json> --shuttle-home <shuttle-folder> \
  --decision approve|reject [--permission-mode <mode>] RQ3
loom-architect-plugin/scripts/triage.py close --project <id> --projects <registry.json> --decision leave RQ3
```

**L'accodamento comprende le Request soltanto su richiesta**: una Request indicata per nome viene sempre accodata, mentre `--every-open` e `--every-project` richiedono l'opzione `--work-requests`. Una Request può ricevere un triage quando la sua riga vale `open` ed è committata, e quando non ne ha già uno in coda o in corso. Con `--every-project` una Request il cui ultimo triage è terminato senza una proposta viene accodata di nuovo soltanto quando cambiano le sue parole: le altre righe, lo Stato e la data del commit non contano. Una Request aperta che resta esclusa compare nell'output con il motivo:

```text
  left out  <project>/architecture-work-requests.md#RQ<n>: <motivo>
```

**L'esito proposto è uno fra `absorb`, `requirement`, `vision`, `question`, `decision` e `discard`, e nessuno crea una task.** Le condizioni di ogni esito, e ciò che la conversazione scrive dopo la conferma, sono nel contratto del triage. Il comando scrive l'esito, il tema, il momento e la soluzione in una sezione `## RQ<n>` sotto la tabella, con la forma di `formats/request-for-architecture-work.md`, e porta la riga a `proposed`. Rispetto a una change request ci sono tre differenze:

- **la proposta aspetta sempre l'umano**, con qualunque delega, quindi `run` non termina mai con `applied` o `delegated`
- **il file contiene anche le altre Request**, quindi il comando modifica soltanto la riga e la sezione della Request esaminata, e `discarded` riguarda una modifica di quelle sole parti
- **prima di scrivere, il comando attende fino a 30 secondi** che le altre session committino le proprie righe. Se una riga resta non committata, il job termina con exit code 1 e la proposta non viene scritta. La stessa attesa vale per `record` e per `close`

**L'umano risponde con `answer` oppure con `close --decision leave`.** Con `answer` la conversazione scrive gli oggetti dell'esito confermato, poi aggiorna la riga con il sottocomando `record`, che il primo messaggio le ha indicato. L'ultima riga di `run-answer` vale `closed` quando la riga è conclusa, e `waiting` quando resta `proposed`.

```bash
loom-architect-plugin/scripts/triage.py record --status taken --link <path> architecture/architecture-work-requests.md#RQ<n>
loom-architect-plugin/scripts/triage.py record --status discarded --reason-file <file> architecture/architecture-work-requests.md#RQ<n>
```

- **`record`** viene eseguito dalla cartella del progetto, scrive nella riga il link oppure il motivo, rimuove la sezione della proposta e committa il solo file. Il link è un path relativo ad `architecture/`, che può terminare con `#` e l'id di un requirement, e viene rifiutato quando l'oggetto non esiste o non si trova in una cartella `architecture/`. Con `--reason-file -` il motivo viene letto dallo standard input
- **`close --decision leave`** respinge la proposta senza la conversazione: la riga passa a `discarded` con il motivo «l'umano ha respinto la proposta». Questa risposta non è ammessa quando l'esito proposto è già `discard`, perché l'umano conferma lo scarto oppure scrive che cosa vuole. `--decision approve` non è ammesso per una Request

Exit code di `record`: **0** riga conclusa · **1** un guasto, un oggetto che non esiste oppure un hook che ha rifiutato il commit, e il file è quello di prima · **2** argomenti non validi, oppure una Request che non è `proposed`.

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

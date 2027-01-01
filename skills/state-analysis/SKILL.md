---
name: state-analysis
description: Analizza lo stato del lavoro di tutti i progetti, visto dall'architettura, e propone al massimo sette cose da decidere, approvare, usare, lanciare o collocare. Si usa in ogni momento, anche più volte al giorno, dopo la chiusura di un lavoro o l'aggiornamento di un oggetto di architecture/.
argument-hint: "[progetti sopra la soglia di attenzione, in ordine e separati da virgole]"
disable-model-invocation: true
allowed-tools: Bash, Read, Grep, Glob, Write, Edit
---

# L'analisi dello stato

L'umano vuole sapere che cosa conviene fare adesso. **Scrivi al massimo sette proposte, già verificate, che l'umano può accettare senza aprire un file.** Poche proposte giuste valgono più di sette: un elenco lungo è il fallimento di questa analisi.

**Che cosa proponi dipende dallo stato dell'architettura.** Un draft o una decision mancante che ferma un lavoro viene prima di ogni altra cosa. Quando i work package sono pronti, proponi di avviarli. Quando mancano gli uni e gli altri, proponi un'architettura nuova da cominciare, a partire da ciò che l'umano vuole già e che manca.

**Ciò che aspetta una risposta dell'umano si trova in un elenco solo, che uno script costruisce e ordina.** L'analisi legge quell'elenco e vi aggiunge un consiglio: riconosce le voci con la stessa risposta, le collega alla roadmap e propone da dove cominciare. Il suo output è un testo, e l'ordine dell'elenco non cambia: le sette proposte seguono l'ordine di §2, che vale soltanto per loro.

La skill si usa dal progetto che contiene gli oggetti comuni a più progetti. Fino alla risposta dell'umano non modificare nessun file, tranne quelli in `.state-analysis/`, nella root del progetto. Se la cartella non esiste, creala con un `.gitignore` che contiene `*`.

Progetti indicati dall'umano: `$ARGUMENTS`

## 1. Raccogli

Se l'umano ha indicato dei progetti, scrivi i loro id in `.state-analysis/attention.txt`, su una riga e separati da virgole: sono i progetti sopra la soglia di attenzione, nel loro ordine. Altrimenti vale il file com'è, e senza il file tutti i progetti sono sopra la soglia.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/awaiting-human.py" --work-packages > .state-analysis/awaiting-human.json
python3 "${CLAUDE_PLUGIN_ROOT}/skills/state-analysis/collect_state.py" --above "$(cat .state-analysis/attention.txt 2>/dev/null)"
```

**Il primo comando scrive l'elenco di ciò che aspetta l'umano**, in tutti i progetti e già in ordine. Leggi tutte le voci, in più parti se l'elenco è lungo: gli ultimi tre punti dicono che cosa puoi abbreviare. `entries` contiene una voce per ogni domanda di una task, change request e Request con una proposta, draft, open question aperta, per ogni work package che aspetta l'umano, e per il kill switch dello shuttle:

- **`stops_work`** vale `true` quando la voce ferma un lavoro, e `blocks` dice quale. Di un progetto sotto la soglia considera soltanto queste voci
- **`question` e `recommendation`** sono copiate dall'oggetto, che si trova in `path`, dalla root di `project`. `waiting_since` dice da quando la voce aspetta, e `chat` è l'id della chat da riprendere
- **una voce `work-package`** riporta in `state` che cosa aspetta: con `to-use` il lavoro è finito e l'umano ne usa il risultato, con `decide` il lavoro si è fermato e l'umano sceglie come prosegue. `assessment` contiene l'ultimo esito con il suo testo, e `answers` le risposte ammesse
- **una domanda che manca dall'elenco non va cercata nelle chat**: l'elenco esclude quelle con una risposta in arrivo e quelle di cui si occupa ancora un agente
- **`unreadable`** contiene i file che il comando non ha potuto leggere. Se non è vuoto l'elenco è incompleto, e l'analisi lo dichiara (§4). Se il comando fallisce l'elenco manca del tutto: prosegui con il resto, e dichiara anche questo
- **le voci con `stops_work` si leggono per intero**, in ogni progetto
- **delle altre voci puoi abbreviare soltanto `recommendation`**, alla fine di una frase e conservando almeno la prima. `question` si legge per intero
- **prima di riunire più voci in una proposta sola** rileggi per intero le loro raccomandazioni: una differenza può trovarsi nella parte abbreviata

**Il secondo comando stampa il lavoro aperto.** Per ogni task riporta la posizione: `running`, `roadmap …`, `blocked by …` oppure `unplaced`, cioè da collocare. Le change request e le Request che stampa, `CR` e `RQ`, aspettano ancora il triage, e quindi mancano dall'elenco. Dei progetti sotto la soglia stampa solo i numeri, le change request che bloccano un lavoro, le Request e le Vision.

Una riga `VISION` riporta una Vision con Request in attesa, cioè Request che il triage le ha assegnato e che nessun requirement realizza ancora: la data della più vecchia, i loro id e il nome della Vision. In ogni progetto la prima riga è quella che aspetta da più tempo.

Una riga `GAP` riporta ciò che è già previsto in `architecture/`, che manca e che non ha una task: un increment `target` di una Business Capability, una riga di un Capability Assessment con Voluto `sì`, un requirement non soddisfatto, in parte o rinviato. Lo script esclude i requirement elencati nella sezione «I requirement in draft» del loro file: una chat di architettura ci lavora già, oppure l'umano li ha sospesi.

Leggi poi `architecture/roadmap.md`, la roadmap di ogni altro progetto sopra la soglia che ne ha una, e `.state-analysis/journal.md`, che contiene le analisi precedenti con le risposte dell'umano.

## 2. Scegli i candidati

Scegli al massimo dodici candidati, in quest'ordine:

1. ciò che ferma un work package aperto della roadmap: le voci con `stops_work` che riguardano il work package o una sua task. Lo script riconosce un draft o una open question soltanto quando la riga del work package li nomina, quindi cerca anche negli oggetti che la riga nomina ciò che il work package aspetta
2. ciò che ferma un altro lavoro, anche in un progetto sotto la soglia: le altre voci con `stops_work`, e una change request bloccante non ancora esaminata
3. una scelta con una scadenza, per esempio una open question da decidere prima di un preflight, o una finestra fra due task che modificano gli stessi file
4. un work package `to-use`: senza la risposta dell'umano resta nella roadmap
5. il work package aperto che viene dopo nella roadmap, e un work package in attesa la cui condizione si è verificata
6. almeno una task `unplaced`, se ne esistono
7. almeno una `VISION`, se ne esistono: quella che aspetta da più tempo, quando nessuna riguarda un altro candidato
8. un `GAP`, quando nessun work package è pronto da avviare

- **una decisione che richiede un approfondimento** diventa la proposta di una chat di architettura dedicata, e non una scelta da fare al volo
- **una decisione che chiude più oggetti è una proposta sola**, e viene prima di una decisione che ne chiude uno. Cerca le voci dell'elenco che hanno la stessa risposta
- **le domande della stessa chat sono una proposta sola**, perché l'umano risponde a tutte insieme
- **un work package `to-use`** diventa una proposta con il verbo Usa, che dice come usare il risultato e riporta ciò che il testo dell'esito elenca dopo «Da provare». Le risposte sono «Funziona» e «Non funziona», e la seconda richiede il motivo. Non dedurre la risposta da ciò che l'umano ha fatto
- **un work package `decide`** ha il verbo Decidi, e riporta il motivo dell'arresto con le tre risposte: «Riprova», «Accetta così» e «Ferma il lavoro»
- **una change request non bloccante** diventa una proposta solo se riguarda un altro candidato o se fa parte di un gruppo
- **una `VISION`** diventa la proposta di una chat di architettura, con il verbo Progetta: la chat sviluppa la Vision e ne ricava gli oggetti. La proposta nomina le Request in attesa, e non ne valuta una da sola. Escludi una Vision che la roadmap contiene già in un work package aperto, o in uno in attesa la cui condizione non si è verificata
- **una Request aperta**, `RQ`, non diventa una proposta, perché il triage assegna una Vision a ogni Request senza l'umano. Riporta nella riga delle anomalie una Request che aspetta da più di un giorno: l'umano esegue di nuovo l'accodamento con il comando `triage.py enqueue` e l'id della Request, come descrive `${CLAUDE_PLUGIN_ROOT}/README.md`
- **una Request dell'elenco** la cui `recommendation` comincia con `discard` è una proposta di scarto: ha il verbo Decidi, e riporta il motivo. Con un altro esito la proposta è precedente alle Vision, e non va riportata all'umano: quella Request riceverà una Vision
- **un `GAP`** diventa la proposta di una chat di architettura, con il verbo Progetta. Più righe con lo stesso target sono una proposta sola. Escludi un `GAP` che la roadmap contiene già in un work package aperto, o in uno in attesa la cui condizione non si è verificata, un requirement a cui manca soltanto una verifica, e un requirement rinviato il cui segnale non è scattato: controlla il segnale prima di proporlo
- **una task `running`** diventa una proposta solo se l'elenco contiene una sua domanda
- **per un lavoro fermo da più di un mese** la proposta chiede prima se interessa ancora, e non propone come riprenderlo
- **un'urgenza richiede una data verificata** su una fonte. Senza la verifica la proposta non la nomina
- **escludi ciò che il journal esclude**: una proposta rifiutata, finché il suo oggetto non cambia, e una proposta rimandata, finché la data o il segnale non arriva

## 3. Verifica ogni candidato

Lo stato cambia in poche ore, e una proposta superata fa perdere fiducia in tutte le altre. Per ogni candidato:

- **leggi il file** e controlla che sia ancora aperto, che cosa manca per cominciare o per concludere, e se la scelta è già stata presa altrove, per esempio in un ADR
- **per la domanda di una task** leggi la sezione `## Awaiting Answer` del task file, e controlla che la domanda ci sia ancora
- **leggi i commit recenti** che lo riguardano, nel suo repo: `git -C <root> log -8 --format='%h %cs %s'`, e `git -C <root> status --short` per il lavoro non ancora committato
- **per un lavoro da avviare cerca le collisioni** con le task `running` e con le altre proposte: gli stessi file, lo stesso plugin da pubblicare, lo stesso repo con modifiche non committate, la stessa area di un draft. Controlla se i due task file dichiarano la collisione

Scarta un candidato che non supera la verifica. Se non riesci a verificare un fatto, scrivilo nella proposta. Una ricerca sul web è ammessa solo per controllare una scadenza, con parole generiche e senza dati dell'umano.

## 4. Scrivi le proposte

```markdown
**Stato del <data e ora>** · <n> progetti sopra la soglia

1. **Decidi** · <progetto>·OQ15 — <la scelta, in parole semplici>
   <perché adesso, e che cosa sblocca>. <Le alternative e la tua raccomandazione, se è una decisione>. Se rimandi: <che cosa accade>.

Da smaltire: <n> CR · <n> open question · <n> Request · <n> draft · <n> task da collocare. Sotto la soglia: <n> task da collocare, <n> CR, <n> Request.
```

- **il verbo** è uno fra Decidi, Approva, Usa, Progetta, Dai il via, Lancia, Colloca. Progetta propone una chat di architettura. Per una task `unplaced` vale Lancia se raccomandi di cominciarla oggi, e Colloca se raccomandi roadmap, rinvio o eliminazione
- **i totali** di «Da smaltire» sono nelle righe `total` dello script
- **al massimo 60 parole per proposta.** L'umano non ricorda gli id: ogni id ha accanto di che cosa si tratta
- **gli id** hanno la forma `<progetto>·<id>`, fuori dai backtick. Una change request, che non ha un id, riporta il progetto e lo slug
- **una collisione** viene scritta nella proposta di lancio che riguarda
- **un elenco incompleto** viene dichiarato subito sotto lo stato: «Elenco incompleto: <n> file non letti», con il path e il motivo di ciascuno, oppure «Elenco assente», con l'errore del comando. L'umano deve sapere che una domanda può mancare
- aggiungi una riga sulle anomalie solo se lo script ne segnala: task senza file, dipendenze illeggibili, Request con uno stato non valido (`UNREADABLE RQ`), Request aperte da più di un giorno

Concludi con la domanda: «Quali accetti? Per esempio: 1 e 3 sì, 2 no perché…, 4 dopo il 10 gennaio».

## 5. Registra nel journal

Aggiungi l'analisi in fondo a `.state-analysis/journal.md` nello stesso turno delle proposte, e aggiorna gli esiti quando l'umano risponde:

```markdown
## <AAAA-MM-GG HH:MM>

- P1 | in attesa | Decidi | <progetto>·OQ15 | <la proposta in una riga>
- Scartata | <progetto>·<id> | <perché non ha superato la verifica>
- Collisione | <progetto>·T290 con <progetto>·T291 | pubblicano lo stesso plugin | dichiarata da nessuna
```

- **l'esito** è uno fra `in attesa`, `accettata`, `rimandata a <data o segnale>`, `rifiutata: <motivo>`, `senza risposta`. All'inizio di un'analisi le proposte precedenti ancora `in attesa` diventano `senza risposta`
- **una collisione** viene registrata anche quando non compare in una proposta, con `dichiarata da entrambe`, `da <task>` oppure `da nessuna`
- **se l'umano segnala una collisione che non avevi visto**, aggiungi una riga `Collisione mancata`

## 6. Smista le risposte

Questa chat consegna ogni risposta alla chat che svolge il lavoro, e non svolge il lavoro da sé. Consegna soltanto ciò che l'umano ha approvato. La chat è quella del field `chat` della voce, e la root è quella del progetto. Prima rileggi per intero le domande a cui rispondi, nell'oggetto che le contiene: se una raccomandazione contraddice qualcosa che l'umano ha detto, lasciala aperta nella consegna e riferiscilo.

Il comando è `loom-deck-headless`. Se non è installato, riporta all'umano quale chat riprendere e il testo da incollare. Quando `.state-analysis/orchestrator.txt` contiene l'id di una task di questo progetto, aggiungi `--orchestrator <id> --orchestrator-root <root di questo progetto>` a ogni consegna: le chat risultano gestite da questa.

```bash
# una chat che aspetta una risposta: il messaggio arriva da stdin
loom-deck-headless reply <sessionId> - --root <root del progetto>
# un lavoro nuovo su una task: preflight, oppure run con i DLV; il contesto arriva da stdin
loom-deck-headless open T<n> preflight|run [<DLV>] --context - --root <root del progetto>
# il ritorno: un comando in background per ogni chat, che termina alla fine del turno
for i in $(seq 12); do loom-deck-headless status <sessionId> --wait 300 --root <root> >/dev/null; [ "$?" -ne 3 ] && break; done; loom-deck-headless status <sessionId> --root <root>
```

- **il messaggio contiene** le decisioni con le parole dell'umano, i fatti nuovi che la chat non conosce e, sotto un titolo proprio, le conclusioni tue e non dell'umano
- **un preflight concluso non avvia il run**, a meno che l'umano lo abbia già approvato. La pubblicazione segue le regole di versionamento dell'umano, e richiede un via separato solo dove quelle regole lo riservano
- **due lavori sugli stessi file** vengono consegnati uno dopo l'altro
- **una decisione su un oggetto di questo progetto** viene eseguita qui: la risposta dell'umano è la direttiva per la skill `write-object`, e per la skill che scrive e chiude le change request
- **la risposta alla proposta di scartare una Request** viene eseguita da un comando, che aggiorna la riga senza una conversazione: `approve` conferma lo scarto, e `reject` conserva la Request nella sua Vision. Non modificare la riga a mano

  ```bash
  "${CLAUDE_PLUGIN_ROOT}/scripts/triage.py" answer --project <id> --projects ~/.claude/*/loom-projects.json \
    --shuttle-home ~/.claude/*/shuttle --decision approve|reject RQ<n>
  ```
- **la risposta su un work package** viene eseguita da un comando, che scrive la roadmap e gli altri oggetti, con i commit e il push. Le risposte sono `works`, `not-working`, `retry`, `accept` e `stop`. Le parole dell'umano arrivano da stdin: sono obbligatorie con `not-working`, facoltative con `retry`, e con le altre risposte l'opzione `--words-file` va tolta. Con exit code 1 ripeti lo stesso comando una volta, perché riprende dal passo mancante. Con ogni altro exit code diverso da 0 riferisci il motivo che il comando stampa, e non modificare la roadmap a mano

  ```bash
  "${CLAUDE_PLUGIN_ROOT}/scripts/answer-work.py" <project>/<object_id> not-working --words-file - \
    --projects ~/.claude/*/loom-projects.json --conclude-program loom-works@lamemind:scripts/task/conclude-task.sh
  ```
- **un lavoro da mettere in roadmap** viene proposto con il verbo Progetta, per una chat di architettura. L'umano approva il record insieme a una parte di una Vision, dopo aver letto i fattori contro. Non scrivere il record da questa chat
- **alla fine di un turno** scrivi all'umano una riga con l'esito. Riporta una domanda solo se richiede lui, con la tua raccomandazione, e indica la chat da riprendere se serve ragionare

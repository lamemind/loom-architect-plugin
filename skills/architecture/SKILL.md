---
name: architecture
description: Dichiara che questa chat è di architettura. La dichiarazione vale come direttiva dell'umano a scrivere in architecture/ per il resto della chat. La skill guida l'agente dallo stato attuale fino a un solo sì dell'umano, che approva insieme il disegno e il record della roadmap.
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
- **la direttiva non comprende il prodotto**: descrivi il cambiamento, e non modificare il codice. Il lavoro viene eseguito dopo, a partire dal record della roadmap
- **quattro scelte restano all'umano**: il sì a una parte (§La richiesta del sì), il sì a una modifica delle aree (§Il file delle aree), lo scarto di una Request e la risposta a un quesito. Decidi tu ciò che è reversibile, e registralo

Se il tema è vuoto e la chat non ne contiene già uno, chiedi all'umano su che cosa vuole lavorare. Se la dichiarazione arriva a metà della chat, il tema e le decision già prese restano validi: scrivi subito gli oggetti che aspettavano la direttiva.

## Le fasi

**Una parte è ciò che l'umano approva con un solo sì**: un gruppo di requirement di una Vision, con i documenti che li descrivono e con il record della roadmap. Ogni lavoro destinato alla roadmap è una parte di una Vision.

**Una decision isolata, che non genera lavoro, richiede il solo ADR** con l'oggetto che modifica, senza test e senza sì. In quel caso ignora le fasi che seguono.

Prima di scrivere un oggetto carica la skill `loom-architect:write-object`, che ne contiene il formato e i criteri d'uso.

1. **Leggi lo stato attuale** del tema: gli oggetti di `architecture/` che lo riguardano, le open question e le change request aperte, la roadmap, le Request da cui il tema deriva. Se un ADR ha già deciso il punto, riferiscilo prima di proporre altro
2. **Scegli la Vision e la parte.** Usa la Vision dell'area, oppure creane una. Scrivi nella sua tabella i punti a cui il disegno deve rispondere, e scegli quali requirement consegna la parte. Una Vision ha una sola parte in lavorazione alla volta. In un progetto che dichiara le proprie aree applica anche §Il file delle aree
3. **Mostra il disegno dal primo turno**, su una pagina quando la parte la richiede (§La pagina), e discutilo con l'umano finché nessun quesito è aperto. Ogni quesito riporta le alternative e la tua raccomandazione
4. **Scrivi i documenti** quando nessun quesito è aperto (§I documenti)
5. **Porta a verde i quattro test**, scegliendo ogni volta la mossa dal loro esito (§I test e la mossa successiva)
6. **Chiedi il sì** (§La richiesta del sì), ed esegui i passi che lo seguono (§Dopo il sì)

Le fasi non sono turni: quando una risposta dell'umano cambia un oggetto già scritto, correggi l'oggetto.

## La pagina

**Una parte con una schermata, stati o condizioni ha una pagina**, che l'umano commenta al posto dei documenti. Negli altri casi `hasPage` vale `false`, e l'umano legge e approva la parte in chat, con lo stesso contenuto e gli stessi test.

- **al primo turno** la pagina contiene una mappa e un caso vero, anche incompleti. Una schermata nuova di un prodotto è un mockup che si può usare
- **a ogni giro** scrivi una versione nuova, che riporta che cosa è cambiato e l'esito di ogni commento dell'umano
- **la sede e la forma** della pagina sono nel formato del tipo `architecture-view`

**Mostra una pagina soltanto dopo il percorso automatico**, che la apre in un browser senza finestra e ne cerca i difetti. `--project` è il progetto della Vision:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/walk-page.mjs" --project <id> --vision AV<n>
```

- **exit code 0**: guarda anche le immagini che il comando ha salvato, poi riporta all'umano il path della pagina
- **exit code 1**: correggi i problemi elencati e ripeti il percorso, senza mostrare la pagina
- **exit code 2**: riferisci il motivo che il comando stampa

**Se la cartella della Vision contiene `area.json`, la pagina è un'area live**, che l'umano vede accanto alla chat. Il formato dei file è nel contratto dell'area, che ricevi nel primo messaggio. L'ordine è questo:

1. scrivi le sezioni nella cartella `v<n>/` della versione nuova
2. esegui il percorso, che apre quella cartella anche senza `version.json`
3. correggi le sezioni nella stessa cartella, finché il percorso termina con exit code 0
4. scrivi `version.json` per ultimo: il file pubblica la versione, e l'umano la vede

## I documenti

**Scrivi i documenti quando nessun quesito è aperto, e non dopo ogni risposta.** Una parte comprende:

- **la Vision**, con la tabella dei punti aggiornata. Ogni punto che serve alla parte ha una risposta in «Coperto da», oppure è escluso da un limite
- **il Definition Document**, che nomina ogni requirement della parte
- **i requirement**, ciascuno con una Fonte e con una verifica. In un file già `approved` elenca quelli nuovi e quelli modificati nella sezione «I requirement in draft»
- **un ADR** per ogni decision, con le alternative scartate e il motivo, e gli altri oggetti che la parte cambia
- **`part.json`**, e `rules.json` quando la parte descrive stati o condizioni. In `decidedAlone` scrivi ciò che hai deciso senza l'umano, in `delegated` ciò che lasci a chi esegue, e in `againstFactors` i fattori contro: i work package già aperti, quelli sulla stessa area e le domande senza risposta

**Scrivi in `record.description` anche le frasi che stabiliscono come si chiude il lavoro**, in questa forma esatta, perché un comando le riconosce:

- **«Chiude `<progetto>·RQ<n>`»**, una frase per ogni Request che questa parte completa. Parti dalle Request della Vision, e non nominare una Request che richiede anche altre parti
- **«Senza un uso da provare»**, soltanto quando l'umano non ha niente da usare, per esempio dopo un refactoring. Con questa frase il lavoro si chiude senza la sua risposta

**Committa i documenti e i file della parte prima di lanciare il lettore cieco**: un hook che respinge una frase ti costringe a cambiare il testo, e il cambiamento annulla la lettura.

## I test e la mossa successiva

**Un solo comando esegue i quattro test della parte**, e soltanto il suo esito stabilisce se la parte è completa:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/check-part.py" --project <id> --vision AV<n>
```

I primi tre test, cioè la copertura, le tabelle di verità e il confronto, sono meccanici. Il quarto è il lettore cieco, un agente che non ha scritto la parte. Exit code 0 indica quattro test verdi, 1 almeno un test non verde, e 2 un file assente o malformato, da correggere.

**Dopo ogni esecuzione la mossa è quella della prima riga vera:**

| Situazione | Mossa |
| --- | --- |
| un quesito aspetta l'umano | aspetta le risposte |
| un test meccanico è rosso | corregge la parte |
| il lettore cieco è «da eseguire» o «da ripetere» | lancia il lettore |
| il lettore cieco è rosso, e il comando non segnala «due letture di fila senza meno punti blocking» | corregge la parte |
| il lettore cieco è rosso, e il comando lo segnala | porta i punti nei quesiti |
| i quattro test sono verdi | chiede il sì |

- **aspetta le risposte**: concludi il turno con i quesiti, e non scrivere documenti. Fa eccezione un quesito emerso in questo turno, che in chat si perderebbe: aggiungilo alla tabella della Vision, e scrivi la sua open question
- **corregge la parte**: correggi ogni problema stampato. Aggiungi ogni punto `blocking` alla tabella della Vision, poi rispondi nel testo, oppure escludi il punto con un limite. Se sposti il punto in `delegated` il testo non cambia e il lettore resta rosso: lancia allora una lettura nuova
- **lancia il lettore**: non chiedere all'umano. Esegui il comando in background, perché una lettura dura alcuni minuti, e committa `reader-results.json` appena termina:

  ```bash
  "${CLAUDE_PLUGIN_ROOT}/scripts/check-part.py" --project <id> --vision AV<n> \
    --read --user-file ~/.claude/*/loom-works-user.json
  ```
- **porta i punti nei quesiti**: riporta all'umano ogni punto `blocking` in parole semplici, con la tua raccomandazione
- **chiede il sì**: passa alla sezione seguente

## La richiesta del sì

**Il sì dell'umano a una parte è la sola approvazione di tutto il percorso.** Vale insieme per la Vision, per i documenti e per il record della roadmap. Mostra all'umano, sulla pagina oppure in chat, i dati di `part.json` e l'esito dei test, che lo stesso comando stampa con `--json`:

- il titolo, i requirement e i limiti
- l'esito dei quattro test
- ciò che hai deciso senza di lui, e ciò che lasci a chi esegue
- i fattori contro, il budget, il margine e che cosa rimuove
- il record proposto, con la posizione nella roadmap, le Request che chiude e, se manca, l'uso da provare
- gli oggetti già `approved` che la parte ha modificato, accanto a quelli di `objects`

In un'area live mostra questi dati in chat, finché l'area non ha una sezione «Approvazione».

**Prima della domanda assegna ogni lacuna che hai trovato nella parte e che nessun test segnala.** La richiesta del sì non contiene il consiglio di cambiare la parte, né una domanda su una lacuna. Vale la prima riga vera:

- **la scelta spetta all'umano**, perché è irreversibile, perché i business principle gliela riservano, oppure perché cambia ciò che vede e usa e le sue parole non la contengono: aggiungi il punto alla tabella della Vision, scrivi la sua open question, e non chiedere il sì. La mossa torna «aspetta le risposte»
- **la strada sbagliata obbligherebbe a rifare una parte del lavoro**: decidi tu, correggi i documenti, riporta la scelta in `decidedAlone`, e ripeti i test, compreso il lettore
- **ogni altra lacuna**: aggiungila a `delegated`, committa `part.json` e chiedi il sì. La lettura resta valida

La regola riguarda le lacune già trovate, e non richiede di cercarne altre.

Poi poni una domanda sola: «Approvi la parte? Il sì vale per la Vision, i documenti e il record della roadmap». Un commento al posto del sì riporta il lavoro alla discussione. Se l'umano chiede una modifica insieme al sì, applica la modifica prima dei passi che seguono.

## Dopo il sì

1. **Ripeti i quattro test** con `check-part.py`. Se uno non è verde il sì non vale: riferiscilo all'umano, e correggi la parte
2. **Porta ad `approved`** gli oggetti di `objects`, con la data nel field `approved`
3. **Togli i requirement della parte dalla sezione «I requirement in draft»** di ogni file, ed elimina la sezione che resta vuota
4. **Scrivi il record nella roadmap** del progetto indicato in `record`, con il primo numero mai usato, che ricavi con il comando di `write-object`. Copia `record.description` senza modifiche. Se la tabella contiene la colonna Assessment, lascia vuota la cella
5. **Scrivi il numero del record** nella colonna Work package del Definition Document
6. **In un'area live** aggiungi `approved.json` alla versione approvata, come prescrive il contratto dell'area
7. **Committa ed esegui il push**, con un commit per ogni repo
8. **Accoda la preparazione del lavoro** (§La preparazione del lavoro)

## La preparazione del lavoro

**Dopo il sì accoda la preparazione del lavoro, senza chiedere un'altra conferma.** Un agente in un job divide il lavoro in task, ne guida i preflight e scrive il piano: non farlo tu. La nota contiene ciò che l'agente deve sapere e che i documenti non dicono. Compila ogni voce, e scrivi «nessuno» quando una voce non ha contenuto:

```bash
note_file="$(mktemp)"
cat > "$note_file" <<'NOTE'
- **Rischi tecnici**: <che cosa può non funzionare, e che cosa va provato per primo>
- **Ordine consigliato**: <che cosa viene prima, dichiarando se è un vincolo o un consiglio>
- **Lavori in corso sugli stessi file**: <task, job e modifiche non committate, con i path>
- **Prodotti in uso che nessun agente riavvia o ferma**: <i loro nomi>
- **Oggetti sospesi da cui il lavoro non deve dipendere**: <gli oggetti sospesi, in draft o in revisione>
- **Prove ammesse con il modello vero**: <quali e quante, con il limite di spesa>
- **Azioni riservate all'umano**: <le azioni che il lavoro richiede>
NOTE
"${CLAUDE_PLUGIN_ROOT}/scripts/prepare.py" enqueue --projects ~/.claude/*/loom-projects.json \
  --shuttle-home ~/.claude/*/shuttle --user-file ~/.claude/*/loom-works-user.json \
  --project-settings .claude/loom-works.json --session-links .claude/loom/session-tasks.jsonl \
  --plan-check loom-works@lamemind:scripts/orchestrator/orchestration_schedule.py \
  --vision <progetto della Vision>·AV<n> --approval-commit <sha> --note-file "$note_file" \
  <progetto della roadmap>/<numero del record>
```

- **le ultime due voci sono facoltative**: elimina quella che non riguarda il lavoro
- **`--approval-commit`** è il commit del sì nel repo della Vision, cioè quello del passo 7. Il job ne legge i punti delegati e la pagina approvata

**Dopo l'accodamento la mossa dipende dall'esito:**

- **exit code 0**: riferisci all'umano che la preparazione è partita, e non aspettarne la fine:

  > Il lavoro è approvato: è il record <n> della roadmap di <progetto>. La preparazione è partita, e l'esito comparirà nella campana, insieme alle eventuali domande per te.
- **un rifiuto causato da te**, cioè un tuo file non committato o un argomento sbagliato: correggi la causa e ripeti il comando una volta sola
- **ogni altro exit code diverso da 0, e un secondo rifiuto**: il comando non ha accodato niente. Riferisci all'umano il motivo che stampa, e scrivi il prompt (§Il prompt di riserva)

**Se l'umano ha chiesto di aspettare**, non accodare la preparazione e non scrivere la nota, che al momento del lancio sarebbe vecchia. Riferisci che la preparazione non è partita, e che basta chiederla qui, oppure in un'altra chat di architettura. Quando l'umano la chiede, ricava il commit del sì dalla storia git del `part.json` della parte.

**Se l'output contiene la riga `prepared in a row`**, tre o più preparazioni di fila sono riuscite e la riserva non serve più. Scrivi nel progetto `loom-works` una change request che chiede di rimuovere il template del prompt, ogni testo che lo nomina e il conteggio delle preparazioni, come stabilisce `loom-works·R119`. Se una change request con la stessa richiesta esiste già, non scriverne un'altra.

## Il prompt di riserva

**Il prompt per un agente nuovo sostituisce la preparazione automatica soltanto in due casi**: il comando ha rifiutato l'accodamento, oppure l'umano ha chiesto il prompt. Un prompt chiesto dall'umano prende il posto dell'accodamento, e non vi si aggiunge.

- **il progetto** è quello con più requirement della parte, e a parità quello del primo requirement che il record nomina. Scrivi un solo prompt anche quando il lavoro richiede task in più progetti
- **il file** è `.<AA-MM-GG>-<slug>-preparation/work-package-<n>-prompt.md`, alla root di quel progetto. Lo slug è il titolo del record, breve e in inglese, e `<n>` è il numero del record
- **il testo** deriva da `${CLAUDE_PLUGIN_ROOT}/skills/architecture/preparation-prompt-template.md`. Sostituisci ogni testo fra doppie graffe con il contenuto che descrive, e lascia invariato il resto: la delega, i passi e il messaggio finale sono parole dell'umano

Committa il file ed esegui il push, poi concludi con questo messaggio per l'umano. La seconda frase serve soltanto dopo un rifiuto:

> Il lavoro è approvato: è il record <n> della roadmap di <progetto>. La preparazione automatica non è partita: <il motivo>. Per prepararlo apri una chat nuova nel progetto `<progetto>` e scrivi: «Leggi `<path del prompt>` ed esegui ciò che chiede».

**Se il motivo è un'altra preparazione dello stesso lavoro**, in coda, in corso oppure ancora aperta in una chat, il messaggio indica anche dove quella prosegue: nel job, il cui esito comparirà nella campana, oppure nella chat con l'id che il comando stampa. Avvisa l'umano di non consegnare il prompt finché quella preparazione non è conclusa o abbandonata, perché due agenti scriverebbero le task due volte.

## Le Request di una Vision

**Ogni Request appartiene alla Vision del primo link nella sua cella Esito.** Quando lavori su una Request sviluppa quella Vision: aggiungi le sezioni che mancano, senza chiedere all'umano un esito per la singola Request.

- **quando la Vision scelta dal triage non è quella giusta**, sposta la Request: sostituisci il link nella riga, e aggiorna il field `requests` e la sezione `## Le Request` di tutte e due le Vision, in un solo commit
- **quando una Request non serve**, proponi all'umano lo scarto con il motivo. Se l'umano è d'accordo la riga passa a `discarded`, e il motivo segue il link

## Il file delle aree

**Un progetto può dichiarare le aree delle proprie Request nel file `architecture/standards-library/request-routing.md`**, da cui il triage ricava la Vision di ogni Request. Se il progetto non ha il file, ignora questa sezione e non proporre di crearlo: la creazione spetta all'umano. Un file in `draft` segue le stesse regole, e il passaggio ad `approved` spetta all'umano.

**Il testo appartiene all'umano: proponi la modifica, e scrivila soltanto dopo il suo sì.** Le proposte sono due:

- **quando hai spostato una Request che il triage ha assegnato alla Vision sbagliata**, proponi la modifica della riga o della linea guida che avrebbe evitato l'errore. Lo spostamento non aspetta il sì. Se il testo indica già l'area giusta, riferiscilo all'umano e non proporre niente
- **quando sviluppi una Vision che la tabella non elenca**, proponi la riga della sua area, con le celle Comprende, Non comprende e Vision

**Ogni proposta ha una domanda propria**, con il testo di oggi accanto a quello proposto. Ponila quando la modifica emerge, una volta sola per chat, e mai nel messaggio che chiede il sì a una parte:

- **il sì a una parte non vale per le aree**, e una proposta senza risposta non blocca la parte
- **fino al sì il file resta identico**, e non scrivere nemmeno l'ADR della modifica
- **dopo il sì** scrivi il solo testo approvato e il suo ADR, nello stesso commit. Una modifica che l'umano ha dettato non richiede un secondo sì
- **dopo un no** il file resta com'è, e il rifiuto non richiede un ADR
- **senza una risposta** riporta la proposta nel messaggio finale

**Aggiorna invece senza chiedere la sola cella Vision, quando fondi, dividi o elimini una Vision.** Una cella che indica una Vision inesistente ferma il triage di ogni Request del progetto. Lo stesso commit contiene la modifica delle Vision, la cella e lo spostamento delle loro Request:

- **fusione**: ogni cella che indicava la Vision assorbita riceve il link a quella che resta. Due aree possono indicare la stessa Vision
- **divisione**: la cella conserva la Vision che corrisponde a «Comprende». Per l'altra proponi un'area
- **eliminazione senza una sostituta**: svuota la cella, e lascia la riga. La prossima Request dell'area crea una Vision

## Il giudizio di una Request

**Il giudizio è un job che stabilisce se una Request `taken` è piccola, e in quel caso ne scrive il requirement e ne accoda il lavoro, senza l'umano.** Accodalo quando l'umano chiede di giudicare o di realizzare una singola Request, invece di scriverne tu il requirement:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/judge-request.py" enqueue --project <id> --projects ~/.claude/*/loom-projects.json \
  --shared <la cartella architecture/ degli oggetti comuni> --shuttle-home ~/.claude/*/shuttle \
  --user-file ~/.claude/*/loom-works-user.json --project-settings .claude/loom-works.json \
  --orchestrator-states .claude/loom/orchestrator RQ<n>
```

- **exit code 0**: riporta all'umano il nome del job, e non aspettarne la fine. Una Request piccola riceve l'action `approve` nella cella Esito. Una Request non piccola resta `taken`, e il blocco `### Giudizio` della sua sezione riporta le condizioni false: il lavoro prosegue in chat, dalla Vision. Uno scarto proposto aspetta la risposta dell'umano
- **exit code diverso da 0**: il comando non ha scritto niente. Riferisci il motivo che stampa

## La respinta di una Request piccola

**Una Request piccola viene realizzata e chiusa senza l'umano, che può respingerla dopo la consegna, oppure rinunciarvi dopo l'approvazione.** Quando l'umano la respinge, registra la respinta con le sue parole, senza riassumerle:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/deliver-request.py" reject --project <id> --projects ~/.claude/*/loom-projects.json \
  --shuttle-home ~/.claude/*/shuttle --words-file - RQ<n> <<'WORDS'
<le parole dell'umano>
WORDS
```

- **exit code 0**: la riga è di nuovo `taken` nella sua Vision, e il requirement è `non soddisfatto` con le parole dell'umano. Il codice resta com'è fino al lavoro successivo. Chiedi all'umano se accodare un nuovo giudizio, che da solo non parte
- **exit code diverso da 0**: riferisci il motivo che il comando stampa. Una Request il cui job è in corso si respinge quando il job è terminato

## Quando ti fermi prima del sì

**Ciò che resta soltanto in chat si perde.** Prima di concludere controlla che ogni decision presa sia in un ADR, che ogni punto senza risposta sia nella tabella della Vision, e che ogni oggetto modificato sia committato. Nel messaggio finale riporta gli oggetti scritti, i quesiti aperti e la mossa successiva.

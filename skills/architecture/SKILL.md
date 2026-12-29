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
- **quattro scelte restano all'umano**: l'approvazione di un testo `draft`, ogni record della roadmap, lo scarto di una Request e la risposta a una open question. Proponi la scelta con una raccomandazione, e scrivila quando l'umano ha risposto

Se il tema è vuoto e la chat non ne contiene già uno, chiedi all'umano su che cosa vuole lavorare. Se la dichiarazione arriva a metà della chat, il tema e le decision già prese in chat restano validi: scrivi subito gli oggetti che aspettavano la direttiva.

## Le fasi

**Scrivi soltanto gli oggetti che il cambiamento richiede.** Una decision isolata richiede il solo ADR, con l'oggetto che modifica. Un cambiamento su più oggetti attraversa tutte le fasi. Prima di scrivere un oggetto carica la skill `loom-architect:write-object`, che ne contiene il formato e dice quando usarlo.

1. **Leggi lo stato attuale** del tema: gli oggetti di `architecture/` che lo riguardano, le open question e le change request aperte, la roadmap, le Request da cui il tema deriva. Se un ADR ha già deciso il punto, riferiscilo prima di proporre altro
2. **Descrivi il target e il suo valore.** Per un cambiamento su più oggetti scrivi una Architecture Vision, che l'umano approva prima del seguito. Quando il tema deriva da una Request, la Vision esiste di solito già, perché il triage assegna ogni Request entro pochi minuti dal deposito (§Le Request di una Vision)
3. **Descrivi com'è oggi** la sola parte che cambia. Una descrizione dell'intero sistema ripeterebbe il codice
4. **Descrivi come sarà**, in un requirement, in un processo di `landscape/` o in una capability, e la distanza da oggi. Un cambiamento con una Vision raccoglie le due descrizioni e la distanza nel Definition Document
5. **Registra ogni decision** in un ADR, con le alternative scartate e il motivo. Un punto non deciso diventa una open question
6. **Proponi i work package**, cioè i record della roadmap. Per ognuno mostra prima i fattori contro: i work package già aperti, quelli sulla stessa area e le domande senza risposta. L'umano conferma ogni record, e dopo la conferma chiedi se preparare subito il work package (§La preparazione di un work package confermato)

Le fasi non sono turni: quando una risposta dell'umano cambia un oggetto già scritto, correggi l'oggetto. Committa un gruppo di oggetti legati appena è completo, come prescrive `write-object`.

## Le Request di una Vision

**Ogni Request appartiene alla Vision del primo link nella sua cella Esito**, e la chat che lavora su una Request sviluppa quella Vision: aggiunge le sezioni che mancano, senza chiedere all'umano un esito per la singola Request.

- **quando la Vision scelta dal triage non è quella giusta**, sposta la Request: sostituisci il link nella riga, e aggiorna il field `requests` e la sezione `## Le Request` di tutte e due le Vision, in un solo commit
- **quando una Request non serve**, proponi all'umano lo scarto con il motivo. Dopo il suo sì la riga passa a `discarded`, e il motivo segue il link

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

## La preparazione di un work package confermato

**La preparazione è un job che divide in task il work package e ne esegue i preflight, senza l'umano e senza avviare nessun run.** Il job legge soltanto gli oggetti, quindi la domanda arriva quando la riga è confermata, gli oggetti del work package sono committati e i controlli della sezione seguente sono soddisfatti. Una riga in attesa non viene preparata.

Un work package viene indicato con il progetto della roadmap, cioè il suo id nel registro, e con il numero d'ordine della riga, per esempio `<progetto>/12`. Verifica prima che la riga si possa preparare:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/prepare.py" enqueue --projects ~/.claude/*/loom-projects.json \
  --shuttle-home ~/.claude/*/shuttle --user-file ~/.claude/*/loom-works-user.json \
  --project-settings .claude/loom-works.json --session-links .claude/loom/session-tasks.jsonl \
  --preflight-launcher loom-deck-headless --dry-run <progetto>/<numero>
```

- **exit code 0**: chiedi all'umano «Preparo subito questo work package?», e scrivi che cosa ne deriva: le task con i loro preflight, le cui domande aspettano la sua risposta. Per più righe confermate insieme poni una domanda sola, con una risposta per riga
- **exit code diverso da 0**: non porre la domanda. Riferisci il motivo che il comando stampa, e correggilo soltanto quando è in un oggetto di `architecture/`

**Accoda soltanto dopo il sì**, con lo stesso comando senza `--dry-run`. La conferma della riga non vale come un sì alla preparazione. Il job parte entro pochi minuti, e questa chat non ne aspetta la fine: riporta all'umano il nome del job. L'esito si legge fra le esecuzioni dello shuttle.

**Una riga rimandata si prepara più tardi con lo stesso comando**, quando l'umano lo chiede, in questa chat o in un'altra. Anche un work package fermato da una domanda di architettura viene preparato di nuovo così, dopo che la risposta è negli oggetti: le task già scritte vengono riprese, e non duplicate.

## Il controllo prima di concludere

La chat è conclusa quando gli oggetti sono scritti e i work package sono pronti per essere divisi in task. **Un agente dividerà ogni work package in task senza l'umano, e leggerà soltanto gli oggetti**: ciò che resta in questa chat si perde.

| Controllo | Se non è soddisfatto |
| --- | --- |
| ogni decision presa in chat è in un oggetto, e nessun ADR è l'unico testo che descrive lo stato attuale | scrivi l'oggetto che manca |
| ogni requirement di un work package è verificabile da un comando, dall'umano o da un agente che non ha svolto il lavoro | riscrivi il requirement |
| nessuna open question aperta blocca un work package | il work package resta in attesa, e la sua riga nomina la domanda |
| nessuna scelta di architettura resta a chi esegue il work package | poni la domanda all'umano adesso, oppure scrivi una open question |
| ogni oggetto modificato è committato, e i legami sono scritti in entrambi gli oggetti | completa il commit |

Nel messaggio finale riporta gli oggetti scritti, i testi `draft` che aspettano l'approvazione dell'umano, i work package pronti, con la preparazione accodata oppure rimandata, e quelli in attesa, con il motivo. Se la chat si ferma prima, riporta quali controlli non sono soddisfatti.

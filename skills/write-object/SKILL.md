---
name: write-object
description: Contiene il formato degli oggetti di `architecture/`, cioè nome del file, numero, front matter, sezioni e legami, e dice quando usare ciascun tipo. Va caricata prima di scrivere o modificare un file sotto `architecture/`, compresi `INDEX.md` e la roadmap. Richiede una direttiva esplicita, cioè un DLV `[ARCHITECTURE]`, una richiesta dell'umano, una chat dichiarata con `/loom-architect:architecture` o la decisione su una change request, per gli oggetti che la decisione rende obsoleti. Una change request di `architecture/change-requests/` ha una skill propria.
allowed-tools: Bash, Read, Write, Edit, Glob
---

## Richiesta
~~~human
$ARGUMENTS
~~~

**Prima di scrivere verifica di avere una direttiva esplicita**, come prescrive il contratto di `architecture/`. In una chat dichiarata con `/loom-architect:architecture` la direttiva vale per ogni oggetto, e non va chiesta di nuovo. Senza la direttiva non scrivere l'oggetto: il fatto emerso si consegna come change request.

## Il tipo e il suo formato

I tipi di oggetto sono dichiarati nel framework del plugin, e uno script li stampa. Il primo comando elenca i tipi abilitati, con la sede, quando si usa ciascuno e quando no. Il secondo stampa di un solo tipo da che cosa deriva, che cosa genera e il formato del file:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/framework.py" types
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/framework.py" format <type>
```

1. **scegli il tipo** con il primo comando. Se conosci già il tipo, passa al secondo
2. **leggi il formato** di ogni tipo che scrivi, compreso quello dell'ADR quando la modifica lo richiede (§L'ADR di una modifica)
3. **scrivi il file** con il formato e con le regole comuni che seguono

Quando un tipo non è abilitato il secondo comando indica che cosa usare al suo posto. Non inventare un tipo, una cartella o un formato che il framework non contiene.

## Le regole comuni

**La sede.** Un oggetto che riguarda un solo progetto viene scritto nell'`architecture/` di quel progetto. Un oggetto che riguarda più progetti viene scritto nel progetto degli oggetti comuni, cioè quello il cui `architecture/INDEX.md` dichiara il livello Strategic. Da un altro progetto un oggetto si cita come `<progetto>·<id>`, per esempio `billing·ADR1`. Una cartella viene creata con il suo primo oggetto.

**Lo slug** è breve, in inglese e in minuscolo, con le parole separate da trattini.

**La lingua.** Il testo e i titoli sono scritti nella lingua del progetto. I nomi e i valori dei field del front matter restano in inglese.

**Il front matter** comincia con `type`, `id` e `status`, e manca soltanto nei tipi il cui formato lo dichiara. L'`id` è quello indicato dal formato, e lo slug senza la data quando il file non ha un numero. Il field `togaf` contiene il riferimento alla sezione di TOGAF 10.

- **`session`** è l'id della conversazione in cui l'oggetto viene creato, che leggi dalla variabile d'ambiente `CLAUDE_CODE_SESSION_ID`
- **ogni data è scritta in un posto solo.** Le date del front matter cambiano con le revisioni, tranne `approved`

**Lo status `approved` e il field `approved`, che ne contiene la data, cambiano solo quando l'umano approva il testo.** Un oggetto `draft` aspetta quell'approvazione. Chi modifica una riga di un oggetto già approvato lascia entrambi com'erano, anche quando l'umano ha chiesto la modifica.

**Un solo sì dell'umano approva una parte di una Vision**, cioè insieme la Vision, i documenti della parte e il record della roadmap. Nessuno di questi oggetti riceve un'approvazione separata:

- **la Vision** viene approvata con la sua prima parte. Il Definition Document e gli altri oggetti della parte restano `draft` fino allo stesso sì
- **un requirement nuovo o modificato in un file già `approved`** viene elencato fino al sì nella sezione «I requirement in draft» del file, che il formato dei requirement descrive
- **un altro oggetto già `approved` che la parte modifica**, come un processo, resta `approved`
- **un ADR** nasce `accepted`, perché registra una scelta già presa. Se la parte viene abbandonata un altro ADR lo sostituisce
- **il record** viene scritto nella roadmap soltanto dopo il sì

La skill `/loom-architect:architecture` descrive il percorso fino al sì.

## Il numero

Il numero di un ADR, di una open question, di una Vision, di una Request o di un requirement nuovo è il più alto già usato più uno.

Il numero di una Vision si cerca anche nella storia di git, perché una Vision può essere eliminata mentre altri oggetti ne citano ancora l'id.

```bash
ls architecture/decisions | grep -oE '^ADR[0-9]+' | sort -V | tail -1
ls architecture/open-questions | grep -oE '^OQ[0-9]+' | sort -V | tail -1
{ ls architecture/architecture-visions; git log --format= --name-only -- architecture/architecture-visions; } | grep -oE '(^|/)AV[0-9]+-' | grep -oE 'AV[0-9]+' | sort -V | tail -1
grep -oE '^\| RQ[0-9]+' architecture/architecture-work-requests.md | sort -V | tail -1
grep -rhoE '^\| R[0-9]+|^Ritirati:.*' architecture/requirements | grep -oE 'R[0-9]+' | sort -V | tail -1
# dopo la scrittura: stampa solo i numeri di requirement doppi
# awk seleziona le tabelle dei requirement, perché anche una tabella di verifica può cominciare con un id
awk 'FNR == 1 || /^#/ { table = 0 } /^\| *Id *\| *Requirement *\|/ { table = 1 } table' architecture/requirements/*.md \
  | grep -oE '^\| R[0-9]+ ' | sort | uniq -d
```

**Il numero di un record della roadmap è il più alto mai usato più uno.** Il record di un lavoro finito viene rimosso, quindi il numero si cerca anche nella storia del file:

```bash
{ cat architecture/roadmap.md; git log -p --format= -- architecture/roadmap.md; } \
  | grep -oE '^[ +-]?\| [0-9]+(,| \|)' | grep -oE '[0-9]+' | sort -n | tail -1
```

## L'ADR di una modifica

**Chi cambia il testo di un oggetto già scritto scrive anche l'ADR che ne contiene il perché, nello stesso commit.** L'ADR è dovuto anche per una decision che vincola più progetti. Non è dovuto per una Request depositata, per un requirement nuovo che nasce da una Request piccola, per uno stato aggiornato, per una cella Task compilata, per una correzione di forma, per un link o per un file spostato.

Un requirement modificato o aggiunto cita l'ADR nella colonna Fonte, e l'ADR lo elenca nelle Conseguenze. Un requirement nuovo che nasce da una Request piccola cita la Request al posto dell'ADR, perché non contiene una scelta fra alternative.

## I legami

Una chiusura, una modifica o una sostituzione viene scritta in entrambi gli oggetti che lega, nel front matter con l'id e nel testo con un link markdown sotto il titolo. Più id si scrivono in una lista, `[ADR12, ADR20]`.

| L'oggetto nuovo | L'altro oggetto | Effetto sull'altro oggetto |
| --- | --- | --- |
| `closes: OQ<n>` | `closed_by: ADR<n>` | `status: closed` |
| `amends: ADR<n>` | `amended_by: ADR<n>` | lo status resta `accepted` |
| `supersedes: ADR<n>` | `superseded_by: ADR<n>` | `status: superseded` |

Una semplice citazione riceve il link solo nel testo che la contiene.

## `architecture/INDEX.md`

Il file indica che il progetto ha una funzione di architettura: solo dove il file esiste il plugin inietta il contratto e l'elenco dei tipi all'avvio di ogni session. Il file non ripete quel testo.

**In un progetto senza il file, crealo insieme al primo oggetto:**

```markdown
# Architecture

`architecture/` è protetta: non scrivere qui senza una direttiva esplicita, e prima di scrivere carica la skill `loom-architect:write-object`.

## Questo progetto
```

Aggiungi poi l'import al `CLAUDE.md` del progetto, dopo l'ultimo import esistente, e crea il `CLAUDE.md` se manca. Un subagent non riceve il testo iniettato, e legge la riga del file soltanto grazie a questo import:

```markdown
- @architecture/INDEX.md [Architecture](architecture/INDEX.md)
```

**La riga sulla protezione è identica in ogni progetto**, e non viene modificata. §Questo progetto contiene le sole righe proprie del progetto:

- **il livello dell'architettura**, `**Livello: Strategic Architecture.**` per il progetto che contiene gli oggetti comuni, oppure `**Livello: Segment Architecture.**` per un progetto fuori dalla famiglia loom. La roadmap di un progetto è la roadmap del suo livello
- **gli import** dei testi che ogni session del progetto riceve all'avvio, come l'identità e gli standard

## Il commit

Il commit contiene l'oggetto, l'ADR e gli oggetti legati, e dichiara i propri path, così che il lavoro di altre session resti escluso:

```bash
git add -- <path>... && git commit -m "architecture: <che cosa cambia>" -- <path>...
```

Quando il lavoro in corso prescrive una propria forma del commit, vale quella forma, e l'ADR resta nello stesso commit della modifica.

---
name: write-object
description: Contiene il formato degli oggetti di `architecture/`, cioè nome del file, numero, front matter, sezioni e legami. Va caricata prima di scrivere o modificare un file sotto `architecture/`, che sia una decision (ADR), una open question, un requirement, un principle, un viewpoint, una lesson learned, un processo di `landscape/`, una ricerca di `reference-library/`, una Business Capability di `capabilities/`, la Stakeholder Map o il livello del progetto. Richiede una direttiva esplicita, cioè un DLV `[ARCHITECTURE]`, una richiesta dell'umano o la decisione su una change request, per gli oggetti che la decisione rende obsoleti. Una change request di `architecture/change-requests/` ha una skill propria.
allowed-tools: Bash, Read, Write, Edit, Glob
---

## Richiesta
~~~human
$ARGUMENTS
~~~

**Prima di scrivere verifica di avere una direttiva esplicita**, come prescrive il contratto di `architecture/INDEX.md`. Senza la direttiva non scrivere l'oggetto: il fatto emerso si consegna come change request.

## Gli oggetti

| Cartella | Che cosa contiene | File | `type` | `status` |
| --- | --- | --- | --- | --- |
| `capabilities/` | una Business Capability, con la baseline, il target e gli increment | `<capability>.md` | `business-capability` | `draft`, poi `approved` |
| la root di `architecture/` | gli stakeholder del progetto | `stakeholder-map.md` | `stakeholder-map` | `draft`, poi `approved` |
| `decisions/` | una decision presa | `ADR<n>-<slug>.md` | `architecture-decision` | `accepted`, poi `superseded` |
| `open-questions/` | una cosa da decidere | `OQ<n>-<slug>.md` | `open-question` | `open`, poi `closed` |
| `requirements/` | i requirement di una feature in uso e il loro stato | `<feature>.md` | `architecture-requirements-repository` | `draft`, poi `approved` |
| `principles/` | una regola che guida le scelte future | `<slug>.md` | `architecture-principle` | `draft`, poi `approved` |
| `viewpoints/` | le domande a cui una view risponde | `<slug>.md` | `architecture-viewpoint` | `draft`, poi `approved` |
| `lessons-learned/` | un errore riconosciuto e la sua correzione | `<AAAA-MM-GG>-<slug>.md` | `lesson-learned` | `recorded` |
| `landscape/` | un processo in uso che attraversa più componenti | `<processo>.md` | `architecture-artifact` | `draft`, poi `approved` |
| `reference-library/` | gli esiti delle ricerche su un argomento | `<argomento>.md` | `reference-material` | `recorded` |

Lo slug è breve, in inglese e in minuscolo, con le parole separate da trattini.

**Lo status `approved` e il field `approved`, che ne contiene la data, cambiano solo quando l'umano approva il testo.** Un oggetto `draft` aspetta quell'approvazione. Chi modifica una riga di un oggetto già approvato lascia entrambi com'erano, anche quando l'umano ha chiesto la modifica.

**La sede.** Un oggetto che riguarda un solo progetto viene scritto nell'`architecture/` di quel progetto. Un oggetto che riguarda più progetti viene scritto nel progetto che `architecture/INDEX.md` indica per gli oggetti comuni. Da un altro progetto un oggetto si cita come `<progetto>·<id>`, per esempio `cockpit·ADR1`.

## Il numero

Il numero di un ADR, di una open question o di un requirement nuovo è il più alto già usato più uno. I requirement di un progetto formano una sola serie per tutti i file di `requirements/`, e gli id ritirati restano in una riga `Ritirati:` in fondo al file e non vengono riusati.

```bash
ls architecture/decisions | grep -oE '^ADR[0-9]+' | sort -V | tail -1
ls architecture/open-questions | grep -oE '^OQ[0-9]+' | sort -V | tail -1
grep -rhoE '^\| R[0-9]+|^Ritirati:.*' architecture/requirements | grep -oE 'R[0-9]+' | sort -V | tail -1
# dopo la scrittura: stampa solo i numeri di requirement doppi
grep -rhoE '^\| R[0-9]+ ' architecture/requirements | sort | uniq -d
```

## Il front matter

Ogni oggetto comincia con `type`, `id` e `status`. L'`id` è `ADR<n>` o `OQ<n>` per un oggetto numerato, e lo slug senza la data per gli altri. Il field `togaf` contiene il riferimento alla sezione di TOGAF 10. Gli altri field dipendono dall'oggetto:

| Cartella | Altri field | `togaf` |
| --- | --- | --- |
| `decisions/` | `date`, `session`, i legami | `C220-Part4e §7.5 Governance Repository` |
| `open-questions/` | `date`, `session`, `closed_by` | assente, perché TOGAF non ha questo oggetto |
| `requirements/` | `declared`, `approved` | `C220-Part4e §7.6 Architecture Requirements Repository` |
| `principles/` | `lessons`, `declared`, `revised` | `C220-Part2e §2.3 Components of Architecture Principles, Table 2-1` |
| `viewpoints/` | `stakeholder`, `declared`, `approved` | `C220-Part0e §4.21 Architecture Viewpoint` |
| `lessons-learned/` | `principles` | `C220-Part1e §10.3.7 Complete the Architecture Development Cycle and Document Lessons Learned` |
| `landscape/` | `declared`, `approved` | `C220-Part4e §7.2 Architecture Landscape` |
| `reference-library/` | nessuno | `C220-Part4e §7.3 Reference Library` |
| `capabilities/` | `declared`, `approved` | `C220-Part0e §4.28 Business Capability` |
| `stakeholder-map.md` | `declared`, `approved` | `C220-Part2e §3.4 Template Stakeholder Map` |

- `session` è l'id della conversazione in cui l'oggetto viene creato, che leggi dalla variabile d'ambiente `CLAUDE_CODE_SESSION_ID`
- ogni data è scritta in un posto solo: la data di una lesson learned si trova nel nome del file e non cambia, mentre le altre si trovano nel front matter e cambiano con le revisioni, tranne `approved`, che cambia solo con l'approvazione dell'umano
- `lessons` e `principles` elencano gli id delle lesson learned e dei principle collegati, per esempio `[queue-without-ui]`

## Le sezioni

| Cartella | Titolo `#` e sezioni `##` |
| --- | --- |
| `decisions/` | `# ADR<n> — <la decision in una frase>`, poi Contesto, Decisione, Conseguenze |
| `open-questions/` | `# OQ<n> — <la question>`, poi Contesto, Alternative, Default |
| `requirements/` | I requirement, La verifica |
| `principles/` | Statement, Rationale, Implications |
| `viewpoints/` | il Concern in apertura, poi Domande a cui la view risponde, Livelli, Fonti dei dati |
| `lessons-learned/` | Segnale, Correzione |
| `landscape/` | una sezione per fase, con l'evento che avvia la fase, i controlli, gli esiti e gli strumenti |
| `reference-library/` | una sezione per ricerca, intitolata con la domanda, con i field Esito, Misurato, Limiti e Materiale |
| `capabilities/` | `# <la capability>`, l'apertura con l'abilità e il suo destinatario, poi Oggi, Target, Gli increment |
| `stakeholder-map.md` | `# Stakeholder Map`, l'apertura, poi la tabella degli stakeholder |

- il testo e i titoli sono scritti nella lingua del progetto, tranne Statement, Rationale e Implications, che sono i nomi di TOGAF; i nomi e i valori dei field del front matter restano in inglese
- la Decisione riporta anche le alternative scartate con il motivo, e le parole dell'umano alla lettera quando la decision è sua
- il Default di una open question stabilisce che cosa accade finché nessuno risponde
- il Materiale di una ricerca indica il repo, il commit e il path da cui recuperare il report

**Un file di `requirements/` contiene una tabella, con un requirement per riga:**

```markdown
| Id | Requirement | Fonte | Task | Stato |
| --- | --- | --- | --- | --- |
| R7 | <la regola, in una o due frasi verificabili> | <l'ADR o il documento che ne contiene il perché> | T12, <progetto>·T34 | soddisfatto |
```

**La colonna Task contiene gli id delle task o delle epiche che realizzano il requirement**, oppure è vuota. Un id ha la forma `T<n>` per una task dello stesso progetto e `<progetto>·T<n>` negli altri casi, e più id sono separati da una virgola.

- **quando si compila**: quando dal requirement nasce una task. La richiesta dell'umano di creare una task da un requirement vale anche come direttiva per la sola cella Task di quel requirement. La session che esegue la task non modifica la cella
- **l'id resta** dopo la chiusura della task, anche quando la task non compare più nella lista. Viene tolto solo se la task è abbandonata senza realizzare il requirement

Lo Stato vale `soddisfatto`, `in parte`, `non soddisfatto` o `rinviato`. Con `in parte` e `non soddisfatto` riporta anche che cosa manca, e con `rinviato` il segnale osservabile che rende dovuto il requirement. La verifica contiene il comando che controlla ogni requirement. Uno stato cambia solo con una prova fornita da un comando, dall'umano o da un agente che non ha scritto il codice.

## La Business Capability, la Stakeholder Map e il livello

**Un file di `capabilities/` descrive una Business Capability, ed è la sua Capability Architecture** (C220-Part3e §3.2). Va scritto quando un'abilità del business cresce per increment attraverso più task, per esempio un'automazione che viene accesa per livelli. Non va scritto per una feature che non cresce per increment, che resta descritta dal suo file di `requirements/`, né per un componente. La sezione Oggi descrive come l'abilità viene realizzata ora, con i puntatori ai requirement, alle spec e ai componenti, e la sezione Target lo stato a cui tende. Gli increment formano una tabella:

```markdown
| Increment | Che cosa consegna | Stato | Task | Fonte |
| --- | --- | --- | --- | --- |
| 1 | <il valore che l'increment consegna, verificabile> | in uso | T12 | <l'ADR, la spec o il documento> |
```

Lo Stato di un increment vale `in uso`, `in corso` o `target`, e la colonna Task segue le regole della colonna Task dei requirement.

**`stakeholder-map.md` elenca gli stakeholder del progetto**, uno per riga:

```markdown
| Stakeholder | Ruolo | Concern | Classe | Che cosa decide o riceve |
| --- | --- | --- | --- | --- |
| <persona o gruppo> | <il ruolo nel progetto> | <ciò che gli interessa dell'architettura> | key players | <le decision che prende, o gli oggetti che riceve> |
```

La Classe è una delle quattro della griglia potere-interesse di TOGAF: `key players`, `keep satisfied`, `keep informed` o `minimal effort` (C220-Part2e §3.3.3). Il file va scritto in ogni progetto che ha stakeholder oltre all'umano, e aggiornato quando uno stakeholder entra o esce. Un registro degli stakeholder già tenuto dal team del cliente non viene copiato: la Stakeholder Map ne classifica gli stakeholder principali e rimanda al registro. Un fatto sconosciuto, come un ruolo non confermato, viene scritto come tale.

**Il livello dell'architettura del progetto è dichiarato in una riga di §Questo progetto di `architecture/INDEX.md`**: `Strategic`, per il progetto che contiene gli oggetti comuni, oppure `Segment`, per un progetto fuori dalla famiglia loom. Una Capability Architecture non è un progetto ma un file di `capabilities/`. La roadmap di un progetto è la roadmap del suo livello.

## L'ADR di una modifica

**Chi cambia il testo di un oggetto già scritto scrive anche l'ADR che ne contiene il perché, nello stesso commit.** L'ADR è dovuto anche per una decision che vincola più progetti. Non è dovuto per uno stato aggiornato, per una cella Task compilata, per una correzione di forma, per un link o per un file spostato.

- **un requirement modificato o aggiunto** cita l'ADR nella colonna Fonte, accanto alle fonti che restano valide
- **un ADR che genera o modifica requirement** li elenca nelle Conseguenze, anche quando appartengono a un altro progetto
- **più decision prese insieme sullo stesso tema** vengono scritte in un solo ADR

## I legami

Una chiusura, una modifica o una sostituzione viene scritta in entrambi gli oggetti che lega, nel front matter con l'id e nel testo con un link markdown sotto il titolo. Più id si scrivono in una lista, `[ADR12, ADR20]`.

| L'oggetto nuovo | L'altro oggetto | Effetto sull'altro oggetto |
| --- | --- | --- |
| `closes: OQ<n>` | `closed_by: ADR<n>` | `status: closed` |
| `amends: ADR<n>` | `amended_by: ADR<n>` | lo status resta `accepted` |
| `supersedes: ADR<n>` | `superseded_by: ADR<n>` | `status: superseded` |

Una open question decisa viene chiusa con un ADR. Una semplice citazione riceve il link solo nel testo che la contiene.

## Il commit

Il commit contiene l'oggetto, l'ADR e gli oggetti legati, e dichiara i propri path, così che il lavoro di altre session resti escluso:

```bash
git add -- <path>... && git commit -m "architecture: <che cosa cambia>" -- <path>...
```

Quando il lavoro in corso prescrive una propria forma del commit, vale quella forma, e l'ADR resta nello stesso commit della modifica.

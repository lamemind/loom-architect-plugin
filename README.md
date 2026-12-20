# loom-architect

> Stato e requisiti rinviati: cappello privato loom-works · `architecture/requirements/loom-architect.md` — un limite del plugin si registra lì.

Il plugin architect della famiglia loom. In ogni progetto la cartella `architecture/` contiene gli oggetti che durano oltre il lavoro che li ha prodotti: decision, open question, requirement, principle, viewpoint, lesson learned, processi in uso ed esiti delle ricerche, con i nomi di TOGAF 10. Il plugin contiene il formato di questi oggetti, e installa l'indice con cui ogni session del progetto sa che gli oggetti esistono e quando può scriverli.

La figura che svolge la funzione di architettura non è ancora nel plugin.

## Installazione

```
/plugin marketplace add lamemind/claude-marketplace
/plugin install loom-architect@lamemind
```

## Che cosa contiene

- **la skill `write-object`**, che una session carica prima di scrivere un file sotto `architecture/`: nome del file, numero, front matter, sezioni e legami di ogni oggetto, e i casi in cui una modifica richiede un ADR
- **il template dell'indice**, `templates/INDEX.md`, con il contratto della cartella, gli otto tipi di oggetto e il criterio con cui una decision diventa un ADR
- **lo script `scripts/install-index.sh`**, che installa l'indice in un progetto
- **il contratto del triage**, `triage/contract.md`, che la conversazione di triage di una change request riceve nel primo messaggio: come esamina la change request, gli esiti ammessi, le azioni riservate all'umano, l'output, e come esegue la risposta dell'umano
- **lo script `scripts/triage.py`**, che accoda un triage per ogni change request aperta, avvia la conversazione e ne scrive la proposta nella change request
- **lo script `scripts/check-delegation.py`**, che confronta la soluzione di un triage con la delega dell'umano

Il formato di una change request non appartiene a questo plugin: si trova nel plugin `loom-feedback`.

## L'indice in un progetto

```bash
loom-architect-plugin/scripts/install-index.sh <project-root> [--shared <project>] [--dry-run]
```

Lo script scrive `architecture/INDEX.md` e ne aggiunge l'import al `CLAUDE.md` del progetto, che viene creato se manca. Non esegue commit. Con `--dry-run` stampa le modifiche senza scrivere nessun file.

**Il file installato ha due parti.** Il testo che precede `## Questo progetto` appartiene al template, e ogni esecuzione dello script lo riscrive. La sezione `## Questo progetto` contiene le righe proprie del progetto, e lo script non la modifica mai. Per aggiornare l'indice di un progetto dopo una modifica del template si esegue di nuovo lo stesso comando.

- **`--shared <project>`** indica il progetto che contiene gli oggetti comuni a più progetti, e l'indice riceve la riga che lo nomina. Il valore non viene conservato: ogni esecuzione senza l'argomento rimuove la riga
- **un indice scritto a mano**, cioè senza la sezione `## Questo progetto`, non viene sostituito: lo script termina con exit code 1 e non modifica niente. Chi installa l'indice sposta prima le righe proprie del progetto sotto quella sezione
- **un file ignorato da git** viene scritto comunque, con una riga `warning:` nell'output

Exit code: **0** indice installato o già aggiornato · **1** il progetto non è pronto, e nessun file è cambiato · **2** argomenti non validi.

## Il triage delle change request

```bash
loom-architect-plugin/scripts/triage.py enqueue --project <id> --delegation <delegation-file> \
  --projects <registry.json> --shared <architecture-folder> --shuttle-home <shuttle-folder> [--dry-run]
```

Il comando scrive nella coda dello shuttle, nella lane `triage`, un job per ogni change request del progetto che è aperta e non ha ancora un triage. `--project` può essere ripetuto, e `--every-project` comprende tutti i progetti del registro. Con `--dry-run` il comando stampa l'elenco e non scrive niente. Restano esclusi un file con modifiche non committate e una change request il cui triage è già in coda o in corso.

- **`--delegation`** è il file della delega, descritto nella sezione seguente
- **`--projects`** è il registro dei progetti, un file JSON con la chiave `projects`
- **`--shared`** è la cartella `architecture/` con gli oggetti comuni a più progetti, che ogni triage può leggere
- **`--shuttle-home`** è la cartella di stato dello shuttle. Senza l'argomento vale la variabile `LOOM_SHUTTLE_HOME`

**Ogni job contiene il path assoluto dello script che lo ha accodato**, quindi i triage usano il contratto della stessa versione del plugin.

Il job esegue `triage.py run`, che avvia una conversazione nel progetto della change request. La conversazione legge soltanto: non ha server MCP, ogni comando che modifica qualcosa viene negato, e le regole `allow` dei settings del progetto non valgono. Il `CLAUDE.md` del progetto resta nel suo contesto. L'ultima riga dell'output riporta l'esito:

| Esito | Significato |
| --- | --- |
| `proposed` | la proposta è nella change request, che resta aperta e aspetta la risposta dell'umano |
| `applied` | la delega ammetteva la soluzione, e la change request è chiusa con `decided-by: delegate` |
| `skipped` | la change request non era più aperta, aveva già un triage oppure aveva modifiche non committate |
| `discarded` | un'altra session ha modificato la change request durante il triage, e la proposta è stata scartata |
| `refused` | un hook ha rifiutato il commit anche dopo due correzioni del testo, e il file è quello di prima |

Ogni commit contiene il solo file della change request, e lo script non esegue mai un push. Una change request senza proposta viene accodata di nuovo dall'esecuzione successiva di `enqueue`. Per rispondere a una proposta l'umano riprende la conversazione, il cui id si trova nel field `triage-session`.

Exit code di `enqueue`: **0** job scritti o elencati · **2** argomenti, registro o delega non validi. Exit code di `run`: **0** il job ha lavorato, con qualunque esito · **1** un guasto della conversazione o di git · **2** argomenti non validi · **143** job interrotto.

## La delega del triage

```bash
loom-architect-plugin/scripts/check-delegation.py validate <delegation-file> --projects <registry.json>
loom-architect-plugin/scripts/check-delegation.py decide <delegation-file> --projects <registry.json> --project <id> \
  --case-type <type> --outcome <outcome> --confidence <number> [--reserved-action <id>]...
```

La delega è un file markdown dell'umano, che si trova fuori dal plugin e contiene i tipi di caso e le soglie. Il formato delle sue due tabelle è descritto nell'header dello script. Con `decide` lo script termina con exit code 0 soltanto quando la delega permette al triage di applicare la soluzione senza l'umano: la confidenza supera la soglia del tipo di caso, l'esito è ammesso e la soluzione non comprende azioni riservate all'umano. Con `validate` controlla il solo formato.

Exit code: **0** soluzione delegata, o file valido · **1** soluzione non delegata · **2** argomenti o delega non validi. Una delega con una riga sbagliata non delega niente.

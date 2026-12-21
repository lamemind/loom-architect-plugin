# Architecture

<!-- Testo scritto da install-index.sh di loom-architect. Le righe proprie del progetto vanno sotto «Questo progetto». -->

`architecture/` è la cartella protetta del progetto.

- Chi esegue un lavoro MUST NOT scrivere in `architecture/` senza una direttiva esplicita: un DLV `[ARCHITECTURE]`, una richiesta dell'umano, oppure il contratto delle change request, per `architecture/change-requests/` e gli oggetti obsoleti dopo una decisione.
- Un DLV `[ARCHITECTURE]` può modificare anche il resto del progetto, compresi test e commenti, ma MUST NOT cambiare il funzionamento del codice.
- La funzione di architettura è in capo all'umano. Le sue parti si automatizzano una alla volta, con una delega scritta dall'umano.

**Ogni cartella contiene un tipo di oggetto, e viene creata con il suo primo oggetto.**

| Cartella | Contenuto |
| --- | --- |
| `decisions/` | decision prese, gli ADR |
| `open-questions/` | cose da decidere |
| `requirements/` | requirement di ogni feature in uso, con il loro stato |
| `principles/` | regole che guidano le scelte |
| `viewpoints/` | domande a cui una view risponde |
| `lessons-learned/` | errori riconosciuti, con la correzione |
| `landscape/` | processi in uso che attraversano più componenti |
| `reference-library/` | esiti delle ricerche |
| `capabilities/` | Business Capability, con la baseline, il target e gli increment |

Gli stakeholder del progetto sono elencati in `stakeholder-map.md`, e il livello della sua architettura (Strategic, Segment o Capability) è dichiarato in «Questo progetto».

**Con la direttiva, una cosa da decidere diventa una open question. Una decision diventa un ADR quando cambia il testo di un oggetto o vincola più progetti.** Chi modifica l'oggetto scrive l'ADR nello stesso commit, e un requirement modificato cita l'ADR nella colonna Fonte. Uno stato aggiornato, una correzione di forma, un link o un file spostato non richiedono un ADR.

**Prima di scrivere o modificare un oggetto carica la skill `loom-architect:write-object`**, che contiene il formato.

Gli oggetti che riguardano più progetti si trovano nell'`architecture/` di `{{SHARED_PROJECT}}`.

## Questo progetto

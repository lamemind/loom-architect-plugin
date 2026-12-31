# Architecture

`architecture/` è la cartella protetta del progetto.

- Chi esegue un lavoro MUST NOT scrivere in `architecture/` senza una direttiva esplicita: un DLV `[ARCHITECTURE]`, una richiesta dell'umano, una chat dichiarata con `/loom-architect:architecture`, un work package confermato nella roadmap, per la cella Task dei requirement e del record, oppure il contratto delle change request, per `architecture/change-requests/` e gli oggetti obsoleti dopo una decisione.
- Un DLV `[ARCHITECTURE]` può modificare anche il resto del progetto, compresi test e commenti, ma MUST NOT cambiare il funzionamento del codice.
- La funzione di architettura è in capo all'umano. Le sue parti si automatizzano una alla volta, con una delega scritta dall'umano.

Questo contratto non viene iniettato ai subagent.

**Ogni tipo di oggetto ha una sede, che viene creata con il suo primo oggetto.**

| Sede | Contenuto |
| --- | --- |
{{OBJECT_TYPES}}

**Con la direttiva, una cosa da decidere diventa una open question. Una decision diventa un ADR quando cambia il testo di un oggetto o vincola più progetti.** Chi modifica l'oggetto scrive l'ADR nello stesso commit, e un requirement modificato cita l'ADR nella colonna Fonte. Uno stato aggiornato, una correzione di forma, un link o un file spostato non richiedono un ADR.

**Prima di scrivere o modificare un oggetto carica la skill `loom-architect:write-object`**, che contiene il formato e dice quando usare ogni tipo.

{{SHARED_PROJECT}}

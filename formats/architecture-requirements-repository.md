**Ogni feature ha un proprio file**, `architecture/requirements/<feature>.md`, e un requirement che riguarda tutto il progetto viene scritto in `architecture/requirements/<progetto>.md`.

```markdown
---
type: architecture-requirements-repository
id: <feature>
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §7.6 Architecture Requirements Repository
---

# Requirements repository di <feature>

## I requirement

| Id | Requirement | Fonte | Task | Stato |
| --- | --- | --- | --- | --- |
| R7 | <la regola, in una o due frasi verificabili> | <l'ADR o il documento che ne contiene il perché> | T12, <progetto>·T34 | soddisfatto |

## I requirement in draft

- **<il titolo della parte>** ([AV<n>](<il link alla Vision>)): nuovi R12 e R13; modificati R7

## La verifica
```

**Gli id dei requirement di un progetto formano una sola serie** per tutti i file di `requirements/`. Gli id ritirati restano in una riga `Ritirati:` in fondo al file e non vengono riusati.

**La colonna Task contiene gli id delle task o delle epiche che realizzano il requirement**, oppure è vuota. Un id ha la forma `T<n>` per una task dello stesso progetto e `<progetto>·T<n>` negli altri casi, e più id sono separati da una virgola.

- **quando si compila**: quando dal requirement nasce una task. La richiesta dell'umano di creare una task da un requirement vale anche come direttiva per la sola cella Task di quel requirement, e lo stesso vale per un work package approvato nella roadmap, per i requirement che il work package comprende. La session che esegue la task non modifica la cella
- **l'id resta** dopo la chiusura della task, anche quando la task non compare più nella lista. Viene tolto solo se la task è abbandonata senza realizzare il requirement

**Lo Stato vale `soddisfatto`, `in parte`, `non soddisfatto` o `rinviato`.** Con `in parte` e `non soddisfatto` riporta anche che cosa manca, e con `rinviato` il segnale osservabile che rende dovuto il requirement. Uno stato cambia solo con una prova fornita da un comando, dall'umano o da un agente che non ha scritto il codice.

- **la verifica** contiene il comando che controlla ogni requirement
- **un requirement modificato o aggiunto** cita nella colonna Fonte l'ADR della modifica, accanto alle fonti che restano valide. Un requirement nuovo derivato da una Request piccola cita il link alla Request, e il suo commit non contiene un ADR

**La sezione «I requirement in draft» elenca i requirement nuovi o modificati che l'umano non ha ancora approvato**, in un file che ha già lo status `approved`. Il file resta `approved`, e chi lo legge trova nella sezione gli id dei testi non ancora in vigore:

- **una riga per ogni parte di una Vision**, con gli id scritti uno per uno oppure in un intervallo, «da R12 a R15»
- **quando si scrive**: nello stesso commit che aggiunge o modifica i requirement
- **quando si rimuove**: con il sì dell'umano alla parte, oppure quando la parte viene abbandonata, insieme ai testi che non valgono più. La sezione viene eliminata quando resta vuota
- **di un requirement modificato** il testo in vigore è quello precedente, che si legge nella storia di git
- **nessuna task nasce da un requirement in draft**, e `state-analysis` non lo propone come lavoro mancante

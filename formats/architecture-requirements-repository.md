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

## La verifica
```

**Gli id dei requirement di un progetto formano una sola serie** per tutti i file di `requirements/`. Gli id ritirati restano in una riga `Ritirati:` in fondo al file e non vengono riusati.

**La colonna Task contiene gli id delle task o delle epiche che realizzano il requirement**, oppure è vuota. Un id ha la forma `T<n>` per una task dello stesso progetto e `<progetto>·T<n>` negli altri casi, e più id sono separati da una virgola.

- **quando si compila**: quando dal requirement nasce una task. La richiesta dell'umano di creare una task da un requirement vale anche come direttiva per la sola cella Task di quel requirement, e lo stesso vale per la conferma di un work package nella roadmap, per i requirement che il work package comprende. La session che esegue la task non modifica la cella
- **l'id resta** dopo la chiusura della task, anche quando la task non compare più nella lista. Viene tolto solo se la task è abbandonata senza realizzare il requirement

**Lo Stato vale `soddisfatto`, `in parte`, `non soddisfatto` o `rinviato`.** Con `in parte` e `non soddisfatto` riporta anche che cosa manca, e con `rinviato` il segnale osservabile che rende dovuto il requirement. Uno stato cambia solo con una prova fornita da un comando, dall'umano o da un agente che non ha scritto il codice.

- **la verifica** contiene il comando che controlla ogni requirement
- **un requirement modificato o aggiunto** cita nella colonna Fonte l'ADR della modifica, accanto alle fonti che restano valide. Un requirement nuovo derivato da una Request confermata cita il link alla Request, e il suo commit non contiene un ADR

**Ogni funzione valutata ha un proprio file**, `architecture/capability-assessments/<funzione>.md`, che confronta ciò che esiste oggi con ciò che l'umano vuole.

```markdown
---
type: capability-assessment
id: <funzione>
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §4.2.10 Capability Assessment
---

# <la funzione, e il modello con cui viene confrontata>

<che cosa confronta il file, e il significato di ogni valore delle colonne>

## <una sezione per gruppo di righe>

| <la voce valutata> | Oggi | Voluto | Da noi |
| --- | --- | --- | --- |
| <la voce> | a metà | sì | <che cosa ne esiste, con i link> |

## Le righe da decidere

| <la voce valutata> | Proposta | Motivo |
| --- | --- | --- |
```

- **ogni riga ha due stati**: Oggi descrive ciò che esiste, e Voluto ciò che l'umano vuole. La differenza è il lavoro ancora da svolgere
- **Oggi** vale `in uso`, `a metà` oppure `assente`
- **Voluto** vale `sì`, `no` oppure `da decidere`. Un valore `sì` o `no` viene deciso dall'umano, e la riga cita l'ADR che lo contiene. La proposta dell'agente resta nella tabella delle righe da decidere
- **il file contiene i giudizi, e non le cifre** che si ricavano dai file
- **il file viene aggiornato sul posto**, nello stesso commit dell'ADR che adotta o scarta una voce

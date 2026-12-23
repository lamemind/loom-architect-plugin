**Il progetto ha una sola mappa**, `architecture/stakeholder-map.md`, che elenca gli stakeholder e classifica ciascuno in base al suo potere e al suo interesse.

```markdown
---
type: stakeholder-map
id: stakeholder-map
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part2e §3.4 Template Stakeholder Map
---

# Stakeholder Map

<chi sono gli stakeholder del progetto, e l'eventuale registro da cui la mappa li sceglie>

| Stakeholder | Ruolo | Concern | Classe | Che cosa decide o riceve |
| --- | --- | --- | --- | --- |
| <persona o gruppo> | <il ruolo nel progetto> | <ciò che gli interessa dell'architettura> | key players | <le decision che prende, o gli oggetti che riceve> |
```

- **la Classe** è una delle quattro della griglia potere-interesse di TOGAF: `key players`, `keep satisfied`, `keep informed` o `minimal effort` (C220-Part2e §3.3.3)
- **un registro degli stakeholder già tenuto dal team del cliente non viene copiato**: la mappa ne classifica gli stakeholder principali e rimanda al registro
- **un fatto sconosciuto**, come un ruolo non confermato, viene scritto come tale

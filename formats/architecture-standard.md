**Ogni argomento ha un proprio file**, `architecture/standards-library/<argomento>.md`, che contiene le regole rispettate da chi esegue il lavoro.

```markdown
---
type: architecture-standard
id: <argomento>
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §7.4 Standards Library
---

# <l'argomento>

**<a quale lavoro si applicano le regole, e che cosa resta fuori>**

1. **<la regola>**: <come si applica>
```

- **ogni regola è numerata**, così che un altro testo la possa citare
- **un testo che precisa uno standard più generale** lo dichiara, e in caso di conflitto prevale

**Uno standard viene importato soltanto se vincola il lavoro di ogni session**, e dopo l'approvazione dell'umano. Quando nessuna session ne ha sempre bisogno, il testo resta da leggere su richiesta.

- **uno standard di un solo progetto** viene importato dall'`architecture/INDEX.md` del progetto
- **uno standard di tutti i progetti** viene scritto nel progetto degli oggetti comuni e importato dal `CLAUDE.md` dell'utente, così che ogni session lo riceva una volta sola

## Il file delle aree delle Request

**Un progetto può dichiarare a quali aree appartengono le sue Request**, nel file `architecture/standards-library/request-routing.md`. Il triage sceglie un'area della tabella e assegna la Request alla Vision di quell'area. Senza il file confronta la Request con le sole Vision, e i gruppi dipendono dall'ordine di arrivo delle Request.

```markdown
---
type: architecture-standard
id: request-routing
status: draft
declared: <AAAA-MM-GG>
approved:
togaf: C220-Part4e §7.4 Standards Library
---

# Le aree delle Request del negozio online

**Il file stabilisce a quale Vision appartiene una Request del negozio.** Il testo appartiene all'umano, che ne approva ogni modifica, tranne la cella Vision.

## Le linee guida

1. **Le Request si raggruppano per pagina**: vale la pagina in cui l'umano troverebbe il risultato, e non l'argomento della Request.

## Le aree

| Area | Comprende | Non comprende | Vision |
| --- | --- | --- | --- |
| Ricerca | i filtri, l'ordine dei risultati, i suggerimenti | la scheda di un prodotto | [AV2](../architecture-visions/AV2-product-search.md) |
| Carrello | i prodotti scelti, le quantità, il totale | il pagamento | |
```

- **il testo appartiene all'umano.** È l'umano a chiedere la creazione del file, e nessun agente la propone. Ogni modifica delle linee guida, di un'area o delle colonne Comprende e Non comprende richiede il suo sì, e ha il proprio ADR nello stesso commit
- **il file vale soltanto con lo status `approved`**, che l'umano assegna al testo intero. Una modifica successiva non cambia lo status né la data in `approved`
- **il triage legge l'intero testo**, quindi una linea guida nuova vale dalla Request successiva
- **la tabella è una sola**, con queste quattro colonne in quest'ordine, e ha almeno un'area. Il triage la riconosce dai nomi delle colonne, che restano questi in ogni lingua. Una `|` dentro una cella è scritta `\|`
- **il nome di un'area** è unico, anche senza contare maiuscole e spazi. Non può essere `new`, né l'id di una Vision
- **la cella Vision** contiene il link a una sola Vision esistente di questo progetto, a partire da `standards-library/`, oppure resta vuota. Il triage crea la Vision con la prima Request dell'area, e ne scrive il link: non creare una Vision vuota per compilare la cella. Due aree possono indicare la stessa Vision
- **una modifica della sola cella Vision** aggiorna un link: non richiede né un sì né un ADR

**Una tabella che non rispetta queste regole ferma il triage di ogni Request del progetto**, finché il file non viene corretto.

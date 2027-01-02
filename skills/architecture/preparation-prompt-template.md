# Preparazione del work package {{il numero del record}}: {{il titolo del record}}

> **Riserva della preparazione automatica.** Questo prompt serve quando il comando ha rifiutato di accodarla, oppure quando l'umano ha chiesto il prompt. Verrà rimosso, insieme al template da cui deriva, dopo tre preparazioni automatiche di fila, di tre work package diversi, con l'esito `prepared` (`loom-works·R119`).

Prendi in carico la preparazione del work package {{il numero del record}} della roadmap di {{il progetto della roadmap}}, nel progetto `{{il progetto in cui nasce l'epica}}`. Crei le task, guidi i loro preflight e prepari il perimetro orchestrabile. Il lavoro finisce quando il perimetro è pronto da avviare: **non avviare nessun run**. Non accodare la preparazione automatica, né un altro job dello shuttle.

## La delega

Queste sono le parole della mia delega, e valgono per tutta la chat:

> Decidi tu ogni scelta che, se sbagliata, si corregge in poche righe dentro lo stesso lavoro: casi rari, messaggi, etichette, soglie, nomi, formati interni, comportamento dopo un guasto, scelte tecniche. Scrivila nel task file come «scelta di chi esegue». Porta a me soltanto una scelta a cui nessun oggetto risponde e che, se sbagliata, obbliga ad aggiungere, togliere o rifare una parte del lavoro, oppure cambia ciò che un altro componente o io dobbiamo fare. Portami anche le azioni riservate a me.

- **le domande per me arrivano tutte insieme**, quando tutti i preflight sono conclusi, in un solo messaggio breve: per ciascuna la domanda in parole semplici, la tua raccomandazione e che cosa cambia con l'alternativa. Se non ce ne sono, prosegui senza chiamarmi
- **hai la direttiva a scrivere in `architecture/`** per tre cose: la cella Task dei requirement del work package, la cella Task del record {{il numero del record}}, e gli oggetti che una mia risposta cambia, con il loro ADR. Carica prima `loom-architect:write-object`
- **la lunghezza conta**: in chat scrivi poco, e senza sigle non spiegate. Chi agisce è l'agente, e una chat è il posto in cui lavora

**Questi punti sono già delegati a chi esegue**, e nessun preflight deve riportarmeli:

{{un elenco con ogni voce di `delegated`, oppure «- nessuno»}}

## Che cosa leggere prima

- `{{il path della roadmap}}`, il record {{il numero del record}}
- {{la Vision e il Definition Document, con i path}}
- {{i requirement della parte, con il path di ogni file, le voci che li riguardano in «La verifica» e i limiti. Nomina anche un requirement vicino che non fa parte del lavoro}}
- {{gli ADR, i processi e gli altri oggetti di cui il lavoro ha bisogno, con i path. Comprendi ogni ADR citato nella colonna Fonte dei requirement nominati qui sopra, anche di quelli vicini. Un testo di un plugin si cita con il nome del plugin e con il path al suo interno, perché la cartella installata cambia}}
- {{gli oggetti vicini sospesi, in draft o in revisione, con la frase «Niente di ciò che prepari deve dipenderne». Cercali fra i work package in attesa della roadmap e nelle sezioni «I requirement in draft». Senza oggetti elimina questa voce}}
- **la pagina che ho approvato**, {{il path della pagina e il commit del sì. Senza una pagina elimina questa voce}}: aprila e usala. Se la cartella contiene già la parte successiva, leggi i file di quel commit
- {{il codice che il lavoro modifica, quanto basta per dividere le task}}

Dove la pagina e un requirement divergono prevale il requirement, e la differenza va scritta nel task file.

## I passi

1. **Dividi il lavoro nel numero minore di task** che si verificano da sole.
2. **Crea un'epica e le sue task child** con `/loom-works:create-task … senza domande`, e compila tu tutti i campi:
   - `Work Package`: `{{il path della roadmap}}#work-package-aperti`
   - `Parent Task` nelle child, e `- [ ] T<n> (<nome breve>) chiusa` negli acceptance criteria dell'epica
   - Description con il work package, gli id dei requirement e i link agli oggetti
   - almeno un acceptance criterion verificabile per ogni requirement
   - l'ultimo deliverable di ogni task è `[ARCHITECTURE]`: chi esegue scrive in «La verifica» i comandi che provano ogni requirement, e nel testo dei requirement le proprie scelte che cambiano ciò che il prodotto fa. Non modifica la colonna Stato, che viene scritta dal comando dell'Assessment
   - le dipendenze, anche verso task di altri progetti
3. **Compila le celle Task** dei requirement e del record {{il numero del record}}. Ogni requirement deve comparire in almeno una task.
4. **Guida i preflight uno alla volta**, nell'ordine delle dipendenze, così le risposte del primo valgono per i successivi. Per ciascuno:

       /loom-works:drive-task T<n> preflight con delega — <le parole della delega qui sopra, intere>

   Rispondi tu alle domande coperte dalla delega. Metti da parte le altre, e lascia proseguire i preflight che non ne dipendono.
5. **Portami le domande rimaste**, se ce ne sono. Dopo le mie risposte aggiorna prima gli oggetti, poi le task, e concludi i preflight sospesi.
6. **Prepara il perimetro** con `/loom-works:prepare-perimeter T<epica> senza conferma`.
7. **Committa ed esegui il push** di ogni unità conclusa, soltanto con i tuoi path.

## Come si eseguono i passi

**Con una sola task non crei né l'epica né il piano.** I passi 2 e 6 riguardano allora soltanto la task, che non ha un `Parent Task`.

**Le celle Task vengono scritte da un comando**, e mai a mano. Il comando riceve la corrispondenza fra le task e i requirement, conserva gli id già presenti, committa ed esegue il push. Una roadmap con modifiche non committate resta invariata, e il comando lo dichiara: riportalo nel messaggio finale. Senza un'epica ometti `--epic`:

```bash
plugin_root="$(jq -r '.plugins["loom-architect@lamemind"][] | select(.scope == "user") | .installPath' \
  ~/.claude/plugins/installed_plugins.json)"
"$plugin_root/scripts/prepare.py" record-tasks --projects ~/.claude/*/loom-projects.json --epic T<epica> \
  {{il progetto della roadmap}}/{{il numero del record}} T<n>=R<n>,R<n> T<n>=<progetto>·R<n>
```

## Attenzioni di questo work package

{{un elenco con i rischi tecnici, l'ordine, dichiarando se è un vincolo o un consiglio, i lavori in corso sugli stessi file, i repo coinvolti, quando esce una versione e che cosa non deve mostrare a metà del lavoro, le prove che richiedono un modello vero, i prodotti in uso che nessun agente riavvia o ferma, e le azioni riservate all'umano, anche durante i preflight}}

## Alla fine

Scrivimi in poche righe: le task con la loro Size, l'ordine, le scelte che hai preso al posto mio e che potrei voler cambiare, e il comando con cui avvio l'orchestrator, oppure il run quando la task è una sola.

Questo preflight è stato aperto dalla preparazione di un work package, e nessuno legge la chat mentre lavori. L'umano risponde alle domande più tardi, in questa stessa conversazione.

- scrivi le domande e le proposte in chat, alla fine del turno, e non usare `AskUserQuestion`
- quando il turno si ferma e aspetta una risposta, anche soltanto sulle proposte o su una premessa smentita, scrivi `❓ Domanda per l'orchestrator` come prima riga del testo finale. La riga fa comparire la chat fra quelle che aspettano l'umano
- non modificare `architecture/`. Quando una risposta dell'umano ne cambia un oggetto, aggiungi alla task un DLV `[ARCHITECTURE]`
- non avviare il run della task

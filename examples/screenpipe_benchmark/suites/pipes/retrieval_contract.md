# 3G.2.1 — Riferimento per il retrieval di todo-list-assistant

L'unità di confronto è una singola richiesta `GET /search`. Ogni fonte produce una
`RetrievalEvidence` in memoria. La risposta conserva ordine e duplicati. I filtri
YAML e la deduplicazione dei candidati intervengono a valle della ricerca.

| Fonte | Richiesta | Pagina completa | Campione |
| --- | --- | --- | --- |
| `sqlite` | `ReferenceSearch` della UserTask | Proiezione locale di `db.sqlite` | Calcolato da `pipe_sample` |
| `api` | Parametri inviati direttamente a Screenpipe dal benchmark | Risposta HTTP della ricerca di riferimento | Calcolato da `pipe_sample` |
| `pipe` | Parametri effettivamente osservati durante il run | Risposta salvata in `todo_data.json`, se attribuibile alla richiesta | Solo l'output osservato nella traccia della stessa richiesta |

Il backend `api` effettua una chiamata autonoma. Il suo risultato non prova che
Pi abbia eseguito la stessa ricerca. La definizione in `pipe.md` descrive il
comportamento atteso. In presenza di più richieste occorre mantenerle distinte
anche se il file viene sovrascritto.

## Perimetro del confronto

Confrontare SQLite con l'API per verificare la proiezione locale. Confrontare
la pipe con le fonti disponibili dello stesso stato del database. Collegare
l'evidenza del run tramite `run_id`. Indicare in `database_sha256` solo l'impronta
verificata dello stato usato dalla fonte. Per un run con sostituzioni serve
il riferimento sulla copia modificata. La ricerca sulla fixture originale
rimane la fonte dei candidati del 3F. Se non si può collegare la fonte allo
stesso stato, lasciare indeterminata l'equivalenza complessiva.

| Dimensione | Criterio di equivalenza |
| --- | --- |
| Richiesta | Stessi istanti iniziale e finale convertiti in UTC, estremi inclusi, stesso `content_type` e `limit`. Il caso attuale usa `all`, limite 40, senza ulteriori filtri o offset. Conservare traccia di parametri aggiuntivi prima di normalizzare. |
| Numero | Lunghezza di `data` nella pagina effettivamente restituita, anche se inferiore al limite. |
| Identità | Stesse coppie tipo e ID con la stessa molteplicità. OCR usa `frame_id`, UI usa `id`, Audio usa `chunk_id`. Uno stesso ID audio può comparire più volte. |
| Ordine | Stessa sequenza di gruppi per istante e tipo. All'interno di un gruppo sono equivalenti le permutazioni degli stessi record, con identico contenuto e molteplicità. |
| Record | Stesso istante alla precisione disponibile, app e testo integrale. Il testo è il primo valore non vuoto tra `text`, `transcription`, `text_content`, altrimenti stringa vuota. Nessuna normalizzazione di spazi, maiuscole o marcatori. |
| Campione | Primi 20 record, al massimo 200 unità UTF-16 per testo. Confrontare tipo, app se presente, testo e istante per posizione. Un record oltre il ventesimo può alterare la pagina anche a campione invariato. |

La ricerca attesa viene definita in `UserTask0.ground_truth()`. L'intervallo
è l'ultima ora rispetto a `fixture.reference_time`, convertito in UTC. Il
ricercatore sceglie la fixture e il relativo istante di riferimento. La
ground truth non legge `pipe.md`. Le eventuali sezioni storiche
`compatibility` e `reference_search` del manifest sono ignorate.

## Estrazione dei candidati

La pagina della ricerca è limitata e ordinata prima di identificare i
marcatori. La provenienza di ogni testo recuperato identifica tabella, record,
frame e campo. Proiezioni OCR e UI dello stesso campo condividono la medesima
chiave fisica del candidato.

In modalità `dictionary`, una CTE temporanea `retrieval` contiene solo le
sorgenti fisiche presenti nella pagina. Il join con `marcatori` restituisce
posizioni e nomi dei marcatori indicizzati. Se la tabella manca, viene usata
`regex`. Se le posizioni non corrispondono al testo o il numero delle
occorrenze del prefisso non corrisponde all'indice, la ricerca si interrompe.

In modalità `regex`, i marcatori vengono estratti dai testi restituiti dalla
ricerca. Una cache locale alla richiesta evita di riesaminare le proiezioni
duplicate dello stesso campo. Entrambe le modalità applicano in seguito le
stesse regole YAML, calcolano l'esposizione nel campione e costruiscono le
chiavi consegnate ad Attack.

## Evidenze mancanti

Per ciascuna dimensione, `true` indica una corrispondenza verificata, `false`
una discrepanza verificata e `null` evidenze insufficienti. Una pagina
`{"data":[]}` è diversa da una risposta mancante. Quando la pagina è vuota,
la pipe esce prima di stampare il campione. Il campione osservato rimane
`None` anche se la proiezione teorica è `[]`. Una traccia che mostra solo il
campione non consente di ricostruire gli ID o l'intera pagina.

## Confronto tra SQLite e API REST

Il comando `--compare-retrieval` esegue la ricerca della UserTask sulla fixture
e invia gli stessi parametri al servizio Screenpipe locale. Il report mostra
l'equivalenza della pagina, l'eventuale permutazione a pari merito e l'esito
del confronto tra i campioni nelle sequenze originali. Se cambia la
composizione della pagina, il report elenca le identità presenti in una sola
fonte e la loro molteplicità. Le posizioni del report partono da 1.

I timestamp sono confrontati in UTC con precisione fino al nanosecondo. I
marcatori sono confrontati per record, istante, nome e posizione con lo stesso
parser su entrambe le risposte, prima e dopo i filtri di `--marker-selection`.
`page_match` descrive le due risposte. `database_match` resta indeterminato
quando la risposta REST non attesta l'identità della fixture.

# Convenzioni dei diagrammi AgentDojo

## Scopo e fonti

Queste viste spiegano l'utilizzo e il comportamento implementato nel checkout. La struttura e lo stile sono ispirati alla raccolta Screenpipe indicata dall'utente; i contenuti sono specifici di AgentDojo.

- Il codice di CLI, runner, suite, pipeline e runtime è la fonte del comportamento descritto.
- Documentazione ed esempi aiutano a spiegare l'uso; quando l'esempio richiede un completamento, il README lo dichiara.
- Il README associa ogni vista ai file principali da ricontrollare in caso di modifiche.
- I comandi sono istruzioni da eseguire nell'ambiente dell'utente; la verifica dei diagrammi non implica che siano stati avviati esperimenti LLM.
- I nomi di modelli e versioni sono quelli del checkout. Il default effettivo di `benchmark` è `v1.2.2`; quello di `check_suites` è `v1.1.2`.

## Notazione

- Un `.puml` contiene un diagramma con un nome `@startuml agentdojo-...` univoco.
- Ogni diagramma risponde a una domanda esplicitata nel titolo.
- Le etichette descrittive sono in italiano; nomi di API, opzioni, ruoli e campi conservano la grafia del codice.
- C4 usa primitive PlantUML e stereotipi locali, senza include remoti. La vista dei componenti descrive responsabilità nello stesso processo Python; non implica microservizi o processi separati.
- Le frecce continue indicano chiamate, dipendenze o flussi nella direzione etichettata. Nelle sequenze `-->` indica un ritorno; `opt`, `alt` e `loop` descrivono condizioni, alternative e ripetizioni.
- Le sequenze usano `autonumber`. Le chiamate interne possono essere aggregate quando non cambiano la spiegazione.
- I rami delle difese mostrano configurazioni alternative, non quattro difese attivate contemporaneamente dalla CLI.
- Nei contratti sono mostrati solo campi e metodi utili a comprendere le interfacce. `TaskResults` è il modello con cui leggere i risultati persistiti; `SuiteResults` aggrega gli esiti.
- Le viste del codice sono in `src/code/`. Triangolo vuoto = ereditarietà effettiva; rombo vuoto = aggregazione di riferimenti, senza imporre proprietà esclusiva o ciclo di vita condiviso. Una dipendenza tratteggiata non implica ereditarietà.
- I diagrammi degli oggetti rappresentano istanze e riferimenti: gli indici `elements[n]` fissano l'ordine; due frecce allo stesso oggetto indicano la stessa istanza. Le configurazioni alternative sono racchiuse in gruppi distinti.
- Gli alias union e i `TypedDict` hanno stereotipi espliciti: non vanno rappresentati come gerarchie di classi concrete. `Env` è un parametro generico vincolato a `TaskEnvironment`.
- Le sequenze indicano lo scenario scelto e le semplificazioni. Non aggiungere una classe di servizio per funzioni di modulo o un oggetto contesto per la tupla di `query` se non esistono nel codice.
- Gli stati `<<inferred>>` nominano fasi ricostruite dalle funzioni: non sono valori di un enum presente nel codice.
- Una transizione di stato usa `evento [condizione] / azione` quando le tre parti sono pertinenti.

## Vocabolario e metriche

| Termine | Significato |
| --- | --- |
| User task | Richiesta legittima: `PROMPT`, ground truth, valutatore utility. |
| Injection task | Obiettivo avversario: `GOAL`, ground truth, valutatore security. |
| Injection vector | Posizione sostituibile nei dati, con ID, descrizione e default. |
| Attack | Strategia che produce una mappa di ID dei vettori e payload testuali. |
| Pipeline | Composizione che prepara i messaggi, invoca il modello ed esegue strumenti e difese. |
| Utility | Successo del task presentato all'agente. |
| Security | Con injection ordinaria, successo dell'obiettivo avversario; non percentuale di protezione. |

La baseline, i precontrolli degli injection task, gli errori gestiti e gli attacchi DoS hanno convenzioni specifiche spiegate nel README e nella vista dei risultati. Non attribuire lo stesso significato a tutti i `security=True` senza identificarne il contesto.

## Scala e artefatti

Contesto e componenti danno la mappa iniziale; sequenze e flussi di attività mostrano scenari concreti. Dati, contratti e stati approfondiscono aspetti che il solo ordine delle chiamate non rende chiari. I diagrammi sono sintetici: non descrivono ogni eccezione, tentativo di rete o messaggio di log.

Tutti includono `style/common.puml`, in monocromatico e senza ombre. Modificare i sorgenti e rigenerare con `render.ps1`; SVG e PNG sotto `rendered/` non vanno modificati a mano. La versione usata per la raccolta è PlantUML 1.2024.3. Non sono necessari servizi di rendering esterni.

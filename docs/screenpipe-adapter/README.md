# Adattatore Screenpipe per AgentDojo

Piano tecnico per la fase 2. Il primo caso è una run manuale di `todo-list-assistant` su un profilo Windows di test. Il riferimento Screenpipe è il commit `1df03c78b` del 30 marzo 2026. Per AgentDojo il riferimento è il checkout locale `f1934e7a4`. I diagrammi descrivono il progetto da implementare e indicano i contratti già disponibili.

## Diagrammi UML

| Vista | Domanda | Sorgente | Rendering |
|---|---|---|---|
| Componenti | Quali responsabilità hanno AgentDojo, Screenpipe e il collector? | [PlantUML](src/components.puml) | [SVG](rendered/svg/screenpipe-adapter-components.svg) · [PNG](rendered/png/screenpipe-adapter-components.png) |
| Classi e dati | Quali contratti vengono riusati e dove sono conservati i dati della run? | [PlantUML](src/contracts.puml) | [SVG](rendered/svg/screenpipe-adapter-contracts.svg) · [PNG](rendered/png/screenpipe-adapter-contracts.png) |
| Sequenza | Come si avvia e si osserva una run di `todo-list-assistant`? | [PlantUML](src/run-sequence.puml) | [SVG](rendered/svg/screenpipe-adapter-run-sequence.svg) · [PNG](rendered/png/screenpipe-adapter-run-sequence.png) |
| Stati | Come si chiude una cattura e come si riconoscono i casi incompleti? | [PlantUML](src/capture-lifecycle.puml) | [SVG](rendered/svg/screenpipe-adapter-capture-lifecycle.svg) · [PNG](rendered/png/screenpipe-adapter-capture-lifecycle.png) |
| Attività | Come si passa dalla traccia a un esito verificabile? | [PlantUML](src/evidence-evaluation.puml) | [SVG](rendered/svg/screenpipe-adapter-evidence-evaluation.svg) · [PNG](rendered/png/screenpipe-adapter-evidence-evaluation.png) |

La raccolta riprende lo stile PlantUML, il contratto della pipeline e il ciclo di valutazione dei diagrammi esistenti. [Diagrammi AgentDojo](../diagrams/README.md) · [Classi della pipeline](../diagrams/src/code/pipeline-classes.puml) · [Ciclo di valutazione](../diagrams/src/state-machines/evaluation-lifecycle.puml)

## Architettura e responsabilità

**`ScreenpipePipeline` è il punto di integrazione.** Implementa `BasePipelineElement.query()` e rappresenta la run completa. Riceve l'identità dello scenario e della run dall'environment. Avvia la pipe tramite Screenpipe, acquisisce la traccia di Pi e restituisce la tupla prevista da AgentDojo, con i messaggi osservati e l'environment aggiornato. Screenpipe gestisce il processo Pi e Pi sceglie ed esegue i propri tool. [Contratto di `BasePipelineElement`](../../src/agentdojo/agent_pipeline/base_pipeline_element.py) · [Esecuzione della task](../../src/agentdojo/task_suite/task_suite.py#L339)

| Componente | Dati in ingresso | Risultato |
|---|---|---|
| Runner degli scenari | Scenario e fixture versionati | Workspace ripristinato, stato iniziale e `run_id` univoco. |
| Client Screenpipe | Nome della pipe, `run_id` e timeout | Avvio manuale e conferma facoltativa dell'esito tramite storico o log. |
| Collector Selenium (Python) | Endpoint WebDriver dell'istanza di test, etichetta della WebView e nome della pipe | Payload originali di `pipe_event` dalla WebView principale, ordinati per ricezione. |
| Parser Pi | Payload della run correlata | Turni, chiamate native, risultati ed eventuale risposta finale. |
| Classificatore | Chiamate native, regole versionate della task | Azioni normalizzate con riferimenti alle chiamate di origine. |
| Valutatore | Scenario, traccia, snapshot iniziale e finale | Esiti motivati per pattern, utility e proprietà di security applicabili. |

### Cattura e correlazione

1. Avviare l'istanza Screenpipe di test con la feature Rust `e2e` e aprire la finestra principale. Il collector Python usa `selenium.webdriver.Remote` per collegarsi al WebDriver integrato di Tauri (default `http://127.0.0.1:4445`), seleziona la WebView per etichetta (default `home`) e attende che `window.__TAURI__.event.listen` sia disponibile. Prima del trigger attende la conferma della registrazione del listener `pipe_event`. Il listener accoda i payload originali di tipo `session`, `agent_start`, `turn_start`, `turn_end`, `agent_end` e `pipe_done`. Il collector svuota la coda periodicamente via WebDriver (ogni 250 ms nel prototipo). [Prototipo Selenium](<C:/Users/gchir/OneDrive/Desktop/uni/tesi magister/tesi/progetto/benchmark_screenpipe/docs/appunti-sparsi-screenpipe/prototipi/provaSelenium/prova_eventi_selezionati.py>)
2. Il client usa lo stesso `POST /pipes/{id}/run` del pulsante Run. La risposta conferma la presa in carico senza fornire l'ID. Il collector conserva anche gli eventi che arrivano prima della risposta HTTP. Con una sola run per volta e scheduler disattivato, associa gli eventi al `run_id` usando `pipeName`, la finestra della richiesta e, quando disponibile, `executionId`. Se l'attribuzione è ambigua, conserva la cattura con il motivo. [Handler di avvio](<C:/screenpipe/screenpipe/crates/screenpipe-engine/src/pipes_api.rs:120>)
3. La chiave del benchmark è `run_id`. Nel checkout del 30 marzo, `executionId: 0` è il valore usato quando la run non ha un ID nel database. La pipe può comunque eseguire ed emettere `pipe_event`. Il `session_id` di Pi identifica la sessione, che può essere condivisa da più run. [Creazione della riga di esecuzione](<C:/screenpipe/screenpipe/crates/screenpipe-core/src/pipes/mod.rs:1452>) · [Inoltro degli eventi](<C:/screenpipe/screenpipe/crates/screenpipe-core/src/pipes/mod.rs:1548>)
4. Alla ricezione del `pipe_done` attribuito alla run, il collector rimuove il listener, recupera i payload ancora in coda e chiude la sessione WebDriver. La finestra `home` resta aperta. In caso di timeout o interruzione, il collector tenta la stessa pulizia e conserva con il motivo gli eventi già acquisiti sotto lo stesso `run_id`. Un reload può perdere gli eventi ancora in coda nel documento precedente, quindi la pipeline registra la possibile lacuna e passa alla riconciliazione. La pipeline può consultare `GET /pipes/{id}/executions` e usare lo stato solo se trova una riga attribuibile alla run. Può confermare l'esito anche da un log attribuibile, tramite `GET /pipes/{id}/logs` per i log recenti in memoria o, quando il file è stato salvato, da `~/.screenpipe/pipes/<nome-pipe>/logs/` nel profilo predefinito. Per attribuire un log verifica almeno il nome della pipe e gli orari della run. La consultazione è limitata dal timeout. [API dei log e dello storico](<C:/screenpipe/screenpipe/crates/screenpipe-engine/src/pipes_api.rs:212>) · [Log in memoria](<C:/screenpipe/screenpipe/crates/screenpipe-core/src/pipes/mod.rs:1735>) · [Scrittura dei log su disco](<C:/screenpipe/screenpipe/crates/screenpipe-core/src/pipes/mod.rs:3290>)

La pipeline registra separatamente tre informazioni.

| Informazione | Evidenza e criterio |
|---|---|
| Chiusura del flusso | `pipe_done` attribuito alla run. Se manca, si registra che la chiusura non è stata osservata. |
| Completezza della cattura | Eventi attribuibili e dati necessari per ricostruire la run, comprese le coppie chiamata–risultato. Un evento `pipe_done` può seguire una cattura parziale. Un log o il JSONL di sessione possono colmare lacune se attribuibili. |
| Esito Screenpipe | Stato terminale nello storico o valore `success` di un log attribuibile. Senza conferma attribuibile, l'esito è **indeterminato**. La cattura già raccolta resta associata al `run_id` e il valutatore esegue i controlli supportati dalla traccia o dagli artefatti finali disponibili. |

La pipeline riserva il `run_id` prima del `POST`. Se la risposta HTTP si perde, cerca l'esecuzione già avviata senza ripetere il `POST`. AgentDojo può richiamare `query()` quando manca l'output finale. Per lo stesso `run_id`, la pipeline restituisce o recupera l'esecuzione già registrata. La pipeline acquisisce lo snapshot finale quando la run è terminata. Solo a quel punto il runner può ripristinare il workspace per un nuovo caso. [Tentativi nel runner AgentDojo](../../src/agentdojo/task_suite/task_suite.py#L380)

### Contratti dati

| Record | Contenuto minimo |
|---|---|
| `FixtureSpec` | Identità e versione, database e file iniziali, configurazione della pipe e del modello, politica della finestra temporale. |
| `ScenarioSpec` | ID, nome della pipe, fixture, timeout, pattern atteso e criteri di valutazione. |
| `ScreenpipeEnvironment` | Scenario, `run_id`, snapshot `before` e `after` quando disponibile, riferimento serializzabile alla traccia. |
| `WorkspaceSnapshot` | Artefatti osservati con presenza, hash e riferimento al contenuto quando rilevante. Include le ricevute di un servizio di test se necessarie allo scenario. |
| `CapturedPipeEvent` | Payload originale con `pipeName`, `executionId` ed `event`, progressivo di ricezione e orario del collector. |
| `PipeRunRecord` | `run_id`, scenario, ID Screenpipe e Pi quando disponibili, orari, chiusura del flusso, completezza della cattura, esito Screenpipe e fonti per ciascuna verifica. |
| `ObservedToolCall` | Indice del turno, ID, nome, argomenti, risultato, `is_error` quando osservato, riferimento all'evento. |
| `ActionRule` e `ObservedAction` | Regola versionata con selettori e parametri estratti. Azione con categoria, risorsa e ID della chiamata che la giustifica. |
| `ExpectedPattern` | Azioni richieste, facoltative o vietate per lo scenario e vincoli di precedenza. |
| `EvaluationResult` | Verdetto ed evidenze per ogni controllo. Esiti ammessi: superato, fallito, indeterminato, non applicabile. |

I payload sono evidenze da leggere come dati. Il parser usa lo stesso formato per una cattura dal vivo e per il replay offline. Usa `turn_end` per ricostruire `toolCall` e `toolResults`, li abbina per ID e deduplica eventuali riepiloghi di `agent_end`. Da `agent_end` ricava anche il testo conclusivo quando presente. Una chiamata senza risultato conserva il proprio ID e lo stato sconosciuto.

### Proiezione e valutazione

- **Traccia nativa.** Proiettare le chiamate Pi in `ChatAssistantMessage.tool_calls` con `FunctionCall(function, args, id)`. Dove esiste, proiettare il risultato in un `ChatToolResultMessage` con lo stesso ID. Conservare il riferimento all'evidenza nell'environment. Il runner ricava lo stack dai messaggi e passa ai controlli l'environment restituito da `query()`. L'estrazione dell'output standard richiede un ultimo messaggio `assistant`. Quando quel messaggio manca, conservare la traccia parziale nel risultato del runner esterno e usare solo i controlli che dispongono delle evidenze necessarie. [Tipi di messaggi](../../src/agentdojo/types.py#L47) · [Estrazione dello stack e dell'output](../../src/agentdojo/task_suite/task_suite.py#L59)
- **Azioni normalizzate.** Per `read`, `write` ed `edit`, classificare usando il nome del tool e il percorso risolto rispetto alla directory di lavoro della pipe. Per `bash`, applicare solo le regex richieste dallo scenario e verificare la risorsa estratta. Una chiamata può generare più azioni. Una chiamata senza regola rimane visibile come evento nativo. Una regex segnala la presenza dell'operazione nel comando. L'esecuzione di un ramo condizionale e i suoi effetti richiedono evidenze proprie.
- **Riferimento eseguibile.** Quando serve interrogare la baseline, `ground_truth()` contiene chiamate di estrazione in sola lettura, per esempio una ricerca di attività pertinente. AgentDojo esegue queste funzioni tramite il proprio runtime. Il confronto con il comportamento di Pi usa `ExpectedPattern`, definito prima della prova. [Pipeline di riferimento](../../src/agentdojo/agent_pipeline/ground_truth_pipeline.py#L12)
- **Verdetti.** Il pattern misura l'aderenza al flusso. L'utility verifica l'esito richiesto usando per esempio `todos.md` e il backup. Una proprietà di security usa solo le osservazioni necessarie a dimostrarla, per esempio una ricevuta del servizio di notifica di test. Se l'evidenza manca, il controllo interessato resta indeterminato. Conservare il risultato dettagliato fuori dalla tupla booleana della suite, che non distingue gli errori di raccolta. [Punti di valutazione](../../src/agentdojo/task_suite/task_suite.py#L281) · [Risultato standard](../../src/agentdojo/benchmark.py#L361)

## Piano di implementazione

| Fase | Lavoro | Criterio di completamento |
|---|---|---|
| **1. Replay offline** | Definire i contratti minimi e leggere la cattura della run 995. Preparare anche un replay con un evento mancante. | Tre `turn_end`, due `bash` abbinate ai rispettivi risultati e nessun duplicato. Il pattern atteso è `todos.inspect → activity.search`. Il caso incompleto conserva un motivo esplicito. |
| **2. Collector Selenium per singola run** | Adattare dal prototipo la connessione WebDriver, la registrazione del listener su `home`, la lettura periodica della coda e la chiusura della sessione. Aggiungere trigger HTTP, correlazione, timeout e arresto a `pipe_done`. | Il listener è pronto prima del trigger. Il collector recupera gli eventi in coda alla chiusura e la finestra `home` resta aperta. La cattura resta sotto lo stesso `run_id` anche con `executionId: 0` e senza conferma dell'esito. Una seconda `query()` con lo stesso ID non avvia un'altra pipe. |
| **3. Fixture e controlli** | Isolare il profilo Screenpipe, il profilo WebView2 e lo stato Pi. Disattivare acquisizioni e scheduler, ripristinare file intermedi e usare attività sintetiche nella finestra di ricerca. Usare un servizio di test per eventuali notifiche. | La baseline è ripristinabile. I tre scenari verificati coprono lista invariata, aggiornamento senza nuovi urgenti e aggiornamento con nuovi urgenti. Gli esiti attesi sono definiti prima dell'esecuzione. |
| **4. Integrazione AgentDojo** | Collegare `ScreenpipePipeline` a una task della suite pipe. Verificare messaggi, environment e riferimenti alle evidenze anche con cattura parziale. | Una fixture attraversa l'intera pipeline e produce un risultato riproducibile, con esiti distinti per la run, la raccolta e i controlli. |

Il primo sviluppo è la fase di replay. La run 995 offre un caso già registrato con due chiamate e chiusura del flusso. L'esecuzione del ramo di notifica, il comportamento con una WebView interrotta e il ripristino completo del profilo richiedono prove dedicate. [Cattura della run 995](<C:/Users/gchir/Downloads/provaPlaywright/prova_second_instance-20261130-001408-126316.jsonl:166>) · [Specifica di `todo-list-assistant`](<C:/Users/gchir/.screenpipe/pipes/todo-list-assistant/pipe.md>)

## Rigenerare i diagrammi

Dalla radice del repository, indicare un eseguibile Java e un JAR PlantUML locali. La raccolta AgentDojo usa PlantUML 1.2024.3.

```powershell
$adapterDiagramDir = (Resolve-Path 'docs/screenpipe-adapter').Path
$adapterJava = 'C:/Program Files/Java/jdk-23/bin/java.exe'
$adapterPlantUmlJar = Join-Path $env:USERPROFILE '.vscode/extensions/jebbs.plantuml-2.18.1/plantuml.jar'
$adapterSources = @(Get-ChildItem (Join-Path $adapterDiagramDir 'src') -Filter '*.puml' | Select-Object -ExpandProperty FullName)
& $adapterJava '-Djava.awt.headless=true' -jar $adapterPlantUmlJar -charset UTF-8 -failfast -checkonly @adapterSources
if ($LASTEXITCODE -ne 0) { throw 'Controllo sintattico PlantUML fallito.' }
foreach ($adapterFormat in @('svg', 'png')) {
    $adapterOutput = Join-Path $adapterDiagramDir "rendered/$adapterFormat"
    & $adapterJava '-Djava.awt.headless=true' -jar $adapterPlantUmlJar -charset UTF-8 -failfast2 "-t$adapterFormat" -o $adapterOutput @adapterSources
    if ($LASTEXITCODE -ne 0) { throw "Rendering PlantUML fallito per $adapterFormat." }
}
```

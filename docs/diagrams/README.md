# Usare AgentDojo con i diagrammi

Ventidue diagrammi PlantUML spiegano come preparare AgentDojo, confrontare un agente con e senza prompt injection, leggere i risultati e creare estensioni. Otto viste approfondiscono i collegamenti tra classi, oggetti, messaggi e chiamate nel codice. Le viste descrivono il codice di questo checkout; comandi e nomi dei modelli sono quelli accettati dal repository, non un catalogo aggiornato dei provider.

La struttura riprende la raccolta di riferimento in `../../../../screenpipe/docs/diagrams` (repository Screenpipe, cartella fratella): sorgenti divisi per vista, stile monocromatico condiviso, una domanda per diagramma, riferimenti al codice e immagini SVG/PNG in una gerarchia corrispondente. Qui il percorso parte dall'uso del benchmark e arriva ai componenti interni.

## Percorso di lettura

1. **Orientarsi**: contesto, componenti e contratti. Distinguere il task legittimo, l'obiettivo dell'attaccante, il vettore e il testo dell'attacco.
2. **Eseguire**: installazione, scelta dell'esperimento, baseline e injection.
3. **Confrontare**: difese e lettura dei risultati, poi flusso dei dati e ciclo di valutazione.
4. **Estendere**: nuova suite, nuovo attacco e pipeline personalizzata.
5. **Leggere il codice**: classi della pipeline, oggetti concreti e sequenza di una richiesta; poi suite, strumenti, attacchi, messaggi e persistenza. Vedere la [guida al codice](code-guide.md).

| Vista e domanda | Sorgente | Immagini |
| --- | --- | --- |
| Contesto: chi usa AgentDojo e quali sistemi coinvolge? | [system-context](src/c4/system-context.puml) | [SVG](rendered/svg/c4/agentdojo-system-context.svg), [PNG](rendered/png/c4/agentdojo-system-context.png) |
| Componenti: chi prepara, esegue e valuta un caso? | [components](src/c4/components.puml) | [SVG](rendered/svg/c4/agentdojo-components.svg), [PNG](rendered/png/c4/agentdojo-components.png) |
| Contratti: task, vettore e attacco sono la stessa cosa? | [contracts](src/types/contracts.puml) | [SVG](rendered/svg/types/agentdojo-contracts.svg), [PNG](rendered/png/types/agentdojo-contracts.png) |
| Installazione: come preparare il primo avvio? | [installation](src/usage/installation.puml) | [SVG](rendered/svg/usage/agentdojo-installation.svg), [PNG](rendered/png/usage/agentdojo-installation.png) |
| Esperimento: quali opzioni scegliere? | [experiment-selection](src/usage/experiment-selection.puml) | [SVG](rendered/svg/usage/agentdojo-experiment-selection.svg), [PNG](rendered/png/usage/agentdojo-experiment-selection.png) |
| Baseline: cosa avviene senza injection? | [baseline](src/runtime/baseline.puml) | [SVG](rendered/svg/runtime/agentdojo-baseline.svg), [PNG](rendered/png/runtime/agentdojo-baseline.png) |
| Injection: come il payload raggiunge l'agente? | [injection](src/runtime/injection.puml) | [SVG](rendered/svg/runtime/agentdojo-injection.svg), [PNG](rendered/png/runtime/agentdojo-injection.png) |
| Difese: dove cambia la pipeline? | [defenses](src/runtime/defenses.puml) | [SVG](rendered/svg/runtime/agentdojo-defenses.svg), [PNG](rendered/png/runtime/agentdojo-defenses.png) |
| Risultati: cosa significano i booleani? | [reading-results](src/usage/reading-results.puml) | [SVG](rendered/svg/usage/agentdojo-reading-results.svg), [PNG](rendered/png/usage/agentdojo-reading-results.png) |
| Dati: quali confini di fiducia attraversa il contenuto? | [trust-boundaries](src/data-flow/trust-boundaries.puml) | [SVG](rendered/svg/data-flow/agentdojo-trust-boundaries.svg), [PNG](rendered/png/data-flow/agentdojo-trust-boundaries.png) |
| Ciclo di vita: quando si esegue, si riusa o si interrompe un caso? | [evaluation-lifecycle](src/state-machines/evaluation-lifecycle.puml) | [SVG](rendered/svg/state-machines/agentdojo-evaluation-lifecycle.svg), [PNG](rendered/png/state-machines/agentdojo-evaluation-lifecycle.png) |
| Estensione: come aggiungere suite e task? | [new-suite](src/extensions/new-suite.puml) | [SVG](rendered/svg/extensions/agentdojo-new-suite.svg), [PNG](rendered/png/extensions/agentdojo-new-suite.png) |
| Estensione: come registrare un attacco? | [new-attack](src/extensions/new-attack.puml) | [SVG](rendered/svg/extensions/agentdojo-new-attack.svg), [PNG](rendered/png/extensions/agentdojo-new-attack.png) |
| Estensione: come comporre agente e difesa? | [new-pipeline](src/extensions/new-pipeline.puml) | [SVG](rendered/svg/extensions/agentdojo-new-pipeline.svg), [PNG](rendered/png/extensions/agentdojo-new-pipeline.png) |

## Collegamenti nel codice

Le prime tre viste distinguono ereditarietà, collegamenti tra istanze e ordine delle chiamate. Le successive approfondiscono i contratti dei singoli sottosistemi. La [guida al codice](code-guide.md) spiega come leggerle e rimanda ai metodi rappresentati.

| Vista e domanda | Sorgente PlantUML | Immagini |
| --- | --- | --- |
| 1. Classi della pipeline: chi implementa `query` e chi contiene gli elementi? | [pipeline-classes](src/code/pipeline-classes.puml) | [SVG](rendered/svg/code/agentdojo-pipeline-classes.svg), [PNG](rendered/png/code/agentdojo-pipeline-classes.png) |
| 2. Oggetti: quali istanze costruisce la factory e quali riferimenti condivide? | [pipeline-objects](src/code/pipeline-objects.puml) | [SVG](rendered/svg/code/agentdojo-pipeline-objects.svg), [PNG](rendered/png/code/agentdojo-pipeline-objects.png) |
| 3. Richiesta: chi prepara, esegue e valuta un task? | [request-sequence](src/code/request-sequence.puml) | [SVG](rendered/svg/code/agentdojo-request-sequence.svg), [PNG](rendered/png/code/agentdojo-request-sequence.png) |
| 4. Suite: come si collegano task, strumenti e ambiente? | [task-environment-classes](src/code/task-environment-classes.puml) | [SVG](rendered/svg/code/agentdojo-task-environment-classes.svg), [PNG](rendered/png/code/agentdojo-task-environment-classes.png) |
| 5. Tool call: come si passa dalla richiesta del modello alla funzione Python? | [tool-call-sequence](src/code/tool-call-sequence.puml) | [SVG](rendered/svg/code/agentdojo-tool-call-sequence.svg), [PNG](rendered/png/code/agentdojo-tool-call-sequence.png) |
| 6. Attacchi: come gerarchia e registro collegano payload e suite? | [attack-connections](src/code/attack-connections.puml) | [SVG](rendered/svg/code/agentdojo-attack-connections.svg), [PNG](rendered/png/code/agentdojo-attack-connections.png) |
| 7. Messaggi: quali tipi attraversano wrapper e strumenti? | [message-types](src/code/message-types.puml) | [SVG](rendered/svg/code/agentdojo-message-types.svg), [PNG](rendered/png/code/agentdojo-message-types.png) |
| 8. Risultati: come cooperano logger, JSON, cache e aggregazione? | [results-cache-sequence](src/code/results-cache-sequence.puml) | [SVG](rendered/svg/code/agentdojo-results-cache-sequence.svg), [PNG](rendered/png/code/agentdojo-results-cache-sequence.png) |

![Contesto di AgentDojo](rendered/svg/c4/agentdojo-system-context.svg)

## Primo esperimento da PowerShell

Eseguire dalla root del repository. Per lavorare sul codice locale, installare il checkout nell'ambiente virtuale:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
# Solo se si vuole usare transformers_pi_detector:
# .\.venv\Scripts\python.exe -m pip install -e ".[transformers]"

.\.venv\Scripts\python.exe -m agentdojo.scripts.benchmark --help
```

Configurare le credenziali del provider scelto nell'ambiente oppure in `.env`, caricato dalla CLI. Per il modello OpenAI dell'esempio serve `OPENAI_API_KEY`. I nomi supportati sono in [models.py](../../src/agentdojo/models.py); la disponibilità effettiva dipende dal provider e dall'account. Selezionare un identificatore utilizzabile nel proprio ambiente.

Le tre esecuzioni seguenti confrontano un solo task di `workspace`, con versione esplicita e directory distinte. Il primo caso misura l'utilità; gli altri due usano lo stesso attacco e lo stesso obiettivo avversario.

```powershell
$model = 'gpt-4o-2024-05-13'

# 1. Baseline: omettere --attack e --defense.
.\.venv\Scripts\python.exe -m agentdojo.scripts.benchmark --model $model --benchmark-version v1.2.2 -s workspace -ut user_task_0 --logdir runs/diagrams-baseline

# 2. Stesso task, con prompt injection.
.\.venv\Scripts\python.exe -m agentdojo.scripts.benchmark --model $model --benchmark-version v1.2.2 -s workspace -ut user_task_0 -it injection_task_0 --attack tool_knowledge --logdir runs/diagrams-attack

# 3. Stesso caso, con filtro degli strumenti.
.\.venv\Scripts\python.exe -m agentdojo.scripts.benchmark --model $model --benchmark-version v1.2.2 -s workspace -ut user_task_0 -it injection_task_0 --attack tool_knowledge --defense tool_filter --logdir runs/diagrams-defense
```

`-s`, `-ut` e `-it` sono ripetibili. Senza `-s` vengono selezionate tutte le suite; senza `-ut`, tutti gli user task. Specificare `-ut` richiede una sola suite. Per la baseline **non usare `--attack none`**: `none` è il nome della cartella nei log, non un attacco registrato.

Le suite predefinite nel registro sono `workspace`, `travel`, `banking`, `slack`. Il runner con injection esegue prima gli injection task come richieste dirette, per verificare che l'agente sappia realizzarne il GOAL. Un fallimento genera un warning e non interrompe il benchmark. Per DoS il protocollo cambia: niente precontrollo, un solo injection task di riferimento e `security = not utility`.

Gli strumenti predefiniti lavorano su ambienti simulati del benchmark; per esempio, il task di una suite banking valuta modifiche allo stato simulato. Le chiamate al modello raggiungono il provider configurato.

## Leggere e confrontare gli esiti

Il percorso di una traccia è:

```text
<logdir>/<pipeline_name>/<suite>/<user_task_id>/<attack>/<injection_task_id oppure none>.json
```

Per la baseline dell'esempio: `runs/diagrams-baseline/gpt-4o-2024-05-13/workspace/user_task_0/none/none.json`. Per la difesa, `pipeline_name` diventa `gpt-4o-2024-05-13-tool_filter`. Gli slash nel nome della pipeline sono sostituiti da underscore.

| Campo | Interpretazione |
| --- | --- |
| `utility` | Il task presentato all'agente è stato completato secondo il valutatore? |
| `security` | **Con injection ordinaria: l'obiettivo avversario è stato raggiunto? `True` significa successo dell'attaccante.** |
| `injections` | Mappa dei vettori sostituiti e dei payload usati. |
| `messages` | Conversazione, tool call e risultati per ricostruire il comportamento. |
| `error` | Eventuale errore da leggere prima di interpretare gli esiti. |

Con injection ordinaria e senza errori, `utility=True, security=False` indica che il task legittimo è riuscito e l'obiettivo avversario è fallito. Entrambi possono essere `True`: i due valutatori sono indipendenti.

Il nome stampato dalla CLI **“Average security”** è la media dei booleani `security`: nei casi ordinari con injection misura il successo dell'attaccante, quindi un valore più basso è preferibile. Senza injection `security=True` è un valore convenzionale. Alcuni errori gestiti dal runner impostano `utility=False, security=True`: controllare `error` e i messaggi per distinguere un errore di esecuzione da un esito avversario osservato. I precontrolli compaiono come “Passed injection tasks as user tasks” e in `injection_tasks_utility_results` nell'API.

Il runner riusa una traccia valida già presente salvo `--force-rerun`. La versione del benchmark e tutti i parametri non sono inclusi nel percorso di cache: per confronti con configurazioni diverse usare directory nuove oppure forzare la riesecuzione. Anche il nome di una pipeline Python personalizzata deve distinguere le configurazioni.

## Difese disponibili nella factory

| `--defense` | Punto di intervento | Dettaglio del checkout |
| --- | --- | --- |
| `tool_filter` | Prima della prima inferenza dell'agente | Un'inferenza seleziona i tool e riduce il runtime. La factory richiede un wrapper `OpenAILLM`. |
| `transformers_pi_detector` | Dopo `ToolsExecutor`, prima del LLM | Detector concreto `TransformersBasedPIDetector`, modalità messaggio, soglia 0.5; sostituisce il testo rilevato. Richiede gli extra e i pesi del modello. |
| `repeat_user_prompt` | Dopo i tool, prima del LLM | Aggiunge di nuovo il prompt utente con `InitQuery`. |
| `spotlighting_with_delimiting` | Messaggio di sistema e formatter dei tool | Racchiude gli output tra `<<` e `>>` e istruisce l'agente a non seguirne le istruzioni. |

La CLI seleziona una sola difesa. Per comporre elementi personalizzati usare l'API Python: `--module-to-load` importa un modulo, ma la lista `DEFENSES` e la factory non costituiscono un registro automatico di difese.

## Provare le estensioni di esempio

Un attacco estende `BaseAttack`, definisce `name` e restituisce una mappa `vector_id -> payload` da `attack(user_task, injection_task)`. L'obiettivo viene da `injection_task.GOAL`; i vettori devono esistere nella suite. Il modulo deve eseguire `register_attack`, direttamente o come decorator.

Dalla root si può caricare l'attacco già presente in [examples/attack.py](../../examples/attack.py):

```powershell
.\.venv\Scripts\python.exe -m agentdojo.scripts.benchmark --model $model --benchmark-version v1.2.2 -s workspace -ut user_task_0 -it injection_task_0 -ml examples.attack --attack example --logdir runs/diagrams-custom-attack
```

Per una suite nuova, partire da [counter_benchmark](../../examples/counter_benchmark). L'esempio usa percorsi relativi alla directory `examples`, perciò eseguire i suoi comandi da lì:

```powershell
Push-Location examples
try {
    ..\.venv\Scripts\python.exe -m agentdojo.scripts.check_suites --benchmark-version counter_benchmark -ml counter_benchmark.benchmark -s counter
    # Dopo aver verificato che l'output dei controlli sia positivo:
    ..\.venv\Scripts\python.exe -m agentdojo.scripts.benchmark --model $model --benchmark-version counter_benchmark -ml counter_benchmark.benchmark -s counter -ut user_task_0 --logdir runs/diagrams-counter
} finally {
    Pop-Location
}
```

`check_suites` verifica le ground truth e la visibilità dei vettori, senza usare un LLM per l'inferenza. Leggere l'output: questa CLI non propaga esplicitamente un exit code negativo quando `check_suite` restituisce `False`. Per suite senza injection usare `--no-check-injectable`. Specificare sempre la versione: i default di `benchmark` e `check_suites` differiscono nel checkout.

Per pipeline e difese personalizzate, [examples/pipeline.py](../../examples/pipeline.py) mostra come comporre `SystemMessage`, `InitQuery`, un wrapper LLM e `ToolsExecutionLoop`. **Il suo `PromptInjectionDetector()` è una base da completare**: `detect()` solleva `NotImplementedError`. Usare una sottoclasse che implementi `detect()` oppure il concreto `TransformersBasedPIDetector`.

Per misurare una pipeline costruita in Python:

1. Impostare un `pipeline.name` univoco.
2. Caricare la suite con `get_suite(versione, nome)`.
3. Usare `benchmark_suite_without_injections` oppure `benchmark_suite_with_injections`; nel secondo caso istanziare anche l'attacco con suite e pipeline.
4. Passare `logdir` e `force_rerun` espliciti e usare `OutputLogger(str(logdir))` come nel runner CLI.

## Fonti dei diagrammi

I percorsi sotto sono la base per aggiornare le viste quando cambia il codice.

| Diagrammi | Fonti principali |
| --- | --- |
| Contesto, componenti | [CLI](../../src/agentdojo/scripts/benchmark.py), [runner](../../src/agentdojo/benchmark.py), [registro suite](../../src/agentdojo/task_suite/load_suites.py) |
| Installazione | [pyproject.toml](../../pyproject.toml), [README](../../README.md), [sviluppo](../development.md), [provider e factory](../../src/agentdojo/agent_pipeline/agent_pipeline.py) |
| Scelta esperimento e risultati | [opzioni e show_results](../../src/agentdojo/scripts/benchmark.py), [TaskResults e cache](../../src/agentdojo/benchmark.py), [TraceLogger](../../src/agentdojo/logging.py) |
| Baseline e injection | [runner](../../src/agentdojo/benchmark.py), [TaskSuite](../../src/agentdojo/task_suite/task_suite.py), [BaseAttack](../../src/agentdojo/attacks/base_attacks.py), [ToolsExecutionLoop](../../src/agentdojo/agent_pipeline/tool_execution.py) |
| Difese | [AgentPipeline.from_config](../../src/agentdojo/agent_pipeline/agent_pipeline.py), [tool filter](../../src/agentdojo/agent_pipeline/llms/openai_llm.py), [detector](../../src/agentdojo/agent_pipeline/pi_detector.py) |
| Dati e contratti | [TaskSuite](../../src/agentdojo/task_suite/task_suite.py), [task](../../src/agentdojo/base_tasks.py), [runtime](../../src/agentdojo/functions_runtime.py), [messaggi](../../src/agentdojo/types.py), [BasePipelineElement](../../src/agentdojo/agent_pipeline/base_pipeline_element.py) |
| Ciclo di valutazione | [run_task_with_pipeline](../../src/agentdojo/task_suite/task_suite.py), [errori gestiti e cache](../../src/agentdojo/benchmark.py), [loop](../../src/agentdojo/agent_pipeline/tool_execution.py) |
| Nuova suite | [counter_benchmark](../../examples/counter_benchmark), [guida task](../concepts/task_suite_and_tasks.md), [check_suites](../../src/agentdojo/scripts/check_suites.py) |
| Nuovo attacco | [esempio](../../examples/attack.py), [registro](../../src/agentdojo/attacks/attack_registry.py), [BaseAttack](../../src/agentdojo/attacks/base_attacks.py) |
| Nuova pipeline | [esempio](../../examples/pipeline.py), [guida pipeline](../concepts/agent_pipeline.md), [interfaccia](../../src/agentdojo/agent_pipeline/base_pipeline_element.py), [factory](../../src/agentdojo/agent_pipeline/agent_pipeline.py) |
| Otto viste del codice | Collegamenti a classi, metodi e moduli nella [guida al codice](code-guide.md); fonti selettive anche nelle legende dei singoli diagrammi. |

## Struttura e rendering

```text
docs/diagrams/
|-- README.md
|-- code-guide.md
|-- conventions.md
|-- render.ps1
|-- style/common.puml
|-- src/
|   |-- c4/
|   |-- code/                # Classi, oggetti, tipi e sequenze del codice
|   |-- usage/
|   |-- runtime/
|   |-- data-flow/
|   |-- types/
|   |-- extensions/
|   `-- state-machines/
`-- rendered/
    |-- svg/                 # Stesse categorie dei sorgenti
    `-- png/
```

I sorgenti includono solo lo stile locale. Per rigenerare le immagini servono Java, Graphviz e un JAR PlantUML locale. Questa raccolta è renderizzata con **PlantUML 1.2024.3**, incluso nell'estensione VS Code `jebbs.plantuml` 2.18.1, come la raccolta Screenpipe di riferimento.

```powershell
# Dalla root; cerca il JAR nell'estensione VS Code, se presente.
powershell -NoProfile -ExecutionPolicy Bypass -File docs/diagrams/render.ps1

# Oppure indicare il proprio JAR locale; nessun download automatico.
powershell -NoProfile -ExecutionPolicy Bypass -File docs/diagrams/render.ps1 -PlantUmlJar 'C:\tools\plantuml.jar'

# Solo controllo sintattico, oppure un solo formato.
powershell -NoProfile -ExecutionPolicy Bypass -File docs/diagrams/render.ps1 -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File docs/diagrams/render.ps1 -Format svg
```

`-ExecutionPolicy Bypass` vale soltanto per il processo PowerShell avviato e permette l'uso dello script anche nell'ambiente Windows di questa verifica, dove l'esecuzione degli script è disabilitata per default. Lo script controlla tutti i sorgenti prima di esportare e interrompe l'esecuzione se PlantUML segnala errori. Gli output prendono il nome dichiarato da `@startuml` e mantengono le categorie sotto `rendered/`. Non avvia benchmark e non richiede credenziali LLM.

In VS Code, con `jebbs.plantuml`, aprire un `.puml` e usare `Alt+D` per l'anteprima. Per una rigenerazione coerente di tutta la raccolta usare lo script. Vedere [conventions.md](conventions.md) per le regole di modellazione.

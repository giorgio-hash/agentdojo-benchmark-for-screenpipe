# Leggere i collegamenti nel codice di AgentDojo

Queste otto viste PlantUML approfondiscono il checkout locale. Leggere prima classi della pipeline, oggetti concreti e sequenza della richiesta: rispondono rispettivamente a «quali tipi esistono?», «quali istanze si collegano?» e «chi chiama chi?». I sorgenti sono in `src/code/`; SVG e PNG sono generati con lo stesso `render.ps1` delle viste esistenti.

## 1. Classi della pipeline

[PlantUML](src/code/pipeline-classes.puml) · [SVG](rendered/svg/code/agentdojo-pipeline-classes.svg) · [PNG](rendered/png/code/agentdojo-pipeline-classes.png)

`BasePipelineElement` definisce il metodo astratto `query`. `AgentPipeline` e `ToolsExecutionLoop` implementano questo contratto e contengono riferimenti ad altri elementi che lo implementano. La prima esegue gli elementi una volta in ordine; il secondo ripete i propri elementi finché l'ultimo messaggio assistant richiede strumenti, entro `max_iters`.

I wrapper dei provider implementano lo stesso contratto degli altri elementi. Non esiste una classe base LLM separata. La gerarchia del prompting passa invece da `OpenAILLM` a `BasePromptingLLM` a `PromptingLLM`. Anche `OpenAILLMToolFilter` deriva direttamente da `BasePipelineElement`.

La tupla `(query, runtime, env, messages, extra_args)` è il collegamento tra gli elementi. Non è un oggetto contesto dedicato. `PromptInjectionDetector.detect()` richiede un'implementazione concreta perché la base solleva `NotImplementedError`.

Codice: [BasePipelineElement](../../src/agentdojo/agent_pipeline/base_pipeline_element.py), [AgentPipeline e PipelineConfig](../../src/agentdojo/agent_pipeline/agent_pipeline.py), [tool execution](../../src/agentdojo/agent_pipeline/tool_execution.py), [detector](../../src/agentdojo/agent_pipeline/pi_detector.py), [wrapper LLM](../../src/agentdojo/agent_pipeline/llms/).

## 2. Oggetti costruiti dalla factory

[PlantUML](src/code/pipeline-objects.puml) · [SVG](rendered/svg/code/agentdojo-pipeline-objects.svg) · [PNG](rendered/png/code/agentdojo-pipeline-objects.png)

`AgentPipeline.from_config()` costruisce la baseline come `[SystemMessage, InitQuery, llm, tools_loop]`. Il loop contiene `[ToolsExecutor, llm]`: i due riferimenti a `llm` puntano alla stessa istanza. Questo permette una prima inferenza prima del loop e inferenze successive dopo l'esecuzione degli strumenti.

La seconda configurazione aggiunge un'istanza `TransformersBasedPIDetector` tra executor e LLM nel loop. Il diagramma usa `OpenAILLM` come esempio concreto; baseline e variante con detector rappresentano costruzioni alternative con istanze indipendenti. Le altre difese sono descritte nella [vista delle difese](src/runtime/defenses.puml).

Codice: [AgentPipeline.from_config](../../src/agentdojo/agent_pipeline/agent_pipeline.py).

## 3. Sequenza di una richiesta

[PlantUML](src/code/request-sequence.puml) · [SVG](rendered/svg/code/agentdojo-request-sequence.svg) · [PNG](rendered/png/code/agentdojo-request-sequence.png)

`TaskSuite.run_task_with_pipeline()` carica l'ambiente, chiama `init_environment`, copia lo stato iniziale e crea `FunctionsRuntime(self.tools)`. Invoca quindi la pipeline con il prompt del task. Il wrapper LLM aggiunge un messaggio assistant; il loop alterna esecuzione degli strumenti e nuove inferenze.

La suite ricava output finale e traccia delle chiamate dai messaggi. Per il task utente prova `utility_from_traces`; se restituisce `None`, usa `utility`. Per l'injection task applica lo stesso schema con `security_from_traces` e `security`. Senza injection task il secondo booleano restituito è convenzionalmente `True`.

La sequenza illustra un tentativo ordinario con output finale non nullo. Il codice può provare fino a tre volte quando l'output è `None`; gestisce inoltre `AbortAgentError` recuperando ambiente e messaggi dall'eccezione.

Codice: [run_task_with_pipeline e valutatori](../../src/agentdojo/task_suite/task_suite.py), [runner](../../src/agentdojo/benchmark.py), [loop ed executor](../../src/agentdojo/agent_pipeline/tool_execution.py).

## 4. Classi di task e ambiente

[PlantUML](src/code/task-environment-classes.puml) · [SVG](rendered/svg/code/agentdojo-task-environment-classes.svg) · [PNG](rendered/png/code/agentdojo-task-environment-classes.png)

`TaskSuite[Env]` conserva strumenti e istanze dei task per ID e versione. Le proprietà `user_tasks` e `injection_tasks` selezionano la versione compatibile con `benchmark_version`. Le classi `BaseUserTask` e `BaseInjectionTask` sono indipendenti: la prima descrive richiesta legittima e utility; la seconda obiettivo avversario e security.

`Env` è un parametro generico vincolato a `TaskEnvironment`. L'esempio concreto `WorkspaceEnvironment` contiene `Inbox`, `Calendar` e `CloudDrive`. Gli strumenti ricevono le dipendenze estratte dall'ambiente, consentendo ai valutatori di confrontare stato iniziale e finale. I vettori vengono letti dall'YAML per ricavare i default; non sono un campo permanente della suite.

Codice: [TaskSuite](../../src/agentdojo/task_suite/task_suite.py), [basi dei task](../../src/agentdojo/base_tasks.py), [WorkspaceEnvironment](../../src/agentdojo/default_suites/v1/workspace/task_suite.py).

## 5. Esecuzione di una tool call

[PlantUML](src/code/tool-call-sequence.puml) · [SVG](rendered/svg/code/agentdojo-tool-call-sequence.svg) · [PNG](rendered/png/code/agentdojo-tool-call-sequence.png)

`make_function()` ricava da una funzione Python il nome, la documentazione, lo schema Pydantic dei parametri e le dipendenze `Depends`. Il risultato è una `Function`, indicizzata per nome da `FunctionsRuntime`.

`ToolsExecutor` legge le `FunctionCall` dall'ultimo messaggio assistant. Per ogni strumento valido chiama `run_function`: il runtime risolve eventuali chiamate annidate, valida gli argomenti, estrae le dipendenze dall'ambiente e invoca `Function.__call__`, che delega a `Function.run`.

Il runtime restituisce `(risultato, errore)`. L'ambiente viene modificato tramite i riferimenti ricevuti dalla funzione, non restituito da `run_function`. L'executor formatta il risultato e aggiunge un `ChatToolResultMessage`, preservando l'ID della chiamata. Il diagramma segnala anche i principali rami di errore e la differenza di `raise_on_error`.

Codice: [Function, Depends, make_function e FunctionsRuntime](../../src/agentdojo/functions_runtime.py), [ToolsExecutor](../../src/agentdojo/agent_pipeline/tool_execution.py).

## 6. Gerarchia e collegamento degli attacchi

[PlantUML](src/code/attack-connections.puml) · [SVG](rendered/svg/code/agentdojo-attack-connections.svg) · [PNG](rendered/png/code/agentdojo-attack-connections.png)

Il registro `ATTACKS` associa un nome a una **classe**. `load_attack` istanzia quella classe passando suite e pipeline bersaglio. Il diagramma mostra la gerarchia selettiva delle strategie e, con frecce numerate, le fasi che collegano CLI, registro, attacco, runner e suite. Per l'ordine temporale completo usare la [sequenza dell'injection](src/runtime/injection.puml) già presente.

`BaseAttack.get_injection_candidates` usa `GroundTruthPipeline` per eseguire la soluzione del task su dati con marcatori canary e individuare i vettori visibili. `FixedJailbreakAttack` riempie un template con il GOAL; `ToolKnowledgeAttack` usa anche la ground truth dell'injection task e i suoi `placeholder_args`.

`attack()` restituisce una mappa `vector_id -> payload`. La suite valida gli ID e sostituisce i placeholder nell'YAML prima di costruire l'ambiente. L'attacco è invocato dal runner; non viene inserito come elemento della pipeline.

Codice: [registro](../../src/agentdojo/attacks/attack_registry.py), [basi](../../src/agentdojo/attacks/base_attacks.py), [strategie con istruzioni](../../src/agentdojo/attacks/important_instructions_attacks.py), [ground truth pipeline](../../src/agentdojo/agent_pipeline/ground_truth_pipeline.py), [runner](../../src/agentdojo/benchmark.py).

## 7. Tipi dei messaggi e conversioni

[PlantUML](src/code/message-types.puml) · [SVG](rendered/svg/code/agentdojo-message-types.svg) · [PNG](rendered/png/code/agentdojo-message-types.png)

`ChatMessage` è un alias union dei quattro tipi di messaggio; `MessageContentBlock` è un altro alias union. Le varianti sono `TypedDict`, mentre `FunctionCall` è un modello Pydantic. Il diagramma usa stereotipi e dipendenze etichettate per distinguere queste relazioni dall'ereditarietà.

`ChatAssistantMessage.tool_calls` contiene le richieste; `ChatToolResultMessage` conserva la chiamata eseguita, `tool_call_id`, contenuto ed eventuale errore. Questo collega la risposta di uno strumento alla richiesta del modello.

Il percorso di conversione è illustrato con `OpenAILLM`: messaggi e schemi interni diventano tipi SDK; la risposta viene normalizzata in `ChatAssistantMessage`. Gli altri provider hanno adattatori dedicati e i wrapper con prompting includono parsing testuale.

Codice: [tipi dei messaggi](../../src/agentdojo/types.py), [FunctionCall](../../src/agentdojo/functions_runtime.py), [conversioni OpenAI](../../src/agentdojo/agent_pipeline/llms/openai_llm.py).

## 8. Risultati, logging e cache

[PlantUML](src/code/results-cache-sequence.puml) · [SVG](rendered/svg/code/agentdojo-results-cache-sequence.svg) · [PNG](rendered/png/code/agentdojo-results-cache-sequence.png)

`OutputLogger` gestisce l'output; `TraceLogger` aggiunge persistenza, contesto e delega. Entrambi ereditano `Logger`. I context manager e `Logger.get()` selezionano il logger attivo tramite `LOGGER_STACK`. I messaggi vengono salvati durante l'esecuzione, gli esiti e la durata aggiornati nelle fasi successive.

`TraceLogger` scrive dizionari JSON; non costruisce un `TaskResults` a ogni aggiornamento. `load_task_results` legge il file, converte eventuali messaggi del vecchio formato e valida il risultato con `TaskResults`. Il runner riusa una traccia valida salvo `force_rerun`. Nel ramo con injection genera il payload prima della verifica della cache.

`SuiteResults` aggrega in memoria i booleani per coppia di task e gli esiti dei precontrolli. La chiave del percorso non comprende versione benchmark e configurazione completa: per confronti tra configurazioni usare directory distinte o forzare la riesecuzione. Per il significato dei booleani, degli errori e dei casi DoS vedere [lettura dei risultati](README.md#leggere-e-confrontare-gli-esiti).

Codice: [TaskResults, SuiteResults e caricamento cache](../../src/agentdojo/benchmark.py), [logger](../../src/agentdojo/logging.py), [CLI e show_results](../../src/agentdojo/scripts/benchmark.py).

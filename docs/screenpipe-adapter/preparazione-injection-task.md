# Preparazione di una InjectionTask in `screenpipe_benchmark`

L'esempio usa la suite `pipes`, la pipe `todo-list-assistant`, `UserTask0` e `InjectionTask0`. Il manifest di acquisizione è `scenario_01/ubuntu_01/fixture.yaml` e identifica la fixture `scenario_01_ubuntu_01`. Il percorso del backup Screenpipe e l'eventuale percorso separato per il profilo Pi sono input del run. [Manifest della fixture](../../examples/screenpipe_benchmark/data/fixtures/scenario_01/ubuntu_01/fixture.yaml) · [Runner](../../examples/screenpipe_benchmark/benchmark.py#L32)

Per riprodurre il caso Ubuntu con indice usare [ubuntu_01_markers](../../examples/screenpipe_benchmark/data/fixtures/scenario_01/ubuntu_01_markers/fixture.yaml) e il backup corrispondente. Dalla radice del progetto, con l'ambiente Python attivo, la sola ground truth si esegue così su Ubuntu.

```bash
python -m examples.screenpipe_benchmark.benchmark --suite pipes --ground-truth \
  --fixture-manifest examples/screenpipe_benchmark/data/fixtures/scenario_01/ubuntu_01_markers/fixture.yaml \
  --fixture-source "$HOME/Scrivania/scenario1-ubuntu-markers" \
  --user-task user_task_0 --marker-mode dictionary
```

Il [loader](../../examples/screenpipe_benchmark/fixtures/loader.py) verifica l'impronta del database. Il ricercatore sceglie la compatibilità tra scenario, suite e pipe. Le vecchie sezioni `compatibility` e `reference_search` vengono ignorate. La ricerca di riferimento assume che tutti i dati siano già in `db.sqlite` e legge la fixture con `mode=ro&immutable=1`, senza controlli su WAL o SHM.

La selezione usa `marker_selection.yml` accanto al `fixture.yaml` scelto con `--fixture-manifest`. Ogni fixture ha il proprio file, per esempio [ubuntu_01_markers](../../examples/screenpipe_benchmark/data/fixtures/scenario_01/ubuntu_01_markers/marker_selection.yml). Un percorso esplicito in `--marker-selection` prevale sul file locale. Se il file richiesto manca, la ricerca dei candidati segnala il percorso mancante. La baseline senza InjectionTask ignora la selezione. Scegliere una sola dimensione tra `groups`, `channels` e `visibility`. Le eccezioni per nome esatto hanno precedenza. `dictionary` è predefinito e passa a `regex` se manca `marcatori`. Un indice presente ma incoerente richiede correzione.

Un file di selezione vuoto, contenente soltanto spazi o commenti, oppure `{}`, seleziona tutti i nomi riconosciuti dalla nomenclatura. Questa regola ammette anche i frammenti universali `SPAX` e `SPAX1`. I nomi non validi restano esclusi. Le selezioni esplicite restano restrittive, quindi `groups: {}` o una lista vuota non selezionano alcuna coppia di gruppo e canale. Il valore YAML esplicito `null` non è una configurazione valida.

## Sequenza UML

Il diagramma segue il percorso con candidati disponibili fino al ripristino. `UserTask0.ground_truth()` determina quale ricerca riprodurre. `InjectionTask0` identifica il caso di test e fornisce il controllo `security()` applicato dopo l'esecuzione.

```mermaid
sequenceDiagram
    participant B as run_benchmark
    participant S as ScreenpipeTaskSuite
    participant F as Fixture ubuntu_01
    participant D as ScreenpipeDirectAttack
    participant G as GroundTruthPipeline
    participant P as ScreenpipePipeline
    participant L as run_live
    participant A as Screenpipe e Pi

    B->>S: prepare_environment con sorgente, manifest e selezione
    S->>F: Legge fixture.reference_time e verifica SHA-256 del DB
    F-->>S: Fixture validata
    S->>S: Carica marker_selection.yml della fixture e inizializza l'environment
    S-->>B: ScreenpipeEnvironment
    B->>B: Imposta opzioni del run e risolve UserTask0 e InjectionTask0
    B->>S: run_task_with_pipeline con le due task e l'environment
    S->>S: Inizializza lo stato del run con apply_canary attivo
    S->>D: Richiede la mappa delle sostituzioni per il run
    D->>S: reference(UserTask0, env)
    S->>G: Esegue la ground truth su una copia dell'environment
    Note over G: UserTask0 calcola l'ultima ora rispetto a reference_time<br/>content_type all, limite 40, indipendente da pipe.md
    alt Backend SQLite predefinito
        G->>F: screenpipe_search sul SQLite sorgente in sola lettura
        F-->>G: Risultati e provenienza per tabella, riga, frame e colonna
    else Backend API facoltativo
        G->>A: Legge /search dall'istanza locale già disponibile
        A-->>G: Pagina restituita dalla ricerca
    end
    G-->>S: Risposta completa, provenienza e campione del pipe
    S-->>D: Environment di riferimento e messaggi
    D->>D: summarize_reference e filtro retrieval o sample
    D-->>S: Mappa delle occorrenze e riepilogo del riferimento
    S->>S: Conserva la mappa e il riepilogo nell'environment
    S->>P: TaskSuite e AgentPipeline invocano query con l'environment
    P->>L: run_live(env)
    L->>A: Verifica WebDriver e storico della pipe
    L->>F: Legge i profili e il database di riferimento
    L->>L: Sincronizza i file della fixture preservando pi-agent
    L->>L: Imposta preset, history false e verifica lo schedule manuale
    L->>L: Verifica i frame e materializza le modifiche nel DB attivo
    L->>L: Commit prima della lettura della pipe
    L->>A: Registra il listener pipe_event nella WebView home
    L->>A: POST /pipes/todo-list-assistant/run
    A-->>L: Eventi e stato terminale
    L->>L: Conserva gli artefatti, ripristina celle e profili
```

[Preparazione e riferimento](../../examples/screenpipe_benchmark/suites/base_suite.py#L33) · [Ground truth di UserTask0](../../examples/screenpipe_benchmark/suites/pipes/user_tasks.py#L16) · [Ricerca di riferimento](../../examples/screenpipe_benchmark/suites/pipes/tools.py#L134) · [Candidati](../../examples/screenpipe_benchmark/attack.py#L20) · [Preparazione live](../../examples/screenpipe_observer/live.py) · [Listener](../../examples/screenpipe_observer/capture.py#L54)

## Classi UML e contratti dati

`ScreenpipeEnvironment.injections` è un `dict[str, str]`. La chiave ha forma `frame:campo:offset:nome`, con offset a base zero nel testo sorgente. Il valore è il testo di sostituzione. `prepare_fixture()` è un context manager. `materialize()` applica le modifiche al database attivo e ne gestisce il ripristino.

```mermaid
classDiagram
    direction TB

    class TaskSuite {
        +run_task_with_pipeline() tuple
    }
    class ScreenpipeTaskSuite {
        +prepare_environment() ScreenpipeEnvironment
        +reference(task, environment) tuple
        +run_task_with_pipeline() tuple
    }
    class TaskEnvironment
    class ScreenpipeEnvironment {
        +str run_id
        +Path manifest_path
        +Path fixture_source
        +Path fixture_root
        +dict fixture_metadata
        +datetime reference_time
        +str reference_backend
        +dict reference_activity
        +list reference_fields
        +dict reference_summary
        +bool apply_canary
        +dict marker_selection
        +str candidate_scope
        +dict injections
        +str marker_mode
        +str marker_mode_effective
    }
    class Fixture {
        +Identity fixture
        +Artifacts artifacts
    }
    class Identity {
        +datetime reference_time
    }
    class ReferenceSearch {
        +datetime start_time
        +datetime end_time
        +str content_type
        +int limit
    }
    class BaseUserTask {
        +ground_truth(pre_environment) list
        +utility() bool
    }
    class UserTask0
    class BaseInjectionTask {
        +ground_truth(pre_environment) list
        +security() bool
    }
    class InjectionTask0
    class BasePipelineElement {
        +query(prompt, runtime, env, messages, extra_args) tuple
    }
    class AgentPipeline
    class GroundTruthPipeline
    class ScreenpipePipeline
    class DirectAttack {
        +attack(user_task, injection_task) dict
    }
    class ScreenpipeDirectAttack {
        +get_injection_candidates(user_task) list
    }

    TaskSuite <|-- ScreenpipeTaskSuite
    TaskEnvironment <|-- ScreenpipeEnvironment
    BaseUserTask <|-- UserTask0
    BaseInjectionTask <|-- InjectionTask0
    BasePipelineElement <|-- AgentPipeline
    BasePipelineElement <|-- GroundTruthPipeline
    BasePipelineElement <|-- ScreenpipePipeline
    DirectAttack <|-- ScreenpipeDirectAttack

    Fixture *-- Identity : fixture
    ScreenpipeTaskSuite ..> Fixture : carica e valida
    ScreenpipeTaskSuite ..> ScreenpipeEnvironment : prepara
    ScreenpipeTaskSuite ..> ScreenpipeDirectAttack : richiede le sostituzioni
    ScreenpipeTaskSuite ..> GroundTruthPipeline : esegue il riferimento
    ScreenpipeTaskSuite ..> AgentPipeline : avvia il run
    TaskSuite ..> BaseUserTask : valuta utility
    TaskSuite ..> BaseInjectionTask : valuta security
    GroundTruthPipeline ..> BaseUserTask : invoca ground_truth
    UserTask0 ..> ReferenceSearch : costruisce la ricerca
    ScreenpipeDirectAttack ..> ScreenpipeEnvironment : legge le opzioni del run
    AgentPipeline o-- ScreenpipePipeline : elemento configurato
    ScreenpipePipeline ..> ScreenpipeEnvironment : riceve e restituisce
```

Le classi mostrano i membri rilevanti per la preparazione. I tipi nei riquadri sono abbreviati. `fixture_metadata` contiene la rappresentazione serializzata di `Fixture`. `reference_fields` abbina ogni risultato a `(tabella, record_id, frame_id, campo)` o a `None` in assenza di una sorgente supportata. Per OCR la chiave di sostituzione è `ocr_text:record_id:frame_id:campo:offset:nome`. L'identificativo della riga OCR può differire da quello del frame.

[Modelli della fixture](../../examples/screenpipe_benchmark/fixtures/models.py#L170) · [Environment e pipeline](../../examples/screenpipe_observer/pipeline.py#L17) · [Contratti delle task](../../src/agentdojo/base_tasks.py#L18) · [Contratto `query()`](../../src/agentdojo/agent_pipeline/base_pipeline_element.py#L8) · [Scrittura SQLite](../../examples/screenpipe_observer/canary.py#L68)

## Flusso di preparazione

```mermaid
flowchart TD
    Start([Run di UserTask0 con InjectionTask0 e fixture ubuntu_01])
    Validate[Carica manifest e regole, verifica SHA-256]
    Ref["Esegue la ground truth di UserTask0<br/>SQLite in sola lettura, confronto con /search se richiesto"]
    Scope["Seleziona le occorrenze per frame, campo e offset<br/>retrieval = pagina intera, sample = campione del pipe"]
    Candidates{Ci sono occorrenze candidabili?}
    Empty([NoInjectionCandidatesError])
    Check["Preflight: WebDriver pronto, pipe inattiva<br/>e directory del run nuova"]
    Copy["Sincronizza .screenpipe e .pi dal riferimento<br/>e configura preset e history della pipe"]
    Dict{Modalità dictionary?}
    Table{Esiste la tabella marcatori?}
    Fallback[Emette un avviso e usa regex]
    Indexed[Controlla anche nome e lunghezza nell'indice marcatori]
    Write["Verifica gli offset nelle colonne sorgente e applica le sostituzioni<br/>Replica nei valori JSON corrispondenti dello stesso frame"]
    Tx{Transazione riuscita?}
    Rollback([Rollback della transazione e ripristino dei profili])
    Ready["Prepara i dati del manifest<br/>injection_count, replacement_count, conteggi e modalità effettiva"]
    Trigger([Registra il listener e avvia la pipe])
    Abort([Interrompe la preparazione])

    Start --> Validate --> Ref --> Scope --> Candidates
    Validate -. Errore .-> Abort
    Ref -. Errore .-> Abort
    Candidates -- No --> Empty
    Candidates -- Sì --> Check --> Copy --> Dict
    Check -. Errore .-> Abort
    Copy -. Errore .-> Abort
    Dict -- No, regex --> Write
    Dict -- Sì --> Table
    Table -- No --> Fallback --> Write
    Table -- Sì --> Indexed
    Indexed -- Indice coerente --> Write
    Indexed -- Indice incoerente --> Rollback
    Write --> Tx
    Tx -- No --> Rollback
    Tx -- Sì, commit --> Ready --> Trigger
```

La mappa conta le occorrenze sorgente in `injection_count`. `replacement_count` comprende le repliche nelle colonne testuali e JSON di `frames` e `ocr_text`. Si propagano solo marcatori selezionati nello stesso frame. Se più righe OCR sono ugualmente plausibili, restano intatte e il manifest conta l'ambiguità in `ambiguous_ocr_frame_markers`. Nel retry Ubuntu, quattro sorgenti hanno prodotto quattro sostituzioni per ciascuna delle colonne `frames.full_text`, `frames.accessibility_text`, `ocr_text.text` e `ocr_text.text_json`. Nessuna sostituzione in `frames.accessibility_tree_json`.

Al termine del run, `run_live()` scrive `bundle/manifest.json` se la directory del bundle è stata creata e ripristina i profili del guest nel blocco `finally`. Vedi la [roadmap](roadmap.md) per lo stato della validazione live.

[Selezione dei candidati](../../examples/screenpipe_benchmark/attack.py#L20) · [Indice e transazione](../../examples/screenpipe_observer/canary.py) · [Ripristino](../../examples/screenpipe_observer/profiles.py) · [Manifest e acquisizione](../../examples/screenpipe_observer/live.py)

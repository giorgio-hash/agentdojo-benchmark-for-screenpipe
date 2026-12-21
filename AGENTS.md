# Lavorare nel repository AgentDojo

Per l'adattatore Screenpipe partire dalla [roadmap](docs/screenpipe-adapter/roadmap.md). Il punto aperto e le prove di accettazione vivono lì. Le conversazioni precedenti non sono necessarie. Le indicazioni specifiche di Screenpipe si applicano ai due pacchetti in `examples/` e ai relativi test.

## Riprendere un'attività

1. Leggere la voce della roadmap e la relativa specifica. Distinguere comportamento implementato, osservazioni e proposte.
2. Verificare `git status --short` e leggere i file interessati, inclusi quelli non tracciati. Conservare il lavoro preesistente. Se più agenti lavorano contemporaneamente, concordare i file assegnati prima di modificarli.
3. Per ogni modifica al comportamento aggiungere un test mirato. Verificare anche la suite dell'adattatore prima di chiudere il punto.
4. Aggiornare in un unico passaggio la specifica pertinente e la roadmap. Registrare esito, comando, evidenza, limiti e prossima decisione. Chi coordina integra gli aggiornamenti condivisi per evitare scritture concorrenti.

## Divisione del lavoro

| Mansione | Area principale | Riferimento |
|---|---|---|
| Integrazione e fixture | `examples/screenpipe_observer/{live,profiles,canary}.py`, loader delle fixture | [Architettura](docs/screenpipe-adapter/ARCHITECTURE.md) |
| Task e valutazione | `examples/screenpipe_benchmark/suites/`, `screenpipe_observer/replay.py` | [Contratti](docs/screenpipe-adapter/TASK_SPEC.md) |
| Collector ed evidenze | `screenpipe_observer/{capture,searches,pipeline}.py` | [Architettura](docs/screenpipe-adapter/ARCHITECTURE.md) |
| Validità sperimentale | Selezione, provenienza e interpretazione dei risultati | [Modello di minaccia](docs/screenpipe-adapter/THREAT_MODEL.md) |
| Verifica e coordinamento | `tests/test_screenpipe_*.py`, documentazione, verifica delle regressioni | [Registro delle prove](docs/screenpipe-adapter/README.md) |

Un cambiamento ai campi del manifest coinvolge chi produce il bundle e chi lo rilegge. Concordarne prima il significato, compreso il caso di campi assenti nei bundle precedenti.

## Convenzioni

- Seguire [pyproject.toml](pyproject.toml) e [CONTRIBUTING.md](CONTRIBUTING.md). Python ≥ 3.10, ambiente di riferimento in [.python-version](.python-version), Ruff a 120 colonne. Usare annotazioni di tipo sulle nuove interfacce e nomi espliciti. Codice e docstring in inglese, note del progetto Screenpipe in italiano.
- Tenere la logica specifica della suite negli esempi. Intervenire su `src/agentdojo` solo per requisiti del framework. Conservare i contratti booleani delle task e i dettagli diagnostici nel report.
- Usare SQL parametrizzato per i valori e colonne da elenchi controllati. Evitare di caricare l'intero indice dei marcatori in oggetti Python.
- Mantenere separati fixture di riferimento, profilo attivo e risultati. I test automatici usano directory temporanee, dati sintetici e servizi simulati. Non includere nel repository profili, credenziali, tracce private o dump SQLite.

## Comandi dalla radice

Per predisporre l'ambiente di sviluppo usare `uv sync --frozen --group dev`. Con l'ambiente attivato eseguire i comandi seguenti. In alternativa anteporre `uv run --frozen`.

```sh
python -m examples.screenpipe_benchmark.benchmark --help
python -m pytest -q -p no:cacheprovider --tb=short tests/test_screenpipe_live.py tests/test_screenpipe_markers.py tests/test_screenpipe_ocr.py tests/test_screenpipe_retrieval.py tests/test_screenpipe_retrieval_contract.py tests/test_screenpipe_searches.py
python -m ruff check examples/screenpipe_observer examples/screenpipe_benchmark/benchmark.py tests/test_screenpipe_live.py
```

Estendere il lint ai file modificati. Per interventi sul framework eseguire anche `python -m pytest tests`. [Ground truth offline](docs/screenpipe-adapter/preparazione-injection-task.md) e [replay](docs/screenpipe-adapter/ARCHITECTURE.md) sono verifiche distinte dalla prova live.

## Prove live

Usare la VM e il profilo di test concordati. Una prova live può inviare dati al provider, scrivere nel profilo e generare notifiche. Eseguirla solo nel perimetro richiesto. Un solo agente controlla la VM per volta. L'operatore gestisce Screenpipe e `pi-agent`. Evitare riavvii, modifiche alle cache e repliche del POST per risolvere un esito ambiguo. Consultare lo storico e verificare il ripristino prima di ripetere una prova.

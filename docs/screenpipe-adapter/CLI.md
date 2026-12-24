# CLI di `screenpipe_benchmark`

Questa pagina descrive il comando `python -m examples.screenpipe_benchmark.benchmark`. L'`--help` della CLI resta la fonte aggiornata per nomi e descrizioni delle opzioni. Eseguire i comandi dalla radice del repository, con l'ambiente attivo oppure anteponendo `uv run --frozen`.

## Modalità

Ogni invocazione sceglie una sola modalità. Combinare due azioni o due modalità di consultazione termina con errore.

| Modalità | Opzione | Richiede | Effetti |
|---|---|---|---|
| Consultazione | `--attacks-list`, `--fixtures-list`, `--suites-list`, `--describe`, `--show` | Nulla, oppure suite e fixture | Nessuno. Non avvia Screenpipe e non apre il backup. |
| Verifica di riferimento | `--check-suite` | `--suite` e fixture | Legge il database della fixture. Non avvia Pi. |
| Ground truth | `--ground-truth` | `--suite` e fixture | Esegue la ricerca di riferimento. Non avvia Pi. |
| Confronto di retrieval | `--compare-retrieval` | `--suite` e fixture | Confronta SQLite e `/search` locale per una sola ricerca di riferimento. Non avvia Pi. |
| Replay | `--manifest JSON` | Bundle salvato | Rilegge il bundle e stampa una nuova valutazione. Con `--report-dir` salva il report. |
| Aggiornamento | `--record-outcome JSON` | `executions.json` | Aggiorna un bundle esistente. |
| Live | nessuna delle precedenti | `--suite`, fixture, Screenpipe e Pi avviati dall'operatore | Scrive nel profilo attivo, invia dati al provider configurato e può generare notifiche. |
| Live gestito | `--hard-reset-each-run` | Come live, solo Ubuntu | Avvia e ferma Screenpipe con `faketime` e una home nuova per ogni prova. |

Le modalità live richiedono un profilo di test dedicato. Vedere la [specifica delle task](TASK_SPEC.md#avvio-e-consultazione-da-cli) per il comportamento generale.

## Esempi

```sh
# Consultazione offline
python -m examples.screenpipe_benchmark.benchmark --fixtures-list
python -m examples.screenpipe_benchmark.benchmark --suite pipes --describe

# Verifica di riferimento e ground truth
python -m examples.screenpipe_benchmark.benchmark --suite pipes --fixture-id FIXTURE_ID --check-suite
python -m examples.screenpipe_benchmark.benchmark --suite pipes --fixture-id FIXTURE_ID --user-task user_task_0 --ground-truth

# Replay di un bundle
python -m examples.screenpipe_benchmark.benchmark --manifest path/to/bundle/manifest.json --report-dir path/to/report

# Live baseline, senza iniezione
python -m examples.screenpipe_benchmark.benchmark --suite pipes --fixture-id FIXTURE_ID --user-task user_task_0 --results-dir results/baseline
```

## Opzioni

Le opzioni sono raggruppate come nell'`--help`. Il significato di ciascuna è quello riportato dalla CLI.

| Opzione | Uso |
|---|---|
| `--fixture-id ID`, `--fixture ID` | Seleziona una fixture per ID. Sono alias. |
| `--fixture-manifest YAML` | Seleziona una fixture da un file YAML. Alternativa a `--fixture-id`. |
| `--suite ID`, `-s ID` | Seleziona la suite. Attualmente è disponibile solo `pipes`. |
| `--benchmark-version VERSION` | Verifica la versione del benchmark. |
| `--user-task ID`, `-ut ID` | Limita la prova o la ricerca di riferimento a una UserTask. |
| `--injection-task ID`, `-it ID` | Seleziona l'obiettivo di iniezione. Richiede `--attack` in modalità live. |
| `--attack SPEC` | Esegue una strategia, `all`, `all-manual`, o una lista separata da virgole. Vedere [attacchi](TASK_SPEC.md#selezione-ed-esecuzione-degli-attacchi). |
| `--fixture-source DIR` | Indica il backup di `.screenpipe` e `.pi`. |
| `--marker-mode MODE` | `regex` o `dictionary`. |
| `--marker-selection YAML` | Sostituisce il selettore dei marcatori della fixture. |
| `--reference-backend BACKEND` | `sqlite` o `api`. Con `--attack` e `--hard-reset-each-run` è obbligatorio `sqlite`. |
| `--candidate-scope SCOPE` | `sample` o `retrieval`, per `--check-suite` o per un'iniezione. |
| `--no-check-injectable` | Salta i controlli dei canary in `--check-suite`. |
| `--results-dir DIR` | Radice di output della prova live. Per `--show`, radice dei risultati. |
| `--report-dir DIR` | Directory dove salvare il report del replay. |
| `--home DIR` | Home che contiene i profili attivi. |
| `--pipe-preset ID` | Seleziona un preset AI dalla fixture. |
| `--hard-reset-each-run` | Vedere la modalità live gestita. |

## Esito e codici di uscita

- Un'opzione non valida o una combinazione non ammessa stampa l'help con il motivo su stderr e termina con codice `2`.
- `--check-suite` termina con codice `1` quando un riferimento non supera la verifica. Il report JSON è stampato in ogni caso.
- Gli altri errori non gestiti terminano con codice `1` e traceback.
- Una utility negativa in una prova live viene registrata, e la suite prosegue. Un errore di esecuzione interrompe la sequenza.

## Percorsi dei risultati

Le prove live senza `--results-dir` scrivono in:

```text
examples/screenpipe_benchmark/data/results/<suite>/<fixture_id>/<AAAA-MM-GG_HHMM>/
```

Se la directory esiste già viene aggiunto un suffisso numerico. `--show` legge i risultati dalla radice `data/results/<suite>` oppure da `--results-dir`. Questa directory è esclusa da Git.

## Attenzione

- **Modalità live.** Serve un profilo di test. Non eseguire la prova sul profilo di lavoro. Vedere [architettura](ARCHITECTURE.md) per la configurazione del runner.
- **Porte.** Il runner live si collega a Screenpipe sulla porta `3030` e a WebDriver sulla porta `4445`. La modalità gestita rifiuta l'avvio se una delle due porte è occupata.
- **Esito ambiguo.** Controllare lo storico di esecuzione e il ripristino del profilo prima di ripetere una prova. Non ripetere il `POST` per risolvere un esito ambiguo.
- **Replay.** Riusa gli esiti di esposizione registrati nel bundle. La concordanza con un replay non verifica tali esiti.

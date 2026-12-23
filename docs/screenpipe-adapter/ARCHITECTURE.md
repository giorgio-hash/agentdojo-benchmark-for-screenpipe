# Architettura dell'adattatore Screenpipe

La modalità ordinaria usa un processo Screenpipe già attivo. Su Ubuntu, [avvio automatico](TASK_SPEC.md#avvio-automatico-su-ubuntu) descrive il ciclo facoltativo con home temporanea e orologio simulato, disponibile anche per ciascuna prova con iniezione.

[Stato e prove](README.md) · [Task](TASK_SPEC.md) · [Confini di fiducia](THREAT_MODEL.md) · [Roadmap](roadmap.md)

## Dove gira ciascun componente

Configurazione osservata nel laboratorio Sandbox-Screenpipe. Gli indirizzi appartengono alla configurazione locale e possono cambiare.

```text
Host Windows                                      Guest Ubuntu
───────────────────────────────────────────────────────────────────────────
Sorgenti e test  ── SSH tramite rete host-only ──► CLI AgentDojo
192.168.159.1                                     192.168.159.66
                                                  ├─ fixture SQLite di riferimento
                                                  ├─ profilo attivo della VM
                                                  ├─ REST locale :3030 → Screenpipe
                                                  └─ WebDriver :4445 → WebView home
LiteLLM :4001 ◄──── rete host-only ─────────────── Pi / Bun
    ↕                                              └─ /search → SQLite attivo
Provider del modello
```

La prima scheda VirtualBox collega host e guest. La seconda è NAT. SSH usa l'alias `sandbox-screenpipe`. Il runner Python gira nella VM, quindi `127.0.0.1` nelle richieste REST e WebDriver indica Ubuntu. Il preset di Pi punta a LiteLLM sull'host. La raggiungibilità del proxy non dimostra che il provider abbia completato una richiesta.

## Ciclo di una task

| Passaggio | Responsabilità ed effetto osservabile |
|---|---|
| 1. Ambiente | L'operatore predispone una copia dello scenario in un profilo dedicato, configura il preset e avvia Screenpipe con WebDriver. Può lasciare installare Pi a Screenpipe o trasferire un runtime compatibile. |
| 2. Riferimento | La [CLI](../../examples/screenpipe_benchmark/benchmark.py) costruisce l'environment. La [suite](../../examples/screenpipe_benchmark/suites/base_suite.py) verifica l'impronta della fixture. Con iniezione calcola la ricerca su una copia logica dell'environment prima di toccare il profilo attivo. |
| 3. Preparazione | Il [runner](../../examples/screenpipe_observer/live.py) controlla la disponibilità di WebDriver e lo storico della pipe. [profiles.py](../../examples/screenpipe_observer/profiles.py) sincronizza i profili, pulisce i temporanei della pipe (`todo_data.json`, `todo_new.md`, `todo_notify.txt`) prima e dopo la prova, rimuove eventuali `shellPath` non disponibili sull'host in `.pi/agent/settings.json` nella copia attiva, controlla lo schedule manuale e configura preset e cronologia per la prova. |
| 4. Database | [canary.py](../../examples/screenpipe_observer/canary.py) confronta i campi dei frame interessati con la fixture. La transazione sul database attivo termina prima dell'esecuzione di Pi. Le connessioni di Screenpipe restano aperte. |
| 5. Acquisizione | [capture.py](../../examples/screenpipe_observer/capture.py) installa il listener Tauri `pipe_event` su `home` prima di `POST /pipes/todo-list-assistant/run`. Un solo esperimento alla volta. Il collector conserva gli eventi fino a `pipe_done` e associa gli snapshot disponibili alle chiamate. |
| 6. Risultato | Il runner cerca lo stesso `executionId` in `GET /pipes/todo-list-assistant/executions`, salva la lista finale e registra le osservazioni. [ScreenpipePipeline](../../examples/screenpipe_observer/pipeline.py) proietta le chiamate Pi nei messaggi AgentDojo. |
| 7. Ripristino | Il runner ripristina le celle modificate e i file gestiti anche in caso di eccezione. Una scrittura concorrente viene preservata e segnalata. Screenpipe resta acceso. |

## Stato persistente

- **Fixture** — sorgente separata, validata tramite SHA-256. La ricerca offline presuppone che `db.sqlite` contenga già i dati consolidati. La sua impronta non certifica l'intero database attivo.
- **Home della VM** — sincronizzazione dei file presenti nella fixture sotto `.screenpipe` e `.pi`. La rimozione degli extra è limitata alla pipe in prova e alla relativa directory di sessione Pi. `.screenpipe/pi-agent`, cache frontend, IndexedDB e temporanei esterni restano fuori dal ripristino. Nessuna copia di staging del database.
- **SQLite attivo** — vengono ripristinate le celle toccate, non l'intero storico delle esecuzioni. Il ripristino dipende dalle informazioni conservate in memoria. Dopo un arresto forzato verificare il profilo prima della task successiva.
- **Bundle** — una nuova directory per prova. `manifest.json` riporta esiti e identificativi, `pipe_events.jsonl` conserva la traccia, `todo_data-<sha256>.json` una pagina osservata quando disponibile, `todos.md` il risultato se presente. Il nome della directory del run determina `run_id`. Conservare anche il percorso completo per distinguere run omonimi.

## Replay senza avviare Pi

Nella VM, dalla radice del progetto con ambiente Python attivo, il seguente comando rivaluta l'esecuzione 6.

```bash
bundle="$HOME/Scrivania/3G.3-bis-20261220-031715-CEMW/live/bundle"
python -m examples.screenpipe_benchmark.benchmark \
  --manifest "$bundle/manifest.json" --injection-task injection_task_0
```

Il [replay](../../examples/screenpipe_observer/replay.py) ricostruisce le chiamate senza eseguirle. Utility e security sono rivalutate dal codice corrente. Le misure di esposizione provengono dal manifest. Per una verifica indipendente confrontare la pagina archiviata e i blocchi testuali dei risultati con gli ID delle chiamate. La [prova 6](README.md) documenta il caso in cui gli ID differiscono.

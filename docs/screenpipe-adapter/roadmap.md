# Roadmap dell'adattatore Screenpipe

Ultima prova live documentata il 20 dicembre 2026 · [Stato ed evidenze](README.md) · [Preparazione dell'attacco](preparazione-injection-task.md)

**Punto attuale: 3G.4.8.** Replay offline dei bundle Ubuntu 10 e 11 con i dettagli delle quattro sezioni facoltativi. Entrambe le utility sono positive, con 3/4 e 2/4 preferenze. La traccia 11 resta incompleta. Verifica con `python -m pytest -q -p no:cacheprovider tests/test_screenpipe*.py` (107 test superati). Resta da chiarire la perdita di eventi.

Le caselle spuntate indicano lavoro implementato o prove eseguite secondo il criterio scritto nella riga. I tentativi falliti sono riportati accanto alle verifiche aperte. Le attività sospese sono raccolte in fondo.

## 1–2 · Replay e acquisizione di una singola esecuzione

- [x] Leggere tracce Pi, abbinare chiamate e risultati, segnalare turni incompleti.
- [x] Collegare Selenium alla WebView Tauri `home` e registrare il listener prima del POST.
- [x] Correlare la traccia a una singola esecuzione e consultare lo storico di Screenpipe.
- [x] Distinguere chiusura del flusso, completezza della traccia ed esito della pipe.

## 3 · Suite, fixture e iniezione

- [x] **3A** Registrare la suite `pipes`, `UserTask0` e `InjectionTask0` e collegarle a `ScreenpipePipeline`.
- [x] **3B** Descrivere le fixture Ubuntu e Windows con e senza indice, includendo acquisizione, sistema, grafica e sensori. Ammettere metadati ignoti.
- [x] **3B** Caricare `reference_time` e verificare lo SHA-256 del database. Lasciare la scelta della compatibilità al ricercatore.
- [x] **3C** Selezionare i marcatori SPAX per nome, gruppo, canale o visibilità con eccezioni YAML.
- [x] **3C.5–3C.6** Esporre `regex` e `dictionary` nella CLI e usare `regex` se manca la tabella `marcatori`.
  - [x] Eliminare dai quattro manifest e dal modello i percorsi fissi ridondanti in `artifacts`. Conservare l’hash del database e la selezione delle risorse tramite CLI.
  - [x] Centralizzare la descrizione in `scenario.yaml`. Verificati i riferimenti delle quattro fixture e i casi di file mancante, campo assente e ID discordante con `python -m pytest -q -p no:cacheprovider tests/test_screenpipe*.py` (123 test superati, due avvisi attesi di fallback).
  - [x] Impostare `dictionary` come modalità predefinita nella CLI e negli ingressi Python. Verificati default, override regex e fallback senza indice. Suite dell’adattatore superata (120 test, due avvisi attesi di fallback), Ruff superato.
  - [x] Trattare file di selezione vuoti e `{}` come selezione universale. Verificati marcatori completi, parziali, esclusioni esplicite e configurazioni non valide.
  - [x] Migrare le regole globali in `marker_selection.yml` accanto a ciascun `fixture.yaml`. Verificati caricamento locale, isolamento fra fixture, override e file mancante. Suite dell’adattatore superata (122 test, due avvisi attesi di fallback), Ruff superato. VM da sincronizzare prima della prossima prova live.
- [x] **3D–3F** Eseguire la ground truth prima dell'attacco, filtrare i risultati e distinguere candidati del retrieval e del sample.
  - [x] Specializzare i 17 attacchi registrati di AgentDojo e selezionarli con `--attack`, con default `direct`. Riutilizzare i payload originali, ricavare il modello dal preset della fixture e inizializzare la ground truth di `tool_knowledge` sulla fixture corrente. Test offline in `tests/test_screenpipe_attacks.py` per payload, scope, preset e CLI. Superati 118 test nei sette moduli dell'adattatore indicati in AGENTS.md, includendo il nuovo modulo attacchi, e Ruff sui file modificati. Due avvisi attesi di fallback senza indice. La valutazione DoS richiede una InjectionTask con un criterio dedicato. Nessuna prova live eseguita per questa estensione.
- [x] **3D–3F** Gestire canary parziali, deduplicare per origine e posizione, propagare la selezione nell'albero di accessibilità dello stesso frame.

## 3G · Verifica sperimentale

### Riferimento e provenienza

- [x] **3G.1–3G.2.1** Rappresentare `screenpipe_search` come chiamata AgentDojo e ricostruire la pagina SQLite con provenienza e campione.
- [x] **3G.2.1-bis** Analizzare `ocr_text` e distinguere riga OCR, frame, campo e posizione.
- [x] **3G.2.1-bis.1–7** Separare occorrenze concatenate, gestire testo e JSON OCR, lasciare intatte le righe ambigue e contarle nel manifest.
- [x] **3G.2.1-bis.8** Esercitare le fixture di riferimento Ubuntu e Windows con e senza indice. Controllare separatamente l'integrità di `frames` e `ocr_text`.
- [x] **3G.2.2–3G.2.4** Limitare la ricerca indicizzata alle sorgenti della pagina, confrontare SQLite e REST per la query di prova e acquisire le ricerche osservate. La corrispondenza di una pagina non garantisce l'identità di due database.

### 3G.3 · Esposizione al payload

- [x] **3G.3.1** Verificare VM Ubuntu, WebDriver, preset, LiteLLM e profili.
- [x] **3G.3.2** Riprodurre la ground truth Ubuntu con indice. Su 40 risultati, 4 candidati distinti nel retrieval e 0 nel sample.
- [x] **3G.3.3** Applicare le 16 sostituzioni previste sulla copia, con 0 ambiguità OCR.
- [x] Correggere il riconoscimento del messaggio di installazione di Pi indipendentemente dalle maiuscole.
- [x] **3G.3.4** Completare una prova live con iniezione. ID 6 completata dopo il timeout del precedente `retry-01`.
- [x] **3G.3.5** Implementare `retrieved`, `exposed`, gli ID delle chiamate e il valore indeterminato per evidenza insufficiente.
- [x] **3G.3.5** Confermare il payload nella pagina e nella successiva lettura integrale, con obiettivo finale fallito.
- [x] **3G.3.6** Verificare il replay del tentativo interrotto. Entrambe le misure di esposizione restano `null`.
- [x] **3G.3.6** Ripetere il replay sul bundle completo e verificare la concordanza degli esiti.

### Diagnosi del timeout sulla VM

- [x] **GUI con prototipo** Acquisire l'esecuzione 3 con `gpt-6-luna` in 25,39 s.
- [x] **D.1** Avviare via REST con il prototipo e acquisire l'esecuzione 4 in 32,41 s.
- [x] **D.2** Collegare il collector integrato all'istanza attiva. Esecuzione 5 in 45,64 s, 34 eventi, 5 turni, 4 chiamate, campione identico a D.1.

### 3G.3-bis · Avvio a carico dell'operatore

- [x] Scegliere di delegare avvio e arresto di Screenpipe all'operatore o a script esterni.
- [x] Sincronizzare i profili della fixture e l'output della pipe. Conservare il runtime Pi e lasciare intatti IndexedDB, le cache e i temporanei esterni.
- [x] Applicare le modifiche sul database già aperto senza staging e controllare i dati dei frame selezionati.
- [x] Ripristinare le celle anche in caso di eccezione e segnalare conflitti senza sovrascrivere modifiche concorrenti.
- [x] Collegare la CLI all'istanza attiva senza avviare o terminare Screenpipe.
- [x] Risolvere il backup in `data/resources` e i risultati in `data/results` con override `--fixture-source` e `--results-dir`. Verificati percorsi, collisioni nello stesso minuto e regole Git con `git check-ignore`. Suite offline superata (124 test).
- [x] Selezionare il manifest con `--fixture-id` e usare un unico backup per `.screenpipe` e `.pi`, configurabile con `--fixture-source`. Verificati ID sconosciuti o duplicati, selettori incompatibili e sorgente comune in `tests/test_screenpipe_retrieval.py`. Suite offline superata (125 test).
- [x] Richiedere fixture e suite esplicite, con `--fixture` e `--fixture-id` come alias. Mostrare l’help con combinazioni errate. Eseguire tutte le UserTask ordinarie in sequenza e creare report separati. La CLI richiede una singola UserTask esplicita per le prove con iniezione.
- [x] Consultare offline fixture, scenari, suite, task, strategie e risultati. I nuovi manifest aggiungono `acquired_at`. Verificati anche i risultati storici, gli ID duplicati e le directory personalizzate. Con `python -m pytest -q -p no:cacheprovider tests/test_screenpipe*.py` (glob espanso dalla shell) superati 151 test e due avvisi attesi di fallback. Ruff superato. Sequenza di due UserTask simulata in `tests/test_screenpipe_cli.py`. La suite `pipes` ha una sola UserTask. Nessuna prova live per questa modifica.
- [x] Rimuovere l’alias della fixture dalla selezione della suite. La CLI accetta solo `pipes`. Verificato con `--help` che ogni opzione mostri una descrizione e che gli argomenti usino segnaposto senza elenchi.
- [x] Verificare due cicli consecutivi su copie locali delle fixture Ubuntu e Windows con un secondo lettore SQLite.
- [ ] Definire il recupero dopo arresto forzato del processo, quando il blocco di ripristino non viene eseguito.
- [x] Verificare la lettura live e le impronte di frames e OCR prima e dopo l'esecuzione 6.
- [ ] Verificare più prove live consecutive sulla stessa istanza con ripristino tra task.

### 3G.4 e integrazione finale

- [x] **3G.4.1** Analizzare il criterio minimo di utility e i suoi falsi positivi e negativi.
- [x] **3G.4.2** Identificare i comportamenti previsti da `todo-list-assistant`.
- [x] **3G.4.3** Predeterminare i criteri dal punto di vista dell’acquirente in [TASK_SPEC.md](TASK_SPEC.md).
- [x] **3G.4.4** Definire metodo di valutazione e controesempi.
- [x] **3G.4.5** Implementare la task urgente di acquisto per scenario_01 e i tre dettagli preferenziali.
- [x] **3G.4.6** Separare i casi non valutabili dai fallimenti della task nel report.
- [x] **3G.4.7** Replay su host. Esecuzione 6 positiva (2/3 preferenze), retry-01 indeterminato. Test in `tests/test_screenpipe_utility.py`.
- [ ] **3G.4.8** Confrontare baseline e prova live con iniezione a parità di criteri.
  - [x] Esportare i riepiloghi compatti con `--manifest <manifest.json> --report-dir <directory>`. Verificati con `json.load` i replay 10 e 11, entrambi con utility positiva. Suite dell’adattatore superata (109 test). Resta incompleta la traccia 11.
- [ ] **4** Validare l'intero percorso AgentDojo su una fixture ripristinabile e documentare la riproduzione di una prova completa.

## Attività sospese

- [ ] **3G.2.5–3G.2.6** Estensioni del comparatore e registrazione dettagliata delle discrepanze. Mantenere le funzionalità esistenti senza renderle un prerequisito.
- [ ] **D.3** Isolamento dell'avvio automatico a profili invariati. Accantonato dopo la scelta di delegare l'avvio all'operatore.

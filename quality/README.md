# Qualità locale di examples

Apri [examples-quality.code-workspace](../examples-quality.code-workspace) in VS Code. Scegli **Tasks → Run Task → Quality: Full Scan**. Il task avvia lo stack, esegue le analisi e i test offline, pubblica i risultati sul [progetto privato locale](http://127.0.0.1:9000/dashboard?id=agentdojo-examples) e attende il Quality Gate. I singoli task di lint generano report, non modificano i sorgenti.

## Preparazione da una nuova copia Windows

Dalla radice, con Docker Desktop attivo e container Linux, esegui in PowerShell

```powershell
uv sync --frozen --group dev --group quality --inexact
.venv\Scripts\python.exe quality/workspace.py
.venv\Scripts\python.exe quality/server.py start
.venv\Scripts\python.exe quality/run_quality.py full
```

Il workspace è locale perché Radon e Dead Code Finder richiedono percorsi assoluti. Rigeneralo dopo aver spostato il progetto o aggiunto moduli di test o cartelle alla radice. Il comando full ricalcola l'elenco a ogni esecuzione. Se VS Code ricorda un altro interprete, seleziona quello nella .venv di progetto. Per il debug usa i test senza coverage. Per la copertura usa Run Tests with Coverage del Test Explorer oppure il task omonimo per produrre XML e HTML.

Se Elasticsearch si ferma con errore 78 e il log segnala vm.max_map_count insufficiente, su questa installazione WSL esegui `wsl.exe -d docker-desktop -u root -- sysctl -w vm.max_map_count=524288` prima di riavviare il task. Il valore vale per la VM corrente e può tornare al precedente al riavvio. Per arrestare i servizi senza cancellare i volumi esegui `.venv\Scripts\python.exe quality/server.py stop`.

## Accesso e Connected Mode

Al primo avvio lo script inizializza l'istanza dedicata. L'utente è `admin`. La password generata si trova in `ADMIN_PASSWORD` in `quality/.env`. Conserva il file con i volumi locali, proteggilo e non condividerlo. La configurazione è in chiaro su disco e il workspace nasconde il file nell'Explorer.

Accetta l'associazione proposta da [Connected Mode](../.sonarlint/connectedMode.json) oppure crea una connessione a `http://127.0.0.1:9000` e associa `agentdojo-examples`. Usa Generate Token per l'IDE con il tuo account. SCAN_TOKEN è limitato all'analisi del progetto. L'autenticazione personale si completa nell'estensione.

## Perimetro e risultati

- Solo i sorgenti Python in `examples/screenpipe_benchmark/` e `examples/screenpipe_observer/`, esclusi runs e cache. I tre esempi alla radice e counter_benchmark restano disponibili per la documentazione. I file `tests/test_screenpipe_*.py` sono indicizzati come test. Il container scanner monta in sola lettura una copia temporanea dei sorgenti, dei test e dei rapporti selezionati. Senza .git non sono disponibili le attribuzioni Git per riga.
- Per sincronizzare inclusioni ed esclusioni di sonar-project.properties su un progetto già inizializzato usa `.venv\Scripts\python.exe quality/server.py scope` prima della scansione.
- Il task Static Analysis genera [il riepilogo](reports/index.html), Ruff JSON, Pylint parseable e i report Radon e Vulture. Lo storico JSON in reports/history usa UTC. Le soglie sono CC maggiore di 10, MI inferiore a 20 e confidenza Vulture almeno 90%. I risultati al 60% restano locali. La whitelist documenta soltanto falsi positivi verificati.
- Il task Run Tests with Coverage genera pytest.xml, coverage.xml e [HTML](reports/coverage-html/index.html). Un fallimento dei test non impedisce la pubblicazione, un errore di raccolta sì. Publish to SonarQube riutilizza gli ultimi report, quindi dopo modifiche usa Full Scan per evitare dati superati.
- Il gate dedicato estende Sonar way con zero errori e fallimenti e copertura dei nuovi rami almeno al 70% quando la misura è disponibile. Il gate valuta il nuovo codice secondo le impostazioni Sonar. Il comando `.venv\Scripts\python.exe quality/server.py gate` mostra le condizioni valutate. Un gate rosso restituisce un codice diverso da zero anche dopo un caricamento riuscito.
- Per controllare gli adattatori senza Docker usa `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider quality/test_quality.py`. I test usano dati sintetici.

## Verifica dei soli pacchetti Screenpipe

Il 24 dicembre 2026 la sequenza `quality/run_quality.py all` e `quality/run_quality.py publish` ha misurato 34 file. Sono passati 251 test su 253 con gli stessi due fallimenti della prima verifica. La copertura combinata è salita all'82,91% per effetto del perimetro più ristretto. Le righe coperte sono rimaste 2233 e i rami coperti 737.

## Prima verifica locale con gli esempi upstream

Il 24 dicembre 2026 la scansione completa ha misurato 37 file e 253 test. Sono passati 251 test. I due fallimenti già documentati riguardano test_offline_listing_and_aliases e test_partial_selection. Copertura combinata 81,48%, righe 83,73%, rami 75,36%. Le 137 segnalazioni comprendono 80 di Pylint, 40 di Radon, 4 di Vulture e 13 di SonarQube. Ruff ha restituito un elenco vuoto. La prima analisi con Sonar way era verde. Il gate dedicato ha rilevato i fallimenti nella seconda analisi.

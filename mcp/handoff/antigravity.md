# Google Antigravity · configurazione e verifica MCP

Apri il repository `C:\screenpipe\agentDojo\agentdojo`. Configura e verifica **solo Google Antigravity** per questo progetto. Rispetta AGENTS.md. Conserva le altre configurazioni e lascia vuoto Vikunja.

## Configurazione

1. Controlla `.agents/mcp_config.json`, già predisposto localmente e ignorato da Git. Usa `mcpServers.<nome> con command e args separati`. Se manca o contiene percorsi obsoleti, integra solo le due voci indicate sotto. Non sovrascrivere il file e non modificare altri client.
2. Usa stdio con l'eseguibile assoluto `C:\screenpipe\agentDojo\agentdojo\.venv\Scripts\python.exe`. Il primo argomento è `C:\screenpipe\agentDojo\agentdojo\mcp\launcher.py`. Il secondo è il nome del server, rispettivamente `sonarqube` e `vikunja`. Nei file JSON raddoppia i backslash.
3. Il launcher gestisce i token. Non aprire i file .env, non copiare credenziali nella configurazione o nella conversazione e non inviare file locali ai servizi.
4. Verifica se la tua edizione carica la configurazione del workspace. Apri MCP Servers e verifica il percorso effettivo. Se è disponibile solo la configurazione globale, segnala il limite prima di estendere il perimetro. Lascia all’utente la decisione sulla fiducia nel workspace.

## Prova dal client

Invoca gli strumenti MCP effettivamente esposti dalla tua sessione. Un controllo HTTP o l'esecuzione di check.py da terminale non basta per confermare il collegamento del client.

- **SonarQube** — cerca `agentdojo-examples` con `search_my_sonarqube_projects` e leggi `get_project_quality_gate_status` per quella chiave. Riporta lo stato e le condizioni fallite. Un gate rosso è un risultato valido se la lettura riesce.
- **Vikunja** — verifica che sia disponibile `vikunja_projects`. Se il token è configurato, usa solo l'operazione list e riporta il numero di progetti. Se manca l'autenticazione, indica “protocollo disponibile, accesso da completare”. Non creare utenti, progetti, token o task.
- Non avviare scansioni, prove live o modifiche ai servizi. Se un server è irraggiungibile, segnala l'errore depurato da dati sensibili.

## Esito richiesto

Restituisci versione del client, percorso caricato, eventuali modifiche e una riga per server con stato della connessione, strumento invocato, risultato e blocchi residui. Distingui sempre la disponibilità degli strumenti dalla lettura autenticata.

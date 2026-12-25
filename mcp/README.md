# MCP locali di AgentDojo

I quattro client avviano processi stdio separati con lo stesso launcher. SonarQube usa la rete Docker agentdojo-quality_default. Vikunja usa l'API locale sulla porta 3456. Le versioni sono fissate in config.json e package-lock.json.

## Ambiente Windows

Dalla radice con Python 3.12 nella .venv, Node e Docker Desktop disponibili, per una nuova copia esegui

```powershell
Push-Location mcp
npm.cmd ci --ignore-scripts --no-audit --no-fund
Pop-Location
.venv\Scripts\python.exe mcp/setup.py
```

setup.py genera i tre file di progetto per Codex, OpenCode e Antigravity con percorsi assoluti. Richiede JSON senza commenti per OpenCode e sostituisce le due definizioni omonime. Usalo solo per la predisposizione comune. Claude Desktop si configura separatamente a livello utente.

Conserva i token in mcp/.env ignorato da Git. Per una nuova copia parti da .env.example. In questa installazione SONARQUBE_TOKEN appartiene ad agentdojo-reader con Browse. VIKUNJA_API_TOKEN resta vuoto finché l'utente decide di creare il primo account e un token con accesso ai progetti. Non sovrascrivere il token SonarQube. Riavvia il processo MCP dopo variazioni.

## Verifica diretta

Con i servizi attivi esegui `.venv\Scripts\python.exe mcp/check.py`. Il controllo verifica i file locali, i protocolli stdio e la lettura del Quality Gate. Per Vikunja senza token verifica solo la disponibilità degli strumenti. Per avviare SonarQube usa `.venv\Scripts\python.exe quality/server.py start`, che verifica anche il limite WSL.

## Schede da consegnare

- [Codex](handoff/codex.md)
- [OpenCode](handoff/opencode.md)
- [Antigravity](handoff/antigravity.md)
- [Claude Desktop](handoff/claude.md)

# Claude Desktop su Windows · configurazione e verifica MCP

Aiutami a collegare Claude Desktop ai server locali di AgentDojo. Se non hai accesso ai file, guidami nei passaggi manuali. Non richiedere credenziali in chat.

1. Apri Settings → Developer → Edit Config nell'app Claude Desktop. Il file utente è normalmente `%APPDATA%\Claude\claude_desktop_config.json`. La configurazione vale anche fuori dal progetto.
2. Integra in `mcpServers` solo le voci `vikunja` e `sonarqube` da `C:\screenpipe\agentDojo\agentdojo\.agents\mcp_config.json`. Il formato command e args è compatibile. Preserva le altre impostazioni e segnala eventuali conflitti. Il launcher gestisce i token.
3. Chiudi completamente Claude Desktop e riaprilo. Verifica gli strumenti in una nuova conversazione.
4. Usa `get_project_quality_gate_status` per `agentdojo-examples`. Riporta lo stato e le condizioni fallite. Un gate rosso può essere una lettura riuscita.
5. Verifica la presenza di `vikunja_projects`. Elenca i progetti solo se autenticato. Lascia Vikunja vuoto e segnala l'eventuale mancanza di autenticazione.

Riporta separatamente connessione e risultato di ciascuna lettura. Non creare utenti, progetti o attività e non avviare scansioni.

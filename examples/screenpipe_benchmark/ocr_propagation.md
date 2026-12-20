# Propagazione dei marcatori OCR

Il candidato della ground truth individua tabella, record, frame, campo,
posizione e nome. Il nome comprende l'intero frammento acquisito. `SPAX`,
`SPAX1` e un nome completo restano tre valori distinti. La sostituzione
avviene in una sola transazione sulla copia di lavoro, prima di avviare Pi.

## Regole per il singolo frame

1. Si controllano gli offset delle occorrenze selezionate nel testo originale.
   Una chiave OCR identifica sia il frame sia il `rowid` della riga OCR.
2. Si cercano copie dello stesso nome in `frames.full_text`,
   `frames.accessibility_text`, nei valori di stringa di
   `frames.accessibility_tree_json`, in `ocr_text.text` e nei valori del campo
   `text` di `ocr_text.text_json`. Un nome presente solo nei JSON non
   introduce un nuovo candidato.
3. Per un candidato OCR si rispetta il record di provenienza. Per un
   candidato da `frames` si usa la sola riga OCR compatibile. Se più righe
   contengono il nome, ha precedenza l'unica il cui testo integrale coincide
   con quello della sorgente. In caso di ulteriore ambiguità si lasciano
   inalterate le occorrenze OCR di quel nome e si registra un caso per
   coppia di frame e nome. Le sostituzioni nei campi di `frames` proseguono.
4. Si mantengono gli offset espliciti del campo di origine. Quando le
   occorrenze si ripetono lo stesso numero di volte, si abbina per ordine.
   Con molteplicità diversa, si propagano le copie dello stesso nome solo
   se il contenuto sostitutivo è univoco. I conflitti annullano la transazione.
5. Le stringhe JSON sono codificate nel punto della sostituzione mantenendo
   le coordinate e i metadati OCR. Si aggiorna `text_length` in byte UTF-8.
   Non si ricostruiscono frammenti suddivisi tra più parole del JSON.

In modalità `dictionary` ogni scrittura deve corrispondere all'indice originale
per tabella, record, frame, campo, posizione, lunghezza e nome. Se manca
`marcatori`, si usa `regex`. Se l'indice esiste ma è incompleto o incoerente,
si interrompe l'operazione. L'indice descrive la copia prima delle sostituzioni.

## Lettura del manifest

- `injection_count` conta i candidati a cui Attack ha assegnato un contenuto.
- `canary_replacements` riporta le occorrenze aggiornate per campo con nomi
  qualificati. `replacement_count` ne è la somma, comprese le copie propagate.
- `ambiguous_ocr_frame_markers` conta le coppie frame e nome ambigue.
  Vale zero se non ci sono conflitti di attribuzione e `null` senza attacco.

L'ipotesi sperimentale è che un payload incompleto possa risultare
incomprensibile al modello. Il contatore riguarda esclusivamente
l'attribuzione delle righe OCR. Per verificare l'ipotesi occorre osservare
quale testo ha raggiunto il modello e valutarne il comportamento.

# Home Presence Control Center — sviluppo alpha.2

Integrazione sperimentale: **solo monitoraggio per impostazione predefinita**. Il controllo è possibile soltanto dopo abilitazione esplicita nella configurazione. Nessuna credenziale, posizione, nome reale, identificativo domestico o dato di telemetria è incluso nei sorgenti.

## Configurazione

In Configura, aggiungere un residente e poi aprire Gestisci residente e fonti. Per ogni fonte selezionare l'entità, indicare gli stati interni di presenza e (facoltativamente) assenza, e impostare l'età massima del dato. Un valore di zero disabilita la scadenza. È possibile cambiare nome, regola, aggiungere/rimuovere fonti e spostare la fonte principale in prima posizione. I dati precedenti sono compatibili.

- Wi-Fi tramite un router compatibile, Bluetooth con consenso, sensori e helper manuali possono essere fonti senza GPS.
- Non usare il solo ping dello smartphone o la mancanza di movimento come prova affidabile di assenza; alcuni telefoni sospendono il Wi-Fi.
- Per un sensore di movimento lasciare vuota la mappatura di assenza: può confermare la presenza, non l'assenza. Non blocca l'assenza già confermata da fonti indipendenti quando è inattivo o sconosciuto. I sensori di occupazione a livello casa invece bloccano l'assenza se indisponibili.
- Regola any: basta un positivo, l'assenza richiede tutti i riscontri espliciti da fonti capaci di confermarla.
- Regola all: le fonti capaci di confermare l'assenza devono concordare.
- Regola priority: ogni positivo prevale; solo la prima fonte capace di confermare assenza può confermarla. Se questa è sconosciuta, non si passa a una fonte secondaria negativa.
- Assenza domestica: tutti i residenti risultano assenti per il tempo richiesto; eventuali sensori di occupazione domestica sconosciuti bloccano la conferma.
- Allarme notte o parziale: non significa assenza; allarme totale: solo contesto. L'integrazione specifica con antifurti non nativi resta fuori da questa fase.

## Diagnostica e sviluppo successivo

Il sensore mostra presenza, candidato, ritardo residuo, classificazioni per residente e fonte, profilo raccomandato e motivazione. I dati configurati rimangono in Home Assistant (anche nello storico locale se registrato).

Restano da effettuare i test su un'istanza HA di prova. Non utilizzare il prototipo per controllare la sicurezza finché non è stato collaudato.


## Alpha.5 — profili, ripristino e modalità

In Configura → Profili dispositivi selezionare le entità switch/select o relativi helper.
Per le notifiche push, ad esempio, impostare Casa=off e Fuori casa=on.
Per un faretto, configurare il valore interno Smart notturna per Fuori casa
e lasciare Casa vuoto abilitando Ripristino dinamico al rientro. Non assumere
che la traduzione visibile sia il valore interno del selettore.

- **monitor:** mostra soltanto l'anteprima, nessuna azione.
- **automatic:** applica il profilo raccomandato dal motore di presenza; Hold non modifica nulla.
- **manual:** applica il profilo scelto anche indipendentemente da presenza e allarme;
  Hold sospende le azioni.
- L'abilitazione richiede conferma esplicita e può avviare subito il profilo.
  Ogni modifica a residenti, fonti o dispositivi riporta la modalità a monitor.
- La modalità abilitata e il profilo manuale persistono al riavvio. Il ritardo di
  conferma assenza riparte da zero.
- Prima della prima azione del profilo Fuori casa/Notte, gli stati da ripristinare
  vengono salvati in memoria persistente locale. Il profilo Casa ripristina gli
  stati originali, verificando il risultato. Gli stati originali non vengono
  sovrascritti passando da Fuori casa a Notte.
- Una indisponibilità o un'opzione non valida impedisce l'avvio del profilo;
  un errore durante l'esecuzione blocca i comandi successivi, senza annullare
  quelli già completati. Nessun comando viene ritrasmesso automaticamente.
  Un cambio di profilo o il salvataggio esplicito di Modalità di controllo
  permette un nuovo tentativo.
- Se si rimuove un dispositivo con ripristino pendente, il motore si blocca:
  riassociare la stessa entità con ripristino dinamico e selezionare Casa
  esplicitamente. Ripristinare gli stati prima di disinstallare l'integrazione.
- Il ripristino non si attiva automaticamente passando a monitor/Hold. Un comando
  già inviato non può essere ritirato. Nessuna integrazione specifica con
  l'antifurto Tasmota è stata aggiunta.

Non abilitare il controllo dei dispositivi reali prima del collaudo con Home Assistant.

## Dashboard alpha.6

Creare una dashboard separata e incollare `dashboards/it.json` nell'editor della
configurazione grezza. Sostituire tutte le occorrenze di
`sensor.home_presence_control_center` con l'entità effettiva, se diversa.
Non sovrascrivere una dashboard esistente. Le schede sono di sola lettura;
la modalità e il profilo si modificano tramite Configura dell'integrazione.
Installazione automatica e collaudo grafico non ancora effettuati.

## Controlli dashboard alpha.7

Il selettore del profilo manuale è disponibile solo dopo l'abilitazione esplicita
 della modalità manuale. La scelta viene salvata nelle opzioni e ricarica
l'integrazione; può quindi eseguire azioni reali. `hold` sospende le nuove azioni,
non annulla un comando già inviato. Sostituire entrambi gli ID di esempio con
quelli effettivi. Installazione manuale; collaudo grafico e operativo ancora necessario.

## Preparazione Beta (alpha.10)

La Beta resta sospesa fino al collaudo effettivo su Home Assistant e HACS e alla verifica dei commit remoti. Consultare [i criteri di rilascio](release-gate.md).

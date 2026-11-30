# Kontrola a opravy 0.1.0 → 0.1.1

Tento dokument popisuje kontrolu původního experimentálního balíčku 0.1.0 a opravy vydané ve verzi 0.1.1.
Verze 0.1.2 na těchto opravách staví a doplňuje veřejný repozitář pro HACS. Verze 0.2.0 následně přidává samostatné AUTO/MANU; níže je zachovaný historický rozsah kontroly 0.1.1.

## Opravené problémy

| Oblast | Původní chování | Oprava |
| --- | --- | --- |
| Teplotní limity | Zápis povoloval 3–39 °C | Zápis 10–30 °C po 0,5 °C; stejná pravidla pro kartu, automatizace i klienta |
| Neplatný požadavek | Nejprve se mohlo číst ze zařízení, až pak kontrolovat hodnotu | Odmítnutí neplatné teploty před otevřením spojení |
| Zaokrouhlení teploty | Drobná numerická odchylka mohla zneplatnit potvrzení správně nastavené teploty | Platný požadavek se sjednotí na přesný půlstupňový krok |
| TCP a MQTT | Některá čekání na odeslání dat neměla časový limit | Limit zahrnuje odesílání, MQTT handshake i ukončení cloudového spojení |
| Záměna odpovědí | Čtení mohlo přijmout krátký rámec zápisu se stejným číslem příkazu | Pro stav se vyžaduje osmibajtová odpověď; krátké potvrzení nenahradí stav |
| Opětovné API přihlášení | Nový login mohl nést starý Bearer token | Před loginem se token zahodí |
| Nové cloudové údaje | Opětovné přihlášení ověřovalo API, ale ne MQTT | Před uložením se provede také čtení vybraného termostatu |
| Změna lokální adresy | Zůstával identifikátor odvozený ze staré IP | Aktualizuje se identifikátor i název a kontrolují se duplicity |
| Datové chyby | Neplatný identifikátor zařízení mohl způsobit neošetřenou výjimku | Kontrola schématu a hláška nepodporovaného formátu |
| Odpověď na login | Neznámé JSON schéma se hlásilo jako chyba hesla | Neznámý formát se rozlišuje od HTTP odmítnutí přihlášení |
| Velikost API odpovědi | Nebyla vlastní horní mez | Streamované čtení s limitem 2 MiB |
| Chyba měřicího čidla | Neplatné teplotní bajty mohly zablokovat celý stav | Při příznaku chyby se aktuální teplota označí jako neznámá, ostatní stav lze číst |
| Teplotní rozhraní HA | Používalo pouze starší názvy vlastností | Používá nové `native_*` vlastnosti s větví pro starší HA |
| Nepodporovaná změna režimu | Požadavek na režim přibalený ke změně teploty se mohl ignorovat | Jiný AUTO/MANU/OFF se výslovně odmítne před zápisem teploty |
| Životní cyklus HA | Koordinátor neobdržel svůj config entry | Koordinátor je s config entry přímo svázaný |

## Co první verze poskytuje

- Lokální TCP nebo cloudové API + MQTT, každé jako samostatné připojení.
- Entitu `climate`: aktuální teplota, požadovaná teplota, aktivita topení a změna požadované teploty.
- Samostatný teplotní `sensor`, interval aktualizace a diagnostiku bez účtu a přístupových hesel.
- Zachování programu a automatického/manuálního nastavení při změně požadované teploty podle rekonstruovaného protokolu.
- Kontrolní čtení po zápisu, bez automatického opakování zápisu při nejasném výsledku.

Nepřepíná provozní režimy, nemění programy, nepáruje zařízení do cloudu a nemění WiFi ani firmware.
Při AUTO může požadovanou teplotu později přepsat časový program termostatu.

## Co zůstává neověřené

Rozbor původní aplikace znovu potvrzuje broker `mqtt.elbock.cz:8883`, směr témat PTWIFI, místní TCP port 4000 a strukturu tříbajtového zápisu požadované teploty.
Není k dispozici skutečný záznam provozu PT32 ani živý účet. Nelze proto tvrdit, že je komunikace s tvým firmwarem nebo dnešním cloudem plně funkční.

Zvlášť je třeba ověřit, že `MqttPass` vrácené API je heslo přijímané brokerem. Aplikace obsahuje i odvozenou vlastnost `MqttPassword`; její úplné mapování není prokázané.
Integrace si proto žádné výchozí ani náhradní heslo nevymýšlí. Pokud požadovaný údaj chybí, skončí chybou formátu; pokud jej broker odmítne, přihlášení není potvrzené.

Použitá jednoduchá varianta rámce nemá identifikátor jednotlivého požadavku. Kontrola příkazu, délky, odmítnutí retained zpráv a následné čtení omezují záměnu odpovědí,
ale nedokazují příčinnou souvislost při souběžném ovládání stejným kanálem jiným klientem. První ověření proto prováděj z jedné ovládací cesty.

## Testy

40 automatických testů: 29 testů protokolu a komunikace s lokálním simulovaným TCP zařízením, MQTT brokerem či HTTP API a 11 jednotkových testů adaptéru HA s náhradami jeho rozhraní.
Testy adaptéru nenahrazují spuštění skutečného Home Assistantu a neověřují jeho celé API, validaci formulářů ani uživatelské rozhraní.
Testy nevyužívají přihlašovací údaje uživatele a neposílají příkazy skutečnému termostatu.

# ELEKTROBOCK PT32 WiFi pro Home Assistant

Experimentální HACS verze **0.3.7** vlastní integrace. [English documentation](README.md) · [Publikování na GitHubu](PUBLISHING_CZ.md).
Podporuje dvě samostatné cesty připojení: přímo na IP adresu termostatu a přes účet ELEKTROBOCK.

Pro aktualizaci existujícího repozitáře přes web použij [postup nahrání celého balíčku](UPDATE_GITHUB_CZ.md).

Verze 0.3.6 přidává binární senzor **Požadavek na topení**. Názvy Heat / Auto zůstávají podle požadavku zachované; balíček obsahuje i předchozí opravy geolokace, startu a komunikace.
Po aktualizaci restartuj HA; uloženou integraci můžeš ponechat. Pokud je geolokační útlum stále aktivní, nejprve v EOB PT-WIFI zvol **Jsem doma**.

Integrace vznikla rozborem dodané aplikace EOB PT-WIFI 1.1.165.0. Automatické testy ověřují implementaci proti simulovanému termostatu, MQTT brokeru a HTTP API.
Uživatel již potvrdil načítání entit a teplot přes cloud. Opravené ovládání z verze 0.3.5 a lokální cesta ještě vyžadují ověření na termostatu.

## Co verze umí

- Číst aktuální teplotu, požadovanou teplotu a stav topení.
- Měnit požadovanou teplotu od **10 do 30 °C po 0,5 °C**.
- Samostatně přepínat AUTO/MANU bez požadavku na novou hodnotu teploty.
- Poskytnout entitu `climate`, samostatný teplotní `sensor` a `binary_sensor` požadavku na topení.
- V nastavení zvolit lokální IP adresu a port nebo cloudové jméno/heslo a termostat.
- Používat lokální a cloudovou cestu současně jako dvě samostatně pojmenovaná zařízení.
- Měnit interval aktualizace a znovu nastavit adresu nebo účet přes uživatelské rozhraní.

Změna teploty zachovává současný program a automatický/manuální režim. V AUTO jde o změnu požadované teploty; může ji později přepsat časový program termostatu.
AUTO/MANU se přepíná samostatně. Tato verze nemění OFF/letní režim, týdenní programy, nastavení sítě ani firmware.
Při vypnutém topení nebo letním režimu je třeba topení nejprve povolit přímo na termostatu nebo v původní aplikaci.

Rozsah 10–30 °C je omezení zápisu z této integrace podle požadovaného použití; není to měřicí rozsah ani změna interních limitů termostatu.
Platí pro ovládací kartu i automatizace a službu `climate.set_temperature`. Požadavky mimo rozsah se odmítnou před navázáním komunikace.
Naměřená teplota nebo hodnota nastavená jiným klientem se neomezují na 10–30 °C. Pokud má PT32 například protizámrazové nastavení 3 °C, zobrazí se skutečné 3 °C.
Hodnota 30 °C je horní mez, nikoli výchozí nebo automaticky nastavená teplota. Integrace při přidání sama požadovanou teplotu nemění.

## Požadavek na topení

Nový binární senzor ukazuje hlášený stav výstupu PT32 pro kotel:

- **Zapnuto**: termostat hlásí sepnutý topný výstup.
- **Vypnuto**: termostat hlásí vypnutý topný výstup.
- **Nedostupné**: nepodařilo se načíst aktuální stav zařízení.

Jde o požadavek termostatu, nikoli o potvrzení hoření plamene v kotli. Stav se neodhaduje z rozdílu naměřené a požadované teploty ani z režimu Heat / Auto.
Senzor sdílí stejné čtení a interval jako ostatní entity: výchozí hodnota je 60 sekund přes cloud a 30 sekund lokálně. Další síťové dotazy nepřidává.
Po aktualizaci a restartu HA přibude pod stejným zařízením. Stávající termostat i teplotní senzor si ponechají své identity.

## Nezávislé ovládání teploty a režimu

Od 0.3.7 lze v **Nastavení → Zařízení a služby → ELEKTROBOCK PT32 WiFi → Konfigurovat** zapnout **Používat pouze režim Vytápění (MANU)**.
Výchozí hodnota je vypnuto. Po zapnutí integrace při běžícím topení nabízí pouze Vytápění, doručené požadavky na AUTO převádí na MANU a před změnou teploty nejprve ověří MANU.
Pokud při aktualizaci zjistí AUTO, přepne jej do MANU; platí to i pro první načtení po uložení volby. OFF, letní režim ani geolokační útlum automaticky nepřepisuje.
Po zapnutí volby znovu načti i každý **HomeKit Bridge**, aby převzal nabídku režimů. Režim MANU neznamená trvale sepnutý kotel; výstup dál řídí termostat podle požadované teploty.

| Volba v HA | Režim termostatu | Význam |
| --- | --- | --- |
| Automaticky / `auto` | AUTO | Řízení podle uloženého programu termostatu |
| Topení / Heat / `heat` | MANU, v původní aplikaci ikona ruky | Udržování jedné nastavené teploty |

Změna teploty používá čerstvě načtený režim a ponechá ho beze změny. Přepnutí režimu zachová aktuální teplotní bajt a vybraný program.
Obě operace ponechají příznak aktivace geolokace vypnutý. V AUTO může termostat hned vyhodnotit program a zvolit jeho teplotu, kterou pak HA zobrazí.
Při přepnutí do MANU se navíc kontroluje zachování předchozí požadované teploty. Pokud firmware vrátí jinou hodnotu, operace se nahlásí jako nepotvrzená a automaticky se neopakuje.

Pro automatizace používej dvě oddělené služby:

- `climate.set_temperature` s položkou `temperature` mění pouze požadovanou teplotu.
- `climate.set_hvac_mode` s `hvac_mode: auto` nebo `hvac_mode: heat` vybírá AUTO nebo MANU.

Pokud do jedné změny teploty přidáš i jiný režim, požadavek se odmítne před zápisem. Pro změnu obou hodnot pošli dvě samostatné akce.
Když je topení OFF nebo v letním režimu, nejprve ho povol přímo na termostatu nebo v původní aplikaci.

## Globus a geolokační útlum

Verze do 0.3.4 při změně teploty chybně nastavovaly příznak `0x10`. Původní aplikace jej pojmenovává `shouldActivateGeofencing`: aktivuje geolokační útlum.
To odpovídá hlášenému globusu a zablokovanému ovládání teploty v původní aplikaci, přestože se běžná požadovaná teplota mohla uložit.
Verze 0.3.5 příznak při běžném ovládání nezapíná. Aktivní útlum ukazuje atribut `geofencing_active` na stávajících entitách a v diagnostice; další entita nepřibývá.
Pokud je útlum aktivní, integrace dál čte stav, ale změny teploty a AUTO/MANU odmítne s vysvětlením. V EOB PT-WIFI nejprve přepni **Cestuji / Jsem doma** na **Jsem doma**.
Nastavená pravidla GPS ani účet se automaticky nepřepisují. Funkci popisuje výrobce na stranách 14–15 [návodu](https://www.elektrobock.cz/pt32-wifi-v14-02-navod/f1115).

## Instalace

Jde o **vlastní integraci**, nikoli doplněk Supervisoru. Není potřeba instalovat Windows aplikaci ani vlastní MQTT broker.

### HACS

V HACS otevři nabídku se třemi tečkami → **Custom repositories**, přidej `https://github.com/Ma1984/ha-pt32-wifi` jako **Integration**,
stáhni **ELEKTROBOCK PT32 WiFi** a restartuj Home Assistant. Potom integraci přidej v **Nastavení → Zařízení a služby**.

### Ruční instalace

1. Rozbal ZIP.
2. Zkopíruj složku `custom_components/pt32_wifi` do konfigurační složky Home Assistantu. Výsledná cesta má být `/config/custom_components/pt32_wifi/manifest.json`.
3. Restartuj Home Assistant.
4. Otevři **Nastavení → Zařízení a služby → Přidat integraci**.
5. Vyhledej **ELEKTROBOCK PT32 WiFi**.
6. Zvol **Lokální síť** nebo **Cloud ELEKTROBOCK**.

Tato HACS sada cílí na Home Assistant Core 2026.3.0 a novější a obsahuje vlastní ikony integrace. Kompatibilita konkrétní instalace se ještě musí ověřit.
Pokud se po restartu neobjeví, obnov stránku prohlížeče a zkontroluj cestu v bodu 2.

### Aktualizace z verze 0.1.x

Nahraď celou složku `/config/custom_components/pt32_wifi` složkou z tohoto ZIPu a restartuj Home Assistant.
Formát uložené konfigurace se nemění; existující připojení nemusíš odstraňovat a přidávat znovu.
Seznam změn je v `CHANGELOG.md`, podrobná kontrola předchozí verze a zbývající nejistoty jsou v `REVIEW_CZ.md`.

### Lokální síť

Zadej IP adresu, například `192.168.1.50`, a TCP port. **Výchozí port nalezený v aplikaci je 4000**; pokud jsi jej dříve změnil, zadej vlastní hodnotu.
Home Assistant musí mít síťový přístup k termostatu. Heslo domácí WiFi sítě se v integraci nezadává.
V této verzi není implementováno případné další přístupové nebo servisní heslo termostatu.

Výchozí aktualizace je každých 30 sekund. Lokální cesta nevyužívá účet ani internet.

### Cloud

Zadej jméno/e-mail a heslo ze stejného účtu, který používáš v EOB PT-WIFI. Pak vyber termostat.
Účet už musí mít termostat přiřazený; integrace zařízení nepáruje a neregistruje nové účty.

Integrace se přihlásí do API výrobce, získá údaje termostatu a následně používá jeho MQTT broker přes TLS. Nemusíš ručně zadávat MQTT heslo ani nastavovat MQTT integraci Home Assistantu.
Pro Home Assistant musí být dostupné `data.elektrobock.cz:443` a `mqtt.elbock.cz:8883`.
Výchozí aktualizace je každých 60 sekund. V této první verzi se MQTT spojení otevírá na dobu jednotlivé operace.

Konkrétní cesta je **HA → HTTPS API `data.elektrobock.cz` → údaje zařízení → MQTT `mqtt.elbock.cz:8883` → PT32**.
Při MQTT připojení integrace odebírá odpovědi pro sériové číslo vybraného termostatu a odesílá do jeho tématu binární dotazy či příkazy zakódované jako Base64.
Tím původní aplikaci při běžné komunikaci nahrazuje. Přihlášení do API a přihlášení k MQTT jsou dva různé kroky.

Použití `MqttPass` z API jako hesla zařízení zatím nebylo ověřené na živém účtu; aplikace obsahuje také vlastnost `MqttPassword`.
Pokud projde přihlášení účtu, ale MQTT ho odmítne, může být potřeba upravit odvození hesla nebo formát připojení podle skutečné odpovědi.
Taková chyba sama o sobě nedokazuje špatné heslo tvého účtu. Při přidání i opětovném přihlášení se proto ověřuje také skutečné čtení přes MQTT.

Chceš-li mít obě cesty, přidej integraci podruhé a vyber druhý způsob. Použij odlišné názvy, například „Obývák Local“ a „Obývák Cloud“.
Pro první ověření měň teplotu vždy jen z jedné cesty, aby se požadavky různých klientů nepřepisovaly.

## První ověření

1. Přidej integraci a porovnej aktuální i požadovanou teplotu s displejem termostatu.
2. Pokud údaje souhlasí, změň požadovanou teplotu o 0,5 °C a ověř ji na displeji.
3. Změna se považuje za potvrzenou až po novém načtení stavu. Při nejasné odpovědi integrace zápis automaticky neopakuje.
4. Přepni z AUTO na **Topení / Heat (MANU)** a ověř ikonu ruky i zachování teploty na displeji.
5. V MANU změň požadovanou teplotu a ověř, že se AUTO nezapnulo.
6. Přepni na AUTO a porovnej stav s programem termostatu; požadovaná teplota se může změnit podle programu.

Pokud zápis skončí hláškou o nepotvrzené změně, termostat ji mohl přijmout. Nejprve ověř jeho aktuální stav.

## Diagnostika

Od verze 0.3.2 se zprávy přes cloud odesílají i přijímají jako **Base64**. Dřívější ladicí výpis Base64 pouze zobrazoval, ale čtení dál zpracovávalo původní text.
Dotaz `80 02 00 00` se odešle jako `gAIAAA==`; lokální TCP zůstává binární.
Správnost této odchozí vrstvy byla ověřena i v rozebrané původní PT32 aplikaci.

Verze 0.3.3 opravuje další doloženou chybu: pole hlavičky `40 08` se chybně považovalo za délku 16 392 bajtů, ačkoli následuje osm bajtů stavu.
Příznak `0x4000` se nyní uchovává odděleně od délky. Původní aplikace při dělení těchto krátkých zpráv používá čtvrtý bajt hlavičky a předchozí bajt do délky nepřičítá.
Zachycená zpráva `gAJACBMAAAMAJgAg` se podle rozebraného formátu dekóduje na naměřenou i požadovanou teplotu **19 °C**, režim **MANU**, program **3** a vypnutý výstup.
Test ověřuje přesné bajty přijaté ze zařízení. Shodu s displejem termostatu a skutečné ovládací zápisy je ještě potřeba ověřit na zařízení.
Starší vzorky `N91AAgAg` a `N+lAAn//` jsou celé zprávy s tímto příznakem, jiným typem a dvoubajtovými daty; nejsou stavem teploty.
Význam příznaku ani význam těchto krátkých dat zatím doložený není. Samotná délka vzorků nepotvrzuje šestibajtovou hlavičku z jiného projektu.

Neplatnou nebo nesouvisející zprávu přeskočí a dál čeká na platný stav. Při čtení přes cloud zkouší původní čtyřbajtovou hlavičku a podle potřeby i šestibajtovou s ID požadavku.
Odpovědi s ID se musejí shodovat s právě odeslaným požadavkem. První hledání formátu může při nulové odezvě trvat přibližně 24 sekund plus navázání spojení.
Formát se pak pamatuje po dobu běhu cloudového připojení. Příkazy ke změně teploty nebo režimu se kvůli hledání formátu neopakují.
Příkazy TS11/U2/PT14 se nepřebírají. Přijetí nové varianty konkrétním PT32 se stále musí ověřit na zařízení.

Pokud se přidání nepodaří, otevři **Nastavení → Systém → Protokoly** a vyhledej `PT32 cloud status validation failed`.
Řádek obsahuje počet zpráv (`publishes`), zachovaných zpráv (`retained`), neplatných rámců (`invalid_frames`), nesouvisejících odpovědí (`unmatched_frames`),
první dva dekódované bajty (`last_command`) a počet dekódovaných bajtů (`last_payload_length`). U neznámého formátu nemusí první dva bajty představovat skutečný typ zprávy.
Diagnostika také uvádí `payload_encoding: base64` a původní délku textu `last_wire_payload_length`.
Položka `last_header_flags` uvádí oddělený příznak hlavičky; u zachycené odpovědi je `0x4000`.
Tento souhrn neobsahuje účet, heslo, sériové číslo ani samotný obsah zprávy. Rozšířené ladicí logování surových zpráv zůstává dostupné při zapnuté úrovni DEBUG.

Při problému pošli verzi Home Assistantu, verzi firmwaru termostatu, zvolený způsob připojení a přesnou chybovou hlášku.
V nabídce integrace lze stáhnout diagnostiku. Obsahuje rozpoznaný stav a osm stavových bajtů; neobsahuje účet, heslo, IP adresu ani MQTT přístupové údaje.

Pro samotné čtení lokálního stavu je přiložen nástroj vyžadující pouze Python 3.11+ a standardní knihovnu:

```shell
python tools/pt32_probe.py --host 192.168.1.50 --port 4000
```

Nástroj neodesílá příkaz ke změně teploty. Spouštěj jej z rozbalené složky tohoto balíčku na počítači, který na termostat síťově dosáhne.

## Vývoj a ověření

Kód a komentáře jsou anglicky. Integrace nevyžaduje další balíčky nad standardní prostředí Home Assistantu.
Testy používají `unittest` a `aiohttp`, které je součástí prostředí Home Assistantu.

```shell
python -m unittest discover -s tests -v
python -m compileall -q custom_components tools tests
```

Podrobnosti o rekonstruovaném protokolu a hranicích ověření jsou v souboru `PROTOCOL.md`.

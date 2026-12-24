# ELEKTROBOCK PT32 WiFi pro Home Assistant / for Home Assistant

![PT32 WiFi](custom_components/pt32_wifi/brand/icon.png)

**[Česky](#česky)** · **[English](#english)** · [Změny / Changelog](CHANGELOG.md) · [Publikování / Publishing](PUBLISHING.md) · [Protokol / Protocol](PROTOCOL.md)

---

## Česky

Experimentální vlastní integrace termostatu **ELEKTROBOCK PT32 WiFi**, verze **0.4.1**. Funguje přímo po lokální síti (TCP), nebo přes cloud ELEKTROBOCK.
Jde o nezávislý komunitní projekt, nikoli o oficiální produkt firmy ELEKTROBOCK.

Přes cloud uživatel potvrdil načítání entit a teplot. Lokální připojení a zápis nastavení ještě čekají na širší ověření na skutečných termostatech.

### Co umí

- Entita `climate`: aktuální a požadovaná teplota, AUTO/MANU a stav topení.
- Senzor teploty a binární senzor **Požadavek na topení** (sepnutý výstup pro kotel; nepotvrzuje, že kotel skutečně hoří).
- Nastavení teploty **10–30 °C po 0,5 °C**. Po každém zápisu se stav znovu načte a ověří; nejistý zápis se sám neopakuje.
- Volba **Pouze na vyžádání**: Home Assistant se připojí, udělá, co je potřeba, a odpojí se.
- Volba **Používat pouze režim Vytápění (MANU)**, vhodná například pro HomeKit.

Integrace nemění týdenní programy, letní režim, vypnutí topení, nastavení sítě ani firmware.

### Požadavky

- Home Assistant **2026.3.0** nebo novější.
- Lokálně: IP adresa termostatu dostupná z Home Assistantu, výchozí TCP port `4000`.
- Přes cloud: účet z aplikace EOB PT-WIFI s přiřazeným termostatem a přístup na `data.elektrobock.cz:443` a `mqtt.elbock.cz:8883`.

### Instalace přes HACS

1. Otevři **HACS → tři tečky → Custom repositories (Vlastní repozitáře)**.
2. Zadej `https://github.com/Ma1984/ha-pt32-wifi`, typ **Integration**, a přidej ho.
3. Najdi **ELEKTROBOCK PT32 WiFi**, stáhni ji a restartuj Home Assistant.
4. Otevři **Nastavení → Zařízení a služby → Přidat integraci** a vyhledej **ELEKTROBOCK PT32 WiFi**.
5. Vyber **Lokální síť**, nebo **Cloud ELEKTROBOCK**, a vyplň údaje.

**Ručně:** zkopíruj složku `custom_components/pt32_wifi` do `/config/custom_components/`, restartuj Home Assistant a pokračuj krokem 4.

**Aktualizace:** stáhni novou verzi v HACS a restartuj Home Assistant. Integraci není potřeba odebírat.

### Lokálně, nebo přes cloud?

| Připojení | Cesta | Výchozí aktualizace | Minimum |
| --- | --- | --- | --- |
| Lokální síť | přímé TCP na termostat | 30 s | 10 s |
| Cloud | HTTPS a MQTT přes TLS na servery výrobce | 60 s | 30 s |

Podle [hlášení uživatele](https://github.com/Ma1984/ha-pt32-wifi/issues/1) termostat nepřijímá lokální ovládání, dokud má aktivní spojení s cloudem.
Integrace spojení trvale nedrží: po každém čtení nebo zápisu se odpojí. Vlastní spojení termostatu s cloudem ale Home Assistant ukončit neumí; to řídí termostat.

- Chceš jen lokální ovládání: vypni na termostatu nebo v aplikaci výrobce cloud a použij připojení **Lokální síť**.
- Chceš cloud, ale co nejméně provozu: zapni volbu **Pouze na vyžádání**.

### Nastavení

**Nastavení → Zařízení a služby → ELEKTROBOCK PT32 WiFi → Konfigurovat**:

- **Interval aktualizace v sekundách**: jak často se čte stav.
- **Pouze na vyžádání (bez pravidelné aktualizace)**: Home Assistant se připojí jen při startu, při změně teploty nebo režimu a při zavolání `homeassistant.update_entity`.
  Mezitím entity ukazují poslední načtené hodnoty, takže změnu provedenou na termostatu uvidíš až po dalším načtení. Interval se nepoužije.
- **Používat pouze režim Vytápění (MANU)**: nabízí jen Vytápění a při načtení stavu vrací AUTO do MANU. Po změně znovu načti HomeKit Bridge.

V režimu na vyžádání si můžeš načítání řídit automatizací, například jednou za hodinu:

```yaml
triggers:
  - trigger: time_pattern
    minutes: 0
actions:
  - action: homeassistant.update_entity
    data:
      entity_id: climate.obyvak_pt32
```

Stačí uvést jednu entitu termostatu; ostatní se obnoví společně s ní.

### Ovládání v automatizacích

| Režim v HA | Režim termostatu |
| --- | --- |
| `auto` | AUTO: řídí se časovým programem termostatu, který může teplotu později změnit |
| `heat` | MANU (ikona ruky): drží nastavenou teplotu |

Teplotu a režim měň dvěma samostatnými akcemi:

```yaml
- action: climate.set_hvac_mode
  target:
    entity_id: climate.obyvak_pt32
  data:
    hvac_mode: heat
- action: climate.set_temperature
  target:
    entity_id: climate.obyvak_pt32
  data:
    temperature: 21.5
```

### Řešení potíží

- **Lokální připojení selže**: ověř IP adresu a port a zkontroluj, zda termostat není připojený ke cloudu.
- **Cloud selže**: ověř přihlášení v EOB PT-WIFI. V **Nastavení → Systém → Protokoly** hledej `PT32 cloud status validation failed`.
- **Změna není potvrzená**: termostat ji mohl přijmout. Nejdřív načti stav nebo se podívej na displej.
- **Aktivní geolokační útlum (ikona globusu)**: změny jsou blokované. V EOB PT-WIFI zvol **Jsem doma**.
- **Topení je vypnuté nebo v letním režimu**: nejdřív ho povol na termostatu.

Chybu nahlas v [Issues](https://github.com/Ma1984/ha-pt32-wifi/issues). Uveď verzi integrace, Home Assistantu a firmwaru, způsob připojení, přesnou hlášku a diagnostiku staženou z nabídky integrace.
Diagnostika neobsahuje heslo, účet, IP adresu ani sériové číslo.

---

## English

Experimental custom integration for the **ELEKTROBOCK PT32 WiFi** thermostat, version **0.4.1**. It works directly over the local network (TCP) or through the ELEKTROBOCK cloud.
This is an independent community project, not an official ELEKTROBOCK product.

A user has confirmed that entities and temperatures load through the cloud. The local connection and writing settings still need wider testing on real thermostats.

### Features

- A `climate` entity: current and target temperature, AUTO/MANU and heating activity.
- A temperature sensor and a **Heating demand** binary sensor (the energized boiler output; it does not prove that the boiler is burning).
- Target temperature from **10 to 30 °C in 0.5 °C steps**. Each write is followed by a read to verify it; an uncertain write is never repeated automatically.
- An **Only on demand** option: Home Assistant connects, does what is needed and disconnects.
- A **Use heating (MANU) mode only** option, useful for HomeKit for example.

The integration does not change weekly programs, summer mode, heating off, network settings or firmware.

### Requirements

- Home Assistant **2026.3.0** or newer.
- Local: a thermostat IP address reachable from Home Assistant, default TCP port `4000`.
- Cloud: an EOB PT-WIFI account with the thermostat assigned, and access to `data.elektrobock.cz:443` and `mqtt.elbock.cz:8883`.

### Install with HACS

1. Open **HACS → three-dot menu → Custom repositories**.
2. Add `https://github.com/Ma1984/ha-pt32-wifi` with type **Integration**.
3. Find **ELEKTROBOCK PT32 WiFi**, download it and restart Home Assistant.
4. Open **Settings → Devices & services → Add integration** and search for **ELEKTROBOCK PT32 WiFi**.
5. Select **Local network** or **ELEKTROBOCK cloud** and fill in the details.

**Manually:** copy `custom_components/pt32_wifi` into `/config/custom_components/`, restart Home Assistant and continue with step 4.

**Upgrading:** download the new version in HACS and restart Home Assistant. You do not need to remove the integration.

### Local or cloud?

| Connection | Path | Default update | Minimum |
| --- | --- | --- | --- |
| Local network | direct TCP to the thermostat | 30 s | 10 s |
| Cloud | HTTPS and MQTT over TLS to the manufacturer's servers | 60 s | 30 s |

According to a [user report](https://github.com/Ma1984/ha-pt32-wifi/issues/1), the thermostat does not accept local control while its cloud connection is active.
The integration does not hold a connection: it disconnects after every read or write. Home Assistant cannot close the thermostat's own cloud connection, though; the thermostat controls that.

- For local control only: turn the cloud off on the thermostat or in the manufacturer's app and use the **Local network** connection.
- For cloud with as little traffic as possible: enable **Only on demand**.

### Options

**Settings → Devices & services → ELEKTROBOCK PT32 WiFi → Configure**:

- **Update interval in seconds**: how often the state is read.
- **Only on demand (no periodic updates)**: Home Assistant connects only at startup, when you change the temperature or mode, and when `homeassistant.update_entity` is called.
  Between these moments the entities show the last values read, so a change made on the thermostat appears only after the next read. The interval is ignored.
- **Use heating (MANU) mode only**: offers only Heat and returns AUTO to MANU whenever the state is read. Reload the HomeKit Bridge after changing it.

In on-demand mode you can control reading with an automation, for example once an hour:

```yaml
triggers:
  - trigger: time_pattern
    minutes: 0
actions:
  - action: homeassistant.update_entity
    data:
      entity_id: climate.living_room_pt32
```

One entity of the thermostat is enough; the others are refreshed with it.

### Control from automations

| HA mode | Thermostat mode |
| --- | --- |
| `auto` | AUTO: follows the thermostat's time program, which may change the temperature later |
| `heat` | MANU (hand icon): holds the set temperature |

Change the temperature and the mode with two separate actions:

```yaml
- action: climate.set_hvac_mode
  target:
    entity_id: climate.living_room_pt32
  data:
    hvac_mode: heat
- action: climate.set_temperature
  target:
    entity_id: climate.living_room_pt32
  data:
    temperature: 21.5
```

### Troubleshooting

- **The local connection fails**: check the IP address and port, and whether the thermostat is connected to the cloud.
- **The cloud fails**: check that you can sign in to EOB PT-WIFI. In **Settings → System → Logs**, look for `PT32 cloud status validation failed`.
- **A change is unconfirmed**: the thermostat may have accepted it. Refresh the state or check the display first.
- **Geolocation setback is active (globe icon)**: changes are blocked. Select **Home** in EOB PT-WIFI.
- **Heating is off or in summer mode**: enable it on the thermostat first.

Report problems in [Issues](https://github.com/Ma1984/ha-pt32-wifi/issues). Include the integration, Home Assistant and firmware versions, the connection type, the exact message and the diagnostics downloaded from the integration menu.
Diagnostics contain no password, account, IP address or serial number.

### Development

See [CONTRIBUTING.md](CONTRIBUTING.md). Tests need Python 3.12 or newer and do not contact a real thermostat:

```shell
python -m pip install -r requirements-test.txt
python tools/validate_repository.py
python -m unittest discover -s tests -v
```

[MIT License](LICENSE). ELEKTROBOCK and product names only identify compatible equipment.

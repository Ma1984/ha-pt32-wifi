# Publikování Ma1984/ha-pt32-wifi

Tento balíček obsahuje celý zdrojový repozitář verze **0.3.2**. Je připravený pro zveřejnění na GitHubu a přidání do HACS jako vlastní repozitář typu **Integration**.
Pro existující repozitář `Ma1984/ha-pt32-wifi` je určen [postup aktualizace přes web](UPDATE_GITHUB_CZ.md).
Neobsahuje původní aplikaci ELEKTROBOCK, firmware, přihlašovací údaje ani soukromé odkazy na soubory z konverzace.

## 1. Založení veřejného repozitáře

Na GitHubu pod účtem **Ma1984** vytvoř veřejný repozitář **ha-pt32-wifi**.
V této sadě už jsou `README.md`, `.gitignore` i licence MIT, takže je při zakládání nemusíš generovat znovu.

Do popisu repozitáře můžeš použít:

> Experimental local and cloud Home Assistant integration for ELEKTROBOCK PT32 WiFi.

V sekci **About** nastav témata například:
`home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`, `mqtt`.
V **Settings → General → Features** ponech zapnuté **Issues**.

## 2. Nahrání zdrojových souborů

Rozbal ZIP. Nahraj **obsah složky `ha-pt32-wifi`** do kořene GitHub repozitáře, včetně složky `.github`.
V kořeni repozitáře musí být přímo `hacs.json`, `README.md`, `LICENSE` a `custom_components`, nikoli další nadřazená složka.
Samotný ZIP nahraný jako běžný soubor HACS nenainstaluje.

Přes web použij **Add file → Upload files** a nahraj rozbalený obsah.
Pokud používáš Git, spusť z rozbalené projektové složky:

```shell
git init -b main
git add .
git commit -m "Prepare PT32 WiFi HACS integration 0.3.2"
git remote add origin https://github.com/Ma1984/ha-pt32-wifi.git
git push -u origin main
```

Tyto příkazy předpokládají nový prázdný vzdálený repozitář. Existující repozitář s historií nejprve naklonuj a přidej do něj tyto soubory běžným commitem.
Nepřepisuj jeho historii příkazem `push --force`.

## 3. Kontroly v GitHub Actions

Po nahrání otevři kartu **Actions** a sleduj workflow **Validate**:

- **Python**: místní kontroly repozitáře, testy, kompilace a sestavení instalačního ZIPu.
- **Hassfest**: oficiální kontrola struktury a metadat vlastní integrace Home Assistantu.
- **HACS**: kontrola požadavků HACS včetně veřejných vlastností repozitáře.

Workflow neignoruje kontroly HACS. Zelený výsledek je potřeba ověřit až na GitHubu; v původním pracovním prostředí tyto dvě vzdálené kontroly spuštěné nebyly.
Při chybě otevři konkrétní běh a oprav uvedený problém. Kontroly veřejného popisu, témat, správce a Issues potřebují správně nastavený skutečný repozitář.

## 4. Vydání verze

Po úspěšných kontrolách otevři **Releases → Draft a new release**:

- Tag: `v0.3.2`.
- Target: větev se zkontrolovaným obsahem, obvykle `main`.
- Název: `0.3.2 — experimental`.
- Popis: změny z `CHANGELOG.md` a viditelná informace, že fyzický PT32 i živý cloud dosud čekají na ověření.

Zveřejni Release. HACS čte adresář integrace ze zdrojového kódu daného vydání, takže samostatná příloha není potřebná.
V `hacs.json` není zapnuté `zip_release`.

Pokud chceš přiložit také ZIP pro ruční instalaci:

```shell
python tools/build_release.py --output dist/pt32_wifi.zip
```

Vzniklý ZIP obsahuje adresář `pt32_wifi` s runtime soubory a ikonami. Rozbaluje se do `/config/custom_components`.
Není to archiv celého GitHub repozitáře a HACS na něj při tomto nastavení nespoléhá.

## 5. Instalace uživatelem přes HACS

1. Otevři **HACS → nabídka se třemi tečkami → Custom repositories**.
2. Zadej `https://github.com/Ma1984/ha-pt32-wifi`.
3. Zvol typ **Integration** a přidej repozitář.
4. Stáhni **ELEKTROBOCK PT32 WiFi** a restartuj Home Assistant.
5. V **Nastavení → Zařízení a služby → Přidat integraci** vyhledej **ELEKTROBOCK PT32 WiFi**.

Tato HACS verze vyžaduje Home Assistant **2026.3.0 nebo novější** kvůli přibaleným obrázkům integrace.
Verze 0.3.2 opravuje zpracování MQTT zpráv, přidává hledání formátu při čtení a zachovává samostatné AUTO/MANU i rozsah zápisu teploty 10–30 °C.

## Výchozí katalog HACS

Veřejný vlastní repozitář lze instalovat výše uvedeným postupem. Zařazení do výchozí nabídky HACS je další krok:

1. Ověř funkčnost na skutečném PT32, ve skutečném HA a pro zveřejněné způsoby připojení.
2. Nech projít HACS Action i Hassfest bez ignorovaných kontrol.
3. Vytvoř po kontrolách plnohodnotný GitHub Release.
4. Jako vlastník nebo hlavní přispěvatel otevři PR v `hacs/default` a přidej `Ma1984/ha-pt32-wifi` abecedně do souboru `integration`.
5. Řiď se aktuální šablonou a výsledkem posouzení správců HACS.

Připravený balíček ani úspěšné místní testy samy nepředstavují přijetí do výchozího katalogu.

Oficiální podklady:

- [Požadavky na integrace](https://www.hacs.xyz/docs/publish/integration/)
- [Obecné požadavky](https://www.hacs.xyz/docs/publish/start/)
- [Vlastní repozitáře](https://www.hacs.xyz/docs/faq/custom_repositories/)
- [Zařazení do výchozího katalogu](https://www.hacs.xyz/docs/publish/include/)

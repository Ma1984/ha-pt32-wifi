# Vydání verze / Releasing a version

**[Česky](#česky)** · **[English](#english)**

---

## Česky

Integrace se distribuuje jako **vlastní repozitář** HACS (Custom repository). Do výchozího katalogu HACS se nepřidává. Postup instalace je v [README](README.md#česky).

### Popis repozitáře (doporučeno)

Na hlavní stránce repozitáře klikni vpravo u **About** na ozubené kolo a vyplň:

- **Description**: `Home Assistant integration for the ELEKTROBOCK PT32 WiFi thermostat (local and cloud)`
- **Topics**: `home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`

Popis a témata pomáhají lidem repozitář najít. Kontrola HACS je v tomto projektu nevyžaduje. **Issues** nech zapnuté.

### Vydání nové verze

1. Zvyš verzi v `custom_components/pt32_wifi/manifest.json` a `const.py`, doplň `CHANGELOG.md` a verzi v `README.md`.
2. Otevři pull request a počkej na zelené kontroly **Python**, **Hassfest** a **HACS**.
3. Sluč pull request do `main` a ověř, že kontroly prošly i tam.
4. Otevři **Releases → Draft a new release**, vytvoř tag ve tvaru `v0.4.0` na větvi `main`, vlož změny z `CHANGELOG.md` a klikni na **Publish release**.

Samotný tag nestačí; aby HACS nabízel verze, potřebuje plnohodnotné vydání (Release). ZIP není nutné přikládat.

---

## English

The integration is distributed as a HACS **custom repository**. It is not submitted to the default HACS catalog. Installation steps are in the [README](README.md#english).

### Repository description (recommended)

On the repository's main page, click the gear next to **About** and fill in:

- **Description**: `Home Assistant integration for the ELEKTROBOCK PT32 WiFi thermostat (local and cloud)`
- **Topics**: `home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`

A description and topics help people find the repository. This project's HACS check does not require them. Keep **Issues** enabled.

### Releasing a new version

1. Raise the version in `custom_components/pt32_wifi/manifest.json` and `const.py`, and update `CHANGELOG.md` and the version in `README.md`.
2. Open a pull request and wait for the **Python**, **Hassfest** and **HACS** checks to pass.
3. Merge it into `main` and confirm that the checks pass there too.
4. Open **Releases → Draft a new release**, create a tag such as `v0.4.0` on `main`, paste the changes from `CHANGELOG.md` and click **Publish release**.

A tag alone is not enough; HACS needs a full release to offer versions. A ZIP attachment is not required.

---

Zdroje / Sources: [integration](https://www.hacs.xyz/docs/publish/integration/), [general](https://www.hacs.xyz/docs/publish/start/), [action](https://www.hacs.xyz/docs/publish/action/).

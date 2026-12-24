# Vydání verze / Releasing a version

**[Česky](#česky)** · **[English](#english)**

---

## Česky

Integrace se distribuuje jako **vlastní repozitář** HACS (Custom repository). Ve výchozím katalogu HACS zatím není. Postup instalace je v [README](README.md#česky).

### Popis repozitáře (povinné)

Na hlavní stránce repozitáře klikni vpravo u **About** na ozubené kolo a vyplň:

- **Description**: `Home Assistant integration for the ELEKTROBOCK PT32 WiFi thermostat (local and cloud)`
- **Topics**: `home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`

Bez popisu a témat kontrola HACS neprojde. **Issues** nech zapnuté.

### Vydání nové verze

1. Zvyš verzi v `custom_components/pt32_wifi/manifest.json` a `const.py`, doplň `CHANGELOG.md` a verzi v `README.md`.
2. Otevři pull request a počkej na zelené kontroly **Python**, **Hassfest** a **HACS**.
3. Sluč pull request do `main` a ověř, že kontroly prošly i tam.
4. Otevři **Releases → Draft a new release**, vytvoř tag ve tvaru `v0.4.1` na větvi `main`, vlož změny z `CHANGELOG.md` a klikni na **Publish release**.

Samotný tag nestačí; aby HACS nabízel verze, potřebuje plnohodnotné vydání (Release). ZIP není nutné přikládat.

### Zařazení do výchozího katalogu HACS

1. Ověř, že kontroly **HACS** a **Hassfest** na `main` prošly bez položky `ignore` a že **po nich** vzniklo vydání.
2. Pod svým osobním účtem vytvoř fork repozitáře [hacs/default](https://github.com/hacs/default) a v něm novou větev z `master`. Žádost musí podat vlastník nebo hlavní přispěvatel.
3. Do souboru `integration` přidej `"Ma1984/ha-pt32-wifi",` **podle abecedy**, ne na konec.
4. Otevři pull request a vyplň celou šablonu včetně odkazů na vydání a na úspěšné běhy kontrol HACS a Hassfest. Neúplnou žádost správci zavřou.
5. Nežádej nikoho o review. Pokud správci převedou žádost na koncept, oprav připomínky a označ ji **Ready for review**.

Posouzení trvá i měsíce. Do té doby se integrace instaluje jako vlastní repozitář.

---

## English

The integration is distributed as a HACS **custom repository**. It is not in the default HACS catalog yet. Installation steps are in the [README](README.md#english).

### Repository description (required)

On the repository's main page, click the gear next to **About** and fill in:

- **Description**: `Home Assistant integration for the ELEKTROBOCK PT32 WiFi thermostat (local and cloud)`
- **Topics**: `home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`

The HACS check fails without a description and topics. Keep **Issues** enabled.

### Releasing a new version

1. Raise the version in `custom_components/pt32_wifi/manifest.json` and `const.py`, and update `CHANGELOG.md` and the version in `README.md`.
2. Open a pull request and wait for the **Python**, **Hassfest** and **HACS** checks to pass.
3. Merge it into `main` and confirm that the checks pass there too.
4. Open **Releases → Draft a new release**, create a tag such as `v0.4.1` on `main`, paste the changes from `CHANGELOG.md` and click **Publish release**.

A tag alone is not enough; HACS needs a full release to offer versions. A ZIP attachment is not required.

### Joining the default HACS catalog

1. Confirm that the **HACS** and **Hassfest** checks passed on `main` without an `ignore` key, and that a release was published **after** them.
2. Fork [hacs/default](https://github.com/hacs/default) under your personal account and create a new branch from `master`. The owner or a major contributor must submit the request.
3. Add `"Ma1984/ha-pt32-wifi",` to the `integration` file in **alphabetical** order, not at the end.
4. Open a pull request and fill in the whole template, including links to the release and the successful HACS and Hassfest runs. Incomplete requests are closed.
5. Do not request reviews. If the maintainers turn the request into a draft, address their comments and mark it **Ready for review**.

Reviews can take months. Until then, the integration is installed as a custom repository.

---

Zdroje / Sources: [include](https://www.hacs.xyz/docs/publish/include/), [integration](https://www.hacs.xyz/docs/publish/integration/), [general](https://www.hacs.xyz/docs/publish/start/), [action](https://www.hacs.xyz/docs/publish/action/).

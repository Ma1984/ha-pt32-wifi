# Vydání verze a zařazení do HACS / Releasing and joining HACS

**[Česky](#česky)** · **[English](#english)**

---

## Česky

### Jednorázové nastavení repozitáře

Na hlavní stránce repozitáře klikni vpravo u **About** na ozubené kolo a vyplň:

- **Description**: `Home Assistant integration for the ELEKTROBOCK PT32 WiFi thermostat (local and cloud)`
- **Topics**: `home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`

Bez popisu a témat kontrola HACS neprojde. **Issues** musí zůstat zapnuté.

### Vydání nové verze

1. Zvyš verzi v `custom_components/pt32_wifi/manifest.json` a `const.py`, doplň `CHANGELOG.md` a verzi v `README.md`.
2. Otevři pull request a počkej na zelené kontroly **Python**, **Hassfest** a **HACS**.
3. Sluč pull request do `main` a ověř, že kontroly prošly i tam.
4. Otevři **Releases → Draft a new release**, vytvoř tag ve tvaru `v0.4.0` na větvi `main`, vlož změny z `CHANGELOG.md` a klikni na **Publish release**.

Samotný tag nestačí, HACS potřebuje plnohodnotné vydání (Release). ZIP není nutné přikládat.

### Zařazení do výchozího katalogu HACS

Jako vlastní repozitář lze integraci instalovat hned. Aby ji uživatelé našli v HACS bez zadávání adresy:

1. Zkontroluj, že kontroly **HACS** a **Hassfest** prošly bez chyb a bez ignorovaných položek a že **po nich** vzniklo vydání.
2. Pod svým osobním účtem vytvoř fork repozitáře [hacs/default](https://github.com/hacs/default). Žádost musí podat vlastník nebo hlavní přispěvatel, ne účet organizace.
3. Ve forku založ z větve `master` novou větev. Neupravuj přímo `master`.
4. Do souboru `integration` přidej řádek `"Ma1984/ha-pt32-wifi",` na správné místo **podle abecedy**, ne na konec.
5. Otevři pull request do `hacs/default` a pečlivě vyplň celou šablonu včetně odkazů na vydání a úspěšné běhy kontrol. Neúplná šablona znamená zavření bez upozornění.
6. Pokud správci převedou žádost na koncept (draft), oprav připomínky a znovu ji označ **Ready for review**.

Posouzení podle HACS trvá i měsíce. Po sloučení se integrace objeví po nejbližším plánovaném načtení katalogu.

---

## English

### One-time repository setup

On the repository's main page, click the gear next to **About** and fill in:

- **Description**: `Home Assistant integration for the ELEKTROBOCK PT32 WiFi thermostat (local and cloud)`
- **Topics**: `home-assistant`, `hacs`, `custom-integration`, `thermostat`, `pt32`, `elektrobock`

The HACS check fails without a description and topics. **Issues** must stay enabled.

### Releasing a new version

1. Raise the version in `custom_components/pt32_wifi/manifest.json` and `const.py`, and update `CHANGELOG.md` and the version in `README.md`.
2. Open a pull request and wait for the **Python**, **Hassfest** and **HACS** checks to pass.
3. Merge it into `main` and confirm that the checks pass there too.
4. Open **Releases → Draft a new release**, create a tag such as `v0.4.0` on `main`, paste the changes from `CHANGELOG.md` and click **Publish release**.

A tag alone is not enough; HACS needs a full release. A ZIP attachment is not required.

### Joining the default HACS catalog

The integration can be installed as a custom repository right away. To let users find it in HACS without entering the address:

1. Confirm that the **HACS** and **Hassfest** checks passed with no errors and nothing ignored, and that a release was published **after** them.
2. Fork [hacs/default](https://github.com/hacs/default) under your personal account. The owner or a major contributor must submit the request, not an organization account.
3. In the fork, create a new branch from `master`. Do not edit `master` directly.
4. In the `integration` file, add the line `"Ma1984/ha-pt32-wifi",` in its **alphabetical** place, not at the end.
5. Open a pull request to `hacs/default` and fill in the whole template, including links to the release and the successful check runs. An incomplete template gets the request closed without notice.
6. If the maintainers turn the request into a draft, address their comments and mark it **Ready for review** again.

HACS says reviews can take months. After merging, the integration appears with the next scheduled catalog scan.

---

Zdroje / Sources: [include](https://www.hacs.xyz/docs/publish/include/), [integration](https://www.hacs.xyz/docs/publish/integration/), [general](https://www.hacs.xyz/docs/publish/start/), [action](https://www.hacs.xyz/docs/publish/action/).

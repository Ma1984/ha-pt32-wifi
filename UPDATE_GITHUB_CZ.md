# Aktualizace na 0.3.4 přes web GitHubu

Balíček obsahuje celý repozitář a vychází z dodaného aktuálního zdrojového kódu. Existující soubory se nahrají na stejné cesty.
Verze 0.3.4 opravuje pád po úspěšném přidání cloudové integrace: `CloudTransport.__init__() takes 4 positional arguments but 5 were given`.
Při startu se nyní používá stejný konstruktor jako v průvodci. Zachovává se oprava příznaku `0x4000`, Base64, omezení teplot i nezávislé AUTO/MANU.
Historie repozitáře zůstane zachovaná. Obsahuje i doplněné soubory pro GitHub Actions ve složce `.github`.

## Nahrání zdrojového kódu

1. Rozbal stažený ZIP a otevři složku `ha-pt32-wifi`.
2. Na GitHubu otevři `https://github.com/Ma1984/ha-pt32-wifi` a vyber větev `main`.
3. V kořeni repozitáře klikni na **Add file → Upload files**.
4. Přetáhni do stránky **všechen obsah** rozbalené složky: `custom_components`, `tests`, `tools`, `.github` i soubory jako `hacs.json` a `README.md`.
   Nahraj obsah vnitřní složky, aby nevznikla další úroveň `ha-pt32-wifi/ha-pt32-wifi`. Samotný ZIP patří ke stažení, nikoli místo rozbalených zdrojových souborů.
5. Zkontroluj, že seznam nahrávaných cest obsahuje `custom_components/pt32_wifi/__init__.py`, `protocol.py`, `transport.py` a `tests/test_entry_setup.py`.
   Zahrň i `.github/workflows/validate.yml`. Balíček má méně než 100 souborů, takže se vejde do jednoho webového nahrání.
6. Jako zprávu commitu zadej `Fix cloud entry startup after successful setup (0.3.4)`.
7. Pokud GitHub nabídne přímý zápis a jsi vlastníkem této větve, vyber **Commit directly to the main branch** a potvrď **Commit changes**.
   Při práci přes novou větev dokonči vytvořený pull request a sluč ho do `main`.
8. V repozitáři otevři `custom_components/pt32_wifi/manifest.json` a ověř `"version": "0.3.4"`.

Dosavadní soubory před nahráním nemaž. Není potřeba znovu zakládat repozitář ani přepisovat jeho historii.

## Kontroly a vydání

1. Otevři **Actions** a zkontroluj běh **Validate**. Místní testy jsou hotové; vzdálené HACS/Hassfest kontroly poběží až na GitHubu.
2. Po úspěšných kontrolách otevři **Releases → Draft a new release**.
3. Vytvoř nový tag `v0.3.4`, jako **Target** zvol aktualizovanou větev `main` a jako název napiš `0.3.4 — experimental`.
4. Do popisu můžeš vložit:

   > Fix the obsolete CloudTransport constructor argument in entry startup; test cloud/local setup through entity creation and retain the captured-status protocol fixes.
   > PT32 firmware compatibility still requires a device test. Temperature and AUTO/MANU writes are not retried automatically.

5. Klikni na **Publish release**. Starý tag ani staré vydání nepřepisuj. Samostatnou ZIP přílohu HACS při tomto nastavení nepotřebuje.

## Aktualizace v Home Assistantu

V HACS stáhni verzi **0.3.4**; pokud se aktualizace ještě nenabízí, použij obnovení informací repozitáře nebo **Redownload** a vyber tuto verzi.
Restartuj Home Assistant. Při ruční instalaci nahraď složku `/config/custom_components/pt32_wifi` složkou z balíčku a také restartuj HA.
Uložené připojení a přihlašovací údaje se nemění. Pokud přidání integrace dříve skončilo chybou a nevznikl záznam, přidej cloudové připojení znovu.
Pokud už záznam existuje a uvádí **Failed to set up / Needs attention**, nemaž jej. Po aktualizaci kódu a restartu se start provede znovu s uloženými údaji.

První pokus o čtení může při hledání formátu čekat přibližně 24 sekund plus dobu připojení.
Pokud čtení selže, v **Nastavení → Systém → Protokoly** vyhledej `PT32 cloud status validation failed` a pošli tento souhrnný řádek.
Při dalším pádu po přidání hledej `Error setting up entry` a přilož celý navazující traceback. Shodu údajů s displejem a skutečné zápisy je ještě potřeba ověřit na termostatu.

Oficiální návody:

- https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository
- https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository

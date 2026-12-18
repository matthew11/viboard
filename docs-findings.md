# Dokumentáció–működés eltérések és dokumentációs review

> Állapot: 2026-12-17, a jelenlegi working tree alapján (a nem commitolt `README.md`, `docs/layouts.md` és kódbeli változásokkal együtt).
>
> Cél: egyesével átnézhető, kipipálható lista.
>
> Jelölések:
> - `[ ]` nyitott / `[x]` kész
> - **P1** – félrevezető vagy hibás állítás, érdemes hamar javítani
> - **P2** – hiányosság, következetlenség
> - **P3** – szerkezeti / stílusbeli javítás
> - **Típus:** `dokumentáció` (elég a doksit javítani), `kód` (a működés tér el a leírástól), `döntés` (el kell dönteni, melyik legyen a mérvadó)

---

## P1 – Félrevezető / hibás állítások

### D-01 – `GESTURE_TYPING.md` elavult fájl- és függvényhivatkozások
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció
- **Megoldva:** a `GESTURE_TYPING.md` fájl- és függvénytérképe az aktuális modulokra (`gesture.py`, `keyboard_input.py`, `suggestion_bar.py`, `dictionaries.py`, `window.py`) frissítve; a tuning rész a `gesture.py` konstansaira és a `window.py` gesture start küszöbére javítva; hozzáadva a vizuális feedback és az `auto_space_pending` viselkedés leírása.
- **Hol:** `GESTURE_TYPING.md` 5–9., 48., 60–66., 83., 99., 132., 192., 254., 267., 276., 280., 369. sor
- **Dokumentum állítása:**
  - Az implementáció fő fájljai: `viboard/window.py`, `viboard/suggestions.py`, `viboard/constants.py`.
  - Függvények: `refresh_gesture_layout_cache()`, `get_gesture_suggestions()`, `replace_gesture_committed_word()`, `apply_gesture_word_case()`, `should_commit_gesture_from_state()` a `window.py`-ban.
  - A tuning konstansok a `viboard/constants.py`-ben vannak.
- **Valós működés:**
  - `viboard/suggestions.py` nem létezik. A gesture logika nagy része a `viboard/gesture.py`-ben van (`GestureDecoder`, `GestureTypingController`), a szótár a `viboard/dictionaries.py`-ben, a suggestion strip a `viboard/suggestion_bar.py`-ben, a bemeneti események a `viboard/keyboard_input.py`-ben.
  - Aktuális nevek: `refresh_layout_cache()`, `GestureDecoder.get_suggestions()`, `replace_committed_word()`, `apply_word_case()`.
  - A `GESTURE_*` konstansok a `viboard/gesture.py` elején vannak.
  - Hiányzik a dokumentumból a vizuális gesture feedback (`Visual Feedback` beállítás) és az `auto_space_pending` automatikus szóköz viselkedés.
- **Teendő:** fájl- és függvénytérkép frissítése, tuning rész átírása a `gesture.py`-ra, feedback és auto-space rövid dokumentálása.

### D-02 – `docs/PERFORMANCE.md` elavult fájlhivatkozások és hibás post-install állítás
- [x] **Státusz:** obsolete (2026-12-18) – `docs/PERFORMANCE.md` törölve · **Prioritás:** P1 · **Típus:** dokumentáció
- **Hol:** `docs/PERFORMANCE.md` 38–70., 96–97. sor
- **Dokumentum állítása:**
  - `viboard/suggestions.py`, `HunspellSuggestionEngine.start_loading()`, `StatusNotifierTrayIcon` a `window.py`-ban.
  - „The KDE rule installer still runs at package-install time (`scripts/meson-post-install.sh`)”.
- **Valós működés:**
  - A Hunspell betöltés a `viboard/dictionaries.py`-ben van (`HunspellDictionary.start_loading()` / `ensure_loaded()`); a `StatusNotifierTrayIcon` a `viboard/tray_icon.py`-ben van.
  - A nyelvdetektálás érintett fájljai: `desktop_kde.py`, `desktop_gnome.py`, `language_detection.py`, `app.py`.
  - A `scripts/meson-post-install.sh` már nem telepít KWin szabályt; a szabályt az alkalmazás első indításakor telepíti (`app.py`: `desktop.install_window_rule(force=False)`), vagy a Settings → System → Window Rules gombbal lehet újraírni.
- **Teendő:** fájl-/osztálynevek frissítése, a „still runs at package-install time” pont törlése/javítása; érdemes dátumot/commitot írni a mérési eredményekhez és jelezni, hogy történelmi snapshot.

### D-03 – KWin ablak-szabály gomb neve és telepítési mechanizmusa
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció (a kód a valóság)
- **Megoldva:** a README a KWin szabály első indításkori telepítését és az **Install / Repair Window Rule** gombot írja le (a „Restore KWin rule” és az „install hooks” hivatkozások javítva).
- **Hol:** `README.md` 169., 330. sor
- **Dokumentum állítása:**
  - „Existing installations need the **Restore KWin rule** button in Settings once…”
  - „install hooks automatically create the appropriate KWin window rule”.
- **Valós működés:**
  - A gomb felirata **Install / Repair Window Rule** (sandboxban **Export Window Rule…**), nem „Restore KWin rule”.
  - A `meson-post-install.sh` nem hoz létre KWin szabályt; az alkalmazás induláskor natívan telepíti (`app.py` → `desktop.install_window_rule(force=False)`).
- **Teendő:** gombnév és telepítési időzítés pontosítása a README-ben (és a `docs/layouts.md` esetleges hivatkozásainál).

### D-04 – Nem létező „Settings → Quit” és pontatlan menüútvonalak
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció / kóddöntés
- **Megoldva:** a README a viselkedésnek megfelelően javítva: a „Settings → Quit” eltávolítva; a modifier gesture-ök útvonala **Settings → Typing → Modifier keys**; az „Automatic (Follow System)” a **Settings → Layout → Language** alatt szerepel, a tray menü említése nélkül.
- **Hol:** `README.md` 280., 671., 704. sor
- **Dokumentum állítása:**
  - A folyamat „Settings → Quit” menüponttal is kilép.
  - „Settings → Modifier keys” alatt vannak a modifier gesture-ök.
  - Az „Automatic (Follow System)” a tray menüből is választható.
- **Valós működés:**
  - A Settings dialógusnak csak **Close** gombja van; `on_settings_quit_clicked` létezik a kódban, de nincs hozzá UI-elem. Kilépni fejléc menüből vagy tray menüből lehet.
  - A modifier gesture-ök valójában **Settings → Typing → Modifier keys** alatt vannak.
  - A tray menü csak a konkrét layoutokat listázza, nincs benne „Automatic (Follow System)” opció; az csak a Settings → Layout → Language kombinált listában van.
- **Teendő:** menüútvonalak és gombnevek igazítása a tényleges UI-hoz; ha kell „Settings → Quit”, akkor külön kódváltozás.

### D-05 – Konkrét beépített nyelvi csomagokra hivatkozás a dokumentációban
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció
- **Megoldva:** a README-ből eltávolítva a konkrét beépített csomagokra (Hungarian / `hu`) vonatkozó állítások; a layout-példák általánosítva, a példákban szereplő magyar hivatkozások megtartásával.
- **Érintett helyek:** `README.md` 47., 65., 465., 530., 558., 560., 701. sor
- **Megjegyzés:** a `docs/layouts.md`-ben lévő magyar hivatkozások példák (`metadata.json` példa, keycap példa), ezért azok maradtak; a beépített csomagokra vonatkozó állítások nem szerepelnek ott.

### D-06 – `docs/layouts.md`: top-level `alternatives`, hidden key gesture és geometriai állítások
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció
- **Megoldva:** a top-level `alternatives` mező eltávolítva a top-level táblázatból; a hidden key leírásból a gesture typing állítás törölve; a character lookup leírása pontosítva; a template geometria a közös 30-unitos Full main blockra és a jobb szélen záródó nav clusterre / numpadra javítva; a Compact main block 31-unitosként megkülönböztetve.
- **Hol:** `docs/layouts.md` 129., 247–249., 758–760., 915–917., 924., 934–936. sor
- **Dokumentum állítása:**
  - A top-level `alternatives` objektum támogatott mező.
  - A hidden key karakterei gesture typinggal is használhatók; a character lookup „powers gesture typing”.
  - A „shared main block”-ban a `\` 3 unit széles, és a sor a 30. oszlopnál végződik.
  - A navigation cluster után „matching margin on the right” van.
  - A numpadot „half-key gap on both sides” veszi körül.
- **Valós működés:**
  - Top-level `alternatives` nincs se a validátorban, se a betöltőben; a long-press alternatívák csak `keys.<key>.alternatives` alatt működnek.
  - A gesture decoder a látható billentyűgombokból épített `key_centers`-t használja (`GestureTypingController.refresh_layout_cache()`); hidden keyhez nincs gombcenter, így nem vehet részt gesture typingban. A `layout_character_lookup` inkább character→key event feloldásra, alternatívákra és word inputra szolgál.
  - A 30 oszlopos / `\` 3 unitos állítás csak a Full / Full + Numpad template-re igaz. A Compact main block 31 unit széles, `\` 2 unit, Backspace/Enter 5 unit, az Enter felső L-nyúlványa a QWERTY sor 29–30. oszlopát foglalja el.
  - A Full width 37, a nav cluster a 31–36. oszlopban van, így nincs jobb oldali margó.
  - A Full + Numpad width 46; a numpad a 38. oszloptól indul, bal oldali félunitos réssel, de jobb oldali rés nincs (a numpad a 46-os szélesség végéig ér).
- **Teendő:** a felsorolt állítások javítása, a geometria style-onkénti pontosítása (Full / Full + Numpad / Compact / Mini).

### D-07 – Layout újratöltés / „reselect the language” állítások
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció / kód
- **Megoldva:** a „reload layouts” és a „reselect the language” állítások eltávolítva; a dokumentáció csak a restartot írja új layout felvételéhez, a gomb neve **Regenerate selected layouts**, és leírja, hogy csak sikeres XKB-regenerálás után scanel újra. A nyelv újraválasztása nem scanel.
- **Hol:** `README.md` 713. sor; `docs/layouts.md` 108., 818. sor
- **Dokumentum állítása:**
  - Új nyelv/layout hozzáadása után „Restart viboard or reload layouts”.
  - A `docs/layouts.md` „Regenerate XKB layouts” akciót említ, ami újraolvassa a nyelvi/layout könyvtárat.
  - „Restart Viboard or reselect the language. The new layout appears…”.
- **Valós működés:**
  - Nincs külön „reload layouts” UI-művelet. A **Regenerate selected layouts** gomb csak XKB-forrással rendelkező nyelvnél generál, és utána hívja a `reload_layouts()`-t.
  - A gomb felirata **Regenerate selected layouts**, nem „Regenerate XKB layouts”.
  - A nyelv újraválasztása (`on_settings_language_changed` → `apply_language`) nem hívja a `discover_layouts()`-t, tehát nem fedezi fel az újonnan létrehozott fájlt; ehhez restart vagy `refresh_layout_discovery()` kell.
- **Teendő:** vagy valódi „Reload layouts” funkciót adni a UI-hoz, vagy a dokumentációban egyértelműen csak a restartot (és az XKB regenerate esetét) dokumentálni; a gombnevet javítani.

### D-08 – `docs/layouts.md` elavult UI-feliratai
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció
- **Megoldva:** a `docs/layouts.md` a tényleges UI-feliratokat használja: **Show Alt Gr values**, **Hold priority**, **Alternatives first** / **Repeat first**, **Show alternatives on long press**.
- **Hol:** `docs/layouts.md` 286., 521., 696., 784. sor
- **Dokumentum állítása:**
  - „Show the Alt Gr character” beállítás.
  - „Hold action” / „hold action” beállítás.
- **Valós működés:**
  - A checkbox felirata **Show Alt Gr values** (a tooltipben szerepel a „Show the Alt Gr character…” megfogalmazás).
  - A Settingsben a felirat **Hold priority**.
- **Teendő:** a dokumentációs hivatkozásokat a tényleges UI-feliratokra cserélni.

### D-09 – uinput hibaüzenetek és hibakezelési leírás elavult
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció
- **Megoldva:** a `uinput.md` és a README az aktuális viselkedést írja le: `InputBackendUnavailable` → nem elrejthető banner `Key output is disabled: Cannot open /dev/uinput (...)`; a terminálon `Warning: Cannot open /dev/uinput (...)`; generikus hibánál `Could not initialize uinput backend (...)`.
- **Hol:** `uinput.md` 18–24. sor; `README.md` 786. sor
- **Dokumentum állítása:**
  - A `viboard.py` `OSError: [Errno 19] Failed to open the uinput device: No such device` tracebackkel elhasal.
  - A terminálban `Could not initialize uinput backend ([Errno 13])` hibát kell keresni.
- **Valós működés:**
  - A `UInputBackend` `InputBackendUnavailable` kivételt dob, amit a `window.py` elkap, és nem elrejthető figyelmeztető sávot jelenít meg: `Key output is disabled: Cannot open /dev/uinput (...)`.
  - A `Could not initialize uinput backend (...)` csak a generikus kivételág szövege; a tipikus megnyitási hiba a `Cannot open /dev/uinput (...)` üzenetet adja.
- **Teendő:** mindkét helyen az aktuális bannerüzeneteket és a „nem dismissible warning bar” viselkedést dokumentálni.

### D-10 – Telepítési útvonal prefix eltérés
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** dokumentáció
- **Megoldva:** a README és a `docs/layouts.md` `<prefix>/share/viboard/viboard/languages/` formában dokumentálja a rendszer-szintű layout könyvtárat, példával a `/usr` és `/usr/local` prefixre.
- **Hol:** `README.md` 431., 563. sor; `docs/layouts.md` 59. sor
- **Dokumentum állítása:**
  - A layoutok telepített helye `/usr/share/viboard/viboard/languages/`.
- **Valós működés:**
  - A README globális telepítése `--prefix=/usr/local`-t használ; a Meson az adatokat `<prefix>/share/viboard/viboard/languages/` alá telepíti, azaz alapértelmezett esetben `/usr/local/share/viboard/viboard/languages/`. A `/usr/share/...` csak `--prefix=/usr` esetén igaz.
- **Teendő:** `<prefix>/share/viboard/viboard/languages/` formában dokumentálni, példával a `/usr` és `/usr/local` prefixre.

### D-11 – `scripts/README.md` uninstall állítása és a script működése
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P1 · **Típus:** kód
- **Megoldva:** a `scripts/meson-uninstall.sh` már nem elavult fájllistát használ, hanem a dedikált `VIBOARD_PYTHON_DIR` alatti összes `.py` modult eltávolítja, valamint a `__pycache__` és `languages` könyvtárakat is; így a később hozzáadott modulok is törlődnek.
- **Hol:** `scripts/README.md` 27–29. sor; `scripts/meson-uninstall.sh`
- **Dokumentum állítása:**
  - A `meson-uninstall.sh` „removes installed viboard files”.
- **Valós működés:**
  - A script fájllistája elavult volt: régi neveket próbált törölni (pl. `suggestions.py`, `app.py`, `constants.py`, `desktop.py`), és nem törölte a jelenlegi modulok nagy részét. Emiatt a README `uninstall-local` parancsa után is maradtak fájlok.
- **Teendő:** a scriptet frissíteni a jelenlegi fájllistára (elkészült).

---

## P2 – Hiányosságok és következetlenségek

### D-12 – README `keys` attribútumlista hiányos / layout részletek duplikálása
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P2 · **Típus:** dokumentáció
- **Megoldva:** a README layout-séma részletei (keys attribútumok, row_settings, takeover, gaps, alternatives csoportok, language package példák, XKB geometria) eltávolítva; a README most a layouts dokumentumra hivatkozik, a UI-ban elérhető műveletek rövid összefoglalójával. Új nyelv hozzáadásához is a `docs/layouts.md` megfelelő szakaszára mutat.
- **Hol:** `README.md` 425–440., 526–534. sor (a korábbi részletes layout-séma szakaszok helyén)
- **Dokumentum állítása:**
  - A `keys` attribútumok: `label`, `shifted`, `width`, `height`, `shape`, `altgr`, `alternatives`.
  - Alternative csak visible key, `shifted`/`altgr` definíció vagy `key_map` alapján érhető el.
- **Valós működés:**
  - Támogatott még az `altgr_shift` és a `visible_when` is (a `docs/layouts.md` már írja őket).
  - Az elérhetőségi lookup az `altgr_shift`-et és a hidden keyek szintjeit is figyelembe veszi.
- **Teendő:** a részletes schema leírásra hivatkozni (elkészült).

### D-13 – `docs/layouts.md` validációs és metadata-részletek pontatlanságai
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P2 · **Típus:** dokumentáció
- **Megoldva:** a startup metadata felsorolás kiegészítve a `generated` mezővel; a `visible_when` row leírások jelzik az automatikus `row_<index>` ID-kat is; a grid-boundary szabály erős ajánlásként szerepel, jelezve, hogy a validátor nem ellenőrzi (a validátorba nem épült be ellenőrzés); a generated file újragenerálási troubleshooting a tényleges `find_packaged_layout()` viselkedést írja le.
- **Hol:** `docs/layouts.md` 103., 260–264., 351–355., 429–431., 1036–1044., 1078–1086. sor

### D-14 – GNOME támogatottság ellentmondásos leírása
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P2 · **Típus:** dokumentáció
- **Megoldva:** a README minden érintett helye pontosítva: KDE Plasma teljes támogatás; GNOME-on részleges támogatás (layout detektálás GSettings-en és XKB konfiguráció), a többi integráció (focus reporting, docked panel, lock-screen overlay, window rule) még nincs implementálva. Az Automatic Layout Detection már a GNOME `org.gnome.desktop.input-sources` forrást is említi.
- **Hol:** `README.md` 4., 15., 29., 338., 527–531. sor; `viboard/desktop_gnome.py`
- **Dokumentum állítása:**
  - „GNOME support is planned for a later release”; az Automatic Layout Detection leírás csak KDE-t említ.
- **Valós működés:**
  - Van részleges GNOME backend: layout detektálás, GSettings (`org.gnome.desktop.input-sources`), XKB config, theme CSS fixup (`viboard/desktop_gnome.py`).
- **Teendő:** pontosítani (elkészült).

### D-15 – További kisebb dokumentációs pontatlanságok
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P2 · **Típus:** dokumentáció
- **Megoldva:** a README swipe typing leírása kiegészítve az aposztróffal és a kötőjellel; a `BackspaceAlt` megfogalmazása javítva 4-unitos, a helyére lépő gombra; a modifier options panel következetesen „pinned panel”-ként szerepel, nem popoverként.
- **Hol:** `README.md` 232., 504., 520. sor; `docs/layouts.md` 961. sor
- **Állítás / valóság:**
  - README korábbi szövege: „swipe typing on alphabetic keys” — a gesture typing a betűk mellett az aposztrófot (`'`) és a kötőjelet (`-`) is kezeli (`key_event_to_gesture_char`), ahogy a `GESTURE_TYPING.md` írja.
  - `docs/layouts.md`: a `BackspaceAlt` „grows to 4 units” megfogalmazás félrevezető volt; a szám row elrejtésekor egy 4 unit széles `BackspaceAlt` jelenik meg a QWERTY sor végén.
  - README: „pinned popover” / „modifier options popover” — a `ModifierOptionsPanel` szándékosan nem `Gtk.Popover`, hanem overlay-be ágyazott panel.
- **Teendő:** a megfogalmazások egységesítése (elkészült).

### D-16 – `docs/layouts.md` top-level mezőtábla és a tényleges schema
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P2 · **Típus:** dokumentáció
- **Megoldva:** a `docs/layouts.md` teljes sémája és dokumentált viselkedése átnézve és pontosítva: discovery, top-level mezők/validáció, key label defaults, AltGr/shifted keymap discovery, key_map és uinput függőség, takeover szabályok, row_settings validáció, kiválasztási fallback sorrend (más orientáció user preferenciája is), metadata nélküli `xkb_layout` kezelés, generált ID-k sanitizálása, warning banner trigger, generated marker használat, validációs lista kiegészítése (`key_map`, `keys`, `row_settings`, takeover részletek).
- **Hol:** `docs/layouts.md` 119–138. sor és a teljes 2–13. szakasz érintett részei

---

## P3 – Szerkezeti, érthetőségi és részletességi javaslatok

### D-17 – README túl nagy monolit, nincs tartalomjegyzék
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P3 · **Típus:** struktúra
- **Megoldva:** a README 655 sorról 307 sorra rövidült, tartalomjegyzéket kapott; a beállítás-/viselkedésreferencia (Settings, lifecycle, settings.json, docked panel, appearance, header layout, key repeat, modifier keys, automatic layout detection) átkerült a `docs/configuration.md`-be; a fejlesztői részek (What's new, development desktop entry, testing) a `docs/development.md`-be; a troubleshooting a `docs/troubleshooting.md`-be. A README ezekre rövid összefoglalókkal és linkekkel hivatkozik.
- **Probléma:** a README 834 sor, és egyszerre tartalmaz felhasználói útmutatót, telepítést, beállításreferenciát, layout-séma leírást, fejlesztői/testing részt, troubleshootingot és „What's new” changelogot.
- **Javaslat:** tartalomjegyzék a README elejére; a részletes beállítás-/layout-séma és a fejlesztői részek külön dokumentumokba (`docs/configuration.md`, `docs/layouts.md`, `docs/development.md`), a README-ben csak összefoglaló és link maradjon.

### D-18 – README és `docs/layouts.md` duplikáció
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P3 · **Típus:** struktúra
- **Megoldva:** a D-12 és D-17 keretében a layout-séma részletes leírása már csak a `docs/layouts.md`-ben él; a README kizárólag rövid összefoglalót és linket tartalmaz. A korábbi elcsúszott `hu` alternative lista, régi layout ID-k és top-level `alternatives` példák eltűntek a README-ből. (A dokumentációs JSON-példák automatikus tesztelése továbbra is nyitott ötlet, de a konkrét duplikáció megszűnt.)
- **Probléma:** a layout formátum, `row_settings`, `alternative_include`, XKB generálás leírása gyakorlatilag kétszer szerepel, és már most elcsúszott egymástól (pl. a `hu` Compact alternative listája, régi layout ID-k, top-level `alternatives`).
- **Javaslat:** egyetlen forrás (a `docs/layouts.md`) legyen a layout-sémára; a README-ben csak rövid áttekintés és link. A példákat érdemes olyan teszttel ellenőrizni, amely a dokumentáció JSON-példáit a tényleges validátoron/sémán átfuttatja.

### D-19 – Nagyon hosszú bekezdések
- [ ] **Státusz:** nyitott · **Prioritás:** P3 · **Típus:** stílus
- **Hol:** `README.md` 197–198., 217. sor; `docs/configuration.md` 18–20., 33., 79., 126–166., 174., 195–197., 222., 244. sor; `docs/layouts.md` 984., 986. sor (hosszú listaelemek)
- **Megjegyzés:** az átszervezés után is aktuális; a korábbi README-s hosszú bekezdések egy része a `docs/configuration.md`-be került, a hosszú header-leírások és a lock-screen bekezdés továbbra is nehezen olvasható. A `docs/layouts.md`-ben főleg a Compact/Mini template hosszú listaelemei és a validációs szakasz hosszú sorai érdemesek tördelésre.
- **Javaslat:** rövid bekezdések, felsorolások, táblázatok; hosszú folyamatleírások lépésekre bontása.

### D-20 – Elavult dokumentumok nincsenek történelmi anyagként megjelölve
- [x] **Státusz:** obsolete (2026-12-18) – a `docs/PERFORMANCE.md` törlésével és a `GESTURE_TYPING.md` frissítésével tárgytalan · **Prioritás:** P3 · **Típus:** struktúra
- **Probléma:** a `docs/PERFORMANCE.md` mérési eredményeket közölt dátum és commit nélkül, miközben a fájlstruktúra már változott; a `GESTURE_TYPING.md` részletes, de a fájlhivatkozásai elavultak voltak.
- **Javaslat:** tárgytalan (PERFORMANCE.md törölve, GESTURE_TYPING.md aktualizálva).

### D-21 – Terminológiai következetlenségek
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P3 · **Típus:** stílus
- **Megoldva:** „Hold action” → „Hold priority”; „pinned popover” → „pinned panel”; „Show the Alt Gr character” → „Show Alt Gr values”; „Restore KWin rule” → „Install / Repair Window Rule”; „Regenerate XKB layouts” → „Regenerate selected layouts”; Onboard teljes/rövid név dokumentálva; „picker” → „options panel”; „hold action” → „long-press action”; „popover surface” → „popup surface”; a prózai `AltGr` előfordulások egységesen `Alt Gr` alakúra javítva.
- **Eredeti példák:** „Hold action” vs. „Hold priority”; „popover” vs. „pinned panel”; „Show the Alt Gr character” vs. „Show Alt Gr values”; „Onboard” vs. „Onboard Droid Theme”; „Restore KWin rule” vs. „Install / Repair Window Rule”; „Regenerate XKB layouts” vs. „Regenerate selected layouts”.
- **Javaslat:** teljesült; a dokumentáció a UI tényleges feliratait használja.

### D-22 – Troubleshooting és `uinput.md` párhuzamos tartalma
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P3 · **Típus:** struktúra
- **Megoldva:** a README Troubleshooting szakasza átkerült a `docs/troubleshooting.md`-be; a `docs/troubleshooting.md` most rövid, nem-uinput témákra fókuszáló útmutató, amely az input/uinput hibáknál az `uinput.md`-re hivatkozik. Az `uinput.md` lett az egyetlen forrás az uinput hibákra; kiegészítve a `scripts/setup-uinput.sh` használatával. A korábbi párhuzamos lépések (python-uinput telepítés, `/dev/uinput` jogosultság, udev, input csoport, boot modul) csak az `uinput.md`-ben vannak részletesen.
- **Probléma:** a troubleshooting tartalom kétszer szerepelt, eltérő részletességgel.
- **Javaslat:** teljesült (a `docs/troubleshooting.md` csak hivatkozik az `uinput.md`-re).

### D-23 – Támogatottsági státusz áttekintése a README elején
- [x] **Státusz:** kész (2026-12-18) · **Prioritás:** P3 · **Típus:** struktúra
- **Megoldva:** a README új **Support and maturity** szakaszt és táblázatot kapott a Project status után, ami összegzi a KDE Plasma Wayland/X11, GNOME, egyéb desktopok, Flatpak/Snap sandbox, gesture typing, word suggestions és automatikus XKB import támogatottsági státuszát; a TOC is hivatkozik rá.
- **Probléma:** KDE Plasma teljes támogatás, GNOME részleges, Flatpak „groundwork / még nem tesztelt sandboxban”, gesture typing „experimental” — ezek a státuszok szétszórtan szerepelnek.
- **Javaslat:** rövid „Status / Maturity” táblázat a README elején (elkészült).

### D-24 – Dokumentációs példák automatikus ellenőrzése
- [ ] **Státusz:** nyitott · **Prioritás:** P3 · **Típus:** folyamat
- **Javaslat:** teszt vagy CI-ellenőrzés, amely a dokumentációban szereplő kulcsfontosságú JSON-példákat, layout ID-kat, metadata defaultokat és UI-feliratokat a tényleges validátorral / kóddal összeveti.

---

## Egyéb megjegyzés a jelenlegi working tree-hez

- [x] **D-25 – Elavult / `hu` layout-függő tesztek**
  - **Megoldva:** a tesztek már nem függnek a csomagolt (playground) `hu` layouttól. Új, önálló tesztségi nyelvi csomag (`qq`, `qq-compact`, `qq-full`, metadata) került a `tests/helpers.py`-be, amelyet a conftest `isolated_home` és a `pure_layouts` fixture is telepít. A `hu-compact`/`hu`/`hu-full` hivatkozások a tesztekben `qq-compact`/`qq-full`/`qq` fixture-re cserélve; a kifejezetten a csomagolt magyar layoutot tesztelő esetek (Hungarian layout alternative-k, key template, modifier Super_R, orientation stb.) törölve vagy általánosítva lettek. A teljes pytest suite (GUI tesztekkel együtt) zöld.
  - A megmaradó `hu` előfordulások a szótártesztekben szándékos nyelvi minták (`test_dictionaries.py`), illetve a rendszer XKB adataiból generáló tesztekben (`test_xkb_layouts.py`) a rendszer Hungarian XKB layoutját használják, nem a csomagolt `hu` layout fájlokat.

---

## Ellenőrzött, jelenleg helyesnek tűnő területek (referencia)

- A README-ben a legtöbb beállítási alapérték (repeat 100 ms / 20–500 ms, modifier gesture defaultok, header height 16–400 / default 48, lock-screen height 370 px, dock height 320 px, resize handle 12 px) egyezik a kóddal.
- A header widget registry, a header options (opacity/spacer/key/separator), az Appearance Floating/Docked oldalak és a header height kezelés leírása nagyrészt egyezik.
- A lock-screen overlay, a `zwp_input_panel_v1` viselkedés, a tray menü szerkezete, a fordítási/telepítési alapfolyamat és a `setup-uinput.sh` script leírása nagyrészt rendben van.
- A `docs/flatpak.md` rövid leírása összhangban van a manifesttel és a Meson installal (a prefixes útvonal pontosítása kivételével).

# Kódelemzés: FORK (vboard) → `keyboard-profiles` branch (viboard)

**Dátum:** 2026-12-29
**Bázis:** `FORK` tag (`6c0a514`, „Added Hungarian layout”). A `FORK^` állapot ehhez képest csak a 30 soros `hu.json`-nal kevesebb, így a számok gyakorlatilag azonosak.
**Összehasonlított állapot:** `HEAD` (`b077ddd`) a `keyboard-profiles` branchen, 41 commit a FORK óta (42 a FORK^ óta).
**Módszer:** statikus AST-alapú elemzés, git-diff és történet, teszt- és dokumentáció-átvizsgálás. A teljes tesztkészletet nem futtattam, csak feltérképeztem.

---

## 1. Mennyiségi áttekintés

| Mérőszám | FORK | HEAD | Változás |
|---|---:|---:|---|
| Termelési Python fájlok | 12 | 70 | kb. 5,8× |
| Termelési Python LOC | 3 919 | 36 831 | kb. 9,4× |
| Teszt Python LOC | 0 | 21 902 | új |
| Tesztfájlok / tesztfüggvények / assert-ek | 0 / 0 / 0 | 53 modul / 720 / 4 122 | új |
| Legnagyobb fájl | `window.py` 2 524 sor | `settings_dialog.py` 4 640 sor | 1,8× |
| Legnagyobb osztály | `VirtualKeyboard` 1 998 sor | `SettingsDialogController` 4 329 sor | 2,2× |
| Leghosszabb függvény | `apply_css` 616 sor | `open_settings_dialog` 1 019 sor | 1,7× |
| `cc ≥ 15` függvények (közelítő) | 4 | 72 | 18× |
| `≥ 80` soros függvények | 3 | 48 | 16× |
| Max. ciklomatikus komplexitás | 24 | 95 | kb. 4× |
| Típusannotáció lefedettség (paraméter + return) | 0% | 28% | nő |
| `from __future__ import annotations` | 0/12 fájl | 38/70 fájl | nő |
| `except Exception` | 5 | 138 | 27× |
| Ebből csendes `except Exception: pass` | 1 | 45 (összesen 87 db `: pass`) | jelentős növekedés |
| `print()` a termelési kódban | 12 | ~44 | nőtt |
| `logging` használat | 0 | 0 | nincs |
| TODO/FIXME/bare `except` | 0 / 0 | 0 / 0 | jó |

Összességében a projekt **prototípusból komoly, több platformot támogató alkalmazássá érett**, de a komplexitás nagy része nem eltűnt, hanem átrendeződött és új helyeken koncentrálódott.

---

## 2. Pozitívumok

- **Architekturális tudatosság javult.**
  - A korábbi 2 524 soros, monolitikus `window.py` helyett kompozíciós controller-ek és egy 995 soros `VirtualKeyboard`-koordinátor van.
  - Valódi absztrakciós rétegek jelentek meg: `DesktopBackend`, `DisplayServerBackend`, `InputBackend`, panel backends, `Renderer`/`StyleSpec`, valamint a `GestureAlgorithm` ABC + lusta betöltés/eviction.
  - A `GestureModel` immutábilis `NamedTuple`/`frozen dataclass` adatokat ad át a swipe-algoritmusoknak, ami tiszta határvonal.
- **Tesztkultúra nulláról épült fel.**
  - 720 tesztfüggvény, 4 122 assert, 21,9k sor teszt – a termelési kódhoz képest kb. 0,6:1 arány.
  - Külön pure-logic és GUI tesztek, automatikus `gui` marker, izolált `$HOME`, stubolt uinput/tray/nyelvfelismerés, `dbus-run-session` + `xvfb` CI-ben.
  - Van olyan commit, amely kifejezetten a tesztkészlet karcsúsításáról szól (`04c3450`, +798/−1 329 sor), tehát a tesztminőségre is figyelnek.
- **Packaging és docs erősek.**
  - Meson, Debian, AUR, CI release automation, `test_packaging.py`, amely a Meson install-listát is ellenőrzi.
  - Bő dokumentáció: README, `GESTURE_TYPING.md`, `docs/layouts.md`, `docs/configuration.md`, `docs/development.md`.
  - A `docs/development.md` őszintén leírja az LLM-központú fejlesztési folyamatot és a humán review fontosságát.
- **Típusosság és szerződések felé fordulás (legutóbbi commitok).**
  - A `b077ddd` explicit ABC-ket vezetett be a gesture/dictionary/backdrop/input/panel rétegekben, és eltávolított több duck-typing fallbacket.
  - A típusannotáció 0%-ról 28%-ra nőtt, a `from __future__ import annotations` 38/70 fájlban már jelen van.
- **Óvatos hibakezelés ott, ahol számít.**
  - JSON-alapú, verziózott beállítások toleráns parsolással és clampeléssel.
  - Atomikus cache-írás `mkstemp`-tel, GUI-mentes subprocess worker a szótári előgeneráláshoz, `shell=True` nincs, bare `except` nincs.
  - A hibás beállítások/idegen környezetek nem crash-elik a teljes alkalmazást.

---

## 3. Negatívumok

- **Új „god class”-ok és gigantikus függvények.**
  - `settings_dialog.py`: 4 640 sor, `SettingsDialogController` 4 329 sor, `open_settings_dialog` 1 019 sor.
  - `header_bar.py`: 1 640 sor; `dictionaries.py`: 1 906 sor; `layout_controller.py`: 1 347 sor; `keyboard_grid.py`: 1 335 sor; `keyboard_input.py`: 1 206 sor.
  - A legösszetettebb függvények: `validate_keyboard_layout` (cc≈95, 181 sor), `collect_key_alternatives` (cc≈78), `hunspell_affix._suffix_forms` / `_prefix_forms` (cc≈52), `key_templates.validate_template` (cc≈52).
  - A legnagyobb osztály nagyobb, mint a FORK-kori monolit volt – a refaktor tehát részben csak áthelyezte a bonyolultságot.
- **A controller-szétválasztás felemás: „god host” és szoros csatolás.**
  - A controllerek több mint 360 helyen nyúlnak át egymáshoz `host.<másik_controller>` formában (`host.input`: 86, `host.layouts`: 84, `host.header_ui`: 42, `host.settings_ui`: 41 stb.).
  - Például a `HeaderController` közvetlenül a SettingsDialog widgetjeit olvassa/írja (`header_bar.py:1413–1415`), a `SettingsDialogController` pedig `appearance_ui`/`header_ui`/`suggestions_ui` belső állapotát kérdezi le.
  - A `KeyboardHost` Protocol lényegében mindent `Any`-ként deklarál, így a típusellenőrzés itt nem véd.
  - A `KeyboardSettings` egy string-kulcsos dinamikus attribútum-zsák (`shared_setting` property-kkel), ami nehezen követhető state-szivárgást tesz lehetővé.
- **Jelentős kódduplikáció.**
  - `shape_match.py` és `contour_match.py`: 20 közös metódusnévből 17 teljesen azonos; a kisebb fájl nem triviális sorainak kb. 84%-a közös. A két algoritmus csak a pontozásban és néhány segédfüggvényben tér el.
  - Booleán-normalizálás három helyen duplikálva (`appearance.py`, `header_layout.py`, `settings_io.py`).
  - A `panel.py` privát segédfüggvényeit (`_display`, `_first_monitor`, `_monitor_rect` stb.) három másik modul importálja: `panel_x11`, `panel_layer_shell`, `desktop_kde`.
  - Néhány hosszú tooltip/szöveg és a tesztekben lévő fake backendek is duplikáltak.
- **Hibaelnyomás és megfigyelhetőség gyenge.**
  - 138 széles `except Exception`, ebből 45 csendesen `pass`-szal nyel el hibát; a `panel_x11` (18), `backdrop_kde` (13), `desktop_gnome` (12), `panel_gnome` (11), `app.py` (8) a fő gócok.
  - Nincs `logging` a termelési kódban, helyette ~44 `print()` figyelmeztetés. Desktop-integrációs hibák diagnosztizálása emiatt nehéz, és a széles catch valódi programozási hibákat is elrejthet.
  - A legtöbb ilyen valóban best-effort D-Bus/GTK határ, tehát indokolt lehet, de akkor is legalább naplózni kellene őket.
- **Automatikus minőségkapuk hiányoznak.**
  - Nincs `pyproject.toml`, ruff/flake8/mypy/pyright konfiguráció, nincs lint/typecheck/coverage lépés a CI-ben.
  - Ennek nyomai látszanak: kb. 36 látszólag nem használt import (néhány szándékos re-export, de sok refaktor-maradék), 33 darab 88 karakternél hosszabb sor, a `gesture.py`-ban típusaliasok ékelődtek az importok közé, több controllerben szokatlanul dupla üres sorok választják el az importcsoportokat.
- **Tesztek fehér-doboz jellege és termelési kódba szivárgó tesztigény.**
  - 449 privát attribútumhozzáférés, 194 `monkeypatch.setattr`, és több teszt `__new__`-val épít `ViboardApplication`-t; a termelési `app.py`-ban emiatt osztályszintű alapértékek vannak, kifejezetten a teszt-double-ok miatt (komment is jelzi).
  - A `conftest.py` megtart egy régi INI→JSON konverziós réteget „a pre-JSON suite” miatt, ami technikai adósság a tesztinfrastruktúrában.
  - Coverage mérés/threshold nincs, a nagy komplexitású modulok valós lefedettsége ismeretlen.
- **Nagy, nehezen review-zható commitok.**
  - `e7c0180`: +10 594/−2 196 Python sor; `909729e`: +6 785/−6 369; a v0.2.0 utáni 4 commit összesen +20 463/−4 227 Python sor.
  - A FORK utáni teljes diff 270 fájl, kb. +69 200/−5 300 sor. Ez önmagában is kockázat; a `WiP with LLM` commit és a sokgenerációs stílusjegy (nagy UI-blokkok, széles exceptok, duplikált logika) miatt az automatikus ellenőrzés kifejezetten fontos lenne.

---

## 4. Trendek

- **Skálázódás:** 41 commit alatt ~9,4× termelési kód. A növekedés gyors, a komplexitáskezelés lépést tartani látszik architektúrában és tesztben, de a fájlméretek és függvénykomplexitás romló tendenciát mutatnak.
- **Tesztelés:** 0 → 720 teszt; a kezdeti lemaradás után a tesztkészlet aránya és színvonala beérte a kódot, CI + headless GUI futtatással. Ez a legerősebb pozitív trend.
- **Architektúra:** monolit → controllerek → absztrakciós rétegek és ABC-k. Ugyanakkor a bonyolultság a `window.py`-ból átvándorolt a settings/header/dictionary/layout modulokba, és a controller-ek közötti közvetlen összefonódás maradt.
- **Típusosság:** 0% → 1% (v0.2.0) → 28% (HEAD) néhány nap alatt. Jó irány, de még korai szakaszban van, és statikus ellenőrzés nélkül a típusok csak dokumentációértékűek.
- **Hibakezelés:** a széles `except Exception` használat a platformintegrációk növekedésével 5-ről 138-ra nőtt; ez a leginkább romló minőségi mutató.
- **Folyamat:** a fejlesztés nagyrészt LLM-segített, nagy sebességű, nagy commitokkal; a dokumentáció ezt nyíltan vállalja. Az irány jó, de a minőségbiztosítás még manuális/review-alapú, nem automatizált.

---

## 5. Fejlesztési irányok (prioritás szerint)

### P0 – azonnali, kis ráfordítású, nagy hatású

1. **Lint + típusellenőrzés + coverage a CI-be.**
   - `pyproject.toml` + `ruff` (E/F/I/UP/B, opcionálisan C901), `mypy` vagy `pyright` fokozatos bevezetéssel (kezdetben a már annotált gesture/dictionary/theme modulokra szigorúan).
   - `pytest-cov` baseline-felvétellel; nem kell rögtön magas threshold, de a visszaesést meg kell akadályozni.
   - Külön CI job lint/typecheck/coverage-ra, esetleg Python-verzió mátrixszal.
2. **Hibakezelés és naplózás rendbetétele.**
   - `logging` bevezetése modulonkénti loggerrel; a `print()`-ek lecserélése.
   - A 45 csendes `except Exception: pass` legalább `debug`/`warning` naplót kapjon; ahol lehet, szűkíteni a kivételtípusokat (`GLib.Error`, `OSError`, D-Bus hibák).
   - Központi `best_effort()` helper a szándékosan elnyelt desktop-integrációs hibákhoz, hogy a minta egységes és látható legyen.
3. **Refaktorálás a legnagyobb hotspotoknál, karakterizációs tesztekkel.**
   - `open_settings_dialog` bontása oldalankénti builder/factory metódusokra; a `SettingsDialogController` állapotkezelésének leválasztása a widget-építésről.
   - `validate_keyboard_layout`, `collect_key_alternatives`, `validate_template` bontása kisebb validációs lépésekre.
   - Előtte/golden tesztekkel rögzíteni a jelenlegi viselkedést.

### P1 – strukturális javítások

4. **Swipe-algoritmusok deduplikálása.**
   - Közös `route_geometry` / `TraceRouting` réteg vagy absztrakt alaposztály a normalizálás, mintavételezés, kulcs-találat, indexelés és jelöltgyűjtés számára; a `shape_match` és `contour_match` csak a pontozási különbségeket tartalmazza.
   - Ranglista-egyezésre regressziós tesztek, hogy a refaktor ne változtasson a találati sorrenden.
5. **A controller-összefonódás oldása.**
   - A `KeyboardHost` `Any`-s felülete helyett célzott protokollok (`InputHost`, `SettingsHost`, `ThemeHost` stb.) vagy esemény/mediátor mechanizmus.
   - A controllerek ne más controllerek widgetjeit olvassák/írják közvetlenül; a SettingsDialog és HeaderBar között explicit szinkronizációs API legyen.
   - A `KeyboardSettings` dinamikus zsák helyett típusos, csoportosított dataclass (appearance/typing/dictionary) verziózott sémával.
6. **Kisebb duplikációk és modulhatárok tisztítása.**
   - Közös bool-normalizáló segédfüggvény.
   - A panel-geometriai segédek nyilvános modulba emelése, a privát importok megszüntetése.
   - A lapos `viboard/` csomag fokozatos tagolása: `platform/` (desktop, display, panel, gnome/kde/x11), `ui/`, `dictionary/`; a `gesture_algorithms`, `styles`, `renderers` már jó példa erre.
   - Elavult importok, formázási hibák takarítása a lint bevezetésével együtt.

### P2 – folyamat és hosszú távú fenntarthatóság

7. **Tesztarchitektúra lazítása.**
   - Kevesebb `__new__`-os app-példányosítás: az oldhatatlan lifecycle-logika kiemelése injektálható szolgáltatásokba, hogy valódi konstruktorral lehessen tesztelni.
   - A régi INI-kompatibilitási réteg kivezetése a fixture-ökből, mindent JSON-ra migrálni.
   - Több viselkedés-alapú teszt a privát attribútumok közvetlen vizsgálata helyett; integrációs smoke tesztek a GNOME/KDE backendekhez fake D-Bus-szal.
8. **Commit- és review-fegyelem.**
   - Nagy feature-commitok bontása logikai egységekre; pre-commit hook (ruff format/check, alapvető tesztek).
   - A CI-ban duplikáció-ellenőrzés (pl. jscpd vagy pylint R0801) és opcionálisan property-based tesztek (Hypothesis) a validátorokhoz és az affix-generáláshoz.
   - A verziószámok (`constants.VERSION`, `meson.build`, `debian/changelog`) összhangjára külön teszt.

---

## Kivitelezési napló – P0 adósságtörlesztés

| ID | Feladat | Állapot | Megjegyzés / ellenőrzés |
|---|---|---|---|
| P0.1 | Lint + typecheck + coverage kapuk | Kész | `ruff 0.17.8`, `mypy 2.5.0`, `pytest-cov 7.1.0`; CI `quality` job + coverage baseline 78.0% |
| P0.2 | Logging és hibaelnyelés | Kész | központi logging setup, 0 `print()`, minden széles kivétel naplózva/kezelve |
| P0.3 | Hotspot-refaktorok | TODO | – |

### P0.1 részletek (2026-12-29)

- **Eszközök:** `pyproject.toml` (ruff/mypy/coverage konfiguráció), `requirements-dev.txt` pinelt verziókkal, `.venv` rendszer-site-packages alapon újraépítve; a `.venv` megmarad a későbbi fejlesztéshez.
- **Ruff:** `E/W/F/B/I` szabálykészlet, 120 karakteres sorhossz, cél Python 3.10. A meglévő hibák rendbetétele: 74 importblokk rendezése, 45 nem használt import eltávolítása, 49 túl hosszú sor tördelése (a kezdeti 88-as limit szerint; a limit később 120-ra nőtt), 12 `zip(..., strict=False)`, 6 nem használt változó, 7 loop-változó closure és egyéb B/F hibák javítása. A `viboard/gtk.py` import-aggregátor szándékos re-exportjai és két hosszú INI-fixture-öt tartalmazó tesztfájl per-file ignore-t kapott.
- **Mypy:** kezdeti típusos mag: `context`, `settings`, `gesture_model`, `gesture_algorithms`, `gesture`, `hunspell_affix`, `pre_generation`, `theme`, `backdrop`, `input_backends`, `styles` (19 forrásfájl). A `dictionaries`, `settings_io`, `backdrop_kde` tudatosan a következő bővítési körbe került; a `follow_imports = "silent"` miatt a még nem listázott modulok nem blokkolják a CI-t.
- **Coverage:** teljes suite headless GNOME Shell alatt, 78,7% baseline; `fail_under = 78.0` a `pyproject.toml`-ban, a CI XML riportot is feltölt. A coverage gyűjtés csak a `viboard` csomagot méri.
- **CI:** új `quality` job (`ruff check`, `mypy`), a pytest job `.venv`-ben `pytest-cov`-val fut és feltölti a coverage XML-t.
- **Dokumentáció:** `docs/development.md` frissítve a venv-es fejlesztői környezettel, lint/typecheck parancsokkal, célzott tesztfuttatással és coverage használattal.
- **Ellenőrzés:** `ruff check viboard tests` zöld; `mypy` zöld (19 fájl); érintett célzott tesztek (7 fájl, 120 teszt) headless GNOME Shell alatt zöldek; teljes suite headless GNOME Shell alatt sikeres, coverage 78,7%. Megjegyzés: a helyi xdist futtatás a PyGObject warning szerializálása miatt belső hibával elhasalt, ezért a teljes suite sorosan futott; a CI továbbra is soros.
- **Következő lépés:** P0.2 (logging + hibaelnyelés), majd P0.3 hotspot-refaktorok; a mypy scope bővítése a P0.2 után `dictionaries`, `settings_io`, `backdrop_kde` modulokkal.

### P0.2 részletek (2026-12-29)

- **Logging infrastruktúra:** új `viboard/logging_setup.py` (`configure_logging()`, `best_effort()`, `VIBOARD_LOG_LEVEL`, default `INFO`, `LEVEL: message` formátum stderr-re); bekötve az `app.main()` belépési ponton. 35 modul használ modulonkénti `logging.getLogger(__name__)` loggert.
- **Print eltávolítás:** minden termelési `print()` lecserélve logger hívásra (warning/info/debug szintek); a CLI help/usage és a `pre_generation` JSON-lines stdout protokoll érintetlen. Ruff `T20` szabály és AST-alapú policy teszt védi a visszaregreszsziót.
- **Kivételkezelés:** a 45 csendes `except Exception: pass` megszűnt; minden széles `except Exception` handler naplóz (`exc_info=True`) vagy továbbdob, illetve a tray hibakezelő útvonala warningot naplóz. A burok nagy része debug szintű „Recovered from error in …” üzenetet kapott, a user-facing hibák warning/info szinten maradtak. Nincs csendes széles kivétel.
- **Tesztek:** új `tests/test_logging_setup.py` (idempotencia, env szint, fallback, `best_effort`, `NullInputBackend` caplog, print/silent-exception policy). Célzott érintett tesztek: 208 GUI/desktop/settings teszt headless GNOME Shell alatt zöld; a teljes suite headless GNOME Shell alatt sikeres, coverage 78,5% (a 78,0%-os küszöb teljesül).
- **Docs:** `docs/development.md` logging szakasz és `docs/troubleshooting.md` `VIBOARD_LOG_LEVEL=DEBUG` útmutató; `meson.build` tartalmazza az új modult; mypy scope 20 fájlra bővült a `logging_setup.py`-val.
- **Következő lépés:** P0.3 hotspot-refaktorok; a mypy scope bővítése `dictionaries`, `settings_io`, `backdrop_kde` modulokkal.

---

## Összegzés

A FORK óta a kód minősége összességében **nagyot javult** – architektúra, tesztelés, dokumentáció és típusosság terén egyaránt –, de a gyors növekedés miatt **új, koncentrált technikai adósság** keletkezett: monolitikus UI-controllerek, duplikált algoritmuslogika, széles és csendes hibaelnyelés, valamint hiányzó automatikus lint/typecheck/coverage kapuk. A legjobb hozam most a **P0 jellegű automatizált minőségkapuk + naplózás + hotspot-refaktor** lenne, mert ezek nélkül a jelenlegi fejlődési sebesség mellett a komplexitás és a rejtett hibák tovább fognak nőni.

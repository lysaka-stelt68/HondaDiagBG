# Готови open source решения за диагностика на Honda

Проверено на 29.12.2026 г. по публичните GitHub хранилища, release страници и README файлове на проектите.
HondaDiag BG не е свързана с тези проекти; изброени са като препоръка и източник на данни.

## Обобщение

| Проект | Лиценз | Език / платформи | Какво дава | Готов exe/инсталатор за Windows? |
|---|---|---|---|---|
| **Honda Diagnostic Suite** (`hondascan`) | GPL-3.0 | Rust; Windows, Linux, macOS | Пълна Honda диагностика: 182 системи, 36 000 Honda кода с описание, 25 833 живи сигнала, freeze frame, запис на пътувания, J2534/ELM327/M-VCI | Да — `hondascan-0.13.1-windows-x86_64.zip` (GUI `hondascan-gui.exe` + CLI) |
| **OBDium** | GPL-3.0 | Rust (Tauri); Windows, Linux, macOS | Модерен безплатен OBD-II скенер за ELM327: живи данни, графики, кодове | Да — `obdium_2.0.0_x64-setup.exe` / `.msi` |
| **python-OBD** | GPL-2.0 | Python | Библиотека за ELM327: OBD-II заявки, PID-ове, кодове, команден ред | Не (библиотека) |
| **openpilot / opendbc** | MIT | Python / C++ | Reverse-engineered CAN дефиниции за Honda; ADAS платформа, не е скенер | Не |
| **Honda HDS / i-HDS** (официален) | платен | Windows | Дилърска диагностика, програмиране, кодиране, калибриране | Да (абонамент + официален интерфейс) |

## 1. Honda Diagnostic Suite (hondascan) — препоръчано за максимална дълбочина

- Хранилище: <https://github.com/huhwhatbruh/HondaDiagnosticSuite> (GPL-3.0, Rust, активен проект, release v0.13.1 от 26.12.2026).
- Какво прави (по README на проекта):
  - открива модулите на автомобила по начина на дилърския HDS и ги разпознава по собствени правила; каталогизирани са **182 системи**;
  - **36 000 Honda кода** със собствените описания и помощ за ремонт (не само стандартните P-кодове), запомнени/чакащи/исторически кодове, freeze frame, готовност;
  - **25 833 дефиниции на живи сигнали** с оригиналните формули на Honda (напр. пропуски по цилиндри, корекции на горивото, ъгъл на разпределителния вал, състояние на CVT);
  - запис на пътувания, експорт JSON, сравнение със запазена база (health report), екран за представяне (0–60, спиране и др.);
  - собствен десктоп интерфейс на Qt/QML (`hondascan-gui.exe`) и команден ред (`hondascan.exe`).
- Хардуер: **ELM327**, **J2534** (GODIAG GD101 в J2534 режим, Tactrix OpenPort и др.; Windows изисква 64-битови J2534 DLL-и), **XHorse M-VCI** и клонинги, SocketCAN/slcan (Linux).
- Проверени автомобили (по README/wiki): 2015 Accord 2.4 CVT (пълно сканиране, кодове, живи данни, запис), 2017/2018 CR-V, 2018 Fit/Jazz, 2020 Accord Hybrid, 2013 Civic (ELM327 — двигател/EVPS), 2015 Fit JDM, 2021 Civic и др. Покритието зависи от модела, годината и адаптера; при част от колите ABS/EPS не отговарят или част от модулите отговарят само функционално.
- Ограничения (по документацията на проекта): Honda K-line (ISO 14230) и старият DIAG-H са налични само в изходния код и симулатора (не в готовия GUI); интерфейсът е на английски; `.exe` файловете не са подписани (SmartScreen предупреждава); за J2534 на Windows са нужни 64-битови драйвери.
- Изтегляне: <https://github.com/huhwhatbruh/HondaDiagnosticSuite/releases> (Windows x64 zip ≈ 56 MB; има и 32-битов CLI архив). В HondaDiag BG може да го изтеглите с един бутон от страница „Open source и помощ“.

## 2. OBDium — най-лесният готов OBD-II скенер

- Хранилище: <https://github.com/provrb/obdium> (GPL-3.0, Rust/Tauri, release 2.0.0 „Alterra“ от 19.12.2026).
- Безплатен офлайн OBD-II скенер за ELM327 (USB/Bluetooth/Wi-Fi): живи данни, графики, кодове за неизправности; готови инсталатори за Windows (`.exe`, `.msi`), Linux (AppImage/deb/rpm) и macOS (dmg).
- Фокус върху стандартния OBD-II (двигател, емисии). Не чете специфичните Honda модули (ABS/VSA, SRS, EPS, табло) и няма Honda-специфични живи сигнали.

## 3. python-OBD

- Хранилище: <https://github.com/obd-tools/python-OBD> (GPL-2.0).
- Python библиотека и прост команден ред за ELM327: OBD-II заявки, декодиране на PID-ове, кодове (речник с 2066 стандартни P/U кода). Не е готова програма за крайни потребители, но е добра основа за собствени инструменти.
- В HondaDiag BG от нея са взети стандартните SAE J2012 описания на кодове (`hd/data/obd_dtc.py`).

## 4. openpilot / opendbc

- Хранилища: <https://github.com/commaai/openpilot>, <https://github.com/commaai/opendbc> (MIT).
- Съдържат reverse-engineered CAN дефиниции за Honda (used за ADAS). Полезни са на разработчици, които искат да четат CAN шината, но не са диагностичен инструмент за сервиз.

## 5. Официалният Honda Diagnostic System (за сравнение)

- HDS / i-HDS е дилърският софтуер на Honda: платен абонамент, Windows, официален интерфейс (DST-i, i-HDS с J2534 VCI и др.). Може и програмиране, кодиране, калибриране и ръководени процедури.
- HondaDiag BG и hondascan не са HDS и не могат да програмират/кодират модули.

## Хардуер — какво да си купите

1. **ELM327 адаптер** — задължителен за HondaDiag BG и достатъчен за OBD-II + голяма част от Honda модулите по 29-битов CAN (приблизително 2008 г. нататък):
   - качествени: OBDLink EX (USB), OBDLink MX+ (Bluetooth), vLinker FS/YS/MC, Vgate iCar Pro;
   - евтини клонинги v1.5 / v2.1 — работят, но често са бавни, нестабилни или с ограничени AT команди; при проблем опитайте друг адаптер.
   - USB → COM порт; Bluetooth → чифтосване в Windows и COM порт (SPP); Wi-Fi → обикновено `192.168.0.10:35000`.
2. **J2534 интерфейс** (GODIAG GD101, Tactrix OpenPort 2.0, XHorse M-VCI и клонинги) — за по-бърза и надеждна работа и за Honda Diagnostic Suite; GD101 се поддържа в J2534 режим, M-VCI — през `mvci:` адаптера на hondascan. За бюджетни проекти GODIAG GD101 е популярен избор.
3. **По-стари Honda (преди ~2008, K-line / DIAG-H)**: ELM327 дава само стандартния OBD-II (двигател). За пълна диагностика на такива автомобили са нужни J2534/DIAG-H интерфейс и hondascan (или официален HDS).

## Какво е взето в HondaDiag BG

- `hd/data/honda_dtc.json.gz`, `hd/data/honda_systems.json`, `hd/data/honda_can_rules.py` — от базата `hondascan/data/hondascan.db` на huhwhatbruh/HondaDiagnosticSuite (GPL-3.0). Това са Honda описания на кодове, CAN адреси/DID правила за разпознаване на модули и дефинициите на PGM-FI сигналите в `hd/pgfi.py`.
- `hd/data/obd_dtc.py` — стандартните SAE описания от obd-tools/python-OBD (GPL-2.0).
- Всичко останало (ELM327 транспорт, OBD-II и UDS логика, симулатор, интерфейс, отчети, инсталатор) е написано за HondaDiag BG.

"""Страница „Open source и помощ“: готови решения, хардуер, ограничения, изтегляне на Honda Diagnostic Suite."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

import customtkinter as ctk

from ..paths import app_data_dir, downloads_dir
from . import theme as T

HDS_REPO = "https://github.com/huhwhatbruh/HondaDiagnosticSuite"
HDS_FIXED_URL = "https://github.com/huhwhatbruh/HondaDiagnosticSuite/releases/download/v0.13.1/hondascan-0.13.1-windows-x86_64.zip"
HDS_LATEST_API = "https://api.github.com/repos/huhwhatbruh/HondaDiagnosticSuite/releases/latest"


class AboutPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent", scrollbar_button_color=T.CARD3,
                         scrollbar_button_hover_color="#3A4252")
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self._downloading = False
        self._dl_result: dict | None = None
        self._build()

    # ------------------------------------------------------------- изграждане
    def _section(self, title: str, row: int) -> None:
        ctk.CTkLabel(self, text=title, font=T.fnt(16, "bold"), text_color=T.TEXT, anchor="w").grid(
            row=row, column=0, sticky="ew", pady=(18, 6))

    def _card(self, row: int) -> ctk.CTkFrame:
        c = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1, border_color=T.BORDER)
        c.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        c.grid_columnconfigure(0, weight=1)
        return c

    def _lines(self, parent, lines: list[str], padx: int = 18, pady_top: int = 0, wrap: int = 820) -> None:
        for i, line in enumerate(lines):
            ctk.CTkLabel(parent, text=("• " + line) if line else "", font=T.fnt(12), text_color="#C9D0DC", anchor="w",
                         justify="left", wraplength=wrap).grid(row=100 + i, column=0, sticky="ew", padx=padx,
                                                               pady=(pady_top if i == 0 else 2, 2))

    def _build(self) -> None:
        ctk.CTkLabel(self, text="ГОТОВИ OPEN SOURCE РЕШЕНИЯ ЗА ДИАГНОСТИКА НА HONDA", font=T.fnt(10, "bold"),
                     text_color=T.MUTED, anchor="w").grid(row=0, column=0, sticky="ew", pady=(0, 2))
        ctk.CTkLabel(self, text="Проверих какво съществува като безплатен и отворен код. Ето подредбата — първите две "
                                "са готови програми с инсталатор за Windows, които можете да използвате веднага.",
                     font=T.fnt(12), text_color="#C9D0DC", anchor="w", justify="left", wraplength=820).grid(
            row=1, column=0, sticky="ew", pady=(0, 4))

        # 1) Honda Diagnostic Suite
        c = self._card(2)
        head = ctk.CTkFrame(c, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        ctk.CTkLabel(head, text="1. Honda Diagnostic Suite (hondascan)", font=T.fnt(15, "bold"), text_color=T.TEXT).pack(
            side="left")
        ctk.CTkLabel(head, text="  GPL-3.0 • Rust • Windows / Linux / macOS", font=T.fnt(11),
                     text_color=T.MUTED).pack(side="left", pady=(3, 0))
        self._lines(c, [
            "Най-пълното безплатно решение за Honda: 182 каталогизирани системи, 36 000 Honda кода с описание и помощ за "
            "ремонта, 25 833 живи сигнала с оригиналните формули на Honda, freeze frame, запис на пътувания и собствен "
            "десктоп интерфейс (hondascan-gui.exe).",
            "Търси модулите по начина на дилърския HDS и работи с ELM327, J2534 (GODIAG GD101, Tactrix OpenPort), "
            "XHorse M-VCI и SocketCAN. Има архиви за Windows 10/11 (64-bit) и Linux.",
            "Проверен на реални автомобили (2015 Accord, 2017/2018 CR-V, 2018 Fit/Jazz, 2013 Civic, 2020 Accord Hybrid "
            "и др.); покритието зависи от модела, годината и адаптера. Изисква повече техническа подготовка, интерфейсът "
            "е на английски, а изпълнимите файлове не са подписани (SmartScreen може да предупреди).",
            "Препоръка: използвайте го заедно с тази програма, когато искате пълната база с Honda кодове, живи сигнали и "
            "поддръжка на J2534 интерфейси.",
        ])
        btnrow = ctk.CTkFrame(c, fg_color="transparent")
        btnrow.grid(row=200, column=0, sticky="ew", padx=18, pady=(8, 2))
        T.secondary_btn(btnrow, "Отвори GitHub", lambda: webbrowser.open(HDS_REPO), width=140, height=34).pack(
            side="left", padx=(0, 8))
        self.btn_dl = T.primary_btn(btnrow, "Изтегли Windows версия (64-bit)", self._start_download, width=270, height=34)
        self.btn_dl.pack(side="left", padx=(0, 8))
        self.btn_folder = T.secondary_btn(btnrow, "Отвори папката", self._open_folder, width=140, height=34)
        self.btn_folder.pack(side="left", padx=(0, 8))
        self.btn_run = T.secondary_btn(btnrow, "Стартирай hondascan-gui.exe", self._run_tool, width=200, height=34)
        self.btn_run.pack(side="left")
        for b in (self.btn_folder, self.btn_run):
            b.configure(state="disabled")
        dlrow = ctk.CTkFrame(c, fg_color="transparent")
        dlrow.grid(row=201, column=0, sticky="ew", padx=18, pady=(6, 14))
        self.progress = ctk.CTkProgressBar(dlrow, width=240, height=8, progress_color=T.ACCENT, fg_color=T.CARD3)
        self.progress.set(0)
        self.progress.pack(side="left", padx=(0, 10))
        self.lbl_dl = ctk.CTkLabel(dlrow, text="Изтеглянето става от официалния GitHub release и се проверява по SHA-256, "
                                               "когато е наличен.", font=T.fnt(11), text_color=T.MUTED, anchor="w")
        self.lbl_dl.pack(side="left", fill="x", expand=True)

        # 2) OBDium
        c = self._card(3)
        head = ctk.CTkFrame(c, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        ctk.CTkLabel(head, text="2. OBDium", font=T.fnt(15, "bold"), text_color=T.TEXT).pack(side="left")
        ctk.CTkLabel(head, text="  GPL-3.0 • Rust • Windows / Linux / macOS", font=T.fnt(11),
                     text_color=T.MUTED).pack(side="left", pady=(3, 0))
        self._lines(c, [
            "Модерен безплатен OBD-II скенер за ELM327 с жив интерфейс, графики и кодове; има готов инсталатор за Windows "
            "(.exe / .msi).",
            "Работи главно със стандартния OBD-II (двигател и емисии) и не чете специфичните Honda модули (ABS, SRS, EPS и др.).",
        ])
        b2 = ctk.CTkFrame(c, fg_color="transparent")
        b2.grid(row=200, column=0, sticky="ew", padx=18, pady=(8, 14))
        T.secondary_btn(b2, "Отвори GitHub", lambda: webbrowser.open("https://github.com/provrb/obdium"), width=140,
                        height=34).pack(side="left", padx=(0, 8))
        T.secondary_btn(b2, "Изтегляния (releases)", lambda: webbrowser.open("https://github.com/provrb/obdium/releases"),
                        width=170, height=34).pack(side="left")

        # 3) python-OBD и openpilot/opendbc
        c = self._card(4)
        ctk.CTkLabel(c, text="3. python-OBD  •  GPL-2.0 • Python", font=T.fnt(15, "bold"), text_color=T.TEXT, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        self._lines(c, [
            "Библиотека за ELM327: OBD-II заявки, декодиране на PID-ове, кодове. От нея са стандартните SAE описания "
            "на кодовете в тази програма. Има и прост команден ред.",
        ])
        b3 = ctk.CTkFrame(c, fg_color="transparent")
        b3.grid(row=200, column=0, sticky="ew", padx=18, pady=(8, 14))
        T.secondary_btn(b3, "Отвори GitHub", lambda: webbrowser.open("https://github.com/obd-tools/python-OBD"),
                        width=140, height=34).pack(side="left", padx=(0, 8))
        T.secondary_btn(b3, "openpilot / opendbc (MIT)", lambda: webbrowser.open("https://github.com/commaai/opendbc"),
                        width=190, height=34).pack(side="left")
        ctk.CTkLabel(c, text="openpilot / opendbc (MIT) — reverse-engineered CAN дефиниции за Honda; полезни за разработчици, "
                             "но не са диагностичен инструмент.", font=T.fnt(11), text_color=T.MUTED, anchor="w",
                     justify="left", wraplength=820).grid(row=201, column=0, sticky="ew", padx=18, pady=(0, 12))

        # 4) официален HDS
        c = self._card(5)
        ctk.CTkLabel(c, text="За сравнение: официалният Honda Diagnostic System (i-HDS / DST-i)", font=T.fnt(15, "bold"),
                     text_color=T.TEXT, anchor="w").grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        self._lines(c, [
            "Дилърският софтуер на Honda е платен, с абонамент, работи само на Windows и с официален интерфейс. Той може "
            "повече: програмиране, кодиране, калибриране, ръководени diagnostics стъпки. Тази програма не е HDS и не го замества.",
        ], pady_top=0)
        ctk.CTkFrame(c, fg_color="transparent", height=12).grid(row=201, column=0)

        # хардуер
        self._section("КАКВО ВИ ТРЯБВА (ХАРДУЕР)", 6)
        c = self._card(7)
        ctk.CTkLabel(c, text="", font=T.fnt(2)).grid(row=0, column=0, pady=(6, 0))
        self._lines(c, [
            "ELM327 адаптер: USB, Bluetooth (COM порт) или Wi-Fi (обикновено 192.168.0.10, порт 35000). За предпочитане "
            "качествен адаптер (OBDLink EX, vLinker FS/YS, Vgate iCar Pro); евтините клонинги работят, но често са бавни и нестабилни.",
            "Тази програма: свържете ELM327 в OBD-II буксата (под волана), включете контакта (ключ на ON, двигателят може да е "
            "в покой или на празен ход), изберете типа връзка вляво и натиснете „Свържи се“.",
            "За по-стари Honda (преди ~2008 г., K-line / DIAG-H) ELM327 дава само стандартния OBD-II (двигател). За пълна "
            "диагностика на такива автомобили и за максимална надеждност използвайте J2534 интерфейс (GODIAG GD101, "
            "Tactrix OpenPort 2.0) или XHorse M-VCI заедно с Honda Diagnostic Suite.",
        ])
        ctk.CTkFrame(c, fg_color="transparent", height=12).grid(row=201, column=0)

        # ограничения
        self._section("КАКВО ПРАВИ И КАКВО НЕ ПРАВИ HONDADIAG BG", 8)
        c = self._card(9)
        ctk.CTkLabel(c, text="", font=T.fnt(2)).grid(row=0, column=0, pady=(6, 0))
        self._lines(c, [
            "Прави: връзка през ELM327, VIN и данни от ECU, живи данни по стандартните OBD-II PID-ове с графика и CSV запис, "
            "OBD-II кодове (запомнени, чакащи, постоянни), freeze frame, готовност на мониторите, изчистване на OBD кодове, "
            "сканиране на Honda модулите по 29-битов CAN (UDS), идентификация, кодове и изчистване за всеки модул поотделно, "
            "експериментални живи данни от PGM-FI (DID 0x2610), отчет за печат.",
            "Не прави: програмиране, кодиране, адаптации, калибриране, управление на изпълнителни механизми, имобилайзер, "
            "ключове, четене на памет. Не е одобрена от Honda Motor Co. и не е свързана с нея.",
            "Ограничения: Honda модулите се достигат по 29-битов CAN през ELM327; при автомобили, които не отговарят на "
            "физическа адресация, програмата опитва функционална (0x18DB33F1). ABS/EPS често не отговарят на TesterPresent и "
            "се откриват чрез четене на DID 4000/4800. Honda PGM-FI живите данни са експериментални и зависят от модела. "
            "Използвайте програмата на своя отговорност и не изчиствайте кодове, преди да сте отстранили причината!",
        ])
        ctk.CTkFrame(c, fg_color="transparent", height=12).grid(row=201, column=0)

        # лиценз
        self._section("ЛИЦЕНЗ И БЛАГОДАРНОСТИ", 10)
        c = self._card(11)
        ctk.CTkLabel(c, text="", font=T.fnt(2)).grid(row=0, column=0, pady=(6, 0))
        self._lines(c, [
            "HondaDiag BG е свободен софтуер, разпространяван под GPL-3.0 (без гаранция).",
            "Данни: описания на Honda кодове, CAN адреси/DID правила и дефиниции на PGM-FI сигнали — от huhwhatbruh/"
            "HondaDiagnosticSuite (GPL-3.0, данните произхождат от Honda HDS); стандартни SAE описания — от obd-tools/python-OBD (GPL-2.0).",
            "Благодарности към авторите на тези проекти за труда им в името на правото на ремонт.",
        ])
        ctk.CTkFrame(c, fg_color="transparent", height=14).grid(row=201, column=0)

    # ------------------------------------------------------------- изтегляне
    def _start_download(self) -> None:
        if self._downloading:
            return
        self._downloading = True
        self.btn_dl.configure(state="disabled", text="Изтегляне…")
        self.btn_folder.configure(state="disabled")
        self.btn_run.configure(state="disabled")
        self.progress.set(0)
        self.lbl_dl.configure(text="Свързване с GitHub…", text_color=T.MUTED)
        self.app.run_bg(lambda: self._download_worker(lambda frac, text: self.app.post(self._dl_progress, frac, text)),
                        on_ok=self._dl_done, on_err=self._dl_failed)

    def _dl_progress(self, frac: float, text: str) -> None:
        self.progress.set(max(0.0, min(1.0, frac)))
        self.lbl_dl.configure(text=text, text_color=T.MUTED)

    def _dl_failed(self, exc: Exception) -> None:
        self._downloading = False
        self.btn_dl.configure(state="normal", text="Изтегли Windows версия (64-bit)")
        self.lbl_dl.configure(text=f"Грешка при изтеглянето: {str(exc)[:120]}", text_color=T.DANGER)
        self.app.show_error("Изтегляне на Honda Diagnostic Suite", exc)

    def _dl_done(self, res: dict) -> None:
        self._downloading = False
        self._dl_result = res
        self.btn_dl.configure(state="normal", text="Изтегли отново")
        self.btn_folder.configure(state="normal")
        if res.get("gui"):
            self.btn_run.configure(state="normal")
        self.progress.set(1.0)
        note = "SHA-256 потвърден" if res.get("verified") else ("SHA-256 не беше наличен" if res.get("verified") is None else "SHA-256 НЕ съвпада")
        self.lbl_dl.configure(text=f"Готово: {res['dir']}  •  {note}", text_color=T.OK if res.get("verified") is not False else T.DANGER)
        self.app.log(f"Honda Diagnostic Suite {res.get('version', '')} е изтеглен в {res['dir']} ({note})")
        if res.get("verified") is False:
            self.app.show_error("Проверка на файла", Exception("Контролната сума SHA-256 не съвпада - изтегленият файл може да е повреден. Опитайте отново или изтеглете ръчно от GitHub."))

    def _download_worker(self, progress_cb) -> dict:
        headers = {"User-Agent": "HondaDiagBG/1.0"}
        url, asset_name, version = HDS_FIXED_URL, HDS_FIXED_URL.rsplit("/", 1)[-1], "0.13.1"
        try:
            req = urllib.request.Request(HDS_LATEST_API, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
                rel = json.load(resp)
            for a in rel.get("assets", []):
                if str(a.get("name", "")).endswith("windows-x86_64.zip"):
                    url, asset_name, version = a["browser_download_url"], a["name"], rel.get("tag_name", "latest")
                    break
        except Exception:  # noqa: BLE001
            pass
        folder = downloads_dir()
        zip_path = folder / asset_name
        progress_cb(0.0, f"Изтегляне на {asset_name}…")
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp, open(zip_path, "wb") as fh:  # noqa: S310
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                frac = 0.85 * (done / total if total else 0.0)
                text = f"Изтегляне… {done / 1048576:.1f} MB" + (f" от {total / 1048576:.1f} MB" if total else "")
                progress_cb(frac, text)
        # SHA-256
        verified: bool | None = None
        try:
            with urllib.request.urlopen(urllib.request.Request(url + ".sha256", headers=headers), timeout=10) as resp:  # noqa: S310
                expected = resp.read().decode("utf-8", "replace").split()[0].lower()
            if len(expected) == 64:
                h = hashlib.sha256()
                with open(zip_path, "rb") as fh:
                    for block in iter(lambda: fh.read(1 << 20), b""):
                        h.update(block)
                verified = h.hexdigest().lower() == expected
        except Exception:  # noqa: BLE001
            verified = None
        if verified is False:
            raise RuntimeError("Контролната сума SHA-256 не съвпада.")
        progress_cb(0.88, "Разархивиране…")
        target = app_data_dir() / "addons" / f"hondascan-{version}"
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True, exist_ok=True)
        root = target.resolve()
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                dest = (target / info.filename).resolve()
                if root not in dest.parents and dest != root:
                    continue  # защита срещу изход извън папката
                zf.extract(info, target)
        gui = None
        for cand in target.rglob("hondascan-gui.exe"):
            gui = cand
            break
        progress_cb(1.0, "Готово.")
        home = str(gui.parent) if gui is not None else str(target)
        return {"dir": home, "gui": str(gui) if gui else None, "zip": str(zip_path),
                "verified": verified, "version": version}

    def _open_folder(self) -> None:
        res = self._dl_result
        path = res["dir"] if res else str(downloads_dir())
        try:
            os.startfile(path)  # noqa: S606
        except Exception as exc:  # noqa: BLE001
            self.app.show_error("Не мога да отворя папката", exc)

    def _run_tool(self) -> None:
        res = self._dl_result
        if not res or not res.get("gui"):
            return
        try:
            subprocess.Popen([res["gui"]], cwd=os.path.dirname(res["gui"]))  # noqa: S603
            self.app.log("Стартиран Honda Diagnostic Suite.")
        except Exception as exc:  # noqa: BLE001
            self.app.show_error("Не мога да стартирам hondascan-gui.exe", exc)

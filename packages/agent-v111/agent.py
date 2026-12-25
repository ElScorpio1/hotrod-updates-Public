#!/usr/bin/env python3
"""
HotRod Bridge Agent — otevreny, citelny Python, zadny skryty .exe.

Co tenhle program dela (a nic vic):
  1. Sleduje slozku  inbox/  vedle sebe a cte z ni soubor tasks.json.
  2. Vykona POUZE ukoly z pevneho whitelistu (viz ALLOWED_TASK_TYPES nize).
     Neumi spustit libovolny prikaz z tasks.json — zadny shell, zadne
     "spust, co ti reknu". Neznamy typ ukolu = odmitnuto.
  3. Cte a zapisuje POUZE uvnitr slozky projektu (project/) a vysledky
     zapisuje do results/. Cesty ven (../, absolutni cesty mimo projekt)
     jsou odmitnuty.
  4. Sit: ve vychozim stavu zadna. Jen kdyz Jan v config.json vyplni
     update_manifest_url + update_allowed_host (jeho souhlas), agent
     pravidelne stahuje manifest a balicek z teto jedine https adresy,
     overi SHA-256 otisk a vybalí do inbox jen tasks.json (a pevny
     skript materialu). Balicek muze jit i delene (v109, Jan 25.12.2026
     povolil delene doruceni, protoze uloziste celek odmitlo HTTP 413):
     manifest pole package_parts = seznam {url, sha256, size} casti,
     ktere se stahnou streamovane v poradi, kazda cast i slozeny celek
     se overi SHA-256 (celek = manifest sha256) a teprve pak se
     instaluje; pri jakekoli chybe se docasny soubor smaze a nic se
     neinstaluje. Bez package_parts plati puvodni package_url.
     Manifest muze navic nest car_repair_script
     (a agent_script): agent novy skript stahne z tehoz povoleneho
     hostu, overi SHA-256 z manifestu, zalohuje stary, atomicky
     prepise compute/blender_car_repair.py (pripadne agent.py a sam
     se restartuje). Zadny pevny otisk opravneho skriptu v agentovi
     neni, takze nova verze uz nevyzaduje Janovu instalaci.
     Nic neposila ven, neotevira zadny port.
     Vypnuti: smazat adresu z configu, STOP.txt, nebo zavrit okno.
  5. Nema pristup k heslum, prohlizeci, e-mailu ani jinym slozkam.
     Soubory typu .env, *.key, credentials* odmita cist i zapisovat.
  6. Vse, co udela, zapise do logs/agent.log a do results/<id>.json.
  7. Jan ho muze kdykoli vypnout: Ctrl+C, zavrit okno, vytvorit soubor
     STOP.txt vedle agenta, nebo celou slozku smazat. Nic se neinstaluje
     do systemu, nic se nespousti samo po startu Windows.
  8. Jedina vyjimka schvalena Janem 2026-12-21: ukol unreal_python
     spusti JEDEN pevny skript inbox/hotrod_generate_materials.py
     (vytvori master PBR materialy a naimportuje textury). Cesta je
     pevna, obsah musi sedet s otiskem SHA-256 nize, z tasks.json se
     nebere zadny prikaz ani argument skriptu. Pri chybe se dalsi
     ukoly nespousti (zadny screenshot ze stareho buildu).
  9. Vypocetni rozsireni schvalene Janem 2026-12-21: ukoly
     ping_compute, blender_render, blender_car_repair, image_to_3d
     a install_compute.
     Pracuji jen ve slozce compute/ (compute/inbox -> compute/results),
     spousti jen pevne skripty z compute/ overene otiskem SHA-256
     a pevny prikaz nvidia-smi. Zadny volny prikaz z tasks.json.
     Agent sam nic neinstaluje: instalace bezi jen ulohou
     install_compute, kterou Jan schvali, nebo rucne Janem.
     Vypnuti vypoctu: "compute_enabled": false v config.json.

Pouziti:
  python agent.py --init     # vytvori slozky a ukazkovou konfiguraci
  python agent.py --once     # zpracuje tasks.json jednou a skonci
  python agent.py --watch    # sleduje inbox a zpracovava nove ukoly

Jen standardni knihovna Pythonu 3.11+, zadne balicky k instalaci.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Bezpecnostni pravidla — tohle je srdce whitelistu. Cokoli mimo ne, agent
# odmitne, i kdyby to v tasks.json bylo napsane.
# ---------------------------------------------------------------------------

ALLOWED_TASK_TYPES = {
    "ping",               # jen odpovi, ze agent zije + zakladni info
    "write_files",        # zapise soubory s kodem do projektu
    "read_file",          # precte textovy soubor z projektu
    "list_files",         # vypise soubory v projektu
    "godot_import",       # Godot: import assetu (headless)
    "godot_export",       # Godot: export hry pro Windows
    "godot_run",          # Godot: spusteni hry (okno na Janove PC, screenshot)
    "unreal_build",       # Unreal: BuildCookRun pres RunUAT (pevne parametry)
    "unreal_compile",     # Unreal: kompilace C++ projektu (UnrealBuildTool)
    "unreal_run",         # Unreal: spusteni hry v editoru + screenshot
    "unreal_python",      # JEN pevny skript na materialy (viz nize)
    "run_game",           # spusteni sestavene hry z projektu (s timeoutem)
    "screenshot_desktop", # snimek obrazovky (jen Windows, pevny skript)
    "ping_compute",       # GPU/VRAM/disk/Blender - jen cteni, pevny prikaz
    "blender_render",     # pevny Blender skript: GLB/OBJ -> PNG rendery
    "blender_car_repair", # pevny Blender skript: oprava auta GLB -> GLB + rendery
    "image_to_3d",        # pevny skript: fotky z compute/inbox -> GLB
    "install_compute",    # JEN se schvalenim Jana: pevny instalacni skript
    "video_frames",       # ffmpeg pevne: video z compute/inbox -> snimky
    "meshroom",           # Meshroom pevne: snimky -> mesh + textura
    "write_compute_input", # base64 vstup (GLB/OBJ/fotka) jen do compute/inbox
    "local_ai",           # dotaz na lokalni Qwen pres Ollamu (localhost:11434)
    "ollama_pull_model",  # JEN se schvalenim Jana: stahne pevny model qwen3-coder:30b
}
# Vsimnete si, co tu NENI: zadny "shell", zadny "command", zadne mazani,
# zadne stahovani z internetu, zadny pristup mimo slozku projektu.

ALLOWED_WRITE_EXTENSIONS = {
    ".gd", ".tscn", ".tres", ".godot", ".cfg", ".ini", ".json", ".md",
    ".txt", ".cs", ".cpp", ".h", ".hpp", ".uproject", ".uplugin",
    ".import", ".shader", ".glsl", ".py", ".tsv", ".csv",
}
ALLOWED_READ_EXTENSIONS = ALLOWED_WRITE_EXTENSIONS | {".log", ".xml", ".csv"}

# Nazvy souboru, ktere agent nikdy necte ani nezapisuje (tajemstvi).
DENIED_NAME_PATTERNS = [
    re.compile(r"^\.env", re.IGNORECASE),
    re.compile(r"credential", re.IGNORECASE),
    re.compile(r"secret", re.IGNORECASE),
    re.compile(r"password", re.IGNORECASE),
    re.compile(r"\.(key|pem|pfx|p12|keystore)$", re.IGNORECASE),
    re.compile(r"^id_rsa", re.IGNORECASE),
]

TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Pevny generujici skript schvaleny Janem. Agent ho spusti jen tehdy,
# kdyz jeho SHA-256 presne sedi s timhle otiskem. Zmeneny nebo jiny
# skript = odmitnuto. Zadna cesta ani argument z tasks.json.
FIXED_MATERIAL_SCRIPT = "hotrod_generate_materials.py"
FIXED_MATERIAL_SCRIPT_SHA256 = "d0039baca751afd2438ac1692b628438a42aac038e262f33182fcc7ac3991b80"
MATERIALS_OK_MARKER = "HOTROD_MATERIALS_OK"
PRESET_RE = re.compile(r"^[A-Za-z0-9 _-]{1,64}$")

MAX_FILES_PER_TASK = 200
# v108 (Jan 25.12.2026: limit agenta presne 1 000 MB).
# Definice jednotky: MB = 1 000 000 B (desetinna, stejne jako
# balicek.py), takze 1 000 MB = presne 1 000 000 000 B.
# Balicky dal drzi mechanismus 50-100 MB (balicek.py/fronta/brana),
# tohle je jen strop agenta.
MB = 1_000_000
MAX_FILE_BYTES = 1000 * MB                # presne 1 000 MB na jeden soubor
MAX_TOTAL_WRITE_BYTES = 4000 * MB         # 4 000 MB na ukol (4x soubor)
MAX_READ_BYTES = 512 * 1024
MAX_LIST_ENTRIES = 1000
MAX_TIMEOUT_SECONDS = 3600
MAX_RUN_SECONDS = 300

DEFAULT_CONFIG = {
    "project_dir": "project",
    "godot_path": "",        # napr. C:\\Godot\\Godot_v4.3-stable_win64.exe
    "unreal_run_uat": "",    # ...\\Engine\\Build\\BatchFiles\\RunUAT.bat
    "unreal_editor_path": "",  # ...\\Engine\\Binaries\\Win64\\UnrealEditor.exe
    "unreal_build_tool": "",   # ...\\Engine\\Binaries\\DotNET\\UnrealBuildTool\\UnrealBuildTool.exe
    "poll_seconds": 5,
    "max_output_chars": 20000,
    # Automaticke aktualizace (jen se souhlasem Jana, viz NAVRH-AUTO-AKTUALIZACE.md).
    # Vychozi je Janem schvaleny manifest; prazdna hodnota v configu
    # znamena pouzit tuto vychozi adresu (ne vypnuto), aby prepsani
    # configu aktualizace potichu nevypnulo.
    "update_manifest_url": "https://raw.githubusercontent.com/ElScorpio1/hotrod-updates-Public/main/manifest.json",
    "update_allowed_host": "raw.githubusercontent.com",
    "update_poll_seconds": 10,
    # Vypocetni rozsireni (compute/). Prazdny blender_path = hleda se
    # compute/blender/blender.exe, pak PATH.
    "compute_enabled": True,
    "blender_path": "",
    "ffmpeg_path": "",    # prazdne = compute/ffmpeg/bin, pak PATH
    "meshroom_path": "",  # prazdne = compute/meshroom, pak PATH
    # Nahrani vysledku na GitHub (volitelne). Prazdny token = vypnuto.
    # Token nikdy neposilej do chatu a nikdy se nezapisuje do logu.
    "github_token": "",
    "github_results_repo": "",
}

# --- Vypocetni rozsireni: pevne skripty v compute/, overene otiskem. ---
# Vyjimka: blender_car_repair.py NEMA pevny otisk. Jeho nove verze
# chodi manifestem (car_repair_script.url + sha256), agent je overi
# otiskem z manifestu, zalohuje a atomicky prepise sam. Pevny otisk
# tady driv blokoval kazdou novou verzi a Jan musel porad instalovat.
COMPUTE_SCRIPTS = {
    "blender_render.py":
        "522b8833eb654c89ec5bb7e6f01af7f7778d5dad0ef00b67e92985736e53dd8c",
    "run_image_to_3d.py":
        "ac976bf0de4c963d406456284a4ec61408261f419226af6b93b7ab12e39a6690",
    "install_compute.py":
        "7e814cfe52f03f618eaa0d292e93972269f565a8515bca6661835ebf9d276855",
}
COMPUTE_INPUT_EXTENSIONS = {".glb", ".gltf", ".obj"}
COMPUTE_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
COMPUTE_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
MAX_COMPUTE_INPUT_BYTES = 1000 * MB  # v108: vstup vypoctu take do 1 000 MB
COMPUTE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

MAX_PACKAGE_BYTES = 2000 * MB  # v108: strop stazeneho balicku; 2 000 MB, aby
# se do tasks.json vesel i cely 1 000 MB soubor vcetne JSON escapovani.
# Balicek se stahuje streamovane na disk (ne cely do RAM), viz
# _fetch_package_to_file. Pozor: tasks.json se pri zpracovani parsuje
# jako JSON do RAM, takze inline obsah blizici se 1 000 MB potrebuje
# nekolik GB volne RAM; stazeni a zapis souboru samy streamuji.
MAX_PACKAGE_PARTS = 1024  # v109: strop poctu casti deleneho balicku
# v109: 64 KiB by na seznam casti (url+sha256+size) nemuselo stacit;
# manifest dal chodi jen z pinovaneho repozitare, strop zustava pevny.
MAX_MANIFEST_BYTES = 1024 * 1024
# v111 (Jan 26.12.2026: GitHub vysledek/konektor limit na 100 MB):
# agentuv vlastni limit uploadu vysledku na GitHub 16 MiB -> presne
# 100 MB (100 000 000 B, MB=1 000 000 B jako balicek.py). Konektor
# Muse (snapshot push 16 MiB) timhle zmenit nelze; GitHub server
# muze velky soubor pres Contents API odmitnout, pak agent chybu
# zaloguje a zkusi znovu po dalsim ukolu, nic se netvrdi jako nahrane.
MAX_RESULT_UPLOAD_BYTES = 100 * MB
MAX_SCRIPT_BYTES = 2 * 1024 * 1024     # strop auto-update skriptu
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
# Z balicku se do inbox smi vybalit jen tyhle soubory, nic jineho.
ALLOWED_PACKAGE_FILES = {"tasks.json", FIXED_MATERIAL_SCRIPT}


class TaskError(Exception):
    """Ukol byl odmitnut nebo selhal — duvod jde do vysledku i logu."""


# ---------------------------------------------------------------------------
# Pomocne funkce
# ---------------------------------------------------------------------------

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_denied_name(name: str) -> bool:
    return any(p.search(name) for p in DENIED_NAME_PATTERNS)


def safe_join(base: Path, relative: str) -> Path:
    """
    Spoji base + relativni cestu a overi, ze vysledek zustava uvnitr base.
    Odmita absolutni cesty, '..' a utek pres symlinky. Tohle je pojistka,
    diky ktere agent nemuze sahnout mimo slozku projektu.
    """
    if not isinstance(relative, str) or not relative.strip():
        raise TaskError("Prazdna cesta.")
    rel = relative.replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise TaskError(f"Absolutni cesta neni povolena: {relative}")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise TaskError(f"Cesta s '..' neni povolena: {relative}")
    base_resolved = base.resolve()
    target = (base_resolved / Path(*parts)).resolve() if parts else base_resolved
    if target != base_resolved and base_resolved not in target.parents:
        raise TaskError(f"Cesta vede mimo povolenou slozku: {relative}")
    return target


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


STREAM_CHUNK_BYTES = 1024 * 1024  # v107: streamovani po 1 MiB kusech


def sha256_file(path: Path) -> str:
    """SHA-256 souboru streamovane z disku, ne cely soubor do RAM
    (v107: tasks.json muze mit az MAX_PACKAGE_BYTES)."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(STREAM_CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    # Zacatek 1/3 + konec 2/3: chyby (LNK1104, Live Coding) byvaji na
    # konci dlouheho logu a rozpoznani opakovani je nesmi ztratit.
    head = limit // 3
    tail = limit - head
    return (text[:head]
            + f"\n... [zkraceno, celkem {len(text)} znaku] ...\n"
            + text[-tail:])


def compile_retry_reason(text: str) -> str | None:
    """Duvod cekat a opakovat compile, nebo None = selhat hned.

    Opakuje se jen kdyz kompilaci blokuje otevreny editor/hra u Jana:
    Live Coding, nebo linker nemuze prepsat DLL drzenou jinym procesem
    (LNK1104 / 'being used by another process' / link error 9001,
    v105/v106 24.12.). Jine chyby (chyba kodu, MSB3073, samotne
    'cannot open file', samotne 9001 bez link kontextu) vraci None.
    """
    low = (text or "").lower()
    if "live coding is active" in low:
        return "Live Coding aktivni (editor/hra otevrena)"
    if "lnk1104" in low:
        return "LNK1104 (linker nemuze otevrit soubor, DLL drzi editor)"
    if "being used by another process" in low:
        return "soubor drzi jiny proces (being used by another process)"
    if re.search(r"\blink(?:er)?\b[^\n]{0,80}?\b9001\b(?![\d\\/])", low):
        return "link error 9001 (linker skoncil kodem 9001)"
    return None


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class BridgeAgent:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.inbox = self.root / "inbox"
        self.results = self.root / "results"
        self.artifacts = self.results / "artifacts"
        self.logs = self.root / "logs"
        self.compute = self.root / "compute"
        self.compute_inbox = self.compute / "inbox"
        self.compute_results = self.compute / "results"
        self._console_lock = threading.Lock()
        self._dots_active = False
        self._dots_label = ""
        self.config = self._load_config()
        self.project = safe_join(self.root, self.config.get("project_dir", "project"))
        self.state_path = self.root / "state.json"
        self.state = self._load_state()

    # -- konfigurace a stav -------------------------------------------------

    def _load_config(self) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        cfg_path = self.root / "config.json"
        if cfg_path.is_file():
            try:
                loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update({k: v for k, v in loaded.items() if k in DEFAULT_CONFIG})
            except (OSError, json.JSONDecodeError) as exc:
                self.log(f"config.json nelze precist ({exc}), pouzivam vychozi.")
        return cfg

    def _load_state(self) -> dict:
        if self.state_path.is_file():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("processed"), list):
                    return data
            except (OSError, json.JSONDecodeError):
                pass
        return {"processed": []}

    def _save_state(self) -> None:
        atomic_write_text(self.state_path, json.dumps(self.state, indent=2))

    # -- logovani: vse, co agent udela, je videt ----------------------------

    def _clear_dots_locked(self) -> None:
        """Smaze radek s teckami. Volat jen s drzenym _console_lock."""
        if self._dots_active:
            print("\r" + " " * (len(self._dots_label) + 5) + "\r",
                  end="", flush=True)

    def log(self, message: str) -> None:
        line = f"[{now_iso()}] {message}"
        with self._console_lock:
            self._clear_dots_locked()
            print(line, flush=True)
        try:
            self.logs.mkdir(parents=True, exist_ok=True)
            with (self.logs / "agent.log").open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass  # log nesmi shodit agenta; konzole to ukazuje tak jako tak

    def _animate_dots(self, stop: threading.Event, label: str) -> None:
        frames = (".  ", ".. ", "...")
        index = 0
        while not stop.is_set():
            with self._console_lock:
                if self._dots_active and self._dots_label == label:
                    print(f"\r{label} {frames[index]}", end="", flush=True)
            index = (index + 1) % len(frames)
            stop.wait(0.4)

    @contextlib.contextmanager
    def working_dots(self, label: str):
        """Animovane tri tecky v konzoli, dokud agent skutecne pracuje.

        Tecky jsou jen na obrazovce, do agent.log se nezapisuji. Kdyz
        agent ceka na ukol, tecky nejsou videt.
        """
        if self._dots_active:
            yield
            return
        stop = threading.Event()
        with self._console_lock:
            self._dots_active = True
            self._dots_label = label
        thread = threading.Thread(
            target=self._animate_dots, args=(stop, label), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()
            with self._console_lock:
                self._clear_dots_locked()
                self._dots_active = False
                self._dots_label = ""

    # -- inicializace ---------------------------------------------------------

    def init_layout(self) -> None:
        for folder in (self.inbox, self.results, self.artifacts, self.logs,
                       self.project, self.compute_inbox, self.compute_results):
            folder.mkdir(parents=True, exist_ok=True)
        cfg_path = self.root / "config.json"
        if not cfg_path.exists():
            atomic_write_text(cfg_path, json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
            self.log("Vytvoren config.json — dopln do nej cestu ke Godotu / Unrealu.")
        example = self.inbox / "tasks.example.json"
        if not example.exists():
            atomic_write_text(example, json.dumps(
                {"tasks": [{"id": "ping-1", "type": "ping", "args": {}}]},
                indent=2) + "\n")
        self.log(f"Slozky pripraveny v {self.root}")

    # -- spusteni prikazu: vzdy seznam argumentu, nikdy shell ----------------

    def run_command(self, argv: list[str], timeout: int,
                    cwd: Path | None = None,
                    extra_env: dict | None = None) -> dict:
        """
        Spousti POUZE prikazy, ktere sestavil sam agent z whitelistu vyse.
        shell=False znamena, ze zadny text z tasks.json se nikdy nestane
        prikazem pro prikazovy radek.
        """
        timeout = max(1, min(int(timeout), MAX_TIMEOUT_SECONDS))
        self.log(f"Spoustim: {' '.join(argv)} (timeout {timeout}s)")
        env = dict(os.environ)
        if extra_env:
            env.update(extra_env)
        try:
            proc = subprocess.run(
                argv, shell=False, cwd=str(cwd or self.project),
                capture_output=True, text=True, errors="replace",
                timeout=timeout, env=env,
            )
            limit = int(self.config.get("max_output_chars", 20000))
            return {
                "exit_code": proc.returncode,
                "stdout": truncate(proc.stdout or "", limit),
                "stderr": truncate(proc.stderr or "", limit),
            }
        except subprocess.TimeoutExpired as exc:
            limit = int(self.config.get("max_output_chars", 20000))
            return {
                "exit_code": None,
                "timed_out": True,
                "stdout": truncate(exc.stdout or "", limit) if isinstance(exc.stdout, str) else "",
                "stderr": f"Prekrocen timeout {timeout}s, proces byl ukoncen.",
            }
        except OSError as exc:
            raise TaskError(f"Prikaz nelze spustit: {exc}") from exc

    def godot_exe(self) -> str:
        path = str(self.config.get("godot_path", "")).strip()
        if not path:
            raise TaskError("V config.json chybi godot_path (cesta ke Godot .exe).")
        if not Path(path).is_file():
            raise TaskError(f"Godot nenalezen na ceste z config.json: {path}")
        return path

    # -- jednotlive typy ukolu (whitelist) -----------------------------------

    def task_ping(self, args: dict) -> dict:
        godot = str(self.config.get("godot_path", "")).strip()
        return {
            "agent": "hotrod-bridge",
            "agent_version": "v111-vysledky-100mb",
            "max_result_upload_bytes": MAX_RESULT_UPLOAD_BYTES,
            "package_parts_supported": True,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_total_write_bytes": MAX_TOTAL_WRITE_BYTES,
            "max_package_bytes": MAX_PACKAGE_BYTES,
            "max_compute_input_bytes": MAX_COMPUTE_INPUT_BYTES,
            "platform": platform.platform(),
            "python": platform.python_version(),
            "project_dir": str(self.project),
            "godot_configured": bool(godot) and Path(godot).is_file(),
            "unreal_configured": bool(str(self.config.get("unreal_editor_path", "")).strip())
                and Path(str(self.config.get("unreal_editor_path", ""))).is_file(),
        }

    def task_write_files(self, args: dict) -> dict:
        files = args.get("files")
        if not isinstance(files, list) or not files:
            raise TaskError("write_files potrebuje neprazdny seznam args.files.")
        if len(files) > MAX_FILES_PER_TASK:
            raise TaskError(f"Prilis mnoho souboru (max {MAX_FILES_PER_TASK}).")
        written, total = [], 0
        for entry in files:
            if not isinstance(entry, dict):
                raise TaskError("Kazdy soubor musi byt objekt {path, content|source}.")
            rel = entry.get("path", "")
            target = safe_join(self.project, rel)
            if target.suffix.lower() not in ALLOWED_WRITE_EXTENSIONS:
                raise TaskError(f"Nepovolena pripona souboru: {rel}")
            if is_denied_name(target.name):
                raise TaskError(f"Tenhle nazev souboru agent nezapisuje: {rel}")
            # v107: zapis streamovane do tmp souboru, limity se hlidaji
            # prubezne a cil se prepise az po uspesnem dokonceni celeho
            # souboru. Drive se cely soubor drzel v RAM (read_bytes /
            # content.encode), u 1 000 MB limitu by to byla druha kopie
            # vedle JSON payloadu. Inline content uz v RAM je (parsuje
            # se z tasks.json), ale zadna dalsi cela kopie nevznika.
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(target.suffix + ".tmp")
            digest = hashlib.sha256()
            size = 0

            def emit(chunk: bytes) -> None:
                nonlocal size
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise TaskError(
                        f"Soubor je prilis velky (max {MAX_FILE_BYTES} B "
                        f"= 1 000 MB): {rel}")
                if total + size > MAX_TOTAL_WRITE_BYTES:
                    raise TaskError(
                        "Ukol zapisuje prilis mnoho dat "
                        f"(max {MAX_TOTAL_WRITE_BYTES} B = 4 000 MB).")
                digest.update(chunk)
                fh.write(chunk)

            try:
                with tmp.open("wb") as fh:
                    if "content" in entry:
                        content = entry["content"]
                        if not isinstance(content, str):
                            raise TaskError(f"content musi byt text: {rel}")
                        import codecs
                        encoder = codecs.getincrementalencoder("utf-8")()
                        step = 1024 * 1024
                        for start in range(0, len(content), step):
                            emit(encoder.encode(
                                content[start:start + step]))
                        emit(encoder.encode("", final=True))
                    elif "source" in entry:
                        # Zdroj smi byt jen uvnitr inbox/ (soucast balicku).
                        source = safe_join(self.inbox, str(entry["source"]))
                        if not source.is_file():
                            raise TaskError(
                                f"Zdrojovy soubor v inbox chybi: {entry['source']}")
                        if source.stat().st_size > MAX_FILE_BYTES:
                            raise TaskError(
                                f"Soubor je prilis velky "
                                f"(max {MAX_FILE_BYTES} B = 1 000 MB): {rel}")
                        with source.open("rb") as src:
                            while True:
                                chunk = src.read(STREAM_CHUNK_BYTES)
                                if not chunk:
                                    break
                                emit(chunk)
                    else:
                        raise TaskError(
                            f"Souboru chybi content i source: {rel}")
            except BaseException:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
            tmp.replace(target)
            total += size
            written.append({"path": rel, "bytes": size,
                            "sha256": digest.hexdigest()[:16]})
            self.log(f"Zapsan soubor do projektu: {rel} ({size} B)")
        return {"written": written}

    def task_read_file(self, args: dict) -> dict:
        rel = str(args.get("path", ""))
        target = safe_join(self.project, rel)
        if target.suffix.lower() not in ALLOWED_READ_EXTENSIONS:
            raise TaskError(f"Nepovolena pripona pro cteni: {rel}")
        if is_denied_name(target.name):
            raise TaskError(f"Tenhle soubor agent necte: {rel}")
        if not target.is_file():
            raise TaskError(f"Soubor v projektu neexistuje: {rel}")
        if target.stat().st_size > MAX_READ_BYTES:
            raise TaskError(f"Soubor je prilis velky pro cteni (max 512 KB): {rel}")
        return {"path": rel, "content": target.read_text(encoding="utf-8", errors="replace")}

    def task_list_files(self, args: dict) -> dict:
        rel = str(args.get("path", "."))
        base = safe_join(self.project, rel)
        if not base.is_dir():
            raise TaskError(f"Slozka v projektu neexistuje: {rel}")
        entries = []
        for path in sorted(base.rglob("*")):
            if len(entries) >= MAX_LIST_ENTRIES:
                break
            if path.is_file() and not is_denied_name(path.name):
                entries.append({
                    "path": str(path.relative_to(self.project)).replace("\\", "/"),
                    "bytes": path.stat().st_size,
                })
        return {"files": entries, "count": len(entries)}

    def task_godot_import(self, args: dict) -> dict:
        return self.run_command(
            [self.godot_exe(), "--headless", "--path", str(self.project), "--import"],
            timeout=int(args.get("timeout_seconds", 600)))

    def task_godot_export(self, args: dict) -> dict:
        preset = str(args.get("preset", "Windows Desktop"))
        if not PRESET_RE.match(preset):
            raise TaskError(f"Nepovoleny nazev exportniho presetu: {preset}")
        output = safe_join(self.project, str(args.get("output", "build/HotRod.exe")))
        if output.suffix.lower() != ".exe":
            raise TaskError("Export musi koncit na .exe a byt uvnitr projektu.")
        output.parent.mkdir(parents=True, exist_ok=True)
        result = self.run_command(
            [self.godot_exe(), "--headless", "--path", str(self.project),
             "--export-release", preset, str(output)],
            timeout=int(args.get("timeout_seconds", 1200)))
        result["output"] = str(output.relative_to(self.project)).replace("\\", "/")
        result["output_exists"] = output.is_file()
        if output.is_file():
            result["output_bytes"] = output.stat().st_size
        return result

    def task_godot_run(self, args: dict) -> dict:
        """
        Spusti hru v okne na Janove PC (pouzije jeho grafiku). Hra muze
        podporovat konvenci: --bridge-screenshot=<cesta> a
        --bridge-quit-after=<sekundy>. Screenshot skonci v results/artifacts.
        """
        seconds = max(1, min(int(args.get("seconds", 10)), MAX_RUN_SECONDS))
        argv = [self.godot_exe(), "--path", str(self.project), "--",
                f"--bridge-quit-after={seconds}"]
        artifacts = []
        shot_name = str(args.get("screenshot", "")).strip()
        if shot_name:
            shot = safe_join(self.artifacts, shot_name)
            if shot.suffix.lower() != ".png":
                raise TaskError("Screenshot musi byt .png v results/artifacts.")
            shot.parent.mkdir(parents=True, exist_ok=True)
            argv.append(f"--bridge-screenshot={shot}")
            artifacts.append(str(shot.relative_to(self.root)).replace("\\", "/"))
        result = self.run_command(argv, timeout=seconds + 60)
        result["artifacts"] = artifacts
        result["screenshot_exists"] = bool(artifacts) and (self.root / artifacts[0]).is_file()
        return result

    def task_unreal_build(self, args: dict) -> dict:
        run_uat = str(self.config.get("unreal_run_uat", "")).strip()
        if not run_uat or not Path(run_uat).is_file():
            raise TaskError("V config.json chybi platna cesta unreal_run_uat.")
        uproject = safe_join(self.project, str(args.get("uproject", "")))
        if uproject.suffix.lower() != ".uproject" or not uproject.is_file():
            raise TaskError("uproject musi byt existujici .uproject uvnitr projektu.")
        configuration = str(args.get("configuration", "Development"))
        if configuration not in ("Development", "Shipping"):
            raise TaskError("configuration smi byt jen Development nebo Shipping.")
        archive_dir = self.artifacts / "unreal"
        archive_dir.mkdir(parents=True, exist_ok=True)
        # Pevne parametry BuildCookRun; z tasks.json se bere jen overeny
        # .uproject a konfigurace z vyctu vyse. Zadne volne prepinace.
        argv = [run_uat, "BuildCookRun",
                f"-project={uproject}", "-noP4", "-platform=Win64",
                f"-clientconfig={configuration}", "-cook", "-build",
                "-stage", "-pak", "-archive",
                f"-archivedirectory={archive_dir}"]
        if platform.system() == "Windows":
            argv = ["cmd.exe", "/c"] + argv
        result = self.run_command(argv, timeout=int(args.get("timeout_seconds", 3600)))
        result["archive_dir"] = str(archive_dir.relative_to(self.root)).replace("\\", "/")
        return result


    def _uproject(self, args: dict) -> Path:
        uproject = safe_join(self.project, str(args.get("uproject", "HotRod.uproject")))
        if uproject.suffix.lower() != ".uproject" or not uproject.is_file():
            raise TaskError("uproject musi byt existujici .uproject uvnitr projektu.")
        return uproject

    def task_unreal_compile(self, args: dict) -> dict:
        """Kompilace C++ kodu hry. Pevne parametry, zadne volne prepinace."""
        ubt = str(self.config.get("unreal_build_tool", "")).strip()
        if not ubt or not Path(ubt).is_file():
            raise TaskError("V config.json chybi platna cesta unreal_build_tool.")
        uproject = self._uproject(args)
        target = str(args.get("target", "HotRodEditor"))
        if target not in ("HotRodEditor", "HotRod"):
            raise TaskError("target smi byt jen HotRodEditor nebo HotRod.")
        configuration = str(args.get("configuration", "Development"))
        if configuration not in ("Development", "Shipping"):
            raise TaskError("configuration smi byt jen Development nebo Shipping.")
        argv = [ubt, target, "Win64", configuration,
                f"-Project={uproject}", "-WaitMutex", "-FromMsBuild"]
        # Live Coding i zamcena DLL (otevreny editor/hra u Jana) nejsou
        # chyba kodu: UBT skonci exit 6 "Unable to build while Live
        # Coding is active", pripadne LINK fatal LNK1104, protoze
        # UnrealEditor.exe drzi UnrealEditor-HotRod.dll (v105/v106
        # 24.12. takhle padl cely balicek). Compile ceka a opakuje,
        # max 90 min, kazdy pokus loguje; ostatni chyby dal selhavaji
        # okamzite. Rozpoznani: compile_retry_reason (stdout+stderr).
        # Solar konzultovan s celym ZADANI.md (24.12.).
        deadline = time.monotonic() + 90 * 60
        pokus = 0
        duvod = None
        while True:
            pokus += 1
            result = self.run_command(
                argv, timeout=int(args.get("timeout_seconds", 3600)))
            if result.get("exit_code") == 0:
                break
            out = ((result.get("stdout") or "")
                   + "\n" + (result.get("stderr") or ""))
            duvod = compile_retry_reason(out)
            if duvod is None:
                break
            if time.monotonic() >= deadline:
                break
            self.log(f"compile: {duvod}, pokus {pokus}, cekam 30 s "
                     f"a opakuji (limit 90 min).")
            time.sleep(30)
        result["compile_pokusy"] = pokus
        if duvod is not None:
            result["compile_duvod_opakovani"] = duvod
        if result.get("exit_code") != 0:
            tail = ((result.get("stdout") or "")
                    + "\n" + (result.get("stderr") or ""))[-3000:]
            raise TaskError(
                f"Kompilace SELHALA (exit {result.get('exit_code')}). "
                "Dalsi ukoly se nespousti, zadny screenshot ze stareho "
                f"buildu. Konec logu:\n{tail}")
        # Pojistka proti staremu buildu: DLL musi byt novejsi nez
        # nejnovější zdrojovy soubor. Kdyz editor bezi a DLL drzi,
        # kompilace bud selze, nebo DLL zustane stara -> tady stop.
        dll = (self.project / "Binaries" / "Win64" /
               "UnrealEditor-HotRod.dll")
        if dll.is_file():
            newest_src = 0.0
            for src in (self.project / "Source").rglob("*"):
                if src.suffix.lower() in (".cpp", ".h", ".cs"):
                    newest_src = max(newest_src, src.stat().st_mtime)
            if dll.stat().st_mtime < newest_src:
                raise TaskError(
                    "Kompilace hlasila uspech, ale DLL je starsi nez "
                    "zdrojovy kod = stary build (pravdepodobne bezi "
                    "Unreal Editor a drzi DLL). Zavri editor a pust "
                    "balicek znovu. Screenshot se nespousti.")
            result["dll_mtime"] = dll.stat().st_mtime
        return result

    def task_unreal_run(self, args: dict) -> dict:
        """
        Spusti hru primo z Unreal editoru na Janove grafice (RTX) a necha
        hru ulozit screenshot do results/artifacts. Hra podporuje konvenci
        -BridgeScreenshot=<cesta> -BridgeQuitAfter=<sekundy> (viz HotRodGameMode).
        """
        editor = str(self.config.get("unreal_editor_path", "")).strip()
        if not editor or not Path(editor).is_file():
            raise TaskError("V config.json chybi platna cesta unreal_editor_path.")
        uproject = self._uproject(args)
        seconds = max(3, min(int(args.get("seconds", 15)), MAX_RUN_SECONDS))
        argv = [editor, str(uproject), "-game", "-windowed",
                "-ResX=1600", "-ResY=900", f"-BridgeQuitAfter={seconds}"]
        artifacts = []
        shot_name = str(args.get("screenshot", "unreal.png")).strip()
        if shot_name:
            shot = safe_join(self.artifacts, shot_name)
            if shot.suffix.lower() != ".png":
                raise TaskError("Screenshot musi byt .png v results/artifacts.")
            shot.parent.mkdir(parents=True, exist_ok=True)
            if shot.is_file():
                shot.unlink()  # stary screenshot nesmi projit jako novy
            argv.append(f"-BridgeScreenshot={shot}")
            artifacts.append(str(shot.relative_to(self.root)).replace("\\", "/"))
        result = self.run_command(argv, timeout=seconds + 180)
        result["artifacts"] = artifacts
        result["screenshot_exists"] = bool(artifacts) and (self.root / artifacts[0]).is_file()
        if result.get("exit_code") != 0:
            raise TaskError(
                f"Spusteni hry selhalo (exit {result.get('exit_code')}).")
        if artifacts and not result["screenshot_exists"]:
            raise TaskError(
                "Hra bezela, ale screenshot nevznikl. "
                "Stary soubor byl predem smazan, takze zadny stary "
                "obrazek se jako novy neposle.")
        return result

    def task_unreal_python(self, args: dict) -> dict:
        """
        JEDINY pevny skript schvaleny Janem 2026-12-21: vytvori master
        PBR materialy a naimportuje textury. Cesta je pevna
        (inbox/hotrod_generate_materials.py), obsah musi sedet s
        otiskem SHA-256 v kodu agenta. Z tasks.json se nebere zadny
        prikaz, cesta ani argument skriptu. Plny log do results.
        """
        if set(args) - {"timeout_seconds"}:
            raise TaskError(
                "unreal_python nebere zadne argumenty z tasks.json "
                "(jen timeout_seconds). Skript i cesta jsou pevne.")
        script = self.inbox / FIXED_MATERIAL_SCRIPT
        if not script.is_file():
            raise TaskError(f"Pevny skript chybi: inbox/{FIXED_MATERIAL_SCRIPT}")
        digest = hashlib.sha256(script.read_bytes()).hexdigest()
        if digest != FIXED_MATERIAL_SCRIPT_SHA256:
            raise TaskError(
                "Otisk skriptu nesedi s otiskem schvalenym v agentovi. "
                f"Ocekavano {FIXED_MATERIAL_SCRIPT_SHA256}, nalezeno "
                f"{digest}. Skript se NESPousti.")
        editor = str(self.config.get("unreal_editor_path", "")).strip()
        if not editor or not Path(editor).is_file():
            raise TaskError("V config.json chybi platna cesta unreal_editor_path.")
        editor_cmd = Path(editor).with_name("UnrealEditor-Cmd.exe")
        if platform.system() == "Windows" and not editor_cmd.is_file():
            raise TaskError(f"Vedle editoru chybi {editor_cmd.name}.")
        uproject = self.project / "HotRod.uproject"
        if not uproject.is_file():
            raise TaskError("project/HotRod.uproject neexistuje.")
        self.artifacts.mkdir(parents=True, exist_ok=True)
        log_path = self.artifacts / "model-4-materialy.log"
        if log_path.is_file():
            log_path.unlink()
        argv = [str(editor_cmd), str(uproject), "-run=pythonscript",
                f'-script="{script}"', "-unattended", "-nopause",
                "-nosplash", "-stdout", f"-abslog={log_path}"]
        timeout = max(60, min(int(args.get("timeout_seconds", 900)), 3600))
        result = self.run_command(argv, timeout=timeout)
        result["script_sha256"] = digest
        result["log"] = str(log_path.relative_to(self.root)).replace("\\", "/")
        log_text = ""
        if log_path.is_file():
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
        result["log_tail"] = log_text[-4000:]
        if result.get("exit_code") != 0:
            raise TaskError(
                f"Generovani materialu SELHALO (exit "
                f"{result.get('exit_code')}). Log: {result['log']}\n"
                + log_text[-3000:])
        if MATERIALS_OK_MARKER not in log_text and \
                MATERIALS_OK_MARKER not in (result.get("stdout") or ""):
            raise TaskError(
                "Skript skoncil bez znacky HOTROD_MATERIALS_OK = "
                f"materialy nejsou hotove. Log: {result['log']}\n"
                + log_text[-3000:])
        # Pojistka MAT 0/6: OK znacka nestaci, assety musi byt na disku.
        mat_dir = self.project / "Content" / "HotRod" / "Materials"
        tex_dir = self.project / "Content" / "HotRod" / "Textures"
        mats = sorted(mat_dir.glob("*.uasset")) if mat_dir.is_dir() else []
        texs = sorted(tex_dir.glob("*.uasset")) if tex_dir.is_dir() else []
        result["material_assets"] = [m.name for m in mats]
        result["texture_assets"] = len(texs)
        if len(mats) < 6 or len(texs) < 21:
            raise TaskError(
                f"Materialy na disku chybi: {len(mats)}/6 materialu, "
                f"{len(texs)}/21 textur v project/Content/HotRod. "
                f"Log: {result['log']}\n" + log_text[-3000:])
        return result

    def task_run_game(self, args: dict) -> dict:
        rel = str(args.get("executable", ""))
        exe = safe_join(self.project, rel)
        if not exe.is_file():
            raise TaskError(f"Hra v projektu neexistuje: {rel}")
        if platform.system() == "Windows" and exe.suffix.lower() != ".exe":
            raise TaskError("Spoustet lze jen .exe uvnitr projektu.")
        seconds = max(1, min(int(args.get("seconds", 15)), MAX_RUN_SECONDS))
        # Bez argumentu z tasks.json — hra se spousti tak, jak je.
        return self.run_command([str(exe)], timeout=seconds)

    def task_screenshot_desktop(self, args: dict) -> dict:
        if platform.system() != "Windows":
            raise TaskError("screenshot_desktop funguje jen na Windows.")
        shot = safe_join(self.artifacts, str(args.get("name", "desktop.png")))
        if shot.suffix.lower() != ".png":
            raise TaskError("Screenshot musi byt .png v results/artifacts.")
        shot.parent.mkdir(parents=True, exist_ok=True)
        # Pevny skript napsany tady v kodu; cesta jde pres promennou prostredi,
        # ne jako text do prikazu, takze ji nejde zneuzit k injekci prikazu.
        script = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
            "$g=[System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
            "$bmp.Save($env:BRIDGE_SCREENSHOT_PATH); $g.Dispose(); $bmp.Dispose()"
        )
        result = self.run_command(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            timeout=60, extra_env={"BRIDGE_SCREENSHOT_PATH": str(shot)})
        result["artifacts"] = [str(shot.relative_to(self.root)).replace("\\", "/")]
        result["screenshot_exists"] = shot.is_file()
        return result


    # -- vypocetni rozsireni (compute/) -------------------------------------
    # Pevne ulohy schvalene Janem 2026-12-21. Vstup jen z compute/inbox,
    # vystup jen do compute/results, skripty pevne a overene otiskem.
    # Zadny prikaz, cesta ani argument mimo overene hodnoty nize.

    def _compute_enabled(self) -> None:
        if not self.config.get("compute_enabled", True):
            raise TaskError(
                "Vypocty jsou vypnute (compute_enabled=false v config.json).")

    def _compute_script(self, name: str) -> Path:
        script = self.compute / name
        if not script.is_file():
            raise TaskError(f"Pevny skript chybi: compute/{name}. "
                            "Zkopiruj celou slozku compute z balicku.")
        if name == "blender_car_repair.py":
            # Bez pevneho otisku: verze chodi manifestem a overuje se
            # SHA-256 z manifestu pri stazeni (viz _apply_script_update).
            return script
        digest = hashlib.sha256(script.read_bytes()).hexdigest()
        if digest != COMPUTE_SCRIPTS[name]:
            raise TaskError(
                f"Otisk skriptu compute/{name} nesedi s otiskem v agentovi "
                f"({digest}). Skript se NESPousti.")
        return script

    def _compute_input(self, name, extensions) -> Path:
        """Vstupni soubor: jen proste jmeno souboru v compute/inbox."""
        if not isinstance(name, str) or not COMPUTE_NAME_RE.match(name) \
                or "/" in name or "\\" in name or ".." in name:
            raise TaskError(f"Nepovolene jmeno vstupniho souboru: {name!r}. "
                            "Jen jmeno souboru bez cesty, v compute/inbox.")
        path = safe_join(self.compute_inbox, name)
        if path.suffix.lower() not in extensions:
            raise TaskError(f"Nepovolena pripona vstupu: {name} "
                            f"(povolene: {sorted(extensions)}).")
        if is_denied_name(path.name):
            raise TaskError(f"Tenhle soubor agent necte: {name}")
        if not path.is_file():
            raise TaskError(f"Vstup v compute/inbox chybi: {name}")
        if path.stat().st_size > MAX_COMPUTE_INPUT_BYTES:
            raise TaskError(f"Vstup je prilis velky: {name}")
        return path

    def _blender_exe(self) -> str | None:
        configured = str(self.config.get("blender_path", "")).strip()
        candidates = [configured] if configured else []
        candidates += [str(self.compute / "blender" / "blender.exe"),
                       str(self.compute / "blender" / "blender")]
        for cand in candidates:
            if cand and Path(cand).is_file():
                return cand
        return shutil.which("blender")

    def task_ping_compute(self, args: dict) -> dict:
        self._compute_enabled()
        if set(args) - {"timeout_seconds"}:
            raise TaskError("ping_compute nebere argumenty (jen timeout).")
        gpu = None
        nvidia = shutil.which("nvidia-smi")
        if nvidia:
            # Pevny prikaz, zadne hodnoty z tasks.json.
            res = self.run_command(
                [nvidia, "--query-gpu=name,memory.total,memory.free,"
                 "driver_version", "--format=csv,noheader"],
                timeout=30, cwd=self.compute)
            if res.get("exit_code") == 0:
                gpu = (res.get("stdout") or "").strip()
        usage = shutil.disk_usage(self.root)
        blender = self._blender_exe()
        return {
            "compute_enabled": True,
            "gpu": gpu or "nvidia-smi nenalezen nebo GPU neodpovida",
            "disk_free_gb": round(usage.free / 1e9, 1),
            "disk_total_gb": round(usage.total / 1e9, 1),
            "blender": blender or "nenalezen (compute/blender, config, PATH)",
            "ffmpeg": self._tool_exe("ffmpeg_path", "ffmpeg/bin/ffmpeg.exe",
                                     "ffmpeg") or "nenalezen",
            "meshroom": self._tool_exe("meshroom_path",
                                       "meshroom/meshroom_batch.exe",
                                       "meshroom_batch") or "nenalezen",
            "blender_car_repair": (
                "ok sha256 " + hashlib.sha256(
                    (self.compute / "blender_car_repair.py")
                    .read_bytes()).hexdigest()
                if (self.compute / "blender_car_repair.py").is_file()
                else "chybi compute/blender_car_repair.py"),
            "ai_installed": (self.compute / "Hunyuan3D-2").is_dir()
                and (self.compute / "venv").is_dir(),
            "compute_inbox": str(self.compute_inbox),
            "compute_results": str(self.compute_results),
            "python": platform.python_version(),
            "platform": platform.platform(),
        }

    def task_local_ai(self, args: dict) -> dict:
        """Dotaz na Janovu lokalni AI (Qwen 14B pres Ollamu na tomto PC).
        Pevna adresa localhost:11434, zadne prikazy, jen text dotazu tam
        a text odpovedi zpet. Model se vybere z /api/tags: qwen*14b*,
        jinak prvni qwen*."""
        self._compute_enabled()
        if set(args) - {"prompt", "timeout_seconds"}:
            raise TaskError("local_ai bere jen args.prompt a timeout.")
        prompt = args.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip() \
                or len(prompt) > 20000:
            raise TaskError("local_ai: prompt musi byt text 1-20000 znaku.")
        try:
            timeout = int(args.get("timeout_seconds", 600))
        except (TypeError, ValueError):
            raise TaskError("local_ai: timeout_seconds musi byt cislo.")
        timeout = max(10, min(timeout, MAX_TIMEOUT_SECONDS))
        base = "http://127.0.0.1:11434"
        try:
            with urllib.request.urlopen(base + "/api/tags", timeout=15) as r:
                tags = json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            raise TaskError(
                f"Ollama na localhost:11434 neodpovida ({exc}). "
                "Je Ollama spustena?")
        names = [str(m.get("name", "")) for m in tags.get("models", [])]
        model = next((n for n in names
                      if n.lower().startswith("qwen3-coder")), None) \
            or next((n for n in names
                     if "qwen" in n.lower() and "14b" in n.lower()), None) \
            or next((n for n in names if "qwen" in n.lower()), None)
        if not model:
            raise TaskError(
                f"V Ollame neni zadny qwen model. Nainstalovane: {names}")
        body = json.dumps({"model": model, "prompt": prompt,
                           "stream": False}).encode("utf-8")
        req = urllib.request.Request(
            base + "/api/generate", data=body,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            raise TaskError(f"Ollama generate selhalo ({exc}).")
        self.log(f"local_ai: model {model}, dotaz {len(prompt)} znaku, "
                 f"odpoved {len(str(data.get('response', '')))} znaku")
        return {"model": model, "response": data.get("response", ""),
                "eval_count": data.get("eval_count"),
                "total_duration_ns": data.get("total_duration")}

    def task_ollama_pull_model(self, args: dict) -> dict:
        """Stahne JEDEN pevny model qwen3-coder:30b do Ollamy.
        Jen se schvalenim Jana. Z tasks.json se nebere zadny nazev
        modelu ani prikaz, jen timeout."""
        self._compute_enabled()
        if set(args) - {"timeout_seconds"}:
            raise TaskError("ollama_pull_model bere jen timeout.")
        try:
            timeout = int(args.get("timeout_seconds", 3600))
        except (TypeError, ValueError):
            raise TaskError("ollama_pull_model: timeout_seconds musi byt cislo.")
        timeout = max(60, min(timeout, MAX_TIMEOUT_SECONDS))
        base = "http://127.0.0.1:11434"
        model = "qwen3-coder:30b"
        body = json.dumps({"model": model, "stream": False}).encode("utf-8")
        req = urllib.request.Request(
            base + "/api/pull", data=body,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            raise TaskError(f"Ollama pull selhalo ({exc}).")
        if str(data.get("status", "")).lower() != "success":
            raise TaskError(f"Ollama pull neskoncilo success: {data}")
        try:
            with urllib.request.urlopen(base + "/api/tags", timeout=15) as r:
                tags = json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            raise TaskError(f"Ollama tags po pull selhalo ({exc}).")
        names = [str(m.get("name", "")) for m in tags.get("models", [])]
        if model not in names:
            raise TaskError(f"Model {model} po pull v Ollame chybi: {names}")
        self.log(f"ollama_pull_model: {model} stazen, modely {names}")
        return {"model": model, "status": "success", "installed": names}

    def task_write_compute_input(self, args: dict) -> dict:
        """Zapise jeden vstupni soubor z balicku (base64) do compute/inbox.
        Jen povolene pripony modelu/fotek, jen proste jmeno, overeni SHA-256."""
        self._compute_enabled()
        if set(args) - {"name", "content_base64", "sha256"}:
            raise TaskError("write_compute_input bere jen name, content_base64, sha256.")
        name = args.get("name")
        exts = COMPUTE_INPUT_EXTENSIONS | COMPUTE_IMAGE_EXTENSIONS
        if not isinstance(name, str) or not COMPUTE_NAME_RE.match(name) \
                or Path(name).suffix.lower() not in exts:
            raise TaskError(f"Nepovolene jmeno vstupu: {name!r}")
        import base64
        try:
            data = base64.b64decode(str(args.get("content_base64", "")), validate=True)
        except Exception:
            raise TaskError("content_base64 neni platne base64.")
        if not data or len(data) > MAX_COMPUTE_INPUT_BYTES:
            raise TaskError("Vstup je prazdny nebo prilis velky.")
        digest = hashlib.sha256(data).hexdigest()
        if args.get("sha256") and str(args["sha256"]).lower() != digest:
            raise TaskError("SHA-256 vstupu nesedi, nezapisuji.")
        self.compute_inbox.mkdir(parents=True, exist_ok=True)
        target = safe_join(self.compute_inbox, name)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        self.log(f"Zapsan vstup do compute/inbox: {name} ({len(data)} B)")
        return {"written": f"compute/inbox/{name}", "bytes": len(data), "sha256": digest}

    def task_blender_render(self, args: dict) -> dict:
        self._compute_enabled()
        if set(args) - {"input", "timeout_seconds"}:
            raise TaskError("blender_render bere jen args.input a timeout.")
        src = self._compute_input(args.get("input"), COMPUTE_INPUT_EXTENSIONS)
        blender = self._blender_exe()
        if not blender:
            raise TaskError(
                "Blender nenalezen. Bud ho nainstaluj ulohou install_compute "
                "(schvaluje Jan), nebo nastav blender_path v config.json.")
        script = self._compute_script("blender_render.py")
        self.compute_results.mkdir(parents=True, exist_ok=True)
        stem = src.stem
        for view in ("zepredu", "zboku", "zezadu"):
            old = self.compute_results / f"{stem}-{view}.png"
            if old.is_file():
                old.unlink()  # stary render nesmi projit jako novy
        result = self.run_command(
            [blender, "-b", "--python", str(script), "--",
             str(src), str(self.compute_results), stem],
            timeout=int(args.get("timeout_seconds", 900)),
            cwd=self.compute)
        renders = [f"compute/results/{stem}-{v}.png"
                   for v in ("zepredu", "zboku", "zezadu")
                   if (self.compute_results / f"{stem}-{v}.png").is_file()]
        result["renders"] = renders
        if result.get("exit_code") != 0 or len(renders) != 3:
            raise TaskError(
                f"Blender render selhal (exit {result.get('exit_code')}, "
                f"renderu {len(renders)}/3). Konec logu:\n"
                + (result.get("stdout") or "")[-2000:])
        return result

    def task_blender_car_repair(self, args: dict) -> dict:
        """Oprava auta v Blenderu na Janove PC (RTX): skript
        compute/blender_car_repair.py (verze z manifestu, overena
        SHA-256 pri stazeni, bez pevneho otisku v agentovi), stejne jako
        blender_render. Z tasks.json se bere jen overene jmeno GLB
        v compute/inbox, druh auta z pevneho vyctu a timeout.
        Zadny volny skript, prikaz ani cesta. Vstup se nemeni.
        Vystup: compute/results/<jmeno>-opravene.glb + 3 rendery."""
        self._compute_enabled()
        if set(args) - {"input", "kind", "timeout_seconds"}:
            raise TaskError(
                "blender_car_repair bere jen args.input, args.kind a timeout.")
        kind = args.get("kind")
        if kind not in ("1000mb", "1100mb", "mbx"):
            raise TaskError(
                "blender_car_repair: kind smi byt jen 1000mb, 1100mb "
                f"nebo mbx, ne {kind!r}.")
        if args.get("input") == "1000mb-orig.glb":
            whole = self.compute_inbox / "1000mb-orig.glb"
            if not whole.is_file():
                parts = [self.compute_inbox / f"1000mb-orig-{i}.glb"
                         for i in range(1, 21)]
                if not all(x.is_file() for x in parts):
                    raise TaskError("Chybi casti vstupu 1000mb-orig-1..20.glb.")
                data = b"".join(x.read_bytes() for x in parts)
                digest = hashlib.sha256(data).hexdigest()
                if digest != ("0bd832b3d715c5b8ce288e228fc78a3200076d0460"
                              "bd3cd1c5a5a88cf46ad497"):
                    raise TaskError("SHA-256 slozeneho vstupu nesedi.")
                whole.write_bytes(data)
                self.log(f"Slozen vstup 1000mb-orig.glb ({len(data)} B).")
        src = self._compute_input(args.get("input"), {".glb"})
        blender = self._blender_exe()
        if not blender:
            raise TaskError(
                "Blender nenalezen. Bud ho nainstaluj ulohou install_compute "
                "(schvaluje Jan), nebo nastav blender_path v config.json.")
        script = self._compute_script("blender_car_repair.py")
        self.compute_results.mkdir(parents=True, exist_ok=True)
        stem = src.stem
        out = self.compute_results / f"{stem}-opravene.glb"
        renders = [self.compute_results / f"{stem}-opravene-{v}.png"
                   for v in ("predni", "bok", "zadni")]
        for old in [out] + renders:
            if old.is_file():
                old.unlink()  # stary vystup nesmi projit jako novy
        try:
            timeout = int(args.get("timeout_seconds", 1800))
        except (TypeError, ValueError):
            raise TaskError("blender_car_repair: timeout_seconds musi byt cislo.")
        timeout = max(60, min(timeout, MAX_TIMEOUT_SECONDS))
        result = self.run_command(
            [blender, "-b", "--python", str(script), "--",
             str(src), str(out),
             str(self.compute_results / f"{stem}-opravene"), kind],
            timeout=timeout, cwd=self.compute)
        done_renders = [f"compute/results/{r.name}" for r in renders
                        if r.is_file()]
        result["kind"] = kind
        result["model"] = f"compute/results/{out.name}"
        result["model_exists"] = out.is_file()
        if out.is_file():
            result["model_bytes"] = out.stat().st_size
            result["model_sha256"] = hashlib.sha256(
                out.read_bytes()).hexdigest()
        result["renders"] = done_renders
        # stdout se zkracuje na max_output_chars, znacka na konci
        # logu se do nej nemusi vejit: rozhoduje exit 0 + GLB + 3 rendery.
        if result.get("exit_code") != 0 or not out.is_file() \
                or len(done_renders) != 3:
            raise TaskError(
                f"Blender oprava auta selhala (exit {result.get('exit_code')}, "
                f"GLB {'ano' if out.is_file() else 'chybi'}, "
                f"renderu {len(done_renders)}/3). Konec logu:\n"
                + ((result.get("stdout") or "")
                   + (result.get("stderr") or ""))[-2000:])
        return result

    def task_image_to_3d(self, args: dict) -> dict:
        self._compute_enabled()
        allowed = {"front", "left", "back", "right", "output",
                   "timeout_seconds"}
        if set(args) - allowed:
            raise TaskError(f"image_to_3d bere jen {sorted(allowed)}.")
        if not (self.compute / "Hunyuan3D-2").is_dir() \
                or not (self.compute / "venv").is_dir():
            raise TaskError(
                "AI neni nainstalovana (chybi compute/Hunyuan3D-2 nebo "
                "compute/venv). Agent sam nic neinstaluje: nejdriv musi "
                "Jan schvalit ulohu install_compute, nebo spustit "
                "compute/install_compute.py rucne.")
        script = self._compute_script("run_image_to_3d.py")
        venv_python = self.compute / "venv" / (
            "Scripts/python.exe" if platform.system() == "Windows"
            else "bin/python")
        if not venv_python.is_file():
            raise TaskError("compute/venv existuje, ale chybi v nem python.")
        argv = [str(venv_python), str(script)]
        for key in ("front", "left", "back", "right"):
            if args.get(key):
                img = self._compute_input(args[key], COMPUTE_IMAGE_EXTENSIONS)
                argv += [f"--{key}", str(img)]
        if not args.get("front"):
            raise TaskError("image_to_3d potrebuje aspon args.front (fotku).")
        out_name = str(args.get("output", "model.glb"))
        if not COMPUTE_NAME_RE.match(out_name) \
                or not out_name.lower().endswith(".glb") or ".." in out_name:
            raise TaskError(f"Nepovolene jmeno vystupu: {out_name!r} "
                            "(jen jmeno.glb, bez cesty).")
        self.compute_results.mkdir(parents=True, exist_ok=True)
        out = self.compute_results / out_name
        if out.is_file():
            out.unlink()
        argv += ["--out", str(out)]
        result = self.run_command(
            argv, timeout=int(args.get("timeout_seconds", 3600)),
            cwd=self.compute)
        result["model"] = f"compute/results/{out_name}"
        result["model_exists"] = out.is_file()
        if out.is_file():
            result["model_bytes"] = out.stat().st_size
        if result.get("exit_code") != 0 or not out.is_file():
            raise TaskError(
                f"image_to_3d selhalo (exit {result.get('exit_code')}). "
                "Konec logu:\n" + ((result.get("stdout") or "")
                + (result.get("stderr") or ""))[-2000:])
        return result

    def task_install_compute(self, args: dict) -> dict:
        """
        Instalace vypocetnich nastroju. Tuhle ulohu smi poslat jen se
        schvalenim Jana; spousti JEDEN pevny skript compute/install_compute.py
        overeny otiskem. Co presne stahuje, je napsane v tom skriptu a
        v NAVOD.md. Zadny argument z tasks.json krome timeoutu a dry_run.
        """
        self._compute_enabled()
        if set(args) - {"timeout_seconds", "dry_run"}:
            raise TaskError("install_compute bere jen timeout a dry_run.")
        script = self._compute_script("install_compute.py")
        argv = [sys.executable, str(script)]
        if args.get("dry_run"):
            argv.append("--dry-run")
        result = self.run_command(
            argv, timeout=int(args.get("timeout_seconds", 3600)),
            cwd=self.compute)
        if result.get("exit_code") != 0:
            raise TaskError(
                f"Instalace selhala (exit {result.get('exit_code')}). "
                "Konec logu:\n" + ((result.get("stdout") or "")
                + (result.get("stderr") or ""))[-3000:])
        return result


    def _tool_exe(self, config_key: str, compute_rel: str,
                  path_name: str) -> str | None:
        configured = str(self.config.get(config_key, "")).strip()
        if configured and Path(configured).is_file():
            return configured
        local = self.compute / compute_rel
        if local.is_file():
            return str(local)
        return shutil.which(path_name)

    def task_video_frames(self, args: dict) -> dict:
        """
        Snimky z videa, ktere dal Jan do compute/inbox. Agent zadne video
        nestahuje. ffmpeg bezi s pevnymi parametry; z tasks.json se bere
        jen overene jmeno souboru, fps z vyctu a strop poctu snimku.
        Vystup: compute/results/<jmeno>-frames/frame-0001.jpg ...
        """
        self._compute_enabled()
        if set(args) - {"input", "fps", "max_frames", "timeout_seconds"}:
            raise TaskError("video_frames bere jen input, fps, max_frames, "
                            "timeout.")
        src = self._compute_input(args.get("input"), COMPUTE_VIDEO_EXTENSIONS)
        fps = args.get("fps", 2)
        if fps not in (1, 2, 5):
            raise TaskError("fps smi byt jen 1, 2 nebo 5.")
        max_frames = args.get("max_frames", 300)
        if not isinstance(max_frames, int) or not 10 <= max_frames <= 600:
            raise TaskError("max_frames smi byt cele cislo 10 az 600.")
        ffmpeg = self._tool_exe("ffmpeg_path", "ffmpeg/bin/ffmpeg.exe",
                                "ffmpeg")
        if not ffmpeg:
            raise TaskError(
                "ffmpeg nenalezen. Nainstaluje ho uloha install_compute "
                "(schvaluje Jan), nebo nastav ffmpeg_path v config.json.")
        out_dir = self.compute_results / f"{src.stem}-frames"
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob("frame-*.jpg"):
            old.unlink()  # stare snimky nesmi projit jako nove
        result = self.run_command(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(src),
             "-vf", f"fps={fps},scale='min(1920,iw)':-2",
             "-frames:v", str(max_frames), "-q:v", "2",
             str(out_dir / "frame-%04d.jpg")],
            timeout=int(args.get("timeout_seconds", 1800)),
            cwd=self.compute)
        frames = sorted(out_dir.glob("frame-*.jpg"))
        result["frames_dir"] = f"compute/results/{src.stem}-frames"
        result["frames"] = len(frames)
        if result.get("exit_code") != 0 or len(frames) < 10:
            raise TaskError(
                f"Vytazeni snimku selhalo (exit {result.get('exit_code')}, "
                f"snimku {len(frames)}). Je video v poradku a dost dlouhe? "
                "Konec logu:\n" + (result.get("stderr") or "")[-1500:])
        return result

    def task_meshroom(self, args: dict) -> dict:
        """
        Fotogrammetrie Meshroomem: slozka snimku (z video_frames v
        compute/results, nebo vlastni fotky v compute/inbox) -> mesh a
        textura v compute/results/<jmeno>-meshroom/. Pevny prikaz
        meshroom_batch, zadne volne parametry z tasks.json.
        """
        self._compute_enabled()
        if set(args) - {"frames", "timeout_seconds"}:
            raise TaskError("meshroom bere jen args.frames a timeout.")
        name = args.get("frames")
        if not isinstance(name, str) or not COMPUTE_NAME_RE.match(name) \
                or "/" in name or "\\" in name or ".." in name:
            raise TaskError(f"Nepovolene jmeno slozky snimku: {name!r}. "
                            "Jen jmeno slozky, bez cesty.")
        frames_dir = None
        for base in (self.compute_results, self.compute_inbox):
            cand = safe_join(base, name)
            if cand.is_dir():
                frames_dir = cand
                break
        if frames_dir is None:
            raise TaskError(f"Slozka snimku chybi: {name} "
                            "(hleda se v compute/results i compute/inbox).")
        images = [p for p in frames_dir.iterdir()
                  if p.is_file()
                  and p.suffix.lower() in COMPUTE_IMAGE_EXTENSIONS]
        if len(images) < 10:
            raise TaskError(f"Ve slozce je jen {len(images)} obrazku, "
                            "Meshroom potrebuje aspon 10 (lepe 50+).")
        meshroom = self._tool_exe("meshroom_path",
                                  "meshroom/meshroom_batch.exe",
                                  "meshroom_batch")
        if not meshroom:
            raise TaskError(
                "Meshroom nenalezen. Stahni 2025.1.0 pro Windows z "
                "github.com/alicevision/Meshroom/releases a rozbal do "
                "compute/meshroom/, nebo nastav meshroom_path v configu.")
        stem = name[:-7] if name.endswith("-frames") else name
        out_dir = self.compute_results / f"{stem}-meshroom"
        out_dir.mkdir(parents=True, exist_ok=True)
        result = self.run_command(
            [meshroom, "--input", str(frames_dir),
             "--output", str(out_dir)],
            timeout=int(args.get("timeout_seconds", 3600)),
            cwd=self.compute)
        outputs = sorted(
            str(p.relative_to(self.root)).replace("\\", "/")
            for p in out_dir.rglob("*")
            if p.is_file() and p.suffix.lower()
            in (".obj", ".mtl", ".png", ".jpg", ".glb", ".gltf"))
        result["meshroom_dir"] = f"compute/results/{stem}-meshroom"
        result["outputs"] = outputs[:50]
        has_mesh = any(o.lower().endswith(".obj") for o in outputs)
        if result.get("exit_code") != 0 or not has_mesh:
            raise TaskError(
                f"Meshroom selhal (exit {result.get('exit_code')}, "
                f"mesh {'ano' if has_mesh else 'chybi'}). Konec logu:\n"
                + ((result.get("stdout") or "")
                   + (result.get("stderr") or ""))[-2000:])
        return result

    # -- nahrani vysledku na GitHub (volitelne, token jen z configu) -------

    def upload_result_github(self, task_id: str) -> None:
        """Nahraje results/<id>.json a nove soubory z compute/results
        (do 100 MB, v111) do Janova repa. Prazdny token = vypnuto. Token se
        nikdy nezapisuje do logu ani vysledku."""
        token = str(self.config.get("github_token", "")).strip()
        repo = str(self.config.get("github_results_repo", "")).strip()
        if not token or not repo:
            return
        if not GITHUB_REPO_RE.match(repo):
            self.log("github_results_repo ma spatny tvar, nenahravam.")
            return
        import base64
        files = [self.results / f"{task_id}.json"]
        if self.compute_results.is_dir():
            files += [p for p in sorted(self.compute_results.iterdir())
                      if p.is_file() and p.stat().st_size <= MAX_RESULT_UPLOAD_BYTES]
        if self.artifacts.is_dir():
            files += [p for p in sorted(self.artifacts.iterdir())
                      if p.is_file() and p.suffix.lower() == ".png"
                      and p.stat().st_size <= MAX_RESULT_UPLOAD_BYTES]
        uploaded = self.state.setdefault("github_uploaded_sha256", {})
        for path in files:
            if not path.is_file():
                continue
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            rel = str(path.relative_to(self.root)).replace("\\", "/")
            if uploaded.get(rel) == digest:
                continue
            url = (f"https://api.github.com/repos/{repo}/contents/"
                   f"results/{path.name}")
            payload = {"message": f"bridge result {path.name}",
                       "content": base64.b64encode(data).decode()}
            # Existujici soubor potrebuje sha pro aktualizaci.
            try:
                req = urllib.request.Request(url, headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload["sha"] = json.loads(resp.read())["sha"]
            except Exception:
                pass  # soubor zatim neexistuje
            try:
                req = urllib.request.Request(
                    url, data=json.dumps(payload).encode(), method="PUT",
                    headers={"Authorization": "Bearer " + token,
                             "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=60):
                    pass
                uploaded[rel] = digest
                self._save_state()
                self.log(f"Vysledek nahran na GitHub: results/{path.name}")
            except Exception as exc:
                self.log(f"Nahrani {path.name} na GitHub selhalo: {exc} "
                         "(zkusi se po dalsim ukolu)")

    # -- zpracovani ukolu ------------------------------------------------------

    def dispatch(self, task: dict) -> dict:
        task_type = task.get("type")
        if task_type not in ALLOWED_TASK_TYPES:
            raise TaskError(
                f"Nepovoleny typ ukolu: {task_type!r}. "
                f"Povolene jsou jen: {', '.join(sorted(ALLOWED_TASK_TYPES))}.")
        args = task.get("args") or {}
        if not isinstance(args, dict):
            raise TaskError("args musi byt objekt.")
        handler = getattr(self, f"task_{task_type}")
        return handler(args)

    def process_tasks_file(self) -> int:
        """Zpracuje inbox/tasks.json. Vraci pocet nove zpracovanych ukolu."""
        if (self.root / "STOP.txt").exists():
            self.log("Existuje STOP.txt — agent nic nevykonava. Smaz ho pro pokracovani.")
            return 0
        tasks_path = self.inbox / "tasks.json"
        if not tasks_path.is_file():
            self.log("inbox/tasks.json zatim neexistuje, neni co delat.")
            return 0
        try:
            # v107: json.load ze souboru, ne read_text+loads (jedna kopie min v RAM)
            with tasks_path.open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            self.log(f"tasks.json nelze precist: {exc}")
            return 0
        tasks = payload.get("tasks") if isinstance(payload, dict) else None
        if not isinstance(tasks, list):
            self.log("tasks.json musi mit tvar {\"tasks\": [ ... ]}.")
            return 0

        processed = set(self.state["processed"])
        # v96: nezavisle ukoly bezi PARALELNE (auto Blender + Pribram
        # Unreal soucasne), depends_on se respektuje. Stav a upload
        # chrani zamek, vysledek kazdeho ukolu je vlastni soubor.
        lock = threading.Lock()
        pending = {}
        for task in tasks:
            if not isinstance(task, dict):
                continue
            task_id = str(task.get("id", ""))
            if not TASK_ID_RE.match(task_id):
                self.log(f"Ukol s neplatnym id preskocen: {task_id!r}")
                continue
            if task_id in processed:
                continue
            deps = task.get("depends_on") or []
            if not isinstance(deps, list) or not all(
                    isinstance(d, str) and TASK_ID_RE.match(d) for d in deps):
                self.log(f"Ukol {task_id}: neplatne depends_on, preskakuji.")
                continue
            pending[task_id] = (task, deps)
        done_now = 0
        finished = {}

        def dep_ok(dep):
            if dep in finished:
                return finished[dep] == "ok"
            dep_file = self.results / f"{dep}.json"
            if dep_file.is_file():
                try:
                    return json.loads(dep_file.read_text(
                        encoding="utf-8")).get("status") == "ok"
                except (OSError, json.JSONDecodeError):
                    return False
            return False

        def run_one(task_id, task):
            self.log(f"Ukol {task_id}: typ={task.get('type')} (paralelne)")
            result = {"id": task_id, "type": task.get("type"),
                      "started_at": now_iso()}
            try:
                result["output"] = self.dispatch(task)
                result["status"] = "ok"
            except TaskError as exc:
                result["status"] = "blocked_or_failed"
                result["error"] = str(exc)
                self.log(f"Ukol {task_id} odmitnut/selhal: {exc}")
            except Exception as exc:
                result["status"] = "error"
                result["error"] = f"{type(exc).__name__}: {exc}"
                self.log(f"Ukol {task_id} chyba: {result['error']}")
            result["finished_at"] = now_iso()
            self.results.mkdir(parents=True, exist_ok=True)
            atomic_write_text(self.results / f"{task_id}.json",
                              json.dumps(result, indent=2,
                                         ensure_ascii=False) + "\n")
            with lock:
                finished[task_id] = result["status"]
                if result["status"] == "ok":
                    processed.add(task_id)
                    self.state["processed"] = sorted(processed)
                    self._save_state()
            with lock:
                self.upload_result_github(task_id)
            self.log(f"Ukol {task_id} hotov: {result['status']} "
                     f"-> results/{task_id}.json")
            return result["status"]

        while pending:
            ready = [tid for tid, (_, deps) in pending.items()
                     if all(dep not in pending and dep_ok(dep)
                            for dep in deps)]
            blocked = [tid for tid, (_, deps) in pending.items()
                       if any(dep not in pending and not dep_ok(dep)
                              for dep in deps)]
            for tid in blocked:
                task, deps = pending.pop(tid)
                unmet = [d for d in deps if not dep_ok(d)]
                self.log(f"Ukol {tid} se NESPOUSTI: zavislosti "
                         f"nesplneny ({', '.join(unmet)}).")
                result = {"id": tid, "type": task.get("type"),
                          "started_at": now_iso(),
                          "status": "blocked_or_failed",
                          "error": f"Zavislosti nesplneny: {unmet}",
                          "finished_at": now_iso()}
                self.results.mkdir(parents=True, exist_ok=True)
                atomic_write_text(self.results / f"{tid}.json",
                                  json.dumps(result, indent=2,
                                             ensure_ascii=False) + "\n")
                finished[tid] = "blocked_or_failed"
                done_now += 1
            if not ready:
                if blocked:
                    continue
                # cyklus zavislosti: zbytek oznacit blocked, neviset
                for tid in list(pending):
                    finished[tid] = "blocked_or_failed"
                    done_now += 1
                break
            threads = []
            for tid in ready:
                task, _ = pending.pop(tid)
                th = threading.Thread(target=run_one, args=(tid, task))
                th.start(); threads.append(th); done_now += 1
            for th in threads:
                th.join()
        if done_now == 0:
            self.log("Zadne nove ukoly (vsechny uz byly zpracovany).")
        return done_now

    # -- automaticke aktualizace (volitelne, jen se souhlasem Jana) ----------
    def _fetch_https(self, url: str, limit: int,
                     allow_external_package: bool = False) -> bytes:
        # v106 (Jan 25.12.2026: jeden balicek 50-100 MB, nedelit):
        # GitHub connector umi push jen 16 MiB, takze velky balicek
        # lezi na Muse ulozisti a manifest (pinovany na Januv
        # GitHub repozitar) nese jeho URL + SHA-256. Externi https
        # je povolena JEN pro package_url a obsah se vzdy overi
        # otiskem z manifestu; manifest i skripty zustavaji pinovane.
        allowed_host = str(self.config.get("update_allowed_host", "")).strip() or DEFAULT_CONFIG["update_allowed_host"]
        parsed = urllib.parse.urlparse(url)
        # Pinujeme cestu, ne jen host: na raw.githubusercontent.com muze
        # publikovat kdokoli, duvera je jen Januv repozitar.
        pinned = (parsed.hostname == allowed_host and parsed.path.startswith(
            "/ElScorpio1/hotrod-updates-Public/main/"))
        if parsed.scheme != "https" or not allowed_host or parsed.fragment \
                or (not pinned and not allow_external_package) \
                or (pinned and parsed.query
                    and not re.fullmatch(r"t=\d+", parsed.query)):
            raise TaskError(
                f"Adresa neni povolena (jen https://{allowed_host}"
                f"/ElScorpio1/hotrod-updates-Public/main/...): {url}")
        request = urllib.request.Request(
            url, headers={"User-Agent": "HotRodBridgeAgent/2"})
        timeout = 900 if allow_external_package else 30
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final = urllib.parse.urlparse(response.geturl())
            if final.scheme != "https" or (
                    not allow_external_package and (
                        final.hostname != allowed_host
                        or not final.path.startswith(
                            "/ElScorpio1/hotrod-updates-Public/main/"))):
                raise TaskError("Presmerovani mimo povoleny host odmitnuto.")
            # v107: cteni po kusech, strop se hlida prubezne a stahovani
            # se prerusi hned po prekroceni (ne az po nacteni do RAM).
            chunks, size = [], 0
            while True:
                chunk = response.read(STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise TaskError(
                        "Stazeny soubor je vetsi nez povoleny strop.")
                chunks.append(chunk)
        return b"".join(chunks)

    def _fetch_package_to_file(self, url: str, dest: Path) -> str:
        """Stahne balicek streamovane na disk, vrati jeho SHA-256.

        v108: balicek muze mit az MAX_PACKAGE_BYTES (2 000 MB), takze se
        nesmi nacist cely do RAM. Stejna pravidla adresy jako
        _fetch_https s allow_external_package=True (externi https jen
        pro package_url, obsah se overi otiskem z manifestu), strop
        se hlida prubezne, pri chybe/prekroceni se castecny soubor maze.
        """
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or parsed.fragment:
            raise TaskError(f"Adresa balicku neni povolena: {url}")
        request = urllib.request.Request(
            url, headers={"User-Agent": "HotRodBridgeAgent/2"})
        digest = hashlib.sha256()
        size = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                final = urllib.parse.urlparse(response.geturl())
                if final.scheme != "https":
                    raise TaskError(
                        "Presmerovani balicku mimo https odmitnuto.")
                with dest.open("wb") as fh:
                    while True:
                        chunk = response.read(STREAM_CHUNK_BYTES)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > MAX_PACKAGE_BYTES:
                            raise TaskError(
                                "Balicek je vetsi nez povoleny strop "
                                f"{MAX_PACKAGE_BYTES} B (2 000 MB).")
                        digest.update(chunk)
                        fh.write(chunk)
        except BaseException:
            try:
                dest.unlink()
            except OSError:
                pass
            raise
        return digest.hexdigest()

    @staticmethod
    def _validate_package_parts(raw) -> list[dict]:
        """Overi manifest pole package_parts, vrati normalizovany seznam.

        Tvar: [{"url": "https://...", "sha256": "<64 hex>",
        "size": <kladne cele cislo bajtu>}, ...] v poradi skladani.
        Externi https je povolena jen pro casti balicku (stejne jako
        dosud pro package_url); obsah kazde casti i celku se vzdy
        overi otiskem z manifestu. Soucet velikosti nesmi prekrocit
        MAX_PACKAGE_BYTES. Jakakoli vada = TaskError, nic se nestahuje.
        """
        if not isinstance(raw, list) or not raw:
            raise TaskError(
                "package_parts musi byt neprazdny seznam casti.")
        if len(raw) > MAX_PACKAGE_PARTS:
            raise TaskError(
                f"package_parts ma prilis mnoho casti "
                f"({len(raw)} > {MAX_PACKAGE_PARTS}).")
        parts, total = [], 0
        for index, entry in enumerate(raw):
            where = f"package_parts[{index}]"
            if not isinstance(entry, dict):
                raise TaskError(f"{where} neni objekt {{url, sha256, size}}.")
            url = entry.get("url")
            sha = entry.get("sha256")
            size = entry.get("size")
            if not isinstance(url, str) or not url:
                raise TaskError(f"{where}.url chybi nebo neni text.")
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme != "https" or not parsed.hostname \
                    or parsed.fragment:
                raise TaskError(
                    f"{where}.url neni povolena https adresa: {url}")
            if not isinstance(sha, str) \
                    or not SHA256_RE.fullmatch(sha.lower()):
                raise TaskError(
                    f"{where}.sha256 neni platny SHA-256 otisk.")
            # bool je podtyp int, True by jinak proslo jako size=1.
            if isinstance(size, bool) or not isinstance(size, int) \
                    or size <= 0:
                raise TaskError(
                    f"{where}.size musi byt kladne cele cislo bajtu.")
            total += size
            if total > MAX_PACKAGE_BYTES:
                raise TaskError(
                    "Soucet casti balicku je vetsi nez povoleny strop "
                    f"{MAX_PACKAGE_BYTES} B (2 000 MB).")
            parts.append({"url": url, "sha256": sha.lower(),
                          "size": size})
        return parts

    def _fetch_package_parts_to_file(self, parts: list[dict],
                                     dest: Path) -> str:
        """Stahne deleny balicek streamovane po castech na disk.

        Casti jdou v poradi manifestu do jednoho docasneho souboru;
        nikdy se nedrzi cele v RAM. U kazde casti se prubezne hlida
        deklarovana velikost (vetsi i mensi = chyba) a jeji SHA-256,
        zaroven se pocita SHA-256 slozeneho celku, ktery vraci a
        volajici ho porovna s manifest sha256. Celkovy strop
        MAX_PACKAGE_BYTES plati pro soucet. Pri jakekoli chybe se
        docasny soubor smaze a vyjimka probubla ven: nic se
        neinstaluje a inbox/tasks.json zustava nedotceny.
        """
        whole = hashlib.sha256()
        total = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with dest.open("wb") as fh:
                for index, part in enumerate(parts):
                    request = urllib.request.Request(
                        part["url"],
                        headers={"User-Agent": "HotRodBridgeAgent/2"})
                    part_digest = hashlib.sha256()
                    part_size = 0
                    with urllib.request.urlopen(
                            request, timeout=900) as response:
                        final = urllib.parse.urlparse(response.geturl())
                        if final.scheme != "https":
                            raise TaskError(
                                f"package_parts[{index}]: presmerovani "
                                "mimo https odmitnuto.")
                        while True:
                            chunk = response.read(STREAM_CHUNK_BYTES)
                            if not chunk:
                                break
                            part_size += len(chunk)
                            if part_size > part["size"]:
                                raise TaskError(
                                    f"package_parts[{index}] je vetsi "
                                    f"nez deklarovanych {part['size']} B.")
                            total += len(chunk)
                            if total > MAX_PACKAGE_BYTES:
                                raise TaskError(
                                    "Balicek je vetsi nez povoleny "
                                    f"strop {MAX_PACKAGE_BYTES} B "
                                    "(2 000 MB).")
                            part_digest.update(chunk)
                            whole.update(chunk)
                            fh.write(chunk)
                    if part_size != part["size"]:
                        raise TaskError(
                            f"package_parts[{index}] ma {part_size} B, "
                            f"manifest deklaruje {part['size']} B.")
                    if part_digest.hexdigest() != part["sha256"]:
                        raise TaskError(
                            f"package_parts[{index}] ODMITNUTA: otisk "
                            f"nesedi ({part_digest.hexdigest()} != "
                            f"{part['sha256']}). Nic se neinstaluje.")
                    self.log(
                        f"Cast balicku {index + 1}/{len(parts)} stazena "
                        f"a overena ({part_size} B, celkem {total} B).")
        except BaseException:
            try:
                dest.unlink()
            except OSError:
                pass
            raise
        return whole.hexdigest()

    def _apply_script_update(self, manifest: dict, key: str,
                               target: Path, label: str) -> bool:
        """Auto-update jednoho pevneho skriptu z manifestu.

        Manifest nese {key: {"url": https://<povoleny host>/...,
        "sha256": "...", "version": "..."}}. Agent stahne, overi
        SHA-256, zkontroluje syntaxi, zalohuje stary soubor a cil
        prepise atomicky (tmp ve stejne slozce + os.replace).
        Cesta cile je pevna v kodu, z manifestu se nebere. Vraci True,
        kdyz se soubor zmenil. Chyba = log + False, stary skript zustava.
        """
        entry = manifest.get(key)
        if entry is None:
            return False
        try:
            if not isinstance(entry, dict):
                raise TaskError(f"{key} v manifestu neni objekt.")
            url = str(entry.get("url", ""))
            expected = str(entry.get("sha256", "")).lower()
            version = str(entry.get("version", "?"))[:64]
            if not SHA256_RE.match(expected):
                raise TaskError(f"{key}: sha256 v manifestu neni platny otisk.")
            if expected in self.state.get(f"bad_{key}_sha256", []):
                return False  # karantena: vadna verze se nestahuje dokola
            ver_num = entry.get("version_number")
            if ver_num is not None:
                if not isinstance(ver_num, int) or ver_num < 0:
                    raise TaskError(f"{key}: version_number musi byt cele cislo.")
                last_num = self.state.get(f"last_{key}_version_number")
                if last_num is not None and ver_num < last_num:
                    raise TaskError(f"{label}: starsi verze {ver_num} "
                                    f"< {last_num}, downgrade odmitnut.")
                if last_num is not None and ver_num == last_num and \
                        self.state.get(f"last_{key}_sha256") not in (None, expected):
                    raise TaskError(f"{label}: stejna verze {ver_num} "
                                    "s jinym otiskem, odmitnuto.")
            current = None
            if target.is_file():
                current = sha256_file(target)
            if current == expected:
                self.state[f"last_{key}_sha256"] = expected
                self._save_state()
                return False
            data = self._fetch_https(url, MAX_SCRIPT_BYTES)
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected:
                raise TaskError(
                    f"{label} {version} ODMITNUT: otisk nesedi "
                    f"({actual} != {expected}). Stary skript zustava.")
            compile(data.decode("utf-8"), str(target), "exec")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file():
                stamp = datetime.now().strftime("%Y%m%d%H%M%S")
                backup = target.with_name(
                    f"{target.name}.zaloha-auto-{stamp}-{current[:8]}")
                fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                with os.fdopen(fd, "wb") as fh:
                    fh.write(target.read_bytes())
                self.log(f"Zaloha stareho skriptu: {backup.name}")
            tmp = target.with_name(target.name + ".tmp-auto")
            with open(tmp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, target)
            if sha256_file(target) != expected:
                raise TaskError(f"{label}: po zapisu otisk nesedi.")
            self.state[f"last_{key}_sha256"] = expected
            if isinstance(entry.get("version_number"), int):
                self.state[f"last_{key}_version_number"] = entry["version_number"]
            self._save_state()
            self.log(f"Auto-update: {label} {version} nainstalovan sam "
                     f"(sha256 {expected[:12]}...), bez Janovy instalace.")
            return True
        except Exception as exc:
            try:
                bad_sha = str(entry.get("sha256", "")).lower()
                if SHA256_RE.match(bad_sha):
                    bad = self.state.setdefault(f"bad_{key}_sha256", [])
                    if bad_sha not in bad:
                        bad.append(bad_sha)
                        self._save_state()
            except Exception:
                pass
            self.log(f"Auto-update {label} selhal, stary skript zustava: {exc}")
            return False

    def check_for_update(self) -> bool:
        """Stahne manifest z pevne adresy v configu. Novy balicek (jiny
        SHA-256 nez naposledy) overi otiskem a vybalí jen povolene soubory
        do inbox. Balicek muze byt ZIP, nebo primo tasks.json (.json),
        protoze GitHub connector binarni ZIP nahrat neumi. Vraci True,
        kdyz prisel novy balicek. Nic nespousti samo: ukoly pak zpracuje
        bezny whitelist jako dosud."""
        manifest_url = str(self.config.get("update_manifest_url", "")).strip() \
            or DEFAULT_CONFIG["update_manifest_url"]
        if (self.root / "STOP.txt").exists():
            return False
        try:
            # v97: cache-buster - raw.githubusercontent cache drzela
            # stary manifest ~5 min, agent vypadal, ze stoji (model-101).
            sep = "&" if "?" in manifest_url else "?"
            manifest = json.loads(
                self._fetch_https(
                    f"{manifest_url}{sep}t={int(time.time())}",
                    MAX_MANIFEST_BYTES).decode("utf-8"))
            if not isinstance(manifest, dict):
                raise TaskError("Manifest neni JSON objekt.")
            # v109: package_url uz neni povinne, kdyz manifest nese
            # package_parts. Pole balicku se tu jen prectou, validuji
            # se az PO aktualizaci skriptu nize: vadny balicek tak
            # nikdy nezablokuje instalaci noveho agenta (a naopak
            # novy agent se restartuje driv, nez se balicek stahuje,
            # takze jeden manifest muze nest agent_script v109
            # i package_parts; stary agent v108 ale package_url
            # v manifestu vyzaduje, viz poznamka v testu v109).
            package_url = manifest.get("package_url")
            package_url = package_url if isinstance(package_url, str) else ""
            expected_sha = manifest.get("sha256")
            expected_sha = expected_sha.lower() \
                if isinstance(expected_sha, str) else ""
            raw_parts = manifest.get("package_parts")
            package_size = manifest.get("package_size")
            version = str(manifest.get("version", "?"))[:64]
        except Exception as exc:
            self.log(f"Kontrola aktualizace selhala: {exc}")
            return False
        # Nejdřív skripty: nova verze opravy auta (a pripadne agenta)
        # se nainstaluje sama, i kdyby balicek ukolu byl stejny.
        self._apply_script_update(
            manifest, "car_repair_script",
            self.compute / "blender_car_repair.py",
            "compute/blender_car_repair.py")
        if self._apply_script_update(
                manifest, "agent_script", self.root / "agent.py",
                "agent.py"):
            if os.environ.get("HOTROD_NO_RESTART") == "1":
                self.log("Novy agent.py je na disku; restart preskocen "
                         "(HOTROD_NO_RESTART=1, test).")
            else:
                self.log("Novy agent.py nainstalovan sam, agent se "
                         "restartuje s novou verzi.")
                # Restart pres Popen, ne os.execv: execv na Windows
                # selhalo na ceste Pythonu (cerveny log, agent stal).
                python = sys.executable
                if not python or not Path(python).is_file():
                    python = shutil.which("python") or shutil.which("py") or python
                self.log(f"Restart agenta: {python} {self.root / 'agent.py'}")
                subprocess.Popen(
                    [python, str(self.root / "agent.py"),
                     "--watch", "--root", str(self.root)],
                    cwd=str(self.root))
                os._exit(0)
        if expected_sha and \
                self.state.get("last_package_sha256") == expected_sha:
            return False  # uz mame, znovu nestahovat
        # v108: balicek se stahuje streamovane na disk a otisk se pocita
        # prubezne; cely balicek (az 2 000 MB) se nikdy nedrzi v RAM.
        # v109: package_parts (delene doruceni) ma prednost pred
        # package_url; bez nej plati puvodni jedina adresa.
        self.inbox.mkdir(parents=True, exist_ok=True)
        package_tmp = self.inbox / ".package-download.tmp"
        try:
            if not SHA256_RE.fullmatch(expected_sha):
                raise TaskError(
                    "Manifest sha256 (otisk celeho balicku) neni "
                    "platny SHA-256 otisk.")
            if raw_parts is not None:
                parts = self._validate_package_parts(raw_parts)
                if package_size is not None:
                    if isinstance(package_size, bool) \
                            or not isinstance(package_size, int) \
                            or package_size != sum(p["size"] for p in parts):
                        raise TaskError(
                            "Manifest package_size nesedi se souctem "
                            "velikosti casti package_parts.")
                self.log(f"Balicek {version}: delene doruceni, "
                         f"{len(parts)} casti, celkem "
                         f"{sum(p['size'] for p in parts)} B.")
                actual_sha = self._fetch_package_parts_to_file(
                    parts, package_tmp)
            elif package_url:
                actual_sha = self._fetch_package_to_file(
                    package_url, package_tmp)
            else:
                raise TaskError(
                    "Manifest nenese package_parts ani package_url.")
        except Exception as exc:
            package_tmp.unlink(missing_ok=True)
            self.log(f"Stazeni balicku {version} selhalo, nic se "
                     f"neinstaluje: {exc}")
            return False
        if actual_sha != expected_sha:
            package_tmp.unlink(missing_ok=True)
            self.log(f"Balicek {version} ODMITNUT: otisk nesedi "
                     f"({actual_sha} != {expected_sha}).")
            return False
        try:
            if raw_parts is not None:
                # Adresy casti nemusi koncit .json, druh slozeneho
                # balicku urcuje obsah: tasks.json zacina "{", ZIP
                # "PK". Otisk celku uz sedi s manifestem, takze
                # obsah je ten, ktery manifest slibil.
                with package_tmp.open("rb") as fh:
                    magic = fh.read(64).lstrip()
                is_json_package = magic[:1] == b"{"
            else:
                package_path = urllib.parse.urlparse(
                    package_url).path.lower()
                is_json_package = package_path.endswith(".json")
            if is_json_package:
                # Balicek je primo tasks.json: overit tvar a presunout
                # do inbox (bez dekodovani celeho souboru do RAM navic;
                # samotne overeni tvaru JSON do RAM parsuje, viz
                # poznamka u MAX_PACKAGE_BYTES).
                with package_tmp.open("r", encoding="utf-8") as fh:
                    payload = json.load(fh)
                if not isinstance(payload, dict) \
                        or not isinstance(payload.get("tasks"), list):
                    raise TaskError(
                        'JSON balicek musi mit tvar {"tasks": [ ... ]}.')
                del payload
                os.replace(package_tmp, self.inbox / "tasks.json")
            else:
                with zipfile.ZipFile(package_tmp) as archive:
                    names = archive.namelist()
                    if not names or any(
                            Path(name).name not in ALLOWED_PACKAGE_FILES
                            or "/" in name or "\\" in name for name in names):
                        raise TaskError(f"Nepovoleny obsah balicku: {names}")
                    if "tasks.json" not in names:
                        raise TaskError("V balicku chybi tasks.json.")
                    # Streamovane vybaleni se stropem na rozbalenou
                    # velikost (pojistka proti zip bombe).
                    extracted_total = 0
                    for name in names:
                        out_tmp = self.inbox / (name + ".tmp-extract")
                        try:
                            with archive.open(name) as src, \
                                    out_tmp.open("wb") as dst:
                                while True:
                                    chunk = src.read(STREAM_CHUNK_BYTES)
                                    if not chunk:
                                        break
                                    extracted_total += len(chunk)
                                    if extracted_total > MAX_PACKAGE_BYTES:
                                        raise TaskError(
                                            "Rozbaleny balicek je vetsi "
                                            "nez povoleny strop "
                                            f"{MAX_PACKAGE_BYTES} B.")
                                    dst.write(chunk)
                        except BaseException:
                            out_tmp.unlink(missing_ok=True)
                            raise
                        os.replace(out_tmp, self.inbox / name)
                package_tmp.unlink(missing_ok=True)
        except Exception as exc:
            package_tmp.unlink(missing_ok=True)
            self.log(f"Balicek {version} ODMITNUT: {exc}")
            return False
        self.state["last_package_sha256"] = expected_sha
        self._save_state()
        self.log(f"Stazen a overen balicek {version} "
                 f"(sha256 {expected_sha[:12]}...), tasks.json je v inbox.")
        return True

    def watch(self) -> None:
        poll = max(1, int(self.config.get("poll_seconds", 5)))
        self.log(f"Sleduji {self.inbox / 'tasks.json'} kazdych {poll}s. "
                 "Vypnuti: Ctrl+C, zavrit okno, nebo vytvorit STOP.txt.")
        _mu = str(self.config.get("update_manifest_url", "")).strip() \
            or DEFAULT_CONFIG["update_manifest_url"]
        self.log(f"Kontrola manifestu: {_mu}")
        last_hash = None
        update_poll = max(10, int(self.config.get("update_poll_seconds", 10)))
        last_update_check = 0.0
        try:
            while True:
                if (self.root / "STOP.txt").exists():
                    self.log("STOP.txt nalezen — agent konci.")
                    return
                if time.monotonic() - last_update_check >= update_poll:
                    last_update_check = time.monotonic()
                    with self.working_dots("Pracuji: kontrola aktualizace"):
                        self.check_for_update()
                tasks_path = self.inbox / "tasks.json"
                current = None
                if tasks_path.is_file():
                    try:
                        current = sha256_file(tasks_path)  # v107: streamovane
                    except OSError:
                        current = None
                if current is not None and current != last_hash:
                    last_hash = current
                    self.process_tasks_file()
                time.sleep(poll)
        except KeyboardInterrupt:
            self.log("Vypnuto Janem (Ctrl+C). Nashledanou.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="HotRod Bridge Agent — whitelistovany vykonavatel ukolu "
                    "ve slozce projektu. Zadny sitovy kod, zadny shell.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent),
                        help="Slozka mostu (vychozi: slozka s agent.py)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--init", action="store_true", help="Vytvorit slozky a config")
    group.add_argument("--once", action="store_true", help="Zpracovat tasks.json jednou")
    group.add_argument("--watch", action="store_true", help="Sledovat inbox prubezne")
    ns = parser.parse_args(argv)

    agent = BridgeAgent(Path(ns.root))
    if ns.init:
        agent.init_layout()
        return 0
    # Slozky vytvorime vzdy, at Jan nemusi nic chystat rucne.
    for folder in (agent.inbox, agent.results, agent.artifacts, agent.logs,
                   agent.project, agent.compute_inbox, agent.compute_results):
        folder.mkdir(parents=True, exist_ok=True)
    if ns.watch:
        agent.watch()
        return 0
    agent.process_tasks_file()  # vychozi chovani: --once
    return 0


if __name__ == "__main__":
    sys.exit(main())

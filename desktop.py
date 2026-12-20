import os
import sys
import time
import ctypes
import socket
import shutil
import subprocess
import urllib.request
import traceback
from pathlib import Path


# ==================================================
# VEXON DESKTOP CONFIGURATION
# ==================================================

APP_NAME = "VEXON"
HOST = "127.0.0.1"
PORT = 8502

SERVER_FLAG = "--vexon-server"
INSTALL_FLAG = "--install"
STARTUP_TIMEOUT = 60

OLLAMA_URL = "http://127.0.0.1:11434/api/tags"

APP_DATA = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home()))
) / "VEXON"

APP_DATA.mkdir(parents=True, exist_ok=True)

LOG_FILE = APP_DATA / "vexon_launcher.log"

CREATION_FLAGS = (
    subprocess.CREATE_NO_WINDOW
    if os.name == "nt"
    else 0
)

_MUTEX = None  # keeps the single-instance lock alive


# ==================================================
# LOGGING + ERROR POPUPS
# ==================================================

def log(message):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"

    print(line)

    try:
        with open(LOG_FILE, "a", encoding="utf-8") as file:
            file.write(line + "\n")
    except Exception:
        pass


def log_error(error):
    log(f"ERROR: {error}")

    try:
        with open(LOG_FILE, "a", encoding="utf-8") as file:
            file.write(traceback.format_exc() + "\n")
    except Exception:
        pass


def show_message(text, error=True):
    """Visible popup (the app runs without a console window)."""
    if os.name != "nt":
        return

    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            str(text),
            APP_NAME,
            0x10 if error else 0x40
        )
    except Exception:
        pass


# ==================================================
# FIND APP.PY
# ==================================================

def find_app():

    candidates = []

    if getattr(sys, "frozen", False):

        candidates.append(
            Path(sys.executable).resolve().parent / "app.py"
        )

        candidates.append(
            Path(sys._MEIPASS) / "app.py"
        )

    else:

        candidates.append(
            Path(__file__).resolve().parent / "app.py"
        )

    for candidate in candidates:

        if candidate.is_file():
            log(f"Using application: {candidate}")
            return candidate

    raise FileNotFoundError(
        "VEXON app.py could not be found:\n"
        + "\n".join(str(p) for p in candidates)
    )


try:
    APP_PATH = find_app()
except Exception as _error:
    log_error(_error)
    show_message(_error)
    sys.exit(1)

ICON_PATH = APP_PATH.parent / "vexon.ico"


# ==================================================
# SINGLE INSTANCE
# ==================================================

def already_running():
    """True if another VEXON window is open (and bring it to the front)."""
    global _MUTEX

    if os.name != "nt":
        return False

    _MUTEX = ctypes.windll.kernel32.CreateMutexW(
        None, False, "Local\\VEXON_Desktop"
    )

    if ctypes.windll.kernel32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return False

    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, APP_NAME)

        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
    except Exception:
        pass

    return True


# ==================================================
# OLLAMA STATUS
# ==================================================

def ollama_is_running():

    try:

        with urllib.request.urlopen(
            OLLAMA_URL,
            timeout=3
        ) as response:

            return response.status == 200

    except Exception:
        return False


def find_ollama():

    found = shutil.which("ollama")

    if found:
        return found

    local_app_data = Path(
        os.environ.get(
            "LOCALAPPDATA",
            str(Path.home() / "AppData" / "Local")
        )
    )

    candidates = [
        local_app_data / "Programs" / "Ollama" / "ollama.exe",
        Path("C:/Program Files/Ollama/ollama.exe"),
    ]

    for candidate in candidates:

        if candidate.exists():
            return str(candidate)

    return None


def saved_models_path():
    """
    Where install_model.ps1 stored the models (OLLAMA_MODELS).

    Read from the Windows registry so it is correct even when VEXON is
    started from a program that was opened before the setting changed.
    """
    if os.name == "nt":

        try:
            import winreg

            locations = (
                (winreg.HKEY_CURRENT_USER, "Environment"),
                (
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SYSTEM\CurrentControlSet\Control"
                    r"\Session Manager\Environment"
                ),
            )

            for hive, subkey in locations:

                try:

                    with winreg.OpenKey(hive, subkey) as key:
                        value, _ = winreg.QueryValueEx(
                            key, "OLLAMA_MODELS"
                        )

                    if value:
                        return os.path.expandvars(value)

                except OSError:
                    continue

        except Exception:
            pass

    return os.environ.get("OLLAMA_MODELS") or None


# ==================================================
# START OLLAMA
# ==================================================

def start_ollama():

    if ollama_is_running():
        log("Ollama is already running.")
        return None

    ollama_path = find_ollama()

    if not ollama_path:
        raise RuntimeError(
            "Ollama was not found. Please install Ollama."
        )

    environment = os.environ.copy()
    models_path = saved_models_path()

    if models_path:
        environment["OLLAMA_MODELS"] = models_path
        log(f"Model storage: {models_path}")

    log("Starting Ollama...")

    process = subprocess.Popen(
        [ollama_path, "serve"],
        env=environment,
        creationflags=CREATION_FLAGS,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

    for _ in range(30):

        if ollama_is_running():
            log("Ollama started successfully.")
            return process

        if process.poll() is not None:
            raise RuntimeError(
                "Ollama exited unexpectedly."
            )

        time.sleep(1)

    stop_ollama(process)

    raise RuntimeError("Ollama startup timed out.")


# ==================================================
# STOP OLLAMA
# ==================================================

def stop_ollama(process):

    if process and process.poll() is None:

        log("Stopping Ollama...")

        process.terminate()

        try:
            process.wait(timeout=10)

        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


# ==================================================
# STREAMLIT SERVER
# ==================================================

def check_port():

    with socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    ) as sock:

        try:
            sock.bind((HOST, PORT))
            return True

        except OSError:
            return False


def run_streamlit_server():

    log(f"Loading application: {APP_PATH}")

    from streamlit.web import cli

    sys.argv = [
        "streamlit",
        "run",
        str(APP_PATH),
        "--global.developmentMode=false",
        f"--server.address={HOST}",
        f"--server.port={PORT}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
        "--server.fileWatcherType=none",
        "--server.runOnSave=false",
        "--client.toolbarMode=minimal",
    ]

    cli.main()


# ==================================================
# START STREAMLIT PROCESS
# ==================================================

def start_server():

    if not APP_PATH.exists():
        raise FileNotFoundError(
            f"Missing application: {APP_PATH}"
        )

    if not check_port():
        raise RuntimeError(
            f"Port {PORT} is already occupied. "
            "Close the previous VEXON instance first."
        )

    if getattr(sys, "frozen", False):

        command = [
            sys.executable,
            SERVER_FLAG
        ]

    else:

        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            SERVER_FLAG
        ]

    log("Starting VEXON server...")

    log_file = open(
        LOG_FILE,
        "a",
        encoding="utf-8"
    )

    try:

        return subprocess.Popen(
            command,
            cwd=str(APP_PATH.parent),
            creationflags=CREATION_FLAGS,
            stdout=log_file,
            stderr=subprocess.STDOUT
        )

    finally:
        log_file.close()


# ==================================================
# WAIT FOR STREAMLIT
# ==================================================

def wait_for_server(server):

    url = f"http://{HOST}:{PORT}"

    log("Waiting for Streamlit...")

    for _ in range(STARTUP_TIMEOUT):

        if server.poll() is not None:
            raise RuntimeError(
                "VEXON server stopped unexpectedly. "
                f"Check the launcher log:\n{LOG_FILE}"
            )

        try:

            with urllib.request.urlopen(
                url,
                timeout=2
            ) as response:

                if response.status == 200:
                    log("VEXON is ready.")
                    return

        except Exception:
            pass

        time.sleep(1)

    raise RuntimeError(
        "VEXON startup timed out."
    )


# ==================================================
# STOP STREAMLIT
# ==================================================

def stop_server(server):

    if server and server.poll() is None:

        log("Stopping VEXON server...")

        server.terminate()

        try:
            server.wait(timeout=10)

        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


# ==================================================
# WINDOW ICON (title bar + taskbar)
# ==================================================

def apply_window_icon():
    """Give the VEXON window its own icon instead of Python's."""
    if os.name != "nt" or not ICON_PATH.exists():
        return

    try:
        user32 = ctypes.windll.user32

        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.LoadImageW.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
            ctypes.c_int, ctypes.c_int, ctypes.c_uint
        ]
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [
            ctypes.c_void_p, ctypes.c_uint,
            ctypes.c_void_p, ctypes.c_void_p
        ]
        user32.SendMessageW.restype = ctypes.c_void_p

        hwnd = None

        for _ in range(40):
            hwnd = user32.FindWindowW(None, APP_NAME)

            if hwnd:
                break

            time.sleep(0.25)

        if not hwnd:
            return

        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x10
        WM_SETICON = 0x80

        for size, kind in ((32, 1), (16, 0)):  # big, small

            handle = user32.LoadImageW(
                None, str(ICON_PATH), IMAGE_ICON,
                size, size, LR_LOADFROMFILE
            )

            if handle:
                user32.SendMessageW(hwnd, WM_SETICON, kind, handle)

    except Exception as error:
        log(f"Could not set window icon: {error}")


# ==================================================
# DESKTOP + START MENU SHORTCUTS
# ==================================================

def install_shortcuts():
    """Run once:  python desktop.py --install"""

    if getattr(sys, "frozen", False):

        target = sys.executable
        arguments = ""
        workdir = Path(sys.executable).resolve().parent

    else:

        python = Path(sys.executable)
        pythonw = python.with_name("pythonw.exe")

        target = str(pythonw if pythonw.exists() else python)
        arguments = f'"{Path(__file__).resolve()}"'
        workdir = Path(__file__).resolve().parent

    icon = str(ICON_PATH) if ICON_PATH.exists() else target

    def quote(value):
        return str(value).replace("'", "''")

    script = (
        "$w = New-Object -ComObject WScript.Shell;"
        "foreach ($f in @('Desktop','Programs')) {"
        "  $p = [Environment]::GetFolderPath($f);"
        "  $s = $w.CreateShortcut((Join-Path $p 'VEXON.lnk'));"
        f"  $s.TargetPath = '{quote(target)}';"
        f"  $s.Arguments = '{quote(arguments)}';"
        f"  $s.WorkingDirectory = '{quote(workdir)}';"
        f"  $s.IconLocation = '{quote(icon)}';"
        "  $s.Description = 'VEXON';"
        "  $s.Save()"
        "}"
    )

    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        check=False,
        creationflags=CREATION_FLAGS
    )

    show_message(
        "VEXON shortcuts were added to your Desktop and Start Menu.",
        error=False
    )


# ==================================================
# MAIN DESKTOP APPLICATION
# ==================================================

def main():

    server = None
    ollama_process = None

    if already_running():
        return

    try:

        import webview

        log("================================")
        log("VEXON LAUNCHER STARTED")
        log(f"Application: {APP_PATH}")
        log("================================")

        # Own taskbar identity (so Windows doesn't group it under Python)
        if os.name == "nt":
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                    "VEXON.Desktop.App"
                )
            except Exception:
                pass

        ollama_process = start_ollama()

        server = start_server()

        wait_for_server(server)

        log("Opening desktop window...")

        webview.create_window(
            title=APP_NAME,
            url=f"http://{HOST}:{PORT}",
            width=1200,
            height=800,
            min_size=(800, 600),
            background_color="#03030a",
            resizable=True,
            fullscreen=False,
            confirm_close=False,
            text_select=True  # lets you select and copy replies
        )

        webview.start(apply_window_icon)

        log("Desktop window closed.")

    except KeyboardInterrupt:

        log("Shutdown requested.")

    except Exception as error:

        log_error(error)
        show_message(f"VEXON could not start.\n\n{error}")

    finally:

        stop_server(server)

        stop_ollama(ollama_process)

        log("VEXON shutdown complete.")


# ==================================================
# ENTRY POINT
# ==================================================

if __name__ == "__main__":

    if SERVER_FLAG in sys.argv:

        run_streamlit_server()

    elif INSTALL_FLAG in sys.argv:

        install_shortcuts()

    else:

        main()


# ==================================================
# END OF DESKTOP.PY
# ==================================================
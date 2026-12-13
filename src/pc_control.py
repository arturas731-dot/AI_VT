import subprocess
import shutil
import os
import ctypes
from ctypes import wintypes
from pathlib import Path
import psutil
import platform
import time

try:
    from .access_policy import (
        PROJECT_DIR,
        DATA_DIR,
        SOURCE_DIR,
        ALLOWED_DIRECTORIES,
        ALLOWED_FILE_EXTENSIONS,
        is_path_within_allowed_directories
    )
except ImportError:
    from access_policy import (
        PROJECT_DIR,
        DATA_DIR,
        SOURCE_DIR,
        ALLOWED_DIRECTORIES,
        ALLOWED_FILE_EXTENSIONS,
        is_path_within_allowed_directories
    )

# Only applications listed here can be launched.
ALLOWED_APPLICATIONS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "vscode": [
        str(
            Path(os.environ["LOCALAPPDATA"])
            / "Programs"
            / "Microsoft VS Code"
            / "Code.exe"
        )
    ],
    "firefox": [
        r"C:\Program Files\Mozilla Firefox\firefox.exe"
    ],
}

# Alternative names understood by the assistant.
APPLICATION_ALIASES = {
    "notepad": "notepad",
    "text editor": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "vscode": "vscode",
    "vs code": "vscode",
    "visual studio code": "vscode",
    "code editor": "vscode",
    "firefox": "firefox",
    "mozilla firefox": "firefox",
}


def list_applications():
    """List approved applications and their availability."""

    available = []

    for name, command in ALLOWED_APPLICATIONS.items():
        executable = shutil.which(command[0])

        if executable:
            available.append(name)

    return available


def open_application(name):
    """Open an approved Windows application."""

    if not isinstance(name, str) or not name.strip():
        return "Error: Please specify a valid application name."

    name = name.strip().lower().replace("_", " ")

    # Convert alternative names into approved application names.
    name = APPLICATION_ALIASES.get(name, name)

    if name not in ALLOWED_APPLICATIONS:
        return (
            f"Error: '{name}' is not an approved application. "
            f"Available applications: "
            f"{', '.join(ALLOWED_APPLICATIONS)}"
        )

    command = ALLOWED_APPLICATIONS[name]
    executable = shutil.which(command[0])

    if not executable:
        return f"Error: {name} is not installed or not available in PATH."

    launch_command = [executable, *command[1:]]

    try:
        subprocess.Popen(
            launch_command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        return f"Successfully launched {name}."

    except OSError:
        return f"Error: Could not launch {name}."


def open_folder(folder_name):
    """Open a folder inside an approved project directory."""

    if not isinstance(folder_name, str) or not folder_name.strip():
        return "Error: Please specify a valid folder name."

    folder_path = (PROJECT_DIR / folder_name).resolve()

    if not is_path_within_allowed_directories(
        folder_path,
        ALLOWED_DIRECTORIES
    ):
        return "Error: Access to this folder is not allowed."

    if not folder_path.exists():
        return "Error: Folder does not exist."

    if not folder_path.is_dir():
        return "Error: The specified path is not a folder."

    try:
        os.startfile(str(folder_path))
        return f"Successfully opened folder: {folder_name}"

    except OSError:
        return "Error: Could not open the folder."


def open_file(filename):
    """Open an approved file inside an approved project directory."""

    if not isinstance(filename, str) or not filename.strip():
        return "Error: Please specify a valid file name."

    file_path = (PROJECT_DIR / filename).resolve()

    # Check that the file is inside an approved directory.
    if not is_path_within_allowed_directories(
        file_path,
        ALLOWED_DIRECTORIES
    ):
        return "Error: Access to this file is not allowed."

    # Check file extension.
    if file_path.suffix.lower() not in ALLOWED_FILE_EXTENSIONS:
        return "Error: This file type is not approved."

    if not file_path.exists():
        return "Error: File does not exist."

    if not file_path.is_file():
        return "Error: The specified path is not a file."

    try:
        # Always open Python scripts as text, never through
        # their default Windows file association.
        if file_path.suffix.lower() == ".py":
            subprocess.Popen(
                [
                    *ALLOWED_APPLICATIONS["notepad"],
                    str(file_path)
                ],
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            return (
                f"Successfully opened Python file in Notepad: {filename}"
            )

        # Other approved file types use their normal Windows handler.
        os.startfile(str(file_path))
        return f"Successfully opened file: {filename}"

    except OSError:
        return "Error: Could not open the file."

def get_system_info():
    """Return basic Windows and computer information."""

    return (
        f"Operating System: {platform.system()} {platform.release()}\n"
        f"Windows Version: {platform.version()}\n"
        f"Computer Name: {platform.node()}\n"
        f"Processor: {platform.processor()}\n"
        f"Python Version: {platform.python_version()}"
    )


def get_cpu_info():
    """Return CPU usage information."""

    cpu_usage = psutil.cpu_percent(interval=1)
    logical_cores = psutil.cpu_count(logical=True)
    physical_cores = psutil.cpu_count(logical=False)
    frequency = psutil.cpu_freq()

    frequency_text = (
        f"{frequency.current:.0f} MHz"
        if frequency else "Unavailable"
    )

    return (
        f"CPU Usage: {cpu_usage}%\n"
        f"Logical Cores: {logical_cores}\n"
        f"Physical Cores: {physical_cores}\n"
        f"Current Frequency: {frequency_text}"
    )


def get_ram_info():
    """Return system memory usage information."""

    memory = psutil.virtual_memory()

    total_gb = memory.total / (1024 ** 3)
    available_gb = memory.available / (1024 ** 3)
    used_gb = memory.used / (1024 ** 3)

    return (
        f"Total RAM: {total_gb:.2f} GB\n"
        f"Used RAM: {used_gb:.2f} GB\n"
        f"Available RAM: {available_gb:.2f} GB\n"
        f"RAM Usage: {memory.percent}%"
    )


def get_disk_info():
    """Return disk space information."""

    partitions = psutil.disk_partitions()
    results = []

    for partition in partitions:
        try:
            usage = psutil.disk_usage(partition.mountpoint)

            total_gb = usage.total / (1024 ** 3)
            used_gb = usage.used / (1024 ** 3)
            free_gb = usage.free / (1024 ** 3)

            results.append(
                f"Drive: {partition.device}\n"
                f"Total: {total_gb:.2f} GB\n"
                f"Used: {used_gb:.2f} GB\n"
                f"Free: {free_gb:.2f} GB\n"
                f"Usage: {usage.percent}%"
            )

        except PermissionError:
            continue

    return "\n\n".join(results) if results else "No accessible drives found."


def get_drive_info(drive_letter):
    """Return disk space information for one specific drive."""

    if not isinstance(drive_letter, str) or not drive_letter.strip():
        return "Invalid drive letter."

    drive_letter = drive_letter.strip().upper().rstrip(":\\")

    # Only accept a single drive letter.
    if len(drive_letter) != 1 or not drive_letter.isalpha():
        return "Invalid drive letter."

    drive_path = f"{drive_letter}:\\"

    if not os.path.exists(drive_path):
        return f"Drive {drive_letter}: does not exist or is unavailable."

    try:
        usage = psutil.disk_usage(drive_path)

        total_gb = usage.total / (1024 ** 3)
        used_gb = usage.used / (1024 ** 3)
        free_gb = usage.free / (1024 ** 3)

        return (
            f"Drive: {drive_letter}:\n"
            f"Total: {total_gb:.2f} GB\n"
            f"Used: {used_gb:.2f} GB\n"
            f"Free: {free_gb:.2f} GB\n"
            f"Usage: {usage.percent}%"
        )

    except PermissionError:
        return f"Permission denied when accessing drive {drive_letter}:"

    except OSError:
        return f"Could not retrieve information for drive {drive_letter}:"


def get_battery_info():
    """Return battery status if a battery is available."""

    battery = psutil.sensors_battery()

    if battery is None:
        return "No battery detected. This computer may be a desktop."

    status = "Charging" if battery.power_plugged else "Discharging"

    return (
        f"Battery Level: {battery.percent}%\n"
        f"Power Status: {status}"
    )


def get_running_processes(limit=20, sort_by="memory"):
    """Return currently running processes, sorted by memory usage."""

    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        return "Error: Process limit must be a positive integer."

    if sort_by not in ("memory", "cpu"):
        return "Error: Sort option must be 'memory' or 'cpu'."

    process_objects = [
        process
        for process in psutil.process_iter(
            ["pid", "name", "memory_info"]
        )
        if process.info["pid"] != 0
    ]

    # Start CPU measurements for all processes
    for process in process_objects:
        try:
            process.cpu_percent(interval=None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    # Allow one second for CPU measurements
    time.sleep(1)

    processes = []

    for process in process_objects:
        try:
            info = process.info

            memory_info = info.get("memory_info")

            if memory_info is None:
                continue

            memory_mb = memory_info.rss / (1024 ** 2)
            cpu_percent = process.cpu_percent(interval=None)

            processes.append({
                "pid": info["pid"],
                "name": info["name"] or "Unknown",
                "memory_mb": memory_mb,
                "cpu_percent": cpu_percent
            })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if sort_by == "cpu":
        processes.sort(
            key=lambda process: process["cpu_percent"],
            reverse=True
        )
        results = ["Top processes by CPU usage:"]

    else:
        processes.sort(
            key=lambda process: process["memory_mb"],
            reverse=True
        )
        results = ["Top processes by RAM usage:"]

    for process in processes[:limit]:
        results.append(
            f"{process['name']} "
            f"(PID: {process['pid']}) - "
            f"RAM: {process['memory_mb']:.1f} MB - "
            f"CPU: {process['cpu_percent']:.1f}%"
        )

    return "\n".join(results)


def get_process_details(target):
    """Return RAM and CPU usage for a specific application."""

    if not isinstance(target, str) or not target.strip():
        return "Please specify an application name."

    target = target.strip().lower()

    # Common application aliases
    aliases = {
        "ollama": "ollama",
        "vscode": "code",
        "vs code": "code",
        "visual studio code": "code"
    }

    search_name = aliases.get(target, target)

    process_objects = []

    for process in psutil.process_iter(
        ["pid", "name", "memory_info"]
    ):
        try:
            if search_name in (process.info["name"] or "").lower():
                process.cpu_percent(interval=None)
                process_objects.append(process)

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if not process_objects:
        return f"{target} is not currently running."

    # Measure all matching processes over one second
    time.sleep(1)

    total_memory = 0.0
    total_cpu = 0.0
    results = []

    for process in process_objects:
        try:
            info = process.info
            memory_info = info.get("memory_info")

            if memory_info is None:
                continue

            memory_mb = memory_info.rss / (1024 ** 2)
            cpu_percent = process.cpu_percent(interval=None)

            total_memory += memory_mb
            total_cpu += cpu_percent

            results.append(
                f"PID: {info['pid']} - "
                f"RAM: {memory_mb:.1f} MB - "
                f"CPU: {cpu_percent:.1f}%"
            )

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if not results:
        return f"Could not retrieve information for {target}."

    output = [
        f"Application: {target}",
        "Status: Running",
        f"Instances: {len(results)}",
        f"Total RAM: {total_memory:.1f} MB",
        f"Combined CPU usage: {total_cpu:.1f}%",
        "",
        "Process details:"
    ]

    output.extend(results)

    return "\n".join(output)


def get_gpu_info():
    """Return GPU utilization and memory usage for the Intel Arc B580."""

    adapter_luid = "luid_0x00000000_0x00010ba3_phys_0"

    command = (
        "$counters = Get-Counter "
        "'\\GPU Engine(*)\\Utilization Percentage',"
        "'\\GPU Adapter Memory(*)\\Dedicated Usage',"
        "'\\GPU Adapter Memory(*)\\Shared Usage'; "
        "$counters.CounterSamples | "
        "Where-Object { $_.Path -match '" + adapter_luid + "' } | "
        "Select-Object Path, CookedValue | "
        "ConvertTo-Json -Compress"
    )

    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                command
            ],
            capture_output=True,
            text=True,
            timeout=15
        )

        if result.returncode != 0:
            return "Could not retrieve GPU information: " + result.stderr.strip()

        import json

        samples = json.loads(result.stdout)

        if isinstance(samples, dict):
            samples = [samples]

        gpu_utilization = []
        dedicated_memory = None
        shared_memory = None

        for sample in samples:
            path = sample["Path"].lower()
            value = float(sample["CookedValue"])

            if "gpu engine" in path:
                gpu_utilization.append(value)

            elif "dedicated usage" in path:
                dedicated_memory = value

            elif "shared usage" in path:
                shared_memory = value

        if dedicated_memory is None or shared_memory is None:
            return "Could not retrieve complete GPU memory information."

        utilization = max(gpu_utilization, default=0.0)

        dedicated_gb = dedicated_memory / (1024 ** 3)
        shared_gb = shared_memory / (1024 ** 3)

        return (
            "GPU: Intel Arc B580\n"
            f"GPU utilization: {utilization:.1f}%\n"
            f"Dedicated GPU memory: {dedicated_gb:.2f} GB\n"
            f"Shared GPU memory: {shared_gb:.2f} GB"
        )

    except subprocess.TimeoutExpired:
        return "GPU monitoring timed out."

    except (OSError, ValueError, KeyError) as error:
        return f"GPU monitoring error: {error}"


def get_open_windows():
    """Retrieve visible Windows application windows."""

    if os.name != "nt":
        return []

    user32 = ctypes.WinDLL("user32", use_last_error=True)

    callback_type = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HWND,
        wintypes.LPARAM
    )

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL

    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int

    user32.GetWindowTextW.argtypes = [
        wintypes.HWND,
        wintypes.LPWSTR,
        ctypes.c_int
    ]
    user32.GetWindowTextW.restype = ctypes.c_int

    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD)
    ]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    user32.EnumWindows.argtypes = [
        callback_type,
        wintypes.LPARAM
    ]
    user32.EnumWindows.restype = wintypes.BOOL

    windows = []

    def enum_callback(hwnd, lparam):

        if not user32.IsWindowVisible(hwnd):
            return True

        title_length = user32.GetWindowTextLengthW(hwnd)

        if title_length <= 0:
            return True

        title_buffer = ctypes.create_unicode_buffer(
            title_length + 1
        )

        user32.GetWindowTextW(
            hwnd,
            title_buffer,
            len(title_buffer)
        )

        title = title_buffer.value.strip()

        if not title:
            return True

        pid = wintypes.DWORD()

        user32.GetWindowThreadProcessId(
            hwnd,
            ctypes.byref(pid)
        )

        try:
            process_name = psutil.Process(pid.value).name()

        except (
            psutil.NoSuchProcess,
            psutil.AccessDenied
        ):
            process_name = "Unknown"

        windows.append({
            "hwnd": int(hwnd),
            "title": title,
            "process": process_name,
            "pid": pid.value
        })

        return True

    callback_reference = callback_type(enum_callback)

    success = user32.EnumWindows(
        callback_reference,
        0
    )

    if not success:
        raise ctypes.WinError(ctypes.get_last_error())

    return sorted(
        windows,
        key=lambda window: (
            window["process"].lower(),
            window["title"].lower()
        )
    )


def list_open_windows():
    """Return a readable list of visible application windows."""

    try:
        windows = get_open_windows()

    except OSError as error:
        return f"Could not retrieve open windows: {error}"

    if not windows:
        return "No visible application windows found."

    output = ["Currently open application windows:"]

    for index, window in enumerate(windows, start=1):

        output.append(
            f"{index}. {window['title']} "
            f"| Application: {window['process']} "
            f"| PID: {window['pid']}"
        )

    return "\n".join(output)

def _find_window(target):
    """Find exactly one window using a safe title or process match."""

    if not isinstance(target, str) or not target.strip():
        return None, "Error: Please specify a window title or application."

    target = target.strip()

    if len(target) > 200:
        return None, "Error: Window search text is too long."

    windows = get_open_windows()

    if not windows:
        return None, "No visible application windows found."

    normalized = target.casefold()

    # Prefer an exact title match.
    matches = [
        window for window in windows
        if window["title"].casefold() == normalized
    ]

    # Otherwise match title text at safe boundaries.
    if not matches:

        def title_matches(title):
            title = title.casefold()
            start = title.find(normalized)

            while start != -1:
                end = start + len(normalized)

                left_valid = (
                    start == 0
                    or not (
                        title[start - 1].isalnum()
                        or title[start - 1] == "_"
                    )
                )

                right_valid = (
                    end == len(title)
                    or not (
                        title[end].isalnum()
                        or title[end] == "_"
                    )
                )

                if left_valid and right_valid:
                    return True

                start = title.find(normalized, start + 1)

            return False

        matches = [
            window for window in windows
            if title_matches(window["title"])
        ]

    # Finally, match the application name.
    if not matches:
        matches = [
            window for window in windows
            if Path(window["process"]).stem.casefold() == normalized
        ]

    if not matches:
        return None, f"No open window matched '{target}'."

    if len(matches) > 1:
        choices = "\n".join(
            f"- {window['title']} ({window['process']})"
            for window in matches
        )

        return None, (
            f"Multiple windows matched '{target}'. "
            f"Specify a more precise title:\n{choices}"
        )

    return matches[0], None


def focus_window(target):
    """Bring a uniquely identified application window to the foreground."""

    if os.name != "nt":
        return "Window management is only supported on Windows."

    try:
        selected, error = _find_window(target)

        if error:
            return error

        user32 = ctypes.WinDLL(
            "user32",
            use_last_error=True
        )

        user32.ShowWindow.argtypes = [
            wintypes.HWND,
            ctypes.c_int
        ]
        user32.ShowWindow.restype = wintypes.BOOL

        user32.SetForegroundWindow.argtypes = [
            wintypes.HWND
        ]
        user32.SetForegroundWindow.restype = wintypes.BOOL

        hwnd = wintypes.HWND(selected["hwnd"])

        # Restore the window if minimized.
        user32.ShowWindow(hwnd, 9)

        if not user32.SetForegroundWindow(hwnd):
            return (
                f"Windows did not allow focusing: "
                f"{selected['title']}"
            )

        return f"Successfully focused window: {selected['title']}"

    except (OSError, KeyError, TypeError, ValueError) as error:
        return f"Window focus error: {error}"

def _set_window_state(target, command, expected_state):
    """Safely change the state of one uniquely identified window."""

    if os.name != "nt":
        return "Window management is only supported on Windows."

    try:
        selected, error = _find_window(target)

        if error:
            return error

        user32 = ctypes.WinDLL(
            "user32",
            use_last_error=True
        )

        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL

        user32.ShowWindow.argtypes = [
            wintypes.HWND,
            ctypes.c_int
        ]
        user32.ShowWindow.restype = wintypes.BOOL

        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL

        user32.IsZoomed.argtypes = [wintypes.HWND]
        user32.IsZoomed.restype = wintypes.BOOL

        hwnd = wintypes.HWND(selected["hwnd"])

        if not user32.IsWindow(hwnd):
            return "Error: The selected window no longer exists."

        user32.ShowWindow(hwnd, command)

        # Verify the resulting window state.
        if expected_state == "minimized":
            success = bool(user32.IsIconic(hwnd))

        elif expected_state == "maximized":
            success = bool(user32.IsZoomed(hwnd))

        else:
            success = (
                not user32.IsIconic(hwnd)
                and not user32.IsZoomed(hwnd)
            )

        if not success:
            return (
                f"Windows could not {expected_state} "
                f"window: {selected['title']}"
            )

        return (
            f"Successfully {expected_state} "
            f"window: {selected['title']}"
        )

    except (OSError, KeyError, TypeError, ValueError) as error:
        return f"Window management error: {error}"


def minimize_window(target):
    """Minimize a uniquely identified application window."""

    return _set_window_state(target, 6, "minimized")


def maximize_window(target):
    """Maximize a uniquely identified application window."""

    return _set_window_state(target, 3, "maximized")


def restore_window(target):
    """Restore a minimized or maximized application window."""

    return _set_window_state(target, 9, "restored")

def close_window(target):
    """Request a normal, non-forced close of one identified window."""

    if os.name != "nt":
        return "Window management is only supported on Windows."

    try:
        selected, error = _find_window(target)

        if error:
            return error

        user32 = ctypes.WinDLL(
            "user32",
            use_last_error=True
        )

        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL

        user32.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM
        ]
        user32.PostMessageW.restype = wintypes.BOOL

        hwnd = wintypes.HWND(selected["hwnd"])

        if not user32.IsWindow(hwnd):
            return "Error: The selected window no longer exists."

        WM_CLOSE = 0x0010

        if not user32.PostMessageW(
            hwnd,
            WM_CLOSE,
            0,
            0
        ):
            return (
                f"Windows could not send a close request "
                f"to: {selected['title']}"
            )

        return (
            f"Close request sent to: {selected['title']}. "
            "The application may ask you to save changes."
        )

    except (OSError, KeyError, TypeError, ValueError) as error:
        return f"Window close error: {error}"

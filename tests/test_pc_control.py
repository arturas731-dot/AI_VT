
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import os
import subprocess
import src.pc_control as pc_control


class PCControlTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.data_dir = self.root / "data"
        self.source_dir = self.root / "src"
        self.data_dir.mkdir()
        self.source_dir.mkdir()

        replacements = {
            "PROJECT_DIR": self.root,
            "ALLOWED_DIRECTORIES": {
                self.data_dir.resolve(),
                self.source_dir.resolve()
            }
        }

        for name, value in replacements.items():
            context = patch.object(pc_control, name, value)
            context.start()
            self.addCleanup(context.stop)

        self.addCleanup(self.temp_dir.cleanup)

    def create_directory_junction_or_skip(self, link_path, target_path):
        if os.name == "nt":
            command = (
                f'mklink /J "{link_path}" "{target_path}"'
            )
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True
            )

            if result.returncode != 0:
                self.skipTest(
                    f"Could not create directory junction: "
                    f"{result.stderr or result.stdout}"
                )

            self.addCleanup(link_path.rmdir)
        else:
            try:
                link_path.symlink_to(
                    target_path,
                    target_is_directory=True
                )
            except (OSError, NotImplementedError) as error:
                self.skipTest(str(error))

            self.addCleanup(link_path.unlink)

    # APPLICATION MANAGEMENT

    def test_open_approved_application_alias(self):
        with (
            patch("src.pc_control.shutil.which",
                  return_value="notepad.exe"),
            patch("src.pc_control.subprocess.Popen") as popen
        ):
            result = pc_control.open_application("text editor")

        self.assertIn("Successfully launched", result)
        popen.assert_called_once()

        self.assertFalse(
            popen.call_args.kwargs["shell"]
        )

    def test_open_firefox_application(self):
        firefox_path = (
            r"C:\Program Files\Mozilla Firefox\firefox.exe"
        )

        with (
            patch(
                "src.pc_control.shutil.which",
                return_value=firefox_path
            ) as which,
            patch("src.pc_control.subprocess.Popen") as popen
        ):
            result = pc_control.open_application("mozilla firefox")

        self.assertIn("Successfully launched firefox", result)
        which.assert_called_once_with(firefox_path)

        popen.assert_called_once()
        self.assertEqual(
            popen.call_args.args[0],
            [firefox_path]
        )
        self.assertFalse(popen.call_args.kwargs["shell"])

    def test_reject_unapproved_application(self):
        with patch("src.pc_control.subprocess.Popen") as popen:
            result = pc_control.open_application("unknown application")

        self.assertIn("not an approved application", result)
        popen.assert_not_called()

    def test_reject_empty_application_name(self):
        result = pc_control.open_application(" ")
        self.assertIn("valid application name", result)

    def test_application_not_installed(self):
        with patch(
            "src.pc_control.shutil.which",
            return_value=None
        ):
            result = pc_control.open_application("Notepad")

        self.assertIn("not installed", result)

    def test_open_application_uses_verified_executable_path(self):
        verified_executable = (
            r"C:\Windows\System32\notepad.exe"
        )

        with (
            patch(
                "src.pc_control.shutil.which",
                return_value=verified_executable
            ) as which,
            patch("src.pc_control.subprocess.Popen") as popen
        ):
            result = pc_control.open_application("notepad")

        self.assertIn("Successfully launched notepad", result)

        which.assert_called_once_with("notepad.exe")

        popen.assert_called_once_with(
            [verified_executable],
            shell=False,
            stdin=pc_control.subprocess.DEVNULL,
            stdout=pc_control.subprocess.DEVNULL,
            stderr=pc_control.subprocess.DEVNULL
        )

    def test_list_applications(self):
        with patch(
            "src.pc_control.shutil.which",
            side_effect=[
                "notepad.exe",
                None,
                None,
                r"C:\Program Files\Mozilla Firefox\firefox.exe"
            ]
        ):
            result = pc_control.list_applications()

        self.assertIn("notepad", result)
        self.assertIn("firefox", result)

    # FOLDER ACCESS

    def test_open_approved_folder(self):
        with patch.object(
            pc_control.os,
            "startfile",
            create=True
        ) as startfile:
            result = pc_control.open_folder("data")

        self.assertIn("Successfully opened folder", result)
        startfile.assert_called_once()

    def test_reject_folder_outside_approved_directories(self):
        outside = self.root / "private"
        outside.mkdir()

        result = pc_control.open_folder("private")

        self.assertIn("not allowed", result)

    def test_reject_missing_folder(self):
        result = pc_control.open_folder("data/missing")

        self.assertIn("does not exist", result)

    # FILE ACCESS

    def test_open_approved_file(self):
        test_file = self.data_dir / "sample.txt"
        test_file.write_text("Test content", encoding="utf-8")

        with patch.object(
            pc_control.os,
            "startfile",
            create=True
        ) as startfile:
            result = pc_control.open_file("data/sample.txt")

        self.assertIn("Successfully opened file", result)
        startfile.assert_called_once()

    def test_open_python_file_in_notepad_safely(self):
        test_file = self.data_dir / "sample.py"
        test_file.write_text(
            "print('This must not execute')",
            encoding="utf-8"
        )

        with (
            patch("src.pc_control.subprocess.Popen") as popen,
            patch.object(
                pc_control.os,
                "startfile",
                create=True
            ) as startfile
        ):
            result = pc_control.open_file("data/sample.py")

        self.assertIn("Python file in Notepad", result)

        popen.assert_called_once_with(
            ["notepad.exe", str(test_file.resolve())],
            shell=False,
            stdin=pc_control.subprocess.DEVNULL,
            stdout=pc_control.subprocess.DEVNULL,
            stderr=pc_control.subprocess.DEVNULL
        )

        startfile.assert_not_called()

    def test_reject_file_outside_approved_directories(self):
        (self.root / "secret.txt").write_text("Private")

        result = pc_control.open_file("secret.txt")

        self.assertIn("not allowed", result)

    def test_reject_unsupported_file(self):
        (self.data_dir / "program.exe").write_text("Test")

        result = pc_control.open_file("data/program.exe")

        self.assertIn("not approved", result)

    def test_reject_file_path_traversal(self):
        result = pc_control.open_file("../secret.txt")

        self.assertIn("not allowed", result)

    def test_open_file_rejects_external_directory_junction(self):
        outside_dir = self.root / "private"
        outside_dir.mkdir()

        secret_file = outside_dir / "secret.txt"
        secret_file.write_text("Private", encoding="utf-8")

        link_path = self.data_dir / "external"

        self.create_directory_junction_or_skip(
            link_path,
            outside_dir
        )

        with patch.object(
            pc_control.os,
            "startfile",
            create=True
        ) as startfile:
            result = pc_control.open_file(
                "data/external/secret.txt"
            )

        self.assertIn("not allowed", result)
        startfile.assert_not_called()

    def test_open_folder_rejects_external_directory_junction(self):
        outside_dir = self.root / "private"
        outside_dir.mkdir()

        link_path = self.data_dir / "external"

        self.create_directory_junction_or_skip(
            link_path,
            outside_dir
        )

        with patch.object(
            pc_control.os,
            "startfile",
            create=True
        ) as startfile:
            result = pc_control.open_folder("data/external")

        self.assertIn("not allowed", result)
        startfile.assert_not_called()

    # SYSTEM INFORMATION

    def test_system_information(self):
        result = pc_control.get_system_info()

        self.assertIn("Operating System:", result)
        self.assertIn("Python Version:", result)
        self.assertIn("Processor:", result)

    def test_cpu_information(self):
        frequency = SimpleNamespace(current=3400)

        with (
            patch("src.pc_control.psutil.cpu_percent",
                  return_value=12.5),
            patch("src.pc_control.psutil.cpu_count",
                  side_effect=[16, 8]),
            patch("src.pc_control.psutil.cpu_freq",
                  return_value=frequency)
        ):
            result = pc_control.get_cpu_info()

        self.assertIn("CPU Usage: 12.5%", result)
        self.assertIn("Logical Cores: 16", result)
        self.assertIn("Physical Cores: 8", result)
        self.assertIn("3400 MHz", result)

    def test_cpu_frequency_unavailable(self):
        with (
            patch("src.pc_control.psutil.cpu_percent",
                  return_value=0),
            patch("src.pc_control.psutil.cpu_count",
                  side_effect=[16, 8]),
            patch("src.pc_control.psutil.cpu_freq",
                  return_value=None)
        ):
            result = pc_control.get_cpu_info()

        self.assertIn("Unavailable", result)

    def test_ram_information(self):
        ram = SimpleNamespace(
            total=16 * 1024**3,
            available=8 * 1024**3,
            used=8 * 1024**3,
            percent=50.0
        )

        with patch(
            "src.pc_control.psutil.virtual_memory",
            return_value=ram
        ):
            result = pc_control.get_ram_info()

        self.assertIn("Total RAM: 16.00 GB", result)
        self.assertIn("Used RAM: 8.00 GB", result)
        self.assertIn("RAM Usage: 50.0%", result)

    def test_disk_information(self):
        partition = SimpleNamespace(
            device="C:",
            mountpoint="C:\\"
        )

        usage = SimpleNamespace(
            total=500 * 1024**3,
            used=250 * 1024**3,
            free=250 * 1024**3,
            percent=50.0
        )

        with (
            patch("src.pc_control.psutil.disk_partitions",
                  return_value=[partition]),
            patch("src.pc_control.psutil.disk_usage",
                  return_value=usage)
        ):
            result = pc_control.get_disk_info()

        self.assertIn("Drive: C:", result)
        self.assertIn("Total: 500.00 GB", result)

    def test_invalid_drive_letter(self):
        for drive in ["", " ", "CC", "123", None]:
                with self.subTest(drive=drive):
                    result = pc_control.get_drive_info(drive)
                    self.assertEqual(result, "Invalid drive letter.")

    def test_valid_drive_path_format(self):
        usage = SimpleNamespace(
            total=500 * 1024**3,
            used=250 * 1024**3,
            free=250 * 1024**3,
            percent=50.0
        )

        with (
            patch("src.pc_control.os.path.exists", return_value=True),
            patch("src.pc_control.psutil.disk_usage", return_value=usage)
        ):
            result = pc_control.get_drive_info("C:\\")

        self.assertIn("Drive: C:", result)
        self.assertIn("Total: 500.00 GB", result)

    def test_missing_drive(self):
        with patch(
            "src.pc_control.os.path.exists",
            return_value=False
        ):
            result = pc_control.get_drive_info("Z")

        self.assertIn("does not exist", result)

    def test_battery_not_detected(self):
        with patch(
            "src.pc_control.psutil.sensors_battery",
            return_value=None
        ):
            result = pc_control.get_battery_info()

        self.assertIn("No battery detected", result)

    # PROCESS MONITORING

    def test_invalid_process_limit(self):
        for limit in [0, -1, True, "20"]:
            with self.subTest(limit=limit):
                result = pc_control.get_running_processes(limit=limit)
                self.assertIn("positive integer", result)

    def test_invalid_process_sort_option(self):
        result = pc_control.get_running_processes(sort_by="invalid")
        self.assertIn("Sort option must be", result)

    def test_running_process_sorting(self):
        process = unittest.mock.Mock()

        process.info = {
            "pid": 1234,
            "name": "firefox.exe",
            "memory_info": SimpleNamespace(
                rss=100 * 1024**2
            )
        }

        process.cpu_percent.side_effect = [0.0, 7.5]

        with (
            patch("src.pc_control.psutil.process_iter",
                  return_value=[process]),
            patch("src.pc_control.time.sleep")
        ):
            result = pc_control.get_running_processes(
                limit=5,
                sort_by="memory"
            )

        self.assertIn("Top processes by RAM usage", result)
        self.assertIn("firefox.exe", result)
        self.assertIn("100.0 MB", result)

    def test_process_details_firefox(self):
        process = unittest.mock.Mock()

        process.info = {
            "pid": 1234,
            "name": "firefox.exe",
            "memory_info": SimpleNamespace(
                rss=200 * 1024**2
            )
        }

        process.cpu_percent.side_effect = [0.0, 12.5]

        with (
            patch("src.pc_control.psutil.process_iter",
                  return_value=[process]),
            patch("src.pc_control.time.sleep")
        ):
            result = pc_control.get_process_details("Firefox")

        self.assertIn("Application: firefox", result)
        self.assertIn("Status: Running", result)
        self.assertIn("Total RAM: 200.0 MB", result)
        self.assertIn("Combined CPU usage: 12.5%", result)

    def test_process_not_running(self):
        with patch(
            "src.pc_control.psutil.process_iter",
            return_value=[]
        ):
            result = pc_control.get_process_details("Firefox")

        self.assertIn("not currently running", result)

    # WINDOW MANAGEMENT

    def test_list_open_windows(self):
        windows = [
            {
                "hwnd": 123,
                "title": "Firefox - YouTube",
                "process": "firefox.exe",
                "pid": 13476
            },
            {
                "hwnd": 456,
                "title": "Visual Studio Code",
                "process": "Code.exe",
                "pid": 11552
            }
        ]

        with patch(
            "src.pc_control.get_open_windows",
            return_value=windows
        ):
            result = pc_control.list_open_windows()

        self.assertIn("Firefox - YouTube", result)
        self.assertIn("firefox.exe", result)
        self.assertIn("13476", result)

        self.assertIn("Visual Studio Code", result)
        self.assertIn("Code.exe", result)
        self.assertIn("11552", result)

    def test_list_open_windows_empty(self):
        with patch(
            "src.pc_control.get_open_windows",
            return_value=[]
        ):
            result = pc_control.list_open_windows()

        self.assertIn("No visible application windows", result)

    def test_list_open_windows_handles_error(self):
        with patch(
            "src.pc_control.get_open_windows",
            side_effect=OSError("Windows API unavailable")
        ):
            result = pc_control.list_open_windows()

        self.assertIn("Could not retrieve open windows", result)

    def test_focus_window_successfully_activates_unique_match(self):
        windows = [
            {
                "hwnd": 123,
                "title": "Main Browser",
                "process": "firefox.exe",
                "pid": 456
            }
        ]

        user32 = Mock()

        with (
            patch(
                "src.pc_control.get_open_windows",
                return_value=windows
            ),
            patch(
                "src.pc_control.ctypes.WinDLL",
                return_value=user32
            ) as win_dll
        ):
            result = pc_control.focus_window("Firefox")

        self.assertIn("Successfully focused window", result)

        win_dll.assert_called_once_with(
            "user32",
            use_last_error=True
        )

        self.assertEqual(
            user32.ShowWindow.call_args.args[0].value,
            123
        )
        self.assertEqual(user32.ShowWindow.call_args.args[1], 9)

        self.assertEqual(
            user32.SetForegroundWindow.call_args.args[0].value,
            123
        )

    def test_focus_window_rejects_ambiguous_match(self):
        windows = [
            {
                "hwnd": 123,
                "title": "Firefox - YouTube",
                "process": "firefox.exe",
                "pid": 456
            },
            {
                "hwnd": 789,
                "title": "Firefox - Other tab",
                "process": "firefox.exe",
                "pid": 456
            }
        ]

        with (
            patch(
                "src.pc_control.get_open_windows",
                return_value=windows
            ),
            patch("src.pc_control.ctypes.WinDLL") as win_dll
        ):
            result = pc_control.focus_window("Firefox")

        self.assertIn("Multiple windows matched", result)
        win_dll.assert_not_called()

    def test_focus_window_rejects_unknown_target(self):
        with patch(
            "src.pc_control.get_open_windows",
            return_value=[]
        ):
            result = pc_control.focus_window("Unknown application")

        self.assertIn("No visible application windows", result)

    def test_focus_window_handles_foreground_denial(self):
        windows = [
            {
                "hwnd": 123,
                "title": "Main Browser",
                "process": "firefox.exe",
                "pid": 456
            }
        ]

        user32 = Mock()
        user32.SetForegroundWindow.return_value = False

        with (
            patch(
                "src.pc_control.get_open_windows",
                return_value=windows
            ),
            patch(
                "src.pc_control.ctypes.WinDLL",
                return_value=user32
            )
        ):
            result = pc_control.focus_window("Firefox")

        self.assertIn("Windows did not allow focusing", result)

    def test_focus_window_rejects_partial_filename_match(self):
        windows = [
            {
                "hwnd": 123,
                "title": "test_pc_control.py - AI_VT - Visual Studio Code",
                "process": "Code.exe",
                "pid": 11552
            }
        ]

        with (
            patch(
                "src.pc_control.get_open_windows",
                return_value=windows
            ),
            patch("src.pc_control.ctypes.WinDLL") as win_dll
        ):
            result = pc_control.focus_window(
                "pc_control.py - AI_VT - Visual Studio Code"
            )

        self.assertIn("No open window matched", result)
        win_dll.assert_not_called()

    def test_minimize_window(self):
        windows = [{
            "hwnd": 123,
            "title": "Firefox",
            "process": "firefox.exe",
            "pid": 456
        }]

        user32 = Mock()
        user32.IsWindow.return_value = True
        user32.IsIconic.return_value = True

        with (
            patch("src.pc_control.get_open_windows", return_value=windows),
            patch("src.pc_control.ctypes.WinDLL", return_value=user32)
        ):
            result = pc_control.minimize_window("Firefox")

        self.assertIn("Successfully minimized", result)
        self.assertEqual(user32.ShowWindow.call_args.args[1], 6)

    def test_maximize_window(self):
        windows = [{
            "hwnd": 123,
            "title": "Firefox",
            "process": "firefox.exe",
            "pid": 456
        }]

        user32 = Mock()
        user32.IsWindow.return_value = True
        user32.IsZoomed.return_value = True

        with (
            patch("src.pc_control.get_open_windows", return_value=windows),
            patch("src.pc_control.ctypes.WinDLL", return_value=user32)
        ):
            result = pc_control.maximize_window("Firefox")

        self.assertIn("Successfully maximized", result)
        self.assertEqual(user32.ShowWindow.call_args.args[1], 3)

    def test_restore_window(self):
        windows = [{
            "hwnd": 123,
            "title": "Firefox",
            "process": "firefox.exe",
            "pid": 456
        }]

        user32 = Mock()
        user32.IsWindow.return_value = True
        user32.IsIconic.return_value = False
        user32.IsZoomed.return_value = False

        with (
            patch("src.pc_control.get_open_windows", return_value=windows),
            patch("src.pc_control.ctypes.WinDLL", return_value=user32)
        ):
            result = pc_control.restore_window("Firefox")

        self.assertIn("Successfully restored", result)
        self.assertEqual(user32.ShowWindow.call_args.args[1], 9)

    def test_minimize_window_detects_failed_operation(self):
        windows = [{
            "hwnd": 123,
            "title": "Firefox",
            "process": "firefox.exe",
            "pid": 456
        }]

        user32 = Mock()
        user32.IsWindow.return_value = True
        user32.IsIconic.return_value = False

        with (
            patch("src.pc_control.get_open_windows", return_value=windows),
            patch("src.pc_control.ctypes.WinDLL", return_value=user32)
        ):
            result = pc_control.minimize_window("Firefox")

        self.assertIn("could not minimized", result)

    def test_close_window_sends_normal_close_request(self):
        windows = [{
            "hwnd": 123,
            "title": "Firefox",
            "process": "firefox.exe",
            "pid": 456
        }]

        user32 = Mock()
        user32.IsWindow.return_value = True
        user32.PostMessageW.return_value = True

        with (
            patch("src.pc_control.get_open_windows", return_value=windows),
            patch("src.pc_control.ctypes.WinDLL", return_value=user32)
        ):
            result = pc_control.close_window("Firefox")

        self.assertIn("Close request sent", result)
        self.assertIn("save changes", result)

        self.assertEqual(
            user32.PostMessageW.call_args.args[0].value,
            123
        )
        self.assertEqual(
            user32.PostMessageW.call_args.args[1],
            0x0010
        )

    def test_close_window_rejects_missing_window(self):
        with patch(
            "src.pc_control.get_open_windows",
            return_value=[]
        ):
            result = pc_control.close_window("Firefox")

        self.assertIn("No visible application windows", result)

    def test_close_window_handles_windows_api_failure(self):
        windows = [{
            "hwnd": 123,
            "title": "Firefox",
            "process": "firefox.exe",
            "pid": 456
        }]

        user32 = Mock()
        user32.IsWindow.return_value = True
        user32.PostMessageW.return_value = False

        with (
            patch("src.pc_control.get_open_windows", return_value=windows),
            patch("src.pc_control.ctypes.WinDLL", return_value=user32)
        ):
            result = pc_control.close_window("Firefox")

        self.assertIn("could not send a close request", result)

    # GPU MONITORING

    def test_gpu_information(self):
        samples = [
            {
                "Path": r"\\desktop-test\gpu engine(pid_10116_luid_0x00000000_0x00010ba3_phys_0_eng_0_engtype_3d)\utilization percentage",
                "CookedValue": 25.5
            },
            {
                "Path": r"\\desktop-test\gpu adapter memory(luid_0x00000000_0x00010ba3_phys_0)\dedicated usage",
                "CookedValue": 1024**3
            },
            {
                "Path": r"\\desktop-test\gpu adapter memory(luid_0x00000000_0x00010ba3_phys_0)\shared usage",
                "CookedValue": 512 * 1024**2
            }
        ]

        completed = SimpleNamespace(
            returncode=0,
            stdout=json.dumps(samples),
            stderr=""
        )

        with patch(
            "src.pc_control.subprocess.run",
            return_value=completed
        ) as run_mock:
            result = pc_control.get_gpu_info()

        powershell_command = run_mock.call_args.args[0][3]

        self.assertIn(
            "luid_0x00000000_0x00010ba3_phys_0",
            powershell_command
        )

        self.assertIn("Intel Arc B580", result)
        self.assertIn("25.5%", result)
        self.assertIn("1.00 GB", result)
        self.assertIn("0.50 GB", result)

    def test_gpu_monitoring_timeout(self):
        with patch(
            "src.pc_control.subprocess.run",
            side_effect=pc_control.subprocess.TimeoutExpired(
                cmd="powershell.exe",
                timeout=15
            )
        ):
            result = pc_control.get_gpu_info()

        self.assertIn("timed out", result)

    def test_gpu_monitoring_incomplete_data(self):
        completed = SimpleNamespace(
            returncode=0,
            stdout="[]",
            stderr=""
        )

        with patch(
            "src.pc_control.subprocess.run",
            return_value=completed
        ):
            result = pc_control.get_gpu_info()

        self.assertIn("complete GPU memory information", result)


if __name__ == "__main__":
    unittest.main()

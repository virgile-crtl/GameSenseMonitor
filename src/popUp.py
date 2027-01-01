import ctypes
import sys
import subprocess


class Popup(Exception):

    def error(self, short_message, full_message):
        print(full_message)
        result = ctypes.windll.user32.MessageBoxW(0, f"{short_message}\n\nsee more ?", "GameSenseMonitor", 0x00000014)
        if result == 6:
            ctypes.windll.user32.MessageBoxW(0, full_message, "Détails de l'erreur", 0x00000040)

    def sonar_switching(self):
        result = ctypes.windll.user32.MessageBoxW(0, "Device switching is enabled in both Sonar and GameSenseMonitor.\n\n" +
            "Turn it off in Sonar: select a device > Device Manager > Automatic backup device switch.\n\n" +
            "Try Again: check again\n" +
            "Continue: start with device switching disabled in GameSenseMonitor\n" +
            "Cancel: quit", "GameSenseMonitor", 0x00000036)
        return {10: "retry", 11: "disable"}.get(result, "quit")

    def error_restart(self, short_message, full_message, menu):
        print(full_message)
        result = ctypes.windll.user32.MessageBoxW(0, f"{short_message}\n\nsee more (click Continue)?", "GameSenseMonitor", 0x00000016)
        if result == 11:
            result = ctypes.windll.user32.MessageBoxW(0, full_message, "Détails de l'erreur", 0x00000045)
            if result == 4:
                self.restart(menu)
        elif result == 10:
            self.restart(menu)

    def restart(self, menu):
        menu.terminate()
        menu.join()
        # Popen doesn't wait: the old instance can exit right after
        subprocess.Popen([sys.executable, sys.argv[0]])
import ctypes, os
import sys
import subprocess


IPS_FORM = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{ Text = 'GameSenseMonitor'; ClientSize = '420,150'; TopMost = $true
    StartPosition = 'CenterScreen'; FormBorderStyle = 'FixedDialog'; MaximizeBox = $false; MinimizeBox = $false }
$label = New-Object Windows.Forms.Label -Property @{ Text = $env:FORM_TEXT; Location = '12,12'; Size = '396,56' }
$ips = New-Object Windows.Forms.TextBox -Property @{ Text = $env:CURRENT_IPS; Location = '12,74'; Width = 396 }
$ok = New-Object Windows.Forms.Button -Property @{ Text = 'OK'; DialogResult = 'OK'; Location = '252,112' }
$cancel = New-Object Windows.Forms.Button -Property @{ Text = 'Cancel'; DialogResult = 'Cancel'; Location = '333,112' }
$form.Controls.AddRange(@($ips, $ok, $cancel, $label))
$form.AcceptButton = $ok
$form.CancelButton = $cancel
if ($form.ShowDialog() -ne 'OK') { exit 1 }
$ips.Text
"""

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

    def ask_device_ips(self, target, current_ips):
        text = (f"IP addresses of the devices allowed to access {target}, separated by commas.\n\n" +
            "Leave empty to allow every device of your private network.")
        result = subprocess.run(["powershell", "-NoProfile", "-Command", IPS_FORM], capture_output=True, text=True,
            env={**os.environ, "FORM_TEXT": text, "CURRENT_IPS": current_ips}, creationflags=subprocess.CREATE_NO_WINDOW)
        return result.stdout.strip() if result.returncode == 0 else None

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
import os, subprocess, sys
from utils import get_resource_path

SONAR_RULE = "GameSenseMonitor Sonar"
PHONEBOX_RULE = "GameSenseMonitor PhoneBox"
# The app can be started from its short path (GAMESE~1), which the firewall refuses
APP_EXE = os.path.realpath(get_resource_path("GameSenseMonitor.exe"))
PHONEBOX_EXE = os.path.join(os.environ["LOCALAPPDATA"], "PhoneBox", "app", "PhoneBoxAgent.exe")
PHONEBOX_PORT = 8766

def run_netsh(*args):
    return subprocess.run(["netsh", "advfirewall", "firewall", *args], creationflags=subprocess.CREATE_NO_WINDOW)

def delete_program_rules(program):
    # The other rules of the program (Windows prompt, rules added by hand) would override ours
    run_netsh("delete", "rule", "name=all", f"program={program}")

def add_rule(name, program, ips, port):
    # Without list: every device of the local network, only if Windows considers it private
    scope = [f"remoteip={','.join(ips)}"] if ips else ["remoteip=localsubnet", "profile=private"]
    run_netsh("add", "rule", f"name={name}", "dir=in", "action=allow", "protocol=TCP",
        f"localport={port}", f"program={program}", *scope).check_returncode()

def open_sonar(ips, port):
    close_sonar()
    delete_program_rules(APP_EXE)
    # Not compiled by Nuitka: python.exe is the program that listens
    program = APP_EXE if os.path.exists(APP_EXE) else sys.executable
    add_rule(SONAR_RULE, program, ips, port)

def close_sonar():
    run_netsh("delete", "rule", f"name={SONAR_RULE}")

def open_phonebox(ips):
    delete_program_rules(PHONEBOX_EXE)
    # Without list: Windows asks again at the next start of PhoneBox, as after its installation
    if ips:
        add_rule(PHONEBOX_RULE, PHONEBOX_EXE, ips, PHONEBOX_PORT)

def restart_phonebox():
    result = subprocess.run(["taskkill", "/f", "/im", os.path.basename(PHONEBOX_EXE)], creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode == 0:
        # Through the explorer: started directly, PhoneBox would inherit our administrator rights
        subprocess.Popen(["explorer", PHONEBOX_EXE])

import os, subprocess, tempfile
from xml.sax.saxutils import escape
from utils import get_resource_path

TASK_NAME = "GameSenseMonitor_Startup"
# XML because the schtasks options can't remove the default 72h limit, which would stop the app
TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <LogonTrigger><UserId>{user}</UserId><Delay>PT1M</Delay></LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>{exe}</Command></Exec>
  </Actions>
</Task>"""

def run_schtasks(*args):
    return subprocess.run(["schtasks", *args], creationflags=subprocess.CREATE_NO_WINDOW)

def create_startup_task():
    user = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
    xml = TASK_XML.format(user=escape(user), exe=escape(get_resource_path("GameSenseMonitor.exe")))
    path = os.path.join(tempfile.gettempdir(), "GameSenseMonitor_task.xml")
    with open(path, "w", encoding="utf-16") as task_file:
        task_file.write(xml)
    run_schtasks("/create", "/tn", TASK_NAME, "/xml", path, "/f").check_returncode()

def delete_startup_task():
    run_schtasks("/delete", "/tn", TASK_NAME, "/f")

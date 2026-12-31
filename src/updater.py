import os, subprocess, tempfile
import requests
from version import VERSION

LATEST_RELEASE_API = "https://api.github.com/repos/virgile-crtl/GameSenseMonitor/releases/latest"
INSTALLER_URL = "https://github.com/virgile-crtl/GameSenseMonitor/releases/latest/download/GameSenseMonitor_installer.exe"

def parse_version(version):
    return tuple(int(part) for part in version.lstrip("v").split("."))

def get_available_update():
    if VERSION is None:
        return None
    try:
        response = requests.get(LATEST_RELEASE_API, timeout=10)
        response.raise_for_status()
        latest = response.json()["tag_name"]
        return latest if parse_version(latest) > parse_version(VERSION) else None
    except (OSError, ValueError, KeyError) as e:
        # Offline or GitHub unavailable: the next check will retry
        print(f"Update check failed: {e}")
        return None

def download_installer():
    path = os.path.join(tempfile.gettempdir(), "GameSenseMonitor_installer.exe")
    with requests.get(INSTALLER_URL, stream=True, timeout=30) as response:
        response.raise_for_status()
        with open(path, "wb") as installer:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                installer.write(chunk)
    return path

def run_installer(path):
    # Popen doesn't wait: the app must exit so that its files can be replaced
    subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS"])

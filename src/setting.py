from pystray import MenuItem, Menu, Icon
from PIL import Image
from utils import get_resource_path
from popUp import Popup
from sonarServer import is_sonar_switching
from updater import get_available_update, download_installer
from firewall import PHONEBOX_EXE, open_sonar, close_sonar, open_phonebox, restart_phonebox
from startupTask import create_startup_task, delete_startup_task
import ipaddress, os, subprocess, threading, time, webbrowser

UPDATE_CHECK_INTERVAL = 6 * 60 * 60

class Setting:

    def __init__(self, infos, update, cpus, gpus):
        self.infos = infos
        self.update = update
        self.available_update = None
        self.downloading = False
        image = Image.open(get_resource_path("assets\\icons\\appIcon.ico"))
        menu = Menu(
            MenuItem(self.get_update_label, self.install_update,
                visible=lambda item: self.available_update is not None,
                enabled=lambda item: not self.downloading),
            MenuItem('Headset screen', Menu(
                MenuItem('Enabled', self.set_headset_enabled(True), checked=self.get_headset_enabled(True), radio=True),
                MenuItem('Disabled', self.set_headset_enabled(False), checked=self.get_headset_enabled(False), radio=True),
                Menu.SEPARATOR,
                MenuItem('Choose the event to send',Menu(
                    MenuItem('All monitoring info', self.set_current_event("ALL_MONITOR_INFO"), checked=self.get_current_event("ALL_MONITOR_INFO"), radio=True),
                    MenuItem('Hour and monitoring info', self.set_current_event("HOUR_TEMP_INFO"), checked=self.get_current_event("HOUR_TEMP_INFO"), radio=True)
                )),
                self.get_device_menu('CPU', "cpu", cpus),
                self.get_device_menu('GPU', "gpu", gpus),
                MenuItem('Refresh rate',Menu(
                    MenuItem('1s', self.set_refresh_rate(1), checked=self.get_refresh_rate(1), radio=True),
                    MenuItem('2s', self.set_refresh_rate(2), checked=self.get_refresh_rate(2), radio=True),
                    MenuItem('3s', self.set_refresh_rate(3), checked=self.get_refresh_rate(3), radio=True),
                    MenuItem('5s', self.set_refresh_rate(5), checked=self.get_refresh_rate(5), radio=True),
                    MenuItem('10s', self.set_refresh_rate(10), checked=self.get_refresh_rate(10), radio=True)
                )),
                MenuItem('The time to display infos',Menu(
                    MenuItem('3s', self.set_display_info_time(3), checked=self.get_display_info_time(3), radio=True),
                    MenuItem('15s', self.set_display_info_time(15), checked=self.get_display_info_time(15), radio=True),
                    MenuItem('30s', self.set_display_info_time(30), checked=self.get_display_info_time(30), radio=True),
                    MenuItem('45s', self.set_display_info_time(45), checked=self.get_display_info_time(45), radio=True),
                    MenuItem('60s', self.set_display_info_time(60), checked=self.get_display_info_time(60), radio=True),
                )),
                MenuItem('The time to display volume',Menu(
                    MenuItem('1s', self.set_display_vol_time(1), checked=self.get_display_vol_time(1), radio=True),
                    MenuItem('3s', self.set_display_vol_time(3), checked=self.get_display_vol_time(3), radio=True),
                    MenuItem('5s', self.set_display_vol_time(5), checked=self.get_display_vol_time(5), radio=True),
                    MenuItem('10s', self.set_display_vol_time(10), checked=self.get_display_vol_time(10), radio=True),
                    MenuItem('15s', self.set_display_vol_time(15), checked=self.get_display_vol_time(15), radio=True),
                    MenuItem('Never', self.set_display_vol_time(0), checked=self.get_display_vol_time(0), radio=True),

                )),
            )),
            MenuItem('Sonar screen', Menu(
                MenuItem('Disabled', self.set_sonar_screen("off"), checked=self.get_sonar_screen("off"), radio=True),
                MenuItem('Local', self.set_sonar_screen("local"), checked=self.get_sonar_screen("local"), radio=True),
                MenuItem('Local network', self.set_sonar_screen("network"), checked=self.get_sonar_screen("network"), radio=True)
            )),
            MenuItem('IP filtering', Menu(
                MenuItem('Sonar screen', self.run_in_thread(self.set_sonar_ips)),
                MenuItem('PhoneBox', self.run_in_thread(self.set_phonebox_ips), visible=os.path.exists(PHONEBOX_EXE))
            )),
            MenuItem('Device switching', Menu(
                MenuItem('Enabled', self.set_device_switching(True), checked=self.get_device_switching(True), radio=True),
                MenuItem('Disabled', self.set_device_switching(False), checked=self.get_device_switching(False), radio=True),
                Menu.SEPARATOR,
                MenuItem('Manage devices', self.open_devices_page)
            )),
            MenuItem('Launch app at startup',Menu(
                MenuItem('Yes', self.set_task_activation("Yes"), checked=self.get_task_activation("Yes"), radio=True),
                MenuItem('No', self.set_task_activation("No"), checked=self.get_task_activation("No"), radio=True)
            )),
            MenuItem('Quit', self.quit_action)
        )
        self.icon = Icon("appIcon", image, menu=menu, title="GameSenseMonitor")
        threading.Thread(target=self.watch_updates, daemon=True).start()
        self.icon.run()

    def quit_action(self, icon, item):
        self.icon.stop()

    def get_update_label(self, item):
        if self.downloading:
            return "Downloading update..."
        return f"Update available ({self.available_update})"

    def watch_updates(self):
        while self.available_update is None:
            self.available_update = get_available_update()
            if self.available_update is None:
                time.sleep(UPDATE_CHECK_INTERVAL)
        self.icon.update_menu()

    def install_update(self, icon, item):
        self.downloading = True
        # In a thread so that the tray menu stays responsive
        threading.Thread(target=self.download_update, daemon=True).start()

    def download_update(self):
        try:
            self.update["installer"] = download_installer()
            self.icon.stop()
        except OSError as e:
            self.downloading = False
            self.icon.update_menu()
            Popup().error("Error while downloading the update.", f"{e}")

    def set_headset_enabled(self, value):
        def inner(icon, item):
                self.infos["headset_enabled"] = value
                return self.infos["headset_enabled"]
        return inner

    def get_headset_enabled(self, value):
        def inner(item):
                return self.infos["headset_enabled"] == value
        return inner

    def set_sonar_screen(self, value):
        def inner(icon, item):
                if value == "network":
                    return self.enable_network()
                close_sonar()
                self.infos["sonar_screen"] = value
                return self.infos["sonar_screen"]
        return inner

    def enable_network(self):
        if self.apply_rule(open_sonar, self.infos["sonar_allowed_ips"], self.infos["sonar_ui_port"]):
            self.infos["sonar_screen"] = "network"

    def run_in_thread(self, action):
        # A dialog opened from the tray thread would block the icon
        def inner(icon, item):
            threading.Thread(target=action, daemon=True).start()
        return inner

    def set_sonar_ips(self):
        ips = self.ask_ips("Sonar screen", "sonar_allowed_ips", "allow every device of your private network")
        # Outside Local network, the port stays closed: the list is only saved
        if ips is not None and (self.infos["sonar_screen"] != "network" or
                self.apply_rule(open_sonar, ips, self.infos["sonar_ui_port"])):
            self.infos["sonar_allowed_ips"] = ips

    def set_phonebox_ips(self):
        ips = self.ask_ips("PhoneBox", "phonebox_allowed_ips", "remove the filter and restart PhoneBox")
        if ips is not None and self.apply_rule(open_phonebox, ips):
            self.infos["phonebox_allowed_ips"] = ips
            if not ips:
                restart_phonebox()

    def ask_ips(self, target, key, empty_effect):
        answer = Popup().ask_device_ips(target, ", ".join(self.infos[key]), empty_effect)
        if not answer:
            # None: cancelled, empty text: no filtering by IP
            return None if answer is None else []
        try:
            return [str(ipaddress.IPv4Address(ip.strip())) for ip in answer.split(",")]
        except ValueError as e:
            Popup().error("Invalid IP address.", f"{e}")
            return None

    def apply_rule(self, open_rule, *args):
        try:
            open_rule(*args)
            return True
        except (OSError, subprocess.CalledProcessError) as e:
            Popup().error("Error while creating the firewall rule.", f"{e}")
            return False

    def get_sonar_screen(self, value):
        def inner(item):
                return self.infos["sonar_screen"] == value
        return inner

    def set_device_switching(self, value):
        def inner(icon, item):
                if value and is_sonar_switching():
                    Popup().error("Turn off device switching in Sonar first.",
                        "In Sonar: select a device > Device Manager > Automatic backup device switch.")
                    return self.infos["device_switching"]
                self.infos["device_switching"] = value
                return self.infos["device_switching"]
        return inner

    def get_device_switching(self, value):
        def inner(item):
                return self.infos["device_switching"] == value
        return inner

    def open_devices_page(self, icon, item):
        webbrowser.open(f"http://127.0.0.1:{self.infos['sonar_ui_port']}/devices")

    def set_current_event(self, value):
        def inner(icon, item):
                self.infos["current_event"] = value
                return self.infos["current_event"]
        return inner

    def get_current_event(self, value):
        def inner(item):
                return self.infos["current_event"] == value
        return inner

    def get_device_menu(self, title, key, devices):
        return MenuItem(title, Menu(*[
            MenuItem(device, Menu(*[
                MenuItem(sensor, self.set_sensor(key, device, sensor), checked=self.get_sensor(key, device, sensor), radio=True)
                for sensor in sensors
            ]))
            for device, sensors in devices.items()
        ]), visible=bool(devices))

    def set_sensor(self, key, device, sensor):
        def inner(icon, item):
                self.infos.update({key: device, f"{key}_sensor": sensor})
        return inner

    def get_sensor(self, key, device, sensor):
        def inner(item):
                return self.infos[key] == device and self.infos[f"{key}_sensor"] == sensor
        return inner

    def set_display_vol_time(self, value):
        def inner(icon, item):
                self.infos["display_volume_time"] = value
                return self.infos["display_volume_time"]
        return inner

    def get_display_vol_time(self, value):
        def inner(item):
                return self.infos["display_volume_time"] == value
        return inner

    def set_display_info_time(self, value):
        def inner(icon, item):
                self.infos["display_info_time"] = value
                return self.infos["display_info_time"]
        return inner

    def get_display_info_time(self, value):
        def inner(item):
                return self.infos["display_info_time"] == value
        return inner

    def set_refresh_rate(self, value):
        def inner(icon, item):
                self.infos["refresh_rate"] = value
                return self.infos["refresh_rate"]
        return inner

    def get_refresh_rate(self, value):
        def inner(item):
                return self.infos["refresh_rate"] == value
        return inner

    def set_task_activation(self, value):
        def inner(item):
            if value == "Yes":
                try:
                    create_startup_task()
                except (OSError, subprocess.CalledProcessError) as e:
                    Popup().error("Error while creating the startup task.", f"{e}")
                    return self.infos["task_activation"]
            else:
                delete_startup_task()
            self.infos["task_activation"] = value
            return self.infos["task_activation"]
        return inner

    def get_task_activation(self, value):
        def inner(item):
            return self.infos["task_activation"] == value
        return inner


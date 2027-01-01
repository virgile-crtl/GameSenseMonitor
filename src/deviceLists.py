import json, os, re, threading, time
from urllib.parse import quote
from utils import get_resource_path

LISTS_PATH = get_resource_path("assets\\config\\deviceLists.json")
POLL_INTERVAL = 2
# Name of each channel in Sonar's device lists -> name of its output
CHANNELS = {"game": "game", "chatRender": "chat", "media": "media", "aux": "aux", "chatCapture": "mic"}


class SonarError(Exception):
    pass


class StaleListError(Exception):
    pass


def normalize_name(label):
    # Windows adds a number ("3- Arctis") each time it recreates a device
    return re.sub(r"\b\d+- ", "", label)


def is_available(device):
    # A wireless headset stays active when it is off, because its base is still plugged in
    return device["isActive"] and (device["isSteelseriesWirelessConnected"] or not device["isSteelseriesWirelessSupported"])


def import_devices(sonar_devices):
    active_names = {normalize_name(d["label"]) for d in sonar_devices if d["isActive"]}
    absent_names = set()
    entries = []
    for device in sonar_devices:
        name = normalize_name(device["label"])
        if not device["isActive"]:
            if name in active_names or name in absent_names:
                continue
            absent_names.add(name)
        entries.append({"id": device["id"], "name": name, "excluded": device["isExcluded"]})
    return entries


def merge_devices(entries, sonar_devices):
    active = {d["id"]: d for d in sonar_devices if d["isActive"]}
    known_ids = {entry["id"] for entry in entries}
    new_devices = [d for d in active.values() if d["id"] not in known_ids]
    merged = []
    for entry in entries:
        device = active.get(entry["id"])
        if not device:
            # Same device recreated by Windows with another id
            device = next((d for d in new_devices if normalize_name(d["label"]) == entry["name"]), None)
            if device:
                new_devices.remove(device)
        merged.append({
            "id": device["id"] if device else entry["id"],
            "name": normalize_name(device["label"]) if device else entry["name"],
            "excluded": entry["excluded"],
            "available": bool(device and is_available(device)),
        })
    for device in new_devices:
        merged.append({"id": device["id"], "name": normalize_name(device["label"]), "excluded": False,
            "available": is_available(device)})
    return merged


def load_lists():
    try:
        with open(LISTS_PATH, encoding="utf-8") as file:
            saved = json.load(file)
        return {channel: [{"id": e["id"], "name": e["name"], "excluded": e["excluded"]} for e in saved[channel]]
            for channel in CHANNELS}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"Device lists unreadable, importing them from Sonar again.\n{e}")
        return None


def save_lists(lists):
    content = {channel: [{"id": e["id"], "name": e["name"], "excluded": e["excluded"]} for e in entries]
        for channel, entries in lists.items()}
    temp_path = LISTS_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(content, file, indent=4, ensure_ascii=False)
    # Replace in one step: a crash mid-write never corrupts the saved lists
    os.replace(temp_path, LISTS_PATH)


class DeviceManager:

    def __init__(self, call_sonar):
        self.call_sonar = call_sonar
        self.lock = threading.Lock()
        self.lists = None
        self.outputs = {}
        self.last_outputs = {}
        self.manual = {}
        self.enabled = False
        self.sonar_auto_switch = False
        self.suspended = True
        self.ready = False

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            self.tick()
            time.sleep(POLL_INTERVAL)

    def tick(self):
        with self.lock:
            try:
                self.refresh()
                self.detect_manual_changes()
                self.switch_outputs()
                self.ready = True
            except Exception as e:
                if self.ready:
                    print(f"Device switching paused.\n{e}")
                self.ready = False
                # Outputs may change while Sonar restarts: that is not a choice of the user
                self.last_outputs.clear()

    def request(self, method, path):
        response = self.call_sonar(method, path)
        if response is None or not response.ok:
            raise SonarError(f"{method} {path}: {response.status_code if response is not None else 'no answer'}")
        return response

    def refresh(self):
        sonar_lists = self.request("GET", "/fallbackSettings/lists").json()
        self.sonar_auto_switch = self.request("GET", "/fallbackSettings/isEnabled").json()
        is_classic = self.request("GET", "/mode").json() == "classic"
        self.suspended = not self.enabled or self.sonar_auto_switch or not is_classic
        redirections = {r["id"]: r["deviceId"] for r in self.request("GET", "/classicRedirections").json()}
        self.outputs = {channel: redirections.get(name) for channel, name in CHANNELS.items()}
        previous = self.lists or load_lists()
        if not previous:
            # Importing now would lose the exclusions
            if not sonar_lists["game"]:
                raise SonarError("Sonar has no device yet")
            previous = {channel: import_devices(sonar_lists[channel]) for channel in CHANNELS}
        lists = {channel: merge_devices(previous[channel], sonar_lists[channel]) for channel in CHANNELS}
        if lists != self.lists:
            self.lists = lists
            save_lists(lists)

    def available_ids(self, channel):
        return [e["id"] for e in self.lists[channel] if e["available"]]

    def detect_manual_changes(self):
        if self.suspended:
            self.manual.clear()
            self.last_outputs.clear()
            return
        for channel, current in self.outputs.items():
            available = self.available_ids(channel)
            # Changed from GG or another page
            if channel in self.last_outputs and current != self.last_outputs[channel] and current in available:
                self.manual[channel] = current
            if self.manual.get(channel) not in available:
                self.manual.pop(channel, None)

    def automatic_id(self, channel):
        return next((e["id"] for e in self.lists[channel] if e["available"] and not e["excluded"]), None)

    def switch_outputs(self):
        if self.suspended:
            return
        for channel in self.lists:
            target = self.manual.get(channel) or self.automatic_id(channel)
            if target and target != self.outputs[channel]:
                self.send_output(channel, target)
            self.last_outputs[channel] = self.outputs[channel]

    def send_output(self, channel, device_id):
        self.request("PUT", f"/classicRedirections/{CHANNELS[channel]}/deviceId/{quote(device_id, safe='')}")
        self.outputs[channel] = device_id

    def check_ready(self):
        if not self.ready:
            raise SonarError("Sonar is not reachable")

    def get_state(self):
        with self.lock:
            self.check_ready()
            return {"enabled": self.enabled, "sonarAutoSwitch": self.sonar_auto_switch, "channels": {
                channel: {"manual": channel in self.manual, "current": self.outputs[channel], "devices": entries}
                for channel, entries in self.lists.items()}}

    def set_list(self, channel, order, excluded):
        with self.lock:
            self.check_ready()
            entries = {e["id"]: e for e in self.lists[channel]}
            if sorted(order) != sorted(entries) or not set(excluded) <= set(entries):
                raise StaleListError("The device list has changed")
            self.lists[channel] = [{**entries[id], "excluded": id in excluded} for id in order]
            save_lists(self.lists)
            if self.manual.get(channel) in excluded:
                del self.manual[channel]
            self.switch_outputs()

    def set_output(self, channel, device_id):
        with self.lock:
            self.check_ready()
            if device_id is None:
                self.manual.pop(channel, None)
                # Applied even when the automatic switching is suspended: the user asked for it
                target = self.automatic_id(channel)
                if target:
                    self.send_output(channel, target)
                    self.last_outputs[channel] = target
                return
            if device_id not in self.available_ids(channel):
                raise StaleListError("The device is no longer available")
            self.send_output(channel, device_id)
            self.manual[channel] = device_id
            self.last_outputs[channel] = device_id

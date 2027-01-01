import ipaddress, json, os, threading, warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests
from urllib3.exceptions import InsecureRequestWarning
from deviceLists import CHANNELS, SonarError, StaleListError
from utils import get_resource_path

# Only place where the listen address is chosen
LISTEN_ADDRESSES = {"off": "127.0.0.1", "local": "127.0.0.1", "network": "0.0.0.0"}
MAX_BODY_SIZE = 1048576
TIMEOUT = 5
PAGES = {
    "/devices": get_resource_path("assets\\web\\devices.html"),
    "/xeneon": get_resource_path("assets\\web\\sonar-xeneon.html"),
    "/phonebox": get_resource_path("assets\\web\\sonar-phonebox.html"),
    "/phonebox-compact": get_resource_path("assets\\web\\sonar-phonebox-compact.html"),
}
PROFILES_PATH = get_resource_path("assets\\config\\profiles.json")
EMPTY_PROFILES = b'{"active":"","profiles":[]}'
sonar_address = None

# GG serves a self-signed certificate on localhost. Set once here because
# warnings.catch_warnings() is not thread-safe and the server answers in several threads
warnings.filterwarnings("ignore", message=r"Unverified HTTPS request is being made to host '127\.0\.0\.1'",
    category=InsecureRequestWarning)


def is_allowed_host(host_header):
    # A domain name here means a web page trying DNS rebinding: only IPs and localhost are accepted
    if not host_header:
        return False
    if host_header.startswith("["):
        hostname = host_header[1:].split("]")[0]
    else:
        hostname = host_header.split(":")[0]
    if hostname == "localhost":
        return True
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        return False


def find_sonar_address():
    programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    try:
        props_path = os.path.join(programdata, "SteelSeries", "GG", "coreProps.json")
        if not os.path.exists(props_path):
            props_path = os.path.join(programdata, "SteelSeries", "SteelSeries Engine 3", "coreProps.json")
        with open(props_path) as file:
            gg_address = json.load(file)["ggEncryptedAddress"]
        response = requests.get(f"https://{gg_address}/subApps", verify=False, timeout=TIMEOUT)
        address = response.json()["subApps"]["sonar"]["metadata"]["webServerAddress"]
        return address.rstrip("/") or None
    except Exception as e:
        print(f"Sonar not found.\n{e}")
        return None


def call_sonar(method, path, body=None, headers=None):
    global sonar_address
    for _ in range(2):
        address = sonar_address or find_sonar_address()
        if not address:
            break
        try:
            response = requests.request(method, address + path, data=body, headers=headers, timeout=TIMEOUT)
            sonar_address = address
            return response
        except requests.exceptions.RequestException:
            # Sonar may have restarted on another port: look for it again
            sonar_address = None
    return None


def is_sonar_switching():
    response = call_sonar("GET", "/fallbackSettings/isEnabled")
    return bool(response and response.json())


class SonarRequestHandler(BaseHTTPRequestHandler):
    devices = None
    screen = None
    profiles_lock = threading.Lock()

    def do_GET(self):
        self.handle_request()

    def do_PUT(self):
        self.handle_request()

    def handle_request(self):
        try:
            if not is_allowed_host(self.headers.get("Host")):
                return self.send_body(403)
            # A target not starting with "/" (e.g. "@evil.com/x") would change the host of the relayed URL
            if not self.path.startswith("/"):
                return self.send_body(400)
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                length = -1
            if length < 0:
                return self.send_body(400)
            if length > MAX_BODY_SIZE:
                return self.send_body(413)
            body = self.rfile.read(length)
            path = self.path.split("?")[0]
            is_devices_route = path == "/bridge/devices" or path.startswith("/bridge/devices/")
            # Without Sonar screen, only the page opened from the tray menu is served
            if self.screen == "off" and path != "/devices" and not is_devices_route:
                return self.send_body(404)
            if self.command == "GET" and path in PAGES:
                self.send_page(PAGES[path])
            elif path == "/bridge/version":
                self.send_body(200, b'{"version":2}', "application/json")
            elif path == "/bridge/profiles":
                self.handle_profiles(body)
            elif is_devices_route:
                self.handle_devices(path, body)
            else:
                self.forward_to_sonar(body)
        except ConnectionError:
            # The page closed the connection (tablet asleep, page reloaded): nobody left to answer
            return
        except Exception as e:
            print(f"Sonar server error.\n{e}")
            self.send_body(500)

    def send_body(self, status, body=b"", content_type=None):
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_page(self, page_path):
        with open(page_path, "rb") as file:
            self.send_body(200, file.read(), "text/html; charset=utf-8")

    def handle_profiles(self, body):
        with self.profiles_lock:
            if self.command == "PUT":
                try:
                    json.loads(body)
                except ValueError:
                    return self.send_body(400)
                temp_path = PROFILES_PATH + ".tmp"
                with open(temp_path, "wb") as file:
                    file.write(body)
                # Replace in one step: a crash mid-write never corrupts the saved profiles
                os.replace(temp_path, PROFILES_PATH)
            elif os.path.exists(PROFILES_PATH):
                with open(PROFILES_PATH, "rb") as file:
                    body = file.read()
            else:
                body = EMPTY_PROFILES
        self.send_body(200, body, "application/json")

    def handle_devices(self, path, body):
        try:
            if self.command == "PUT":
                channel, action = path.removeprefix("/bridge/devices/").split("/")
                data = json.loads(body)
                if channel not in CHANNELS or action not in ("list", "output"):
                    return self.send_body(400)
                if action == "list":
                    self.devices.set_list(channel, data["order"], data["excluded"])
                else:
                    self.devices.set_output(channel, data["id"])
            self.send_body(200, json.dumps(self.devices.get_state()).encode(), "application/json")
        except StaleListError:
            self.send_body(409)
        except SonarError:
            self.send_body(502)
        except (ValueError, KeyError, TypeError):
            self.send_body(400)

    def forward_to_sonar(self, body):
        headers = {}
        if self.headers.get("Content-Type"):
            headers["Content-Type"] = self.headers["Content-Type"]
        response = call_sonar(self.command, self.path, body or None, headers)
        if response is None:
            return self.send_body(502)
        self.send_body(response.status_code, response.content,
            response.headers.get("Content-Type", "application/json"))

    def log_request(self, code="-", size="-"):
        # The page polls Sonar all the time: only log changes
        if self.command != "GET":
            super().log_request(code, size)

    def log_message(self, format, *args):
        # The default logger writes to sys.stderr, which is None in the windowed build
        print(format % args)


class SonarHTTPServer(ThreadingHTTPServer):
    # On Windows, SO_REUSEADDR lets another process share the port: fail instead if it is taken
    allow_reuse_address = False
    allowed_ips = ()

    def verify_request(self, request, client_address):
        if not self.allowed_ips:
            return ipaddress.ip_address(client_address[0]).is_private
        return client_address[0] == "127.0.0.1" or client_address[0] in self.allowed_ips


class SonarServer:

    def __init__(self, port, devices):
        SonarRequestHandler.devices = devices
        self.port = port
        self.server = None
        self.screen = None
        self.allowed_ips = None

    def apply(self, screen, allowed_ips):
        if screen == self.screen and allowed_ips == self.allowed_ips:
            return
        self.stop()
        SonarRequestHandler.screen = screen
        self.server = SonarHTTPServer((LISTEN_ADDRESSES[screen], self.port), SonarRequestHandler)
        self.server.allowed_ips = allowed_ips
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.screen = screen
        self.allowed_ips = allowed_ips

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        self.screen = None

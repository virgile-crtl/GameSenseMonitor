import ipaddress, json, os, threading, warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import requests
from urllib3.exceptions import InsecureRequestWarning
from utils import get_resource_path

# Only place where the listen address is chosen: local only for Xeneon, network for PhoneBox
LISTEN_ADDRESSES = {"xeneon": "127.0.0.1", "phonebox": "0.0.0.0"}
MAX_BODY_SIZE = 1048576
TIMEOUT = 5
PAGES = {
    "xeneon": get_resource_path("assets\\web\\sonar-widget.html"),
    "phonebox": get_resource_path("assets\\web\\sonar-phonebox.html"),
}
COMPACT_PAGE = get_resource_path("assets\\web\\sonar-phonebox-compact.html")
PROFILES_PATH = get_resource_path("assets\\config\\profiles.json")
EMPTY_PROFILES = b'{"active":"","profiles":[]}'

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


class SonarRequestHandler(BaseHTTPRequestHandler):
    sonar_address = None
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
            if self.command == "GET" and path in ("/", "/sonar-widget.html"):
                self.send_page(self.server.page_path)
            elif self.command == "GET" and path == "/compact":
                self.send_page(COMPACT_PAGE)
            elif path == "/bridge/version":
                self.send_body(200, b'{"version":2}', "application/json")
            elif path == "/bridge/profiles":
                self.handle_profiles(body)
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

    def forward_to_sonar(self, body):
        headers = {}
        if self.headers.get("Content-Type"):
            headers["Content-Type"] = self.headers["Content-Type"]
        for _ in range(2):
            if not SonarRequestHandler.sonar_address:
                SonarRequestHandler.sonar_address = find_sonar_address()
            if not SonarRequestHandler.sonar_address:
                break
            try:
                response = requests.request(self.command, SonarRequestHandler.sonar_address + self.path,
                    data=body or None, headers=headers, timeout=TIMEOUT)
            except requests.exceptions.RequestException:
                # Sonar may have restarted on another port: look for it again
                SonarRequestHandler.sonar_address = None
                continue
            return self.send_body(response.status_code, response.content,
                response.headers.get("Content-Type", "application/json"))
        self.send_body(502)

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


class SonarServer:

    def __init__(self, port):
        self.port = port
        self.server = None
        self.screen = "off"

    def apply(self, screen):
        if screen == self.screen:
            return
        self.stop()
        if screen in LISTEN_ADDRESSES:
            self.server = SonarHTTPServer((LISTEN_ADDRESSES[screen], self.port), SonarRequestHandler)
            self.server.page_path = PAGES[screen]
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.screen = screen

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        self.screen = "off"

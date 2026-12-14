"""Private LAN training only. No persistent database or production credentials."""
import argparse
import ipaddress
import json
import secrets
import socket
import sqlite3
import tempfile
import threading
import webbrowser
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path

import access
import demo
import server


def local_address(value):
    address = ipaddress.IPv4Address(value)
    if not any(address in ipaddress.ip_network(net) for net in
               ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError('Χρειάζεται ιδιωτική IPv4 του υπολογιστή στο Wi-Fi.')
    return str(address)


def detect():
    # UDP routing lookup, no payload is transmitted.
    candidates = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 9))
            candidates.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        candidates.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    for candidate in candidates:
        try:
            return local_address(candidate)
        except ValueError:
            continue
    raise ValueError('Δεν εντοπίστηκε το Wi-Fi. Δώσε την IP του υπολογιστή με --ip.')


class TrainingHandler(server.Handler):
    cookie_name = "ntore_training"

    def log_message(self, *args):
        pass

    def allowed(self):
        if self.headers.get('Host') != self.server.authority:
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        if not self.server.desktop and self.path == '/':
            shell = (server.ROOT / 'index.html').read_text(encoding='utf-8')
            return self.reply(shell.replace('<body ', '<body data-training="phone" ').encode(), 'text/html')
        if self.server.desktop:
            if self.path == '/connect':
                return self.reply((server.ROOT / 'connect.html').read_bytes(), 'text/html')
            if self.path == '/qr.js':
                return self.reply((server.ROOT / 'vendor/qrcode.js').read_bytes(), 'application/javascript')
        super().do_GET()

    def do_POST(self):
        if not self.allowed():
            return
        if self.server.desktop and self.path == '/pair':
            if self.headers.get('Content-Type') != 'application/json' or not secrets.compare_digest(
                    self.headers.get('X-Pair', '').encode(), self.server.pair.encode()):
                return self.send_error(403)
            token = access.login(server.DB, 'manager', self.server.manager_password)
            return self.reply(json.dumps(self.server.phone).encode(), cookie=token)
        super().do_POST()

    def authenticate(self, payload):
        if not self.server.desktop and payload['login'] != 'sala':
            raise PermissionError
        return super().authenticate(payload)


@contextmanager
def training(ip, port=3211):
    ip = local_address(ip)
    previous = server.DB
    with tempfile.TemporaryDirectory() as tmp:
        try:
            server.DB = Path(tmp) / 'training.db'
            password = secrets.token_urlsafe(20)
            demo.seed(password)
            mobile_code = str(secrets.randbelow(9000000000) + 1000000000)
            with sqlite3.connect(server.DB) as db:
                access.staff(db, 'sala', 'floor', mobile_code)
            with ThreadingHTTPServer((ip, port), TrainingHandler) as phone, \
                    ThreadingHTTPServer(('127.0.0.1', 0), TrainingHandler) as desktop:
                phone.desktop = False
                phone.authority = f'{ip}:{phone.server_port}'
                desktop.desktop = True
                desktop.authority = f'127.0.0.1:{desktop.server_port}'
                desktop.manager_password = password
                desktop.pair = secrets.token_urlsafe(24)
                desktop.phone = dict(url=f'http://{phone.authority}/', code=mobile_code)
                threading.Thread(target=phone.serve_forever, daemon=True).start()
                try:
                    yield desktop
                finally:
                    phone.shutdown()
        finally:
            server.DB = previous


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ip')
    parser.add_argument('--port', type=int, default=3211)
    args = parser.parse_args()
    try:
        with training(args.ip or detect(), args.port) as http:
            url = f'http://{http.authority}/connect#{http.pair}'
            print('Ντορέ • Δοκιμή Wi-Fi με συνθετικά δεδομένα')
            print('Άνοιξε στον υπολογιστή:', url)
            print('Άφησε το παράθυρο ανοιχτό. Τερματισμός με Ctrl+C.', flush=True)
            threading.Timer(0.5, webbrowser.open, args=(url,)).start()
            http.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

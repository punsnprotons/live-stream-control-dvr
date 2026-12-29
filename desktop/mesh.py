"""Private Ethernet discovery and mutually authenticated, pinned TLS connections."""
from __future__ import annotations

import datetime as dt
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import threading
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

PORT = 48542
MAGIC = b'LSCD1'
MAX_PART = 32 << 20
STALE = 7


def digest(data):
    return hashlib.sha256(data).hexdigest()


def device(root: Path):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / 'device.pem'
    if not path.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        now = dt.datetime.now(dt.timezone.utc)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, str(x509.random_serial_number()))])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-dt.timedelta(days=1)).not_valid_after(now+dt.timedelta(days=3650))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        pem = serialization.Encoding.PEM
        tmp = root/'new-device.tmp'
        with tmp.open('wb') as f:
            tmp.chmod(0o600)
            f.write(cert.public_bytes(pem))
            f.write(key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
        tmp.replace(path)
    return path, x509.load_pem_x509_certificate(path.read_bytes()).public_bytes(serialization.Encoding.DER)


def read_exact(conn, size):
    data = bytearray()
    while len(data) < size:
        block = conn.recv(min(65536, size-len(data)))
        if not block:
            raise EOFError('Incomplete transfer')
        data.extend(block)
    return bytes(data)


def receive(conn, limit):
    length, = struct.unpack('!I', read_exact(conn, 4))
    if not 0 < length <= limit:
        raise ValueError('Invalid frame length')
    return read_exact(conn, length)


def send(conn, body):
    conn.sendall(struct.pack('!I', len(body)))
    conn.sendall(body)


def encode(obj):
    return json.dumps(obj, separators=(',', ':')).encode()


def group(ids, host):
    return dict(zip('ABC', [host]+sorted(set(ids)-{host})))


def comparison(roster):
    code = digest(encode(roster))[:12].upper()
    return '   '.join(code[i:i+4] for i in range(0,12,4))


class Mesh:
    def __init__(self, root, ip, prefix, serve, *, port=PORT, targets=None):
        self.root = Path(root)
        self.path, self.cert = device(self.root)
        self.me = digest(self.cert)
        self.ip, self.port = ip, port
        self.network = ipaddress.IPv4Network((ip,prefix), strict=False)
        self.targets = targets or [(str(self.network.broadcast_address), port)]
        self.serve = serve
        self.lock = threading.RLock()
        self.dead = threading.Event()
        self.gate = threading.BoundedSemaphore(12)
        self.directory = {}
        self.hosting = False
        self.roster = {}
        self.contexts = {}
        self.error = ''
        self.settings = self.root/'group.json'
        if self.settings.exists():
            record = json.loads(self.settings.read_text())
            if (set(record) in (set('AB'),set('ABC')) and self.me in record.values()
                    and len(set(record.values()))==len(record)):
                self.roster = group(record.values(),record['A'])
                self.hosting = record['A']==self.me
        self.tcp = socket.socket()
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Switching back from solo can leave connected sockets in TIME_WAIT.
            # Windows SO_REUSEADDR would allow sharing an active listener.
            if os.name!='nt':
                self.tcp.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            self.tcp.bind((ip,port))
            self.tcp.listen(12)
            self.tcp.settimeout(.4)
            self.rx.bind(('' if targets is None else ip,port))
            self.rx.settimeout(.25)
            self.tx.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            self.tx.bind((ip,0))
        except Exception:
            self.close()
            raise
        for func in (self.discover,self.listen):
            threading.Thread(target=func, daemon=True).start()

    @property
    def role(self):
        return next((k for k,v in self.roster.items() if v==self.me),None)

    def beacon(self):
        return MAGIC + bytes([self.hosting]) + struct.pack('!H',self.port) + self.cert

    def observe(self, body, ip):
        if ipaddress.ip_address(ip) not in self.network or not 100 < len(body) < 1200:
            return
        if not body.startswith(MAGIC) or body[5] not in (0,1):
            return
        port, = struct.unpack('!H',body[6:8])
        if port < 1024 or (self.port==PORT and port!=PORT):
            return
        der = body[8:]
        peer = digest(der)
        if peer==self.me or self.roster and peer not in self.roster.values():
            return
        with self.lock:
            if len(self.directory)>16 and peer not in self.directory:
                return
            x509.load_der_x509_certificate(der)
            self.directory[peer]=(ip,port,der,bool(body[5]),time.monotonic())

    def discover(self):
        due=0
        while not self.dead.is_set():
            if time.monotonic()>=due:
                due=time.monotonic()+1
                with self.lock:
                    self.directory={k:v for k,v in self.directory.items() if time.monotonic()-v[-1]<STALE}
                try:
                    for target in self.targets:
                        self.tx.sendto(self.beacon(),target)
                    self.error=''
                except OSError:
                    self.error='Check Ethernet and local network permission.'
            try:
                data, (ip,_) = self.rx.recvfrom(1200)
                self.observe(data,ip)
            except (ValueError, OSError):
                continue

    def proposed(self):
        with self.lock:
            hosts = [k for k,v in self.directory.items() if v[3]]
            if self.hosting:
                hosts.append(self.me)
            if len(hosts)==1 and len(self.directory) in (1,2):
                return group([self.me,*self.directory],hosts[0])
            return {}

    def pair(self, roster):
        with self.lock:
            if self.roster or not roster or roster != self.proposed():
                raise ValueError('Group changed. Compare the new code on all laptops.')
            tmp=self.settings.with_suffix('.tmp')
            tmp.write_bytes(encode(roster))
            tmp.replace(self.settings)
            self.roster=roster.copy()

    def forget(self):
        with self.lock:
            self.settings.unlink(missing_ok=True)
            self.roster={}
            self.contexts.clear()
            self.hosting=False
            self.directory.clear()

    def context(self, server, ident=None):
        with self.lock:
            ids = set(self.roster.values())-{self.me}
            if not self.roster or (not server and ident not in ids):
                raise OSError('Unpaired')
            pins = tuple(sorted(ids & self.directory.keys())) if server else (ident,)
            if not pins or any(k not in self.directory for k in pins):
                raise OSError('Waiting for peers')
            key=(server,pins)
            if key not in self.contexts:
                ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
                ctx.minimum_version=ssl.TLSVersion.TLSv1_3
                if not server:
                    ctx.check_hostname=False
                ctx.verify_mode=ssl.CERT_REQUIRED
                ctx.load_cert_chain(self.path)
                for k in pins:
                    ctx.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(self.directory[k][2]))
                self.contexts[key]=ctx
            return self.contexts[key]

    def listen(self):
        while not self.dead.is_set():
            try:
                conn, addr=self.tcp.accept()
            except OSError:
                continue
            if (not self.roster or ipaddress.ip_address(addr[0]) not in self.network
                    or not self.gate.acquire(False)):
                conn.close()
                continue
            threading.Thread(target=self.handle,args=(conn,),daemon=True).start()

    def handle(self,conn):
        try:
            with conn:
                conn.settimeout(5)
                with self.context(True).wrap_socket(conn,server_side=True) as channel:
                    peer=digest(channel.getpeercert(binary_form=True))
                    req=json.loads(receive(channel,1024))
                    if peer not in self.roster.values() or peer==self.me or not isinstance(req,dict):
                        return
                    if req.get('group') != self.roster:
                        return
                    response=self.serve(req)
                    if response is not None:
                        send(channel,response)
        except (OSError,EOFError,ValueError,KeyError,TypeError,RecursionError):
            pass
        finally:
            self.gate.release()

    def request(self, role, action, *, session=None, number=None):
        with self.lock:
            ident=self.roster.get(role)
            ctx=self.context(False,ident)
            address=self.directory[ident][:2]
            roster=self.roster
        with socket.create_connection(address,timeout=4,source_address=(self.ip,0)) as conn:
            with ctx.wrap_socket(conn) as channel:
                if digest(channel.getpeercert(binary_form=True))!=ident or roster!=self.roster:
                    raise OSError('Unexpected receiver')
                send(channel,encode(dict(group=roster,action=action,session=session,number=number)))
                return receive(channel,MAX_PART if action=='part' else 2<<20)

    def close(self):
        self.dead.set()
        for s in [self.tcp,self.rx,self.tx]:
            s.close()

"""Run a private Mosquitto instance. Optional --lan <private IPv4> enables TLS."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "mqtt/private"
ENV = ROOT / "backend/.env"
SKETCH = ROOT / "firmware/watering_esp32/tree_watering_esp32"


def executable(name):
    return shutil.which(name) or str(Path(os.environ.get("ProgramFiles", "C:/Program Files"))
                                     / "mosquitto" / (name + ".exe"))


def certificate(ip):
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, str(ip))])
    certfile = PRIVATE / f"{ip}.crt"
    keyfile = PRIVATE / f"{ip}.key"
    if not certfile.exists() or not keyfile.exists():
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), critical=False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .sign(key, hashes.SHA256()))
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return certfile, keyfile


def setup(lan):
    env = ENV.read_text(encoding="utf-8-sig")
    values = dict(re.findall(r"^([A-Z_]+)=(.*)$", env, re.M))
    if values.get("MQTT_HOST") not in ("", "127.0.0.1"):
        raise SystemExit("Refusing to overwrite an existing external MQTT configuration")
    device = values.get("DEVICE_ID", "esp32-01")
    if not re.fullmatch("[a-zA-Z0-9_-]{1,64}", device):
        raise SystemExit("Invalid DEVICE_ID")
    PRIVATE.mkdir(exist_ok=True)
    device_key = PRIVATE / "device-password"
    if not device_key.exists():
        device_key.write_text(secrets.token_hex(24))
    password = device_key.read_text().strip()
    api_key = values.get("MQTT_PASSWORD") or secrets.token_hex(24)
    if not re.fullmatch("[a-f0-9]{48}", api_key) or values.get("MQTT_USER") not in ("", "api"):
        raise SystemExit("Existing MQTT credentials detected, not overwriting")
    passwd = PRIVATE / "passwords"
    passwd.write_text(f"api:{api_key}\nboard:{password}\n", encoding="ascii")
    try:
        subprocess.run([executable("mosquitto_passwd"), "-U", str(passwd)], check=True)
    except Exception:
        passwd.unlink(missing_ok=True)
        raise
    acl = ""
    for user, incoming, outgoing in [("api", "telemetry status ack", "config command"),
                                      ("board", "config command", "telemetry status ack")]:
        acl += f"user {user}\n"
        for access, topics in [("read", incoming), ("write", outgoing)]:
            for topic in topics.split():
                acl += f"topic {access} irrigation/{device}/{topic}\n"
    (PRIVATE / "acl").write_text(acl, encoding="ascii")
    conf = ("allow_anonymous false\npassword_file passwords\nacl_file acl\n"
            "listener 1883 127.0.0.1\n")
    if lan:
        ip = ipaddress.IPv4Address(lan)
        if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            raise SystemExit("Use the laptop's private LAN IPv4 address")
        crt, key = certificate(ip)
        conf += f"listener 8883 {ip}\ncertfile {crt.name}\nkeyfile {key.name}\n"
        (SKETCH / "mqtt_local.h").write_text(
            f'#pragma once\n#define MQTT_URI "mqtts://{ip}:8883"\n'
            f'#define MQTT_DEVICE "{device}"\n#define MQTT_USER "board"\n'
            f'#define MQTT_PASSWORD "{password}"\n'
            f'static const char MQTT_CA[] = R"PEM({crt.read_text()})PEM";\n', encoding="ascii")
    (PRIVATE / "broker.conf").write_text(conf, encoding="ascii")
    for k, v in dict(MQTT_HOST="127.0.0.1", MQTT_PORT="1883", MQTT_TLS="false",
                     MQTT_USER="api", MQTT_PASSWORD=api_key).items():
        if k in values:
            env = re.sub(f"^{k}=.*$", f"{k}={v}", env, flags=re.M)
        else:
            env += f"\n{k}={v}\n"
    if ENV.read_text(encoding="utf-8-sig") != env:
        ENV.write_text(env, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lan")
    args = parser.parse_args()
    setup(args.lan)
    try:
        raise SystemExit(subprocess.call([executable("mosquitto"), "-c", "broker.conf"], cwd=PRIVATE))
    except KeyboardInterrupt:
        pass

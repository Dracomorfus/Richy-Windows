"""On-demand Windows 11 lab. Only a physical host may touch Docker."""

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
from native import local, ps, save

PROJECT = "richy-windows-lab"
LAB = local() / "lab"
COMPOSE = LAB / "compose.json"
MIN_GUEST_GIB = 4
PLAN_RESERVE_MIB = 3072
MIN_FREE_MIB = MIN_GUEST_GIB * 1024 + PLAN_RESERVE_MIB


def hardware():
    return ps("Hardware.ps1")


def plan(host):
    cores, total = host["cpus"], host["total_mib"]
    free = host["free_mib"]
    ram = min(total * 2 // 3, free - PLAN_RESERVE_MIB)
    return {
        "detected_guest": host["virtual"],
        "ceiling_mib": total,
        "free_mib": free,
        "minimum_free_mib": MIN_FREE_MIB,
        "shortfall_mib": max(0, MIN_FREE_MIB - free),
        "logical_processors": cores,
        "ram_gib": max(0, ram // 1024),
        "cores": max(0, cores - 2 if cores >= 6 else cores - 1),
        "eligible": host["virtual"] is False
        and host["identified"] is True
        and host["build"] >= 22000
        and ram >= MIN_GUEST_GIB * 1024
        and cores >= 3,
    }


def guard(host):
    if host.get("virtual") is not False or host.get("identified") is not True or host.get("build", 0) < 22000:
        raise ValueError("Physical Windows 11 required. Docker was not contacted.")
    if os.environ.get("RICHY_GUEST") or os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise ValueError("Guest or external Docker context blocked.")


def spec(cores, ram, disk):
    return {
        "name": PROJECT,
        "services": {
            "windows": {
                "image": "dockurr/windows",
                "devices": ["/dev/kvm", "/dev/net/tun"],
                "cap_add": ["NET_ADMIN"],
                "restart": "no",
                "stop_grace_period": "2m",
                "environment": {
                    "VERSION": "11",
                    "CPU_CORES": str(cores),
                    "RAM_SIZE": f"{ram}G",
                    "DISK_SIZE": f"{disk}G",
                    "USERNAME": "RichyLab",
                    "PASSWORD": "${RICHY_LAB_PASSWORD:-}",
                },
                "volumes": ["disk:/storage", "./exchange:/shared"],
                "ports": ["127.0.0.1:18006:8006", "127.0.0.1:13389:3389/tcp", "127.0.0.1:13389:3389/udp"],
            }
        },
        "volumes": {"disk": {}},
    }


def configure(host, cores=None, ram=None, disk=80):
    sizing = plan(host)
    cores = cores if cores is not None else sizing["cores"]
    ram = ram if ram is not None else max(MIN_GUEST_GIB, sizing["ram_gib"])
    if not (2 <= cores <= host["cpus"] and 64 <= disk <= 2048):
        raise ValueError("Invalid CPU or disk size. Review vm plan.")
    required = ram * 1024 + PLAN_RESERVE_MIB
    if ram < MIN_GUEST_GIB or ram * 1024 > host["total_mib"] * 2 // 3 or required > host["total_mib"]:
        raise ValueError(f"Choose at least {MIN_GUEST_GIB} GiB within the host RAM limit. Review vm plan.")
    if required > sizing["free_mib"]:
        raise ValueError(
            f"A {ram} GiB guest needs {required} MiB free including the host reserve. "
            f"Free another {required - sizing['free_mib']} MiB and rerun vm plan."
        )
    if COMPOSE.exists():
        raise ValueError("Lab already configured. Existing storage left alone.")
    (LAB / "exchange").mkdir(parents=True, exist_ok=True)
    save(COMPOSE, spec(cores, ram, disk))
    return {"configured": True, "ram_gib": ram, "cores": cores, "disk_gib": disk, "running": False}


def manage(action, *, status_timeout=180, **options):
    host = hardware()
    if action == "plan":
        return plan(host)
    guard(host)
    if action not in ("setup", "status", "up", "down", "resume", "pause", "console", "rdp"):
        raise ValueError("Unknown VM operation")
    if action == "setup":
        if not options.pop("physical_host", False):
            raise ValueError("Confirm a physical PC using --physical-host.")
        return configure(host, **options)
    if not COMPOSE.is_file():
        raise ValueError("Run vm setup --physical-host on the physical host first.")
    if action == "console":
        os.startfile("http://127.0.0.1:18006")
        return {"opened": "console"}
    if action == "rdp":
        subprocess.Popen(["mstsc.exe", "/v:127.0.0.1:13389"])
        return {"opened": "rdp"}
    if not shutil.which("docker"):
        raise ValueError("Set up Docker Desktop with the WSL 2 Linux engine first.")

    def docker(*args, env=None):
        result = subprocess.run(
            ["docker", *args],
            cwd=LAB,
            env=env,
            capture_output=True,
            text=True,
            timeout=status_timeout if action == "status" else (1800 if "up" in args else 180),
        )
        if result.returncode:
            raise RuntimeError("Docker command failed. Check Desktop, KVM, available disk and lab logs.")
        return result.stdout.strip()

    if not docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").startswith(
        ("npipe:////./pipe/", "npipe://./pipe/")
    ):
        raise ValueError("Use the local Docker Desktop engine.")
    compose = ["compose", "-p", PROJECT, "-f", str(COMPOSE)]
    if action == "status":
        return {"state": docker(*compose, "ps", "-a", "--format", "{{.State}}") or "absent"}
    if action == "up":
        config = json.loads(COMPOSE.read_text())["services"]["windows"]["environment"]
        reservation = int(config["RAM_SIZE"][:-1])
        if docker(*compose, "ps", "--status", "running", "-q"):
            return {"state": "running"}
        engine = json.loads(
            docker("info", "--format", '{"type":"{{.OSType}}","ram":{{.MemTotal}},"cpu":{{.NCPU}}}')
        )
        if (
            engine["type"] != "linux"
            or reservation * 1024 + 2048 > host["free_mib"]
            or engine["ram"] < (reservation + 1) * 1024**3
            or engine["cpu"] < int(config["CPU_CORES"])
        ):
            raise ValueError("Insufficient Windows or Docker capacity. Leave headroom for both.")
        if docker(*compose, "ps", "-aq"):
            docker(*compose, "start")
        else:
            if not sys.stdin.isatty():
                raise ValueError("First boot needs an interactive password prompt.")
            password = getpass.getpass("Unique lab password (visible to local Docker admins) > ")
            if len(password) < 12:
                raise ValueError("Use at least 12 characters.")
            docker(*compose, "up", "-d", env={**os.environ, "RICHY_LAB_PASSWORD": password})
    else:
        docker(*compose, {"down": "stop", "pause": "pause", "resume": "unpause"}[action])
    return {"state": docker(*compose, "ps", "-a", "--format", "{{.State}}"), "desktop_verified": False}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    for name in ("plan", "status", "up", "down", "pause", "resume", "console", "rdp"):
        commands.add_parser(name)
    setup = commands.add_parser("setup")
    setup.add_argument("--physical-host", action="store_true")
    for key in ("cores", "ram", "disk"):
        setup.add_argument("--" + key, type=int, default=80 if key == "disk" else None)
    try:
        print(json.dumps(manage(**vars(p.parse_args())), indent=2))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))

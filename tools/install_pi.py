"""Install Nordnet and its card below Huskeliste, with backup and rollback."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid

DOCKER = "/usr/bin/docker"


def place_card(storage):
    matches = []

    def is_huskeliste(node):
        while isinstance(node, dict) and isinstance(node.get("card"), dict):
            node = node["card"]
        return isinstance(node, dict) and node.get("type") == "todo-list" and str(node.get("title", "")).casefold() == "huskeliste"

    def walk(node):
        if isinstance(node, list):
            node[:] = [item for item in node if not isinstance(item, dict) or item.get("type") != "custom:nordnet-portfolio-card"]
            for index, item in enumerate(node):
                if is_huskeliste(item):
                    matches.append((node, index))
                else:
                    walk(item)
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)
    walk(storage["data"]["config"])
    if len(matches) != 1:
        raise ValueError("Expected exactly one Huskeliste card; dashboard left unchanged")
    cards, index = matches[0]
    cards.insert(index + 1, {"type": "custom:nordnet-portfolio-card"})


def update_resources(storage, version):
    items = storage["data"]["items"]
    matching = [item for item in items if item.get("url", "").split("?")[0] == "/local/nordnet-card.js"]
    if len(matching) > 1:
        raise ValueError("Duplicate Nordnet resources")
    if matching:
        item = matching[0]
    else:
        item = {"id": uuid.uuid4().hex, "type": "module"}
        items.append(item)
    item["url"] = "/local/nordnet-card.js?v=" + version


def atomic_json(path, data):
    temporary = path.with_name(path.name + ".nordnet-" + uuid.uuid4().hex)
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    shutil.copystat(path, temporary)
    os.replace(temporary, path)


def main():
    if os.geteuid() != 0:
        raise SystemExit("Run this installer with sudo on the Raspberry Pi.")
    source = Path(__file__).resolve().parents[1]
    root = Path("/opt/homeassistant")
    component = root / "custom_components/nordnet"
    asset = root / "www/nordnet-card.js"
    dashboard = root / ".storage/lovelace.dashboard_ipad"
    resources = root / ".storage/lovelace_resources"
    preview = json.loads(dashboard.read_text())
    place_card(preview)
    running = subprocess.check_output([DOCKER, "inspect", "--format", "{{.State.Running}}", "homeassistant"], text=True).strip()
    if running != "true":
        raise SystemExit("Start Home Assistant before running this installer.")
    backup = root / ("backup-before-nordnet-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    backup.mkdir(mode=0o700)
    print("Backup:", backup, flush=True)
    component_existed = component.exists()
    asset_existed = asset.exists()
    if component_existed:
        shutil.copytree(component, backup / "component")
    if asset_existed:
        shutil.copy2(asset, backup / asset.name)
    stopped = False
    code_changed = False
    try:
        # A separate Python process validates imports before the HA restart.
        code_changed = True
        shutil.copytree(source / "custom_components/nordnet", component, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "._*"))
        for path in [component, *component.rglob("*")]:
            path.chmod(0o755 if path.is_dir() else 0o644)
            os.chown(path, 0, 0)
        subprocess.run([DOCKER, "exec", "-i", "homeassistant", "python", "-"],
                       input=(source / "tools/smoke_ha.py").read_text(), text=True, check=True, timeout=60)
        subprocess.run([DOCKER, "exec", "homeassistant", "python", "-m", "homeassistant",
                        "--script", "check_config", "--config", "/config"], check=True, timeout=180)
        stopped = True
        subprocess.run([DOCKER, "stop", "homeassistant"], check=True, timeout=120)
        for path in (dashboard, resources):
            shutil.copy2(path, backup / path.name)
        current = json.loads(dashboard.read_text())
        registry = json.loads(resources.read_text())
        place_card(current)
        payload = (source / "dashboard/nordnet-card.js").read_bytes()
        update_resources(registry, hashlib.sha256(payload).hexdigest()[:12])
        asset.write_bytes(payload)
        asset.chmod(0o644)
        os.chown(asset, 0, 0)
        atomic_json(dashboard, current)
        atomic_json(resources, registry)
        subprocess.run([DOCKER, "start", "homeassistant"], check=True, timeout=120)
        stopped = False
    except BaseException:
        if code_changed:
            if component.exists():
                shutil.rmtree(component)
            if component_existed:
                shutil.copytree(backup / "component", component)
        for path in (dashboard, resources):
            saved = backup / path.name
            if saved.exists():
                shutil.copy2(saved, path)
        if asset_existed:
            shutil.copy2(backup / asset.name, asset)
        elif asset.exists():
            asset.unlink()
        raise
    finally:
        if stopped:
            subprocess.run([DOCKER, "start", "homeassistant"], check=True, timeout=120)
    print("Nordnet integration and card installed. Reload the iPad dashboard and tap Forbind.")


if __name__ == "__main__":
    main()

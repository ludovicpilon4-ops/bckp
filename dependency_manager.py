#!/usr/bin/env python3
"""Gestion simplifiée des dépendances Python pour Backup Suite."""

import importlib.util
import subprocess
import sys
from pathlib import Path

RUNTIME_DEPENDENCIES = ["cryptography", "paramiko", "requests"]
DEV_DEPENDENCIES = ["pytest"]


def is_package_installed(package_name: str) -> bool:
    spec = importlib.util.find_spec(package_name)
    return spec is not None


def install_packages(packages):
    if not packages:
        return True

    command = [sys.executable, "-m", "pip", "install", *packages]
    print("[Backup Suite] Installation automatique des dépendances manquantes :", " ".join(packages))
    try:
        subprocess.check_call(command)
        return True
    except subprocess.CalledProcessError as exc:
        print("[Backup Suite] Échec de l'installation des paquets :", exc)
        return False


def ensure_runtime_dependencies():
    missing = [pkg for pkg in RUNTIME_DEPENDENCIES if not is_package_installed(pkg)]
    if not missing:
        return True

    print("[Backup Suite] Dépendances requises manquantes détectées :", missing)
    success = install_packages(missing)
    if not success:
        raise ImportError(
            "Impossible d'installer automatiquement les dépendances requises. "
            "Exécutez 'python -m pip install -r requirements.txt' manuellement."
        )
    return True


def ensure_dev_dependencies():
    missing = [pkg for pkg in DEV_DEPENDENCIES if not is_package_installed(pkg)]
    if not missing:
        return True
    return install_packages(missing)


def ensure_all_dependencies():
    requirements_file = Path(__file__).parent / "requirements.txt"
    if requirements_file.exists():
        with requirements_file.open("r", encoding="utf-8") as handle:
            packages = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
        return install_packages(packages)
    return ensure_runtime_dependencies()

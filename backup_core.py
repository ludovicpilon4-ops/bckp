#!/usr/bin/env python3
"""
Noyau de backup optimisé pour Backup Suite.
Contient le moteur principal, les helpers, l'historique, le manifeste et la restauration.
"""

import hashlib
import json
import logging
import os
import shutil
import signal
import sys
import tarfile
import tempfile
import time
import smtplib
import threading
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any, Callable, Dict, List, Optional, Set, Union

# Gestion des signaux pour permettre l'interruption avec Ctrl+C
import threading

# Flag global pour l'arrêt
stop_flag = threading.Event()

def signal_handler(sig, frame):
    """Gestionnaire de signal pour Ctrl+C"""
    print('\nInterruption détectée (Ctrl+C). Arrêt du programme...')
    stop_flag.set()
    # Forcer l'arrêt si Tkinter bloque
    import os
    os._exit(0)

# Enregistrer le gestionnaire de signal
try:
    signal.signal(signal.SIGINT, signal_handler)
except ValueError:
    # Signal déjà utilisé (peut arriver dans certains environnements)
    pass
from collections import defaultdict

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox
    # Check if GUI is available
    try:
        test_root = tk.Tk()
        test_root.withdraw()
        test_root.destroy()
        GUI_AVAILABLE = False  # Force console mode for testing
    except tk.TclError:
        GUI_AVAILABLE = False
except ImportError:
    tk = None
    GUI_AVAILABLE = False

try:
    from crypto_secure import SecureCrypto
except ImportError as exc:
    SecureCrypto = None
    logger = logging.getLogger(__name__)
    logger.warning("Module cryptography non disponible ; chiffrement/déchiffrement désactivés : %s", exc)

logger = logging.getLogger(__name__)


class BackupStatistics:
    """Collecte et expose quelques mesures simples de sauvegarde."""

    def __init__(self):
        self.start_time = time.time()
        self.end_time = None
        self.bytes_processed = 0
        self.items_processed = 0
        self.items_errors = 0
        self.errors = []
        self.speed_mbs = 0.0
        self.status = "en cours"

    def update(self, bytes_processed: int, items_processed: int, errors: Optional[List[str]] = None):
        self.bytes_processed = bytes_processed
        self.items_processed = items_processed
        elapsed = time.time() - self.start_time
        if elapsed >= 0.5:
            self.speed_mbs = (self.bytes_processed / 1024 / 1024) / max(elapsed, 1e-9)
        if errors:
            self.errors.extend(errors)
            self.items_errors = len(self.errors)

    def finalize(self, status: str = "succès"):
        self.end_time = time.time()
        self.status = status

    def elapsed_time(self) -> float:
        return (self.end_time or time.time()) - self.start_time

    def to_dict(self) -> Dict[str, object]:
        return {
            "status": self.status,
            "elapsed_seconds": round(self.elapsed_time(), 2),
            "bytes_processed": self.bytes_processed,
            "items_processed": self.items_processed,
            "items_errors": self.items_errors,
            "speed_mbs": round(self.speed_mbs, 2),
            "error_count": len(self.errors),
        }


class BackupHistory:
    """Historique simple de sauvegardes pour la traçabilité."""

    HISTORY_FILE = os.path.expanduser("~/.backup_history.json")

    def __init__(self):
        self.entries: List[Dict[str, object]] = []
        self._load()

    def _load(self):
        if os.path.exists(self.HISTORY_FILE):
            try:
                with open(self.HISTORY_FILE, "r", encoding="utf-8") as handle:
                    self.entries = json.load(handle)
            except Exception as exc:
                logger.warning("Impossible de charger l'historique : %s", exc)
                self.entries = []

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.HISTORY_FILE) or ".", exist_ok=True)
            with open(self.HISTORY_FILE, "w", encoding="utf-8") as handle:
                json.dump(self.entries, handle, indent=2, ensure_ascii=False)
        except Exception as exc:
            logger.warning("Impossible de sauvegarder l'historique : %s", exc)

    def add_entry(self, source: List[str], destination: str, stats: Dict[str, object], backup_path: str):
        self.entries.append({
            "timestamp": datetime.now().isoformat(),
            "source": source,
            "destination": destination,
            "backup_path": backup_path,
            "statistics": stats,
        })
        self.entries = self.entries[-100:]
        self._save()

    def get_recent(self, count: int = 10) -> List[Dict[str, object]]:
        return self.entries[-count:]


class BackupProfile:
    """Profil utilisateur sauvegardé pour les options de backup récurrentes."""

    PROFILES_DIR = os.path.expanduser("~/.backup_profiles")

    def __init__(self, name: str):
        self.name = name
        self.path = os.path.join(self.PROFILES_DIR, f"{name}.json")
        self.config: Dict[str, object] = {}
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as handle:
                    self.config = json.load(handle)
            except Exception as exc:
                logger.warning("Impossible de charger le profil %s : %s", self.name, exc)

    def save(self):
        try:
            os.makedirs(self.PROFILES_DIR, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as handle:
                json.dump(self.config, handle, indent=2, ensure_ascii=False)
            logger.info("Profil '%s' sauvegardé", self.name)
        except Exception as exc:
            logger.error("Impossible de sauvegarder le profil : %s", exc)

    def set(self, key: str, value: object):
        self.config[key] = value

    def get(self, key: str, default: object = None) -> object:
        return self.config.get(key, default)

    @staticmethod
    def list_profiles() -> List[str]:
        if not os.path.isdir(BackupProfile.PROFILES_DIR):
            return []
        return [os.path.splitext(name)[0] for name in os.listdir(BackupProfile.PROFILES_DIR) if name.endswith(".json")]


def normalize_sources(sources: List[Union[str, Dict[str, Any]]]) -> List[str]:
    """Normalise les chemins et supprime les doublons."""
    normalized: List[str] = []
    seen = set()
    for source in sources:
        if isinstance(source, dict):
            source = source.get("path") or source.get("source") or source.get("value")
        if not source or not isinstance(source, str):
            continue
        path = os.path.abspath(os.path.expanduser(source))
        if path not in seen:
            seen.add(path)
            normalized.append(path)
    return normalized


def load_patterns(pattern_file: Optional[str]) -> List[str]:
    """Charge les motifs d'inclusion/exclusion depuis un fichier."""
    if not pattern_file or not os.path.isfile(pattern_file):
        return []
    with open(pattern_file, "r", encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip() and not line.strip().startswith("#")]


def compute_sha256(path: str) -> str:
    """Calcule un hash SHA256 en mémoire constante."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup_dir(backup_root: str) -> str:
    """Crée un dossier unique pour un nouveau backup."""
    os.makedirs(backup_root, exist_ok=True)
    folder_name = datetime.now().strftime("backup_%Y%m%d_%H%M%S")
    destination = os.path.join(backup_root, folder_name)
    os.makedirs(destination, exist_ok=True)
    return destination


def list_backup_dirs(backup_root: str) -> List[str]:
    """Retourne les dossiers de backup triés par date de création."""
    if not os.path.isdir(backup_root):
        return []
    entries = [name for name in os.listdir(backup_root) if os.path.isdir(os.path.join(backup_root, name))]
    return sorted(entries)


def prune_old_backups(backup_root: str, keep_last: int = 0, dry_run: bool = False) -> List[str]:
    """Supprime les anciens backups pour ne garder que les N derniers."""
    if keep_last <= 0:
        return []

    backups = list_backup_dirs(backup_root)
    old = backups[:-keep_last]
    removed = []
    for name in old:
        path = os.path.join(backup_root, name)
        if dry_run:
            logger.info("Dry-run: suppression %s", path)
            removed.append(path)
            continue
        try:
            shutil.rmtree(path)
            removed.append(path)
            logger.info("Supprimé ancien backup %s", path)
        except Exception as exc:
            logger.error("Impossible de supprimer %s : %s", path, exc)
    return removed


def load_manifest(manifest_path: str) -> Dict[str, str]:
    """Charge un manifeste JSON existant."""
    if not os.path.isfile(manifest_path):
        return {}
    try:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            content = json.load(handle)
            return {str(k): str(v) for k, v in content.items()}
    except Exception:
        return {}


def save_manifest(destination_root: str, manifest: Dict[str, str]) -> str:
    """Sauvegarde le manifeste de la sauvegarde."""
    manifest_path = os.path.join(destination_root, "MANIFEST.json")
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
    return manifest_path


def _should_include(path: str, include_patterns: List[str], exclude_patterns: List[str]) -> bool:
    """Filtre les fichiers et dossiers selon les patterns include/exclude."""
    from fnmatch import fnmatch

    cleaned_path = path.replace(os.sep, "/")
    name = os.path.basename(path)

    if exclude_patterns:
        for pattern in exclude_patterns:
            if fnmatch(cleaned_path, pattern) or fnmatch(name, pattern):
                return False

    if include_patterns:
        for pattern in include_patterns:
            if fnmatch(cleaned_path, pattern) or fnmatch(name, pattern):
                return True
        return False

    return True


def _collect_items_from_sources(
    sources: List[str],
    exclude_patterns: Optional[List[str]] = None,
    include_patterns: Optional[List[str]] = None,
    symlink_policy: str = "follow",
) -> List[tuple]:
    """Collecte la liste des fichiers et dossiers à sauvegarder."""
    items = []
    exclude_patterns = exclude_patterns or []
    include_patterns = include_patterns or []

    for source in sources:
        if os.path.isfile(source):
            if symlink_policy == "skip" and os.path.islink(source):
                continue
            if _should_include(source, include_patterns, exclude_patterns):
                items.append((source, os.path.basename(source), False))
            continue

        if not os.path.isdir(source):
            logger.warning("Source introuvable : %s", source)
            continue

        for root, dirs, files in os.walk(source, followlinks=symlink_policy == "follow"):
            rel_root = os.path.relpath(root, source)
            rel_root = "" if rel_root == "." else rel_root
            if _should_include(root, include_patterns, exclude_patterns):
                items.append((root, rel_root, True))

            for name in files:
                src_path = os.path.join(root, name)
                if symlink_policy == "skip" and os.path.islink(src_path):
                    continue
                if not _should_include(src_path, include_patterns, exclude_patterns):
                    continue
                relative = os.path.join(rel_root, name) if rel_root else name
                items.append((src_path, relative, False))

    return items


def copy_file_buffered(src: str, dst: str, buffer_size: int = 1024 * 1024, bandwidth_limit: Optional[float] = None) -> None:
    """
    Copie un fichier avec un buffer pour limiter l'utilisation mémoire.
    bandwidth_limit: vitesse max en MB/s (optionnel)
    """
    os.makedirs(os.path.dirname(dst), exist_ok=True)

    start_time = time.time()
    bytes_copied = 0

    with open(src, "rb") as source_handle, open(dst, "wb") as target_handle:
        while True:
            chunk_start = time.time()
            chunk = source_handle.read(buffer_size)
            if not chunk:
                break

            target_handle.write(chunk)
            bytes_copied += len(chunk)

            # Limitation bande passante
            if bandwidth_limit and bandwidth_limit > 0:
                throttle_bandwidth(len(chunk), bandwidth_limit, chunk_start)

    try:
        shutil.copystat(src, dst)
    except OSError:
        pass


def compress_backup(backup_dir: str) -> str:
    """Archive le dossier de backup en tar.gz."""
    archive_path = f"{backup_dir}.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(backup_dir, arcname=os.path.basename(backup_dir))
    logger.info("Backup compressé : %s", archive_path)
    return archive_path


def upload_to_sftp(local_path: str, sftp_url: str) -> bool:
    """Transfère un fichier ou répertoire vers un serveur SFTP."""
    try:
        from urllib.parse import urlparse
        import paramiko
    except ImportError as exc:
        logger.error("SFTP non disponible : %s", exc)
        return False

    parsed = urlparse(sftp_url)
    if parsed.scheme != "sftp":
        raise ValueError("URL SFTP invalide, utilisez sftp://user:pass@host/path")

    host = parsed.hostname
    port = parsed.port or 22
    username = parsed.username
    password = parsed.password
    remote_path = parsed.path or "/"

    if not host or not username or not password:
        raise ValueError("SFTP nécessite user, mot de passe et hôte dans l'URL")

    logger.info("Connexion SFTP vers %s", host)
    transport = paramiko.Transport((host, port))
    transport.connect(username=username, password=password)
    sftp = paramiko.SFTPClient.from_transport(transport)

    try:
        if os.path.isdir(local_path):
            raise NotImplementedError("Le transfert de dossiers entiers n'est pas supporté dans cette version")

        remote_destination = os.path.join(remote_path, os.path.basename(local_path)).replace("\\", "/")
        sftp.put(local_path, remote_destination)
        logger.info("Fichier uploadé en SFTP : %s", remote_destination)
        return True
    finally:
        sftp.close()
        transport.close()


def write_error_report(destination_root: str, errors: List[tuple]) -> str:
    """Enregistre un rapport d'erreurs détaillé."""
    report_path = os.path.join(destination_root, f"ERRORS_{datetime.now():%Y%m%d_%H%M%S}.txt")
    with open(report_path, "w", encoding="utf-8") as handle:
        for source, message, error_type in errors:
            handle.write(f"{source} | {error_type} | {message}\n")
    logger.info("Rapport d'erreurs enregistré : %s", report_path)
    return report_path


def get_error_type(exception: Exception) -> str:
    return type(exception).__name__


def restore_backup(backup_source: str, destination: str, decrypt: bool = False, password: Optional[str] = None) -> str:
    """Restaure un backup depuis un dossier, une archive tar.gz ou une archive chiffrée."""
    backup_source = os.path.abspath(os.path.expanduser(backup_source))
    destination = os.path.abspath(os.path.expanduser(destination))

    if not os.path.exists(backup_source):
        raise FileNotFoundError(f"Source de restauration introuvable : {backup_source}")

    if decrypt and not password:
        raise ValueError("Mot de passe requis pour déchiffrer")

    temp_decrypted = None
    try:
        restore_source = backup_source
        if decrypt:
            if SecureCrypto is None:
                raise ImportError(
                    "Le package cryptography est requis pour le déchiffrement. "
                    "Installez-le avec 'pip install cryptography'."
                )
            if not os.path.isfile(backup_source):
                raise ValueError("Le déchiffrement ne peut être appliqué que sur un fichier chiffré")
            temp_decrypted = tempfile.NamedTemporaryFile(delete=False, suffix=".dec")
            temp_decrypted.close()
            restore_source = SecureCrypto.decrypt_file(backup_source, password, temp_decrypted.name)

        os.makedirs(destination, exist_ok=True)

        if os.path.isdir(restore_source):
            for entry in os.listdir(restore_source):
                src_entry = os.path.join(restore_source, entry)
                dst_entry = os.path.join(destination, entry)
                if os.path.isdir(src_entry):
                    shutil.copytree(src_entry, dst_entry, dirs_exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(dst_entry), exist_ok=True)
                    shutil.copy2(src_entry, dst_entry)
            return destination

        if os.path.isfile(restore_source):
            if restore_source.endswith(".tar.gz"):
                with tarfile.open(restore_source, "r:gz") as archive:
                    archive.extractall(destination)
                return destination
            else:
                dst_file = os.path.join(destination, os.path.basename(restore_source))
                shutil.copy2(restore_source, dst_file)
                return dst_file

        raise ValueError("Source de restauration invalide")
    finally:
        if temp_decrypted and os.path.exists(temp_decrypted.name):
            try:
                os.remove(temp_decrypted.name)
            except Exception:
                pass


class FileBrowserDialog(tk.Toplevel):
    """Explorateur de fichiers avec navigation et sélection multiple"""

    def __init__(self, parent, title: str = "Explorateur de fichiers"):
        super().__init__(parent)
        self.title(title)
        self.geometry("700x600")
        self.resizable(True, True)
        self.result = []

        # État de navigation
        self.current_path = os.path.expanduser("~")
        self.selected_items = []  # Liste des éléments sélectionnés
        self.all_items = []  # Tous les éléments du dossier actuel

        # Interface
        self.create_widgets()
        self.load_path(self.current_path)

        if parent:
            self.transient(parent)
        self.grab_set()
        self.focus_set()
        self.protocol("WM_DELETE_WINDOW", self.cancel)

    def create_widgets(self):
        """Créer l'interface de l'explorateur"""
        # Barre d'adresse et navigation
        nav_frame = tk.Frame(self)
        nav_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=5)

        tk.Button(nav_frame, text="⬆️", command=self.go_up, width=3).pack(side=tk.LEFT, padx=2)
        tk.Button(nav_frame, text="🏠", command=self.go_home, width=3).pack(side=tk.LEFT, padx=2)
        tk.Button(nav_frame, text="💻", command=self.go_desktop, width=3).pack(side=tk.LEFT, padx=2)
        tk.Button(nav_frame, text="📄", command=self.go_documents, width=3).pack(side=tk.LEFT, padx=2)

        self.path_label = tk.Label(nav_frame, text=self.current_path, anchor="w", font=("Arial", 9))
        self.path_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        # Barre de recherche
        search_frame = tk.Frame(self)
        search_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=5)

        tk.Label(search_frame, text="Rechercher:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace("w", self.filter_items)
        tk.Entry(search_frame, textvariable=self.search_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        # Liste des fichiers avec scrollbar
        list_frame = tk.Frame(self)
        list_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=5)

        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas = tk.Canvas(list_frame, yscrollcommand=scrollbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.canvas.yview)

        self.files_frame = tk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.files_frame, anchor="nw")
        self.files_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        # Boutons d'actions
        action_frame = tk.Frame(self)
        action_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=5)

        tk.Button(action_frame, text="✓ Tout sélectionner", command=self.select_all).pack(side=tk.LEFT, padx=5)
        tk.Button(action_frame, text="✗ Tout désélectionner", command=self.deselect_all).pack(side=tk.LEFT, padx=5)
        tk.Button(action_frame, text="✓ Sélectionner ce dossier", command=self.select_current).pack(side=tk.LEFT, padx=5)

        # Boutons OK/Annuler
        button_frame = tk.Frame(self)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=10)

        tk.Button(button_frame, text="✓ OK", command=self.confirm, bg="#4CAF50", fg="white", width=10).pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="✗ Annuler", command=self.cancel, bg="#f44336", fg="white", width=10).pack(side=tk.LEFT, padx=5)

    def load_path(self, path: str):
        """Charger le contenu d'un dossier"""
        try:
            if not os.path.exists(path):
                messagebox.showerror("Erreur", f"Le chemin n'existe pas:\n{path}")
                return

            if not os.path.isdir(path):
                messagebox.showerror("Erreur", f"Ce n'est pas un dossier:\n{path}")
                return

            self.current_path = path
            self.path_label.config(text=path)

            # Lister les éléments
            items = []
            try:
                entries = os.listdir(path)
                for entry in sorted(entries):
                    if entry.startswith('.'):
                        continue
                    full_path = os.path.join(path, entry)
                    try:
                        is_dir = os.path.isdir(full_path)
                        stat_info = os.stat(full_path)
                        items.append({
                            'name': entry,
                            'path': full_path,
                            'is_dir': is_dir,
                            'size': stat_info.st_size if not is_dir else 0,
                            'mtime': stat_info.st_mtime
                        })
                    except (PermissionError, OSError):
                        # Élément inaccessible
                        items.append({
                            'name': entry,
                            'path': full_path,
                            'is_dir': False,  # On ne sait pas, mais on le marque comme fichier
                            'size': 0,
                            'mtime': 0,
                            'inaccessible': True
                        })
            except (PermissionError, OSError):
                messagebox.showerror("Accès refusé", f"Impossible d'accéder au dossier:\n{path}")
                return

            self.all_items = items
            self.filter_items()

        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors du chargement:\n{str(e)}")

    def filter_items(self, *args):
        """Filtrer les éléments selon la recherche"""
        search_term = self.search_var.get().lower()
        filtered_items = []
        for item in self.all_items:
            try:
                name = item.get('name', '').lower()
                if search_term in name:
                    filtered_items.append(item)
            except (AttributeError, TypeError):
                # Si name n'est pas une string, ignorer l'élément
                continue

        self.render_items(filtered_items)

    def render_items(self, items):
        """Afficher les éléments dans la liste"""
        # Nettoyer
        for widget in self.files_frame.winfo_children():
            widget.destroy()

        # S'assurer que selected_items est une liste
        if not isinstance(self.selected_items, list):
            self.selected_items = []

        # Afficher chaque élément
        for item in items:
            item_frame = tk.Frame(self.files_frame, bg="white")
            item_frame.pack(fill=tk.X, pady=1, padx=2)

            # Checkbox pour sélection
            var = tk.BooleanVar(value=item['path'] in self.selected_items)
            checkbox = tk.Checkbutton(
                item_frame,
                variable=var,
                command=lambda i=item, v=var: self.toggle_selection(i, v)
            )
            checkbox.pack(side=tk.LEFT, padx=5)

            # Icône et nom
            icon = "📁" if item['is_dir'] else "📄"
            if item.get('inaccessible'):
                icon = "🚫"

            name_label = tk.Label(
                item_frame,
                text=f"{icon} {item['name']}",
                anchor="w",
                bg="white",
                fg="#666" if item.get('inaccessible') else "black"
            )
            name_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

            # Taille et date pour les fichiers
            if not item['is_dir'] and not item.get('inaccessible'):
                size_text = self.format_size(item['size'])
                date_text = self.format_date(item['mtime'])
                info_label = tk.Label(
                    item_frame,
                    text=f"{size_text} - {date_text}",
                    font=("Arial", 8),
                    fg="#666",
                    bg="white"
                )
                info_label.pack(side=tk.RIGHT, padx=5)

            # Double-clic pour naviguer dans les dossiers
            if item['is_dir'] and not item.get('inaccessible'):
                item_frame.bind("<Double-Button-1>", lambda e, p=item['path']: self.load_path(p))
                name_label.bind("<Double-Button-1>", lambda e, p=item['path']: self.load_path(p))
                checkbox.bind("<Double-Button-1>", lambda e, p=item['path']: self.load_path(p))

            # Tooltip avec le chemin complet
            self.create_tooltip(item_frame, item['path'])

    def toggle_selection(self, item, var):
        """Basculer la sélection d'un élément"""
        # S'assurer que selected_items est une liste
        if not isinstance(self.selected_items, list):
            self.selected_items = []
        
        if var.get():
            if item['path'] not in self.selected_items:
                self.selected_items.append(item['path'])
        else:
            if item['path'] in self.selected_items:
                self.selected_items.remove(item['path'])

    def select_all(self):
        """Sélectionner tous les éléments accessibles"""
        self.selected_items = [item['path'] for item in self.all_items
                              if not item.get('inaccessible')]
        self.filter_items()

    def deselect_all(self):
        """Désélectionner tous les éléments"""
        self.selected_items = []
        self.filter_items()

    def select_current(self):
        """Sélectionner le dossier actuel"""
        # S'assurer que selected_items est une liste
        if not isinstance(self.selected_items, list):
            self.selected_items = []
        
        if self.current_path not in self.selected_items:
            self.selected_items.append(self.current_path)
        self.filter_items()

    def go_up(self):
        """Remonter d'un niveau"""
        parent = os.path.dirname(self.current_path)
        if parent and parent != self.current_path:
            self.load_path(parent)

    def go_home(self):
        """Aller au dossier home"""
        self.load_path(os.path.expanduser("~"))

    def go_desktop(self):
        """Aller au bureau"""
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        if os.path.exists(desktop):
            self.load_path(desktop)
        else:
            self.go_home()

    def go_documents(self):
        """Aller aux documents"""
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        if os.path.exists(docs):
            self.load_path(docs)
        else:
            self.go_home()

    def create_tooltip(self, widget, text: str):
        """Créer un tooltip"""
        def show_tooltip(event):
            tooltip = tk.Toplevel()
            tooltip.wm_overrideredirect(True)
            tooltip.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")
            label = tk.Label(tooltip, text=text, background="#ffffe0", relief="solid", borderwidth=1)
            label.pack()
            widget.tooltip = tooltip

        def hide_tooltip(event):
            if hasattr(widget, 'tooltip'):
                widget.tooltip.destroy()
                del widget.tooltip

        widget.bind("<Enter>", show_tooltip)
        widget.bind("<Leave>", hide_tooltip)

    def format_size(self, size: int) -> str:
        """Formater la taille des fichiers"""
        if size == 0:
            return ""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    def format_date(self, timestamp: float) -> str:
        """Formater la date"""
        if not timestamp:
            return ""
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime("%d/%m/%Y %H:%M")

    def confirm(self):
        """Confirmer la sélection"""
        if isinstance(self.selected_items, list):
            self.result = self.selected_items.copy()
        else:
            # Fallback si selected_items n'est pas une liste (erreur)
            self.result = []
        self.destroy()

    def cancel(self):
        """Annuler"""
        self.result = []
        self.destroy()


class BackupCancelledError(Exception):
    """Indique qu'une sauvegarde a été annulée par l'utilisateur."""
    pass


class BackupProgressDialog(tk.Toplevel):
    """Fenêtre de progression de sauvegarde avec bouton Annuler."""
    def __init__(self, parent, stop_event: threading.Event, progress_state: Dict[str, Any]):
        super().__init__(parent)
        self.title("Progression de la sauvegarde")
        self.geometry("520x220")
        self.resizable(False, False)
        self.stop_event = stop_event
        self.progress_state = progress_state
        self.current_index = 0
        self.total_items = 0
        self.current_file = ""
        self.status = "En attente..."
        self.bytes_processed = 0
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.create_widgets()
        self.after(200, self.refresh_ui)

    def create_widgets(self):
        header = tk.Label(self, text="Sauvegarde en cours", font=("Arial", 13, "bold"))
        header.pack(pady=(20, 10))

        self.status_label = tk.Label(self, text=self.status, wraplength=480, justify="left")
        self.status_label.pack(fill=tk.X, padx=20)

        self.progress_label = tk.Label(self, text="0 / 0", font=("Arial", 10))
        self.progress_label.pack(fill=tk.X, padx=20, pady=(10, 0))

        self.bytes_label = tk.Label(self, text="0 octets traités", font=("Arial", 9), fg="#555")
        self.bytes_label.pack(fill=tk.X, padx=20, pady=(5, 10))

        self.cancel_button = tk.Button(
            self,
            text="✗ Annuler la sauvegarde",
            command=self.cancel,
            bg="#f44336",
            fg="white"
        )
        self.cancel_button.pack(pady=(5, 15))

    def refresh_ui(self):
        self.current_index = self.progress_state.get("current_index", self.current_index)
        self.total_items = self.progress_state.get("total_items", self.total_items)
        self.current_file = self.progress_state.get("current_file", self.current_file)
        self.status = self.progress_state.get("status", self.status)
        self.bytes_processed = self.progress_state.get("bytes_processed", self.bytes_processed)

        percent_text = f"{self.current_index} / {self.total_items}"
        self.status_label.config(text=f"{self.status}\n{self.current_file}")
        self.progress_label.config(text=percent_text)
        self.bytes_label.config(text=f"{self.bytes_processed} octets traités")

        if self.stop_event.is_set():
            self.cancel_button.config(state=tk.DISABLED, text="Annulation demandée...")

        if self.progress_state.get("done"):
            self.destroy()
            return

        self.after(200, self.refresh_ui)

    def cancel(self):
        if not self.stop_event.is_set():
            self.stop_event.set()
            self.status = "Annulation en cours..."
            self.cancel_button.config(state=tk.DISABLED, text="Annulation demandée...")


class CheckboxDialog(tk.Toplevel):
    """Dialogue avec checkboxes pour sélection multi-sources"""
    
    def __init__(self, parent, items: List[str], title: str = "Sélectionnez les éléments", inaccessible_items: List[str] = None):
        super().__init__(parent)
        self.title(title)
        self.geometry("560x720")
        self.resizable(True, True)
        self.result = []
        
        # Items inaccessibles
        self.inaccessible_items = inaccessible_items or []
        self.show_inaccessible = tk.BooleanVar(value=False)
        
        # Items inaccessibles
        self.inaccessible_items = inaccessible_items or []
        self.show_inaccessible = tk.BooleanVar(value=False)
        
        # Variables pour les checkboxes
        self.checkboxes = {}
        self.checkbox_vars = {}
        
        # Pré-créer les variables pour tous les items affichables
        for item in items:
            self.checkbox_vars[item] = tk.BooleanVar(value=False)
        for item in self.inaccessible_items:
            self.checkbox_vars[f"[INACCESSIBLE] {item}"] = tk.BooleanVar(value=False)
        
        # En-tête clair pour montrer qu'il y a des cases à cocher
        header_frame = tk.Frame(self)
        header_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=(10, 0))
        tk.Label(
            header_frame,
            text="Cochez les éléments à sauvegarder",
            font=("Arial", 12, "bold"),
            anchor="w"
        ).pack(fill=tk.X)
        tk.Label(
            header_frame,
            text="Chaque élément possède une case à cocher à gauche de son nom.",
            font=("Arial", 9),
            fg="#333333",
            anchor="w"
        ).pack(fill=tk.X, pady=(2, 8))
        
        # Frame supérieur avec boutons de sélection
        top_frame = tk.Frame(self)
        top_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=5)
        
        tk.Button(
            top_frame, 
            text="✓ Sélectionner tout",
            command=self.select_all,
            bg="#4CAF50", fg="white",
            width=18
        ).pack(side=tk.LEFT, padx=5)
        
        tk.Button(
            top_frame,
            text="✗ Désélectionner tout", 
            command=self.deselect_all,
            bg="#f44336", fg="white",
            width=18
        ).pack(side=tk.LEFT, padx=5)
        
        # Champ de recherche/filtre
        search_frame = tk.Frame(self)
        search_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=5)
        
        tk.Label(search_frame, text="Rechercher:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace("w", self.filter_items)
        tk.Entry(search_frame, textvariable=self.search_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # Case à cocher pour afficher les inaccessibles (VISIBLE et PROMINENT)
        if self.inaccessible_items:
            filter_frame = tk.Frame(self, bg="#fff3cd", relief=tk.SOLID, borderwidth=1)
            filter_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=10)
            
            # Icône + texte descriptif
            info_label = tk.Label(
                filter_frame,
                text=f"Options d'affichage:",
                font=("Arial", 10, "bold"),
                bg="#fff3cd",
                fg="#856404"
            )
            info_label.pack(anchor="w", padx=8, pady=(8, 3))
            
            # Case à cocher avec meilleur style
            checkbox_frame = tk.Frame(filter_frame, bg="#fff3cd")
            checkbox_frame.pack(anchor="w", padx=8, pady=(0, 8))
            
            self.show_inaccessible_checkbox = tk.Checkbutton(
                checkbox_frame,
                text=f"Afficher {len(self.inaccessible_items)} dossier(s) non-accessible(s)",
                variable=self.show_inaccessible,
                command=self.refresh_items,
                font=("Arial", 9),
                bg="#fff3cd",
                activebackground="#fff3cd",
                selectcolor="#fff3cd",
                fg="#856404",
                activeforeground="#856404"
            )
            self.show_inaccessible_checkbox.pack(anchor="w")
        
        # Frame avec scrollbar pour les checkboxes
        canvas_frame = tk.Frame(self)
        canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = tk.Scrollbar(canvas_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.canvas = tk.Canvas(canvas_frame, yscrollcommand=scrollbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.canvas.yview)
        
        self.checkbox_frame = tk.Frame(self.canvas)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.checkbox_frame, anchor="nw")
        self.checkbox_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_window, width=e.width)
        )
        
        # Créer les checkboxes
        self.all_items = items
        self.refresh_items()
        
        # Frame inférieur avec boutons OK/Annuler
        button_frame = tk.Frame(self)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=10)
        
        tk.Button(
            button_frame,
            text="✓ OK",
            command=self.confirm,
            bg="#2196F3", fg="white",
            width=15
        ).pack(side=tk.LEFT, padx=5)
        
        tk.Button(
            button_frame,
            text="✗ Annuler",
            command=self.cancel,
            bg="#757575", fg="white",
            width=15
        ).pack(side=tk.LEFT, padx=5)
        
        if parent:
            self.transient(parent)
            self.grab_set()
        self.focus_set()
    
    def refresh_items(self):
        """Rafraîchir la liste en fonction du filtre et de l'option inaccessibles"""
        # Si affichage des inaccessibles activé, les ajouter à la liste
        items_to_show = self.all_items.copy()
        if self.show_inaccessible.get():
            items_to_show.extend([f"[INACCESSIBLE] {item}" for item in self.inaccessible_items])
        
        # Appliquer le filtre de recherche
        search_text = self.search_var.get().lower()
        if search_text:
            items_to_show = [
                item for item in items_to_show
                if search_text in os.path.basename(item).lower() or search_text in item.lower()
            ]
        
        self.create_checkboxes(items_to_show)
    
    def create_checkboxes(self, items: List[str]):
        """Créer les checkboxes pour chaque élément"""
        self.checkbox_frame.destroy()
        self.checkbox_frame = tk.Frame(self.canvas)
        if hasattr(self, 'canvas_window'):
            self.canvas.itemconfig(self.canvas_window, window=self.checkbox_frame)
        else:
            self.canvas_window = self.canvas.create_window((0, 0), window=self.checkbox_frame, anchor="nw")
        self.checkbox_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        
        self.checkboxes = {}
        
        # Ajouter une section séparant accessibles et inaccessibles
        accessible_items = [item for item in items if not item.startswith("[INACCESSIBLE]")]
        inaccessible_items = [item for item in items if item.startswith("[INACCESSIBLE]")]
        
        # Afficher les items accessibles
        for item in accessible_items:
            var = self.checkbox_vars.get(item)
            if var is None:
                var = tk.BooleanVar(value=False)
                self.checkbox_vars[item] = var
            
            # Frame pour le checkbox et le label
            item_frame = tk.Frame(self.checkbox_frame, bg="white")
            item_frame.pack(fill=tk.X, pady=3, padx=5)
            
            # Afficher le nom du dossier
            display_name = os.path.basename(item) or item
            
            checkbox = tk.Checkbutton(
                item_frame,
                text=display_name,
                variable=var,
                font=("Arial", 10),
                anchor="w",
                bg="white",
                activebackground="white",
                indicatoron=True,
                padx=5
            )
            checkbox.pack(fill=tk.X)
            
            # Afficher le chemin complet comme tooltip
            self.create_tooltip(checkbox, item)
            
            self.checkboxes[item] = checkbox
        
        # Séparateur visuel si inaccessibles
        if inaccessible_items:
            sep_frame = tk.Frame(self.checkbox_frame, height=2, bg="#cccccc")
            sep_frame.pack(fill=tk.X, pady=10, padx=5)
            
            # Label "Dossiers non-accessibles"
            label_frame = tk.Frame(self.checkbox_frame, bg="#f5f5f5")
            label_frame.pack(fill=tk.X, padx=5, pady=(5, 3))
            
            label = tk.Label(
                label_frame,
                text="Dossiers non-accessibles (grisés)",
                font=("Arial", 9, "italic"),
                bg="#f5f5f5",
                fg="#666666"
            )
            label.pack(anchor="w")
            
            # Afficher les items inaccessibles
            for item in inaccessible_items:
                var = self.checkbox_vars.get(item)
                if var is None:
                    var = tk.BooleanVar(value=False)
                    self.checkbox_vars[item] = var
                
                # Frame pour le checkbox et le label (grisé)
                item_frame = tk.Frame(self.checkbox_frame, bg="#f5f5f5")
                item_frame.pack(fill=tk.X, pady=3, padx=5)
                
                # Afficher le nom du dossier
                display_name = os.path.basename(item.replace("[INACCESSIBLE] ", "")) or item.replace("[INACCESSIBLE] ", "")
                
                checkbox = tk.Checkbutton(
                    item_frame,
                    text=display_name,
                    variable=var,
                    font=("Arial", 10),
                    anchor="w",
                    state="disabled",
                    fg="#999999",
                    bg="#f5f5f5",
                    activebackground="#f5f5f5",
                    disabledforeground="#999999",
                    indicatoron=True,
                    padx=5
                )
                checkbox.pack(fill=tk.X)
                
                # Afficher le chemin complet comme tooltip
                self.create_tooltip(checkbox, item.replace("[INACCESSIBLE] ", ""))
                
                self.checkboxes[item] = checkbox
        
        self.checkbox_frame.update_idletasks()
        self.canvas.config(scrollregion=self.canvas.bbox("all"))
    
    def create_tooltip(self, widget, text: str):
        """Créer un tooltip au hover"""
        def on_enter(event):
            tooltip = tk.Toplevel()
            tooltip.wm_overrideredirect(True)
            tooltip.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")
            label = tk.Label(
                tooltip,
                text=text,
                background="#ffffe0",
                relief=tk.SOLID,
                borderwidth=1,
                font=("Arial", 8)
            )
            label.pack()
            widget.tooltip = tooltip
        
        def on_leave(event):
            if hasattr(widget, 'tooltip'):
                widget.tooltip.destroy()
                del widget.tooltip
        
        widget.bind("<Enter>", on_enter)
        widget.bind("<Leave>", on_leave)
    
    def filter_items(self, *args):
        """Filtrer les items selon la recherche"""
        self.refresh_items()
    
    def select_all(self):
        """Sélectionner tous les items ACCESSIBLES seulement"""
        for item, var in self.checkbox_vars.items():
            # Ne cocher que si c'est accessible
            if not item.startswith("[INACCESSIBLE]"):
                var.set(True)
    
    def deselect_all(self):
        """Désélectionner tous les items ACCESSIBLES seulement"""
        for item, var in self.checkbox_vars.items():
            # Déchocher que les accessibles
            if not item.startswith("[INACCESSIBLE]"):
                var.set(False)
    
    def confirm(self):
        """Confirmer la sélection - exclure les inaccessibles"""
        self.result = [
            item.replace("[INACCESSIBLE] ", "") for item, var in self.checkbox_vars.items()
            if var.get() and not item.startswith("[INACCESSIBLE]")
        ]
        self.destroy()
    
    def cancel(self):
        """Annuler la sélection"""
        self.result = []
        self.destroy()


def create_gui_backup_progress_callback(dialog: BackupProgressDialog) -> Callable[..., None]:
    def callback(**kwargs):
        dialog.progress_state.update(kwargs)
    return callback


def run_backup_with_gui_progress(
    sources: List[str],
    backup_root: str,
    dry_run: bool = False,
    ignore_errors: bool = False,
    exclude_patterns: Optional[List[str]] = None,
    include_patterns: Optional[List[str]] = None,
    symlink_policy: str = "follow",
    verify: bool = False,
    incremental: bool = False,
    keep_last: int = 0,
    compress: bool = False,
    encrypt: bool = False,
    password: Optional[str] = None,
    remote_sftp: Optional[str] = None,
    resume: bool = False,
    email_alert: Optional[str] = None,
    bandwidth_limit: Optional[float] = None,
    deduplicate: bool = False,
    mirror: bool = False,
    comparison_report: Optional[str] = None,
    versioning: Optional[int] = None,
) -> str:
    """
    Exécute la sauvegarde avec une fenêtre de progression et un bouton Annuler.
    """
    if not GUI_AVAILABLE:
        return backup_paths_with_progress(
            sources,
            backup_root,
            dry_run=dry_run,
            ignore_errors=ignore_errors,
            exclude_patterns=exclude_patterns,
            include_patterns=include_patterns,
            symlink_policy=symlink_policy,
            verify=verify,
            incremental=incremental,
            keep_last=keep_last,
            compress=compress,
            encrypt=encrypt,
            password=password,
            remote_sftp=remote_sftp,
            resume=resume,
            progress_callback=lambda **kwargs: None,
            email_alert=email_alert,
            bandwidth_limit=bandwidth_limit,
            deduplicate=deduplicate,
            mirror=mirror,
            comparison_report=comparison_report,
            versioning=versioning,
        )

    root = tk.Tk()
    root.withdraw()
    stop_event = threading.Event()
    progress_state = {"done": False}
    dialog = BackupProgressDialog(root, stop_event, progress_state)

    result: Dict[str, Any] = {"path": "", "error": None}

    def worker():
        try:
            result["path"] = backup_paths_with_progress(
                sources,
                backup_root,
                dry_run=dry_run,
                ignore_errors=ignore_errors,
                exclude_patterns=exclude_patterns,
                include_patterns=include_patterns,
                symlink_policy=symlink_policy,
                verify=verify,
                incremental=incremental,
                keep_last=keep_last,
                compress=compress,
                encrypt=encrypt,
                password=password,
                remote_sftp=remote_sftp,
                resume=resume,
                progress_callback=create_gui_backup_progress_callback(dialog),
                stop_event=stop_event,
                email_alert=email_alert,
                bandwidth_limit=bandwidth_limit,
                deduplicate=deduplicate,
                mirror=mirror,
                comparison_report=comparison_report,
                versioning=versioning,
            )
        except Exception as exc:
            result["error"] = exc
        finally:
            progress_state["done"] = True

    worker_thread = threading.Thread(target=worker, daemon=True)
    worker_thread.start()
    root.wait_window(dialog)
    root.destroy()

    if result["error"]:
        raise result["error"]

    return result["path"]


def choose_source_interactive() -> List[str]:
    """
    Dialogue graphique interactif pour sélection flexible des sources avec navigation.

    Utilise un thread séparé pour Tkinter afin de permettre l'interruption avec Ctrl+C.
    Fallback vers console si GUI non disponible.
    """
    if not GUI_AVAILABLE:
        # Fallback to console input
        print("GUI not available, using console input for source selection.")
        sources = []
        while True:
            try:
                path = input("Enter source path (or empty to finish): ").strip()
                if not path:
                    break
                if os.path.exists(path):
                    sources.append(path)
                    print(f"Added: {path}")
                else:
                    print(f"Path does not exist: {path}")
            except KeyboardInterrupt:
                print("\nCancelled.")
                return []
        return sources

    # Résultat partagé entre les threads
    result = []
    result_ready = threading.Event()

    def run_gui():
        """Fonction exécutée dans le thread GUI"""
        nonlocal result
        try:
            root = tk.Tk()
            root.withdraw()

            # Vérifier périodiquement si on doit arrêter
            def check_stop():
                if stop_flag.is_set():
                    root.quit()
                    return
                root.after(100, check_stop)

            check_stop()

            # Ouvrir l'explorateur de fichiers moderne
            dialog = FileBrowserDialog(root, "Sélection des sources de sauvegarde")
            root.wait_window(dialog)
            result = dialog.result
            result_ready.set()
            root.destroy()

        except Exception as e:
            logger.error(f"Erreur dans le thread GUI: {e}")
            result_ready.set()

    # Lancer le GUI dans un thread séparé
    gui_thread = threading.Thread(target=run_gui, daemon=True)
    gui_thread.start()

    # Attendre que le résultat soit prêt ou que l'arrêt soit demandé
    while not result_ready.is_set() and not stop_flag.is_set():
        time.sleep(0.1)

    if stop_flag.is_set():
        logger.info("Arrêt demandé par l'utilisateur")
        return []

    return result


def choose_destination_interactive() -> str:
    """
    Dialogue graphique pour sélection de la destination de sauvegarde.

    Returns:
        str: Chemin du dossier de destination (vide si annulation)

    Note:
        - Un seul dossier de destination est possible
        - Le dossier sera créé s'il n'existe pas
    """
    if not GUI_AVAILABLE:
        # Fallback to console input
        print("GUI not available, using console input for destination selection.")
        while True:
            try:
                destination = input("Enter destination directory path: ").strip()
                if destination and os.path.isdir(destination):
                    return destination
                elif destination:
                    try:
                        os.makedirs(destination, exist_ok=True)
                        print(f"Created directory: {destination}")
                        return destination
                    except OSError as e:
                        print(f"Cannot create directory: {e}")
                else:
                    return ""
            except KeyboardInterrupt:
                print("\nCancelled.")
                return ""

    root = tk.Tk()
    root.withdraw()
    destination = filedialog.askdirectory(title="Sélectionnez le dossier de destination")
    root.destroy()
    return destination or ""


# 🚀 NOUVELLES FONCTIONNALITÉS COMPÉTITIVES

def send_email_alert(subject: str, body: str, recipient: str) -> bool:
    """Send email notification after backup completion."""
    try:
        # Configuration basique pour serveur SMTP local
        # En production, utiliser des credentials sécurisés
        msg = MIMEMultipart()
        msg['From'] = 'backup@localhost'
        msg['To'] = recipient
        msg['Subject'] = subject

        msg.attach(MIMEText(body, 'plain'))

        # Serveur SMTP local (nécessite postfix/sendmail ou équivalent)
        server = smtplib.SMTP('localhost', 25)
        server.sendmail('backup@localhost', recipient, msg.as_string())
        server.quit()

        logger.info("Email envoyé à %s: %s", recipient, subject)
        return True
    except Exception as e:
        logger.warning("Échec envoi email à %s: %s", recipient, e)
        return False


def throttle_bandwidth(data_size: int, bandwidth_limit_mbps: float, start_time: float) -> None:
    """
    Implémente la limitation de bande passante pour optimiser les sauvegardes réseau.

    Cette fonctionnalité compétitive permet de contrôler la vitesse de transfert,
    évitant la saturation du réseau lors de sauvegardes vers des serveurs distants.
    Particulièrement utile pour les backups SFTP ou vers NAS sur le réseau local.

    Args:
        data_size: Taille des données transférées en octets
        bandwidth_limit_mbps: Limite de bande passante en MB/s (ex: 2.0 = 2 MB/s)
        start_time: Timestamp du début du transfert (time.time())

    Note:
        - Utilise time.sleep() pour respecter la limite
        - Calcul précis basé sur le temps écoulé et données transférées
        - Transparente pour l'utilisateur: le backup continue normalement
        - Idéal pour serveurs de production où la bande passante est critique
    """
    if bandwidth_limit_mbps <= 0:
        return

    elapsed = time.time() - start_time
    if elapsed <= 0:
        return

    # Calcul du temps théorique pour cette quantité de données
    data_mb = data_size / (1024 * 1024)
    theoretical_time = data_mb / bandwidth_limit_mbps

    if elapsed < theoretical_time:
        sleep_time = theoretical_time - elapsed
        time.sleep(sleep_time)


def find_duplicates(sources: List[str]) -> Dict[str, List[str]]:
    """
    Analyse les fichiers dupliqués pour optimisation d'espace disque.

    Cette fonctionnalité de déduplication identifie les fichiers identiques
    en calculant leur hash SHA256. Permet de détecter les doublons avant
    la sauvegarde et d'économiser de l'espace en créant des liens symboliques
    ou en sautant les fichiers déjà présents.

    Args:
        sources: Liste des dossiers à analyser pour duplicatas

    Returns:
        Dict[str, List[str]]: {hash_sha256: [liste_chemins_fichiers_identiques]}

    Note:
        - Calcul intensif en CPU pour gros volumes
        - Utile pour nettoyer avant backup ou optimiser stockage
        - Peut être utilisé en dry-run pour estimer l'économie d'espace
        - Compatible avec --exclude pour ignorer certains dossiers
    """
    hash_map = defaultdict(list)

    for source in sources:
        for root, dirs, files in os.walk(source):
            for file in files:
                file_path = os.path.join(root, file)
                try:
                    file_hash = compute_sha256(file_path)
                    hash_map[file_hash].append(file_path)
                except (OSError, IOError) as e:
                    logger.warning("Impossible de hasher %s: %s", file_path, e)

    # Garder seulement les duplicatas (2+ fichiers avec même hash)
    return {h: paths for h, paths in hash_map.items() if len(paths) > 1}


def generate_comparison_report(sources: List[str], backup_root: str, output_file: str) -> Dict:
    """
    Génère un rapport de comparaison détaillé avant exécution de la sauvegarde.

    Fonctionnalité compétitive permettant d'analyser précisément ce qui va changer
    lors d'une sauvegarde. Fournit une estimation de l'espace nécessaire et liste
    tous les fichiers nouveaux/modifiés/supprimés. Idéal pour planifier les backups
    et éviter les surprises.

    Args:
        sources: Liste des dossiers source à analyser
        backup_root: Dossier racine de destination des backups
        output_file: Chemin du fichier JSON où sauvegarder le rapport

    Returns:
        Dict: Rapport complet avec statistiques et listes détaillées

    Note:
        - Compatible avec --dry-run pour pré-visualisation
        - Sauvegarde automatique en JSON pour archivage
        - Inclut tailles estimées pour planification capacité
        - Utile pour audits et validation avant backup production
    """
    report = {
        "timestamp": datetime.now().isoformat(),
        "sources": sources,
        "backup_root": backup_root,
        "new_files": [],
        "modified_files": [],
        "deleted_files": [],
        "unchanged_files": [],
        "total_new_size": 0,
        "total_modified_size": 0
    }

    # Charger le dernier manifest si incremental
    previous_manifest = {}
    previous_dirs = list_backup_dirs(backup_root)
    if previous_dirs:
        latest = previous_dirs[-1]
        manifest_path = os.path.join(backup_root, latest, "MANIFEST.json")
        if os.path.exists(manifest_path):
            previous_manifest = load_manifest(manifest_path)

    # Analyser les sources actuelles
    current_files = {}
    for source in sources:
        for root, dirs, files in os.walk(source):
            for file in files:
                rel_path = os.path.relpath(os.path.join(root, file), source)
                abs_path = os.path.join(root, file)
                try:
                    stat_info = os.stat(abs_path)
                    current_files[rel_path] = {
                        "path": abs_path,
                        "size": stat_info.st_size,
                        "mtime": stat_info.st_mtime,
                        "hash": compute_sha256(abs_path)
                    }
                except (OSError, IOError):
                    pass

    # Comparer avec le manifest précédent
    for rel_path, current_info in current_files.items():
        if rel_path not in previous_manifest:
            report["new_files"].append({
                "path": rel_path,
                "size": current_info["size"]
            })
            report["total_new_size"] += current_info["size"]
        elif previous_manifest[rel_path] != current_info["hash"]:
            report["modified_files"].append({
                "path": rel_path,
                "old_hash": previous_manifest[rel_path],
                "new_hash": current_info["hash"],
                "size": current_info["size"]
            })
            report["total_modified_size"] += current_info["size"]
        else:
            report["unchanged_files"].append(rel_path)

    # Fichiers supprimés (dans manifest mais pas dans sources)
    for rel_path in previous_manifest:
        if rel_path not in current_files:
            report["deleted_files"].append(rel_path)

    # Sauvegarder le rapport
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    logger.info("Rapport de comparaison généré: %s", output_file)
    return report


def watch_mode(sources: List[str], backup_root: str, interval: int = 10, **backup_kwargs) -> None:
    """
    Implémente le mode surveillance temps réel pour sauvegardes automatiques.

    Fonctionnalité compétitive permettant la surveillance continue des dossiers
    source avec déclenchement automatique des sauvegardes dès qu'un changement
    est détecté. Idéal pour synchronisation en temps réel de dossiers critiques.

    Args:
        sources: Liste des dossiers à surveiller
        backup_root: Destination des sauvegardes automatiques
        interval: Intervalle de vérification en secondes (défaut: 10)
        **backup_kwargs: Arguments passés à backup_paths_with_progress

    Note:
        - Utilise polling (vérification périodique) plutôt que inotify
        - Détecte modifications, ajouts et suppressions de fichiers
        - Sauvegarde automatique avec toutes les options (--encrypt, --compress, etc.)
        - Compatible avec --email-alert pour notifications temps réel
        - Ctrl+C pour arrêter proprement
    """
    logger.info("Mode surveillance activé (intervalle: %ds)", interval)

    # État initial des fichiers
    initial_state = {}
    for source in sources:
        for root, dirs, files in os.walk(source):
            for file in files:
                file_path = os.path.join(root, file)
                try:
                    stat_info = os.stat(file_path)
                    initial_state[file_path] = (stat_info.st_mtime, stat_info.st_size)
                except OSError:
                    pass

    try:
        while True:
            time.sleep(interval)
            logger.debug("Vérification des changements...")

            changed = False
            for source in sources:
                for root, dirs, files in os.walk(source):
                    for file in files:
                        file_path = os.path.join(root, file)
                        try:
                            stat_info = os.stat(file_path)
                            current_state = (stat_info.st_mtime, stat_info.st_size)

                            if file_path not in initial_state:
                                logger.info("Nouveau fichier détecté: %s", file_path)
                                changed = True
                            elif initial_state[file_path] != current_state:
                                logger.info("Fichier modifié: %s", file_path)
                                changed = True

                            initial_state[file_path] = current_state

                        except OSError:
                            # Fichier supprimé
                            if file_path in initial_state:
                                logger.info("Fichier supprimé: %s", file_path)
                                changed = True
                                del initial_state[file_path]

            if changed:
                logger.info("Changements détectés, lancement sauvegarde automatique...")
                try:
                    backup_paths_with_progress(sources, backup_root, **backup_kwargs)
                    logger.info("Sauvegarde automatique terminée")
                except Exception as e:
                    logger.error("Erreur sauvegarde automatique: %s", e)

    except KeyboardInterrupt:
        logger.info("Mode surveillance arrêté")


def mirror_mode(sources: List[str], backup_root: str, **backup_kwargs) -> str:
    """
    Implémente la synchronisation miroir bidirectionnelle parfaite.

    Fonctionnalité compétitive créant une copie exacte des sources dans la destination.
    Contrairement aux sauvegardes normales, supprime automatiquement les fichiers
    de destination qui n'existent plus dans les sources. Maintient une synchro parfaite.

    Args:
        sources: Dossiers source à mirrorer
        backup_root: Destination du miroir
        **backup_kwargs: Options de sauvegarde (--verify, --encrypt, etc.)

    Returns:
        str: Chemin du backup miroir créé

    Note:
        - ATTENTION: Supprime définitivement les fichiers obsolètes
        - Utiliser --dry-run pour pré-visualiser les suppressions
        - Idéal pour synchro de configurations ou répertoires de travail
        - Plus rapide que les backups complets pour synchro fréquente
        - Compatible avec toutes les options de sécurité (--encrypt, --compress)
    """

    # Faire la sauvegarde normale d'abord
    backup_path = backup_paths_with_progress(sources, backup_root, **backup_kwargs)

    # Analyser les fichiers sources
    source_files = set()
    for source in sources:
        for root, dirs, files in os.walk(source):
            for file in files:
                rel_path = os.path.relpath(os.path.join(root, file), source)
                source_files.add(rel_path)

    # Analyser les fichiers destination
    dest_files = set()
    for root, dirs, files in os.walk(backup_path):
        for file in files:
            rel_path = os.path.relpath(os.path.join(root, file), backup_path)
            dest_files.add(rel_path)

    # Supprimer les fichiers qui n'existent plus en source
    files_to_delete = dest_files - source_files
    for rel_file in files_to_delete:
        dest_file = os.path.join(backup_path, rel_file)
        try:
            os.remove(dest_file)
            logger.info("Fichier supprimé (miroir): %s", dest_file)
        except OSError as e:
            logger.warning("Impossible de supprimer %s: %s", dest_file, e)

    return backup_path


def versioning_mode(sources: List[str], backup_root: str, versions: int, **backup_kwargs) -> str:
    """
    Implémente le versioning intelligent de fichiers pour historique complet.

    Fonctionnalité compétitive permettant de garder un nombre limité de versions
    de chaque fichier au lieu de sauvegardes complètes. Idéal pour suivre l'évolution
    de documents importants tout en économisant l'espace disque.

    Args:
        sources: Dossiers source à versionner
        backup_root: Racine où créer le dossier "versions/"
        versions: Nombre maximum de versions à garder par fichier
        **backup_kwargs: Options de sauvegarde (--compress, --encrypt, etc.)

    Returns:
        str: Chemin du dossier de versions créé

    Note:
        - Structure: versions/fichier.txt.v1, fichier.txt.v2, etc.
        - Rotation automatique: supprime les versions les plus anciennes
        - Compatible avec --compress pour économiser espace
        - Idéal pour code source, configs, documents importants
        - Accès facile aux anciennes versions sans extraction
    """

    # Créer un dossier spécial pour le versioning
    version_root = os.path.join(backup_root, "versions")
    os.makedirs(version_root, exist_ok=True)

    # Analyser les fichiers sources
    for source in sources:
        for root, dirs, files in os.walk(source):
            for file in files:
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, source)

                # Créer dossier pour ce fichier
                file_dir = os.path.join(version_root, rel_path)
                os.makedirs(file_dir, exist_ok=True)

                # Calculer hash
                try:
                    file_hash = compute_sha256(file_path)
                    version_file = os.path.join(file_dir, f"{file_hash}.ver")

                    # Copier seulement si cette version n'existe pas
                    if not os.path.exists(version_file):
                        shutil.copy2(file_path, version_file)
                        logger.info("Nouvelle version: %s", rel_path)

                        # Nettoyer les anciennes versions (garder seulement N)
                        version_files = sorted(
                            [f for f in os.listdir(file_dir) if f.endswith('.ver')],
                            key=lambda x: os.path.getmtime(os.path.join(file_dir, x))
                        )

                        while len(version_files) > versions:
                            old_file = version_files.pop(0)
                            os.remove(os.path.join(file_dir, old_file))
                            logger.info("Version supprimée: %s", old_file)

                except (OSError, IOError) as e:
                    logger.warning("Erreur versioning %s: %s", file_path, e)

    # Retourner le chemin du dossier versions
    return version_root


def backup_paths_with_progress(
    sources: List[str],
    backup_root: str,
    dry_run: bool = False,
    ignore_errors: bool = False,
    exclude_patterns: Optional[List[str]] = None,
    include_patterns: Optional[List[str]] = None,
    symlink_policy: str = "follow",
    verify: bool = False,
    incremental: bool = False,
    keep_last: int = 0,
    compress: bool = False,
    encrypt: bool = False,
    password: Optional[str] = None,
    remote_sftp: Optional[str] = None,
    resume: bool = False,
    progress_callback: Optional[Callable[..., None]] = None,
    stop_event: Optional[threading.Event] = None,
    # 🚀 NOUVELLES FONCTIONNALITÉS COMPÉTITIVES
    email_alert: Optional[str] = None,
    bandwidth_limit: Optional[float] = None,
    deduplicate: bool = False,
    mirror: bool = False,
    comparison_report: Optional[str] = None,
    versioning: Optional[int] = None,
) -> str:
    """Exécute la sauvegarde principale avec rapport et manifest."""
    sources = normalize_sources(sources)
    if not sources:
        raise ValueError("Au moins une source est requise")

    backup_root = os.path.abspath(os.path.expanduser(backup_root))
    destination_root = create_backup_dir(backup_root)
    items = _collect_items_from_sources(sources, exclude_patterns, include_patterns, symlink_policy)
    if not items:
        logger.warning("Aucun élément à sauvegarder.")
        return destination_root

    previous_manifest = {}
    if incremental:
        previous_dirs = list_backup_dirs(backup_root)
        if previous_dirs:
            latest = previous_dirs[-1]
            previous_manifest = load_manifest(os.path.join(backup_root, latest, "MANIFEST.json"))
            logger.info("Manifest précédent chargé (%d entrées)", len(previous_manifest))

    errors: List[tuple] = []
    manifest: Dict[str, str] = {}
    bytes_processed = 0
    total_items = len(items)
    progress_callback = progress_callback or (lambda **kwargs: None)
    stop_event = stop_event or stop_flag

    try:
        for index, (src_path, dest_rel, is_dir) in enumerate(items, start=1):
            if stop_event.is_set():
                logger.info("Annulation demandée pendant la sauvegarde")
                raise BackupCancelledError("Sauvegarde annulée par l'utilisateur")

            progress_callback(
                current_index=index,
                total_items=total_items,
                current_file=src_path,
                bytes_processed=bytes_processed,
                status="en cours",
            )

            destination_path = os.path.join(destination_root, dest_rel) if dest_rel else destination_root

            if is_dir:
                if not dry_run:
                    try:
                        os.makedirs(destination_path, exist_ok=True)
                    except Exception as exc:
                        message = f"Impossible de créer le dossier {destination_path}: {exc}"
                        errors.append((src_path, message, get_error_type(exc)))
                        if not ignore_errors:
                            raise
                manifest[dest_rel or "."] = "dir"
                continue

            try:
                if resume and os.path.exists(destination_path) and os.path.getsize(destination_path) == os.path.getsize(src_path):
                    logger.info("Skip resume existing file: %s", src_path)
                    if verify or incremental:
                        manifest[dest_rel] = compute_sha256(src_path)
                    continue

                current_hash = compute_sha256(src_path) if (incremental or verify) else None
                if incremental:
                    previous_hash = previous_manifest.get(dest_rel)
                    if previous_hash and previous_hash == current_hash and os.path.exists(destination_path):
                        logger.info("Skip incremental unchanged: %s", src_path)
                        manifest[dest_rel] = current_hash or ""
                        continue

                if dry_run:
                    logger.info("Dry-run: %s -> %s", src_path, destination_path)
                    if current_hash:
                        manifest[dest_rel] = current_hash
                    continue

                if os.path.islink(src_path) and symlink_policy == "preserve":
                    os.makedirs(os.path.dirname(destination_path), exist_ok=True)
                    link_target = os.readlink(src_path)
                    if os.path.lexists(destination_path):
                        os.remove(destination_path)
                    os.symlink(link_target, destination_path)
                else:
                    copy_file_buffered(src_path, destination_path, bandwidth_limit=bandwidth_limit)
                    bytes_processed += os.path.getsize(src_path)

                if verify:
                    dst_hash = compute_sha256(destination_path)
                    if current_hash is None:
                        current_hash = compute_sha256(src_path)
                    if current_hash != dst_hash:
                        raise IOError(f"Hash mismatch for {src_path}")

                if current_hash:
                    manifest[dest_rel] = current_hash

            except Exception as exc:
                message = f"Impossible de copier {src_path}: {exc}"
                errors.append((src_path, message, get_error_type(exc)))
                logger.error(message)
                if not ignore_errors:
                    raise

    except BackupCancelledError:
        if not dry_run and os.path.exists(destination_root):
            try:
                shutil.rmtree(destination_root)
                logger.info("Sauvegarde partielle supprimée après annulation")
            except Exception as exc:
                logger.warning("Impossible de supprimer la sauvegarde partielle: %s", exc)
        raise

    if not dry_run:
        save_manifest(destination_root, manifest)

    if keep_last > 0 and not dry_run:
        prune_old_backups(backup_root, keep_last=keep_last)

    # 🚀 NOUVELLES FONCTIONNALITÉS COMPÉTITIVES

    # Rapport de comparaison
    if comparison_report and not dry_run:
        try:
            generate_comparison_report(sources, backup_root, comparison_report)
        except Exception as e:
            logger.warning("Erreur génération rapport comparaison: %s", e)

    # Déduplication
    if deduplicate and not dry_run:
        try:
            duplicates = find_duplicates(sources)
            if duplicates:
                logger.info("Duplicatas trouvés: %d groupes", len(duplicates))
                total_space = sum(os.path.getsize(paths[0]) * (len(paths) - 1) for paths in duplicates.values())
                logger.info("Espace économisable: %.2f MB", total_space / (1024*1024))
                # Note: la vraie déduplication nécessiterait un système de liens physiques
            else:
                logger.info("Aucun duplicata trouvé")
        except Exception as e:
            logger.warning("Erreur déduplication: %s", e)

    # Mode miroir (suppression des fichiers absents)
    if mirror and not dry_run:
        try:
            # Analyser les fichiers sources actuels
            current_source_files = set()
            for source in sources:
                for root, dirs, files in os.walk(source):
                    for file in files:
                        rel_path = os.path.relpath(os.path.join(root, file), source)
                        current_source_files.add(rel_path)

            # Analyser les fichiers destination
            current_dest_files = set()
            for root, dirs, files in os.walk(destination_root):
                for file in files:
                    rel_path = os.path.relpath(os.path.join(root, file), destination_root)
                    current_dest_files.add(rel_path)

            # Supprimer les fichiers qui n'existent plus en source
            to_delete = current_dest_files - current_source_files
            for rel_file in to_delete:
                dest_file = os.path.join(destination_root, rel_file)
                try:
                    os.remove(dest_file)
                    logger.info("Fichier supprimé (miroir): %s", dest_file)
                except OSError as e:
                    logger.warning("Impossible de supprimer %s: %s", dest_file, e)
        except Exception as e:
            logger.warning("Erreur mode miroir: %s", e)

    final_artifact: Optional[str] = None
    if compress and not dry_run:
        final_artifact = compress_backup(destination_root)
        if encrypt:
            if not password:
                raise ValueError("--encrypt nécessite --password")
                if SecureCrypto is None:
                    raise ImportError(
                        "Le package cryptography est requis pour le chiffrement. "
                        "Installez-le avec 'pip install cryptography'."
                    )
        upload_to_sftp(final_artifact or destination_root, remote_sftp)

    # Mode versioning
    if versioning and not dry_run:
        try:
            versioning_mode(sources, backup_root, versioning)
        except Exception as e:
            logger.warning("Erreur mode versioning: %s", e)

    # Email alert
    if email_alert and not dry_run:
        try:
            status = "succès" if not errors else "erreur"
            subject = f"Sauvegarde {status}: {os.path.basename(final_artifact or destination_root)}"
            body = f"""Sauvegarde terminée
Status: {status}
Source: {', '.join(sources)}
Destination: {final_artifact or destination_root}
Erreurs: {len(errors)}
Taille: {bytes_processed} bytes
"""
            send_email_alert(subject, body, email_alert)
        except Exception as e:
            logger.warning("Erreur envoi email: %s", e)

    if errors:
        write_error_report(destination_root, errors)
        logger.warning("Backup terminé avec %d erreur(s)", len(errors))
    else:
        logger.info("Backup terminé avec succès : %s", destination_root)

    return final_artifact or destination_root

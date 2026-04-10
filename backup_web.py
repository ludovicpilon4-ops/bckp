#!/usr/bin/env python3
"""
Serveur web simple pour l'interface HTML/CSS de Backup Suite.
"""

import http.server
import json
import logging
import os
import socket
import socketserver
import threading
import time
import urllib.parse
import sys
import webbrowser

# Ensure local module imports work regardless of current working directory.
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backup_core import backup_paths_with_progress, normalize_sources, BackupProfile

logger = logging.getLogger(__name__)
WEB_UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


def find_free_port() -> int:
    """Trouve un port TCP libre sur localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class BackupWebServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    """Serveur web local pour l'interface de backup."""
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass, ui_root):
        super().__init__(server_address, RequestHandlerClass)
        self.ui_root = ui_root
        self.status_data = {
            "status": "attente",
            "message": "Prêt",
            "current_index": 0,
            "total_items": 0,
            "current_file": "",
            "bytes_processed": 0,
            "errors": [],
            "result": None,
        }
        self.backup_thread = None
        self.shutdown_requested = False
        self.last_profile = self._load_last_profile()  # Charger le dernier profil utilisé

    def _load_last_profile(self) -> str:
        """Charge le nom du dernier profil utilisé depuis un fichier cache."""
        cache_file = os.path.expanduser("~/.backup_last_profile.txt")
        if os.path.exists(cache_file):
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    profile_name = f.read().strip()
                    # Vérifier que le profil existe réellement
                    if profile_name in BackupProfile.list_profiles():
                        return profile_name
            except Exception:
                pass
        return None

    def _save_last_profile(self, profile_name: str) -> None:
        """Sauvegarde le nom du dernier profil utilisé."""
        try:
            cache_file = os.path.expanduser("~/.backup_last_profile.txt")
            with open(cache_file, "w", encoding="utf-8") as f:
                f.write(profile_name)
        except Exception as e:
            logger.warning("Impossible de sauvegarder le dernier profil: %s", e)


class BackupWebHandler(http.server.SimpleHTTPRequestHandler):
    """Handler HTTP minimal pour servir l'UI et l'API de backup."""

    def log_message(self, format, *args):
        logger.debug("[WEB] %s", format % args)

    def translate_path(self, path):
        parsed = urllib.parse.urlparse(path)
        path = parsed.path
        if path == "/":
            path = "/backup_ui.html"
        if path.startswith("/api/"):
            return ""
        path = path.lstrip("/")
        return os.path.join(self.server.ui_root, path)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/status":
            self._send_json(self.server.status_data)
            return
        if parsed.path == "/api/shutdown":
            self.server.shutdown_requested = True
            self._send_json({"status": "shutdown"})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if parsed.path == "/api/profiles":
            profiles = BackupProfile.list_profiles()
            self._send_json({"profiles": profiles})
            return
        if parsed.path == "/api/last-profile":
            self._send_json({"profile_name": self.server.last_profile})
            return
        if parsed.path == "/api/profile/load":
            query = urllib.parse.parse_qs(parsed.query)
            name = query.get("name", [""])[0]
            if not name:
                self._send_json({"error": "Nom de profil requis"}, status=400)
                return
            try:
                profile = BackupProfile(name)
                # Enregistrer comme dernier profil utilisé
                self.server._save_last_profile(name)
                self.server.last_profile = name
                self._send_json({"profile": profile.config})
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return
        if parsed.path == "/api/browse":
            query = urllib.parse.parse_qs(parsed.query)
            path = query.get("path", [""])[0] or os.path.expanduser("~")
            items = []
            try:
                for item in sorted(os.listdir(path)):
                    full_path = os.path.join(path, item)
                    try:
                        is_dir = os.path.isdir(full_path)
                        stat_info = os.stat(full_path)
                        items.append({
                            "name": item,
                            "path": full_path,
                            "is_dir": is_dir,
                            "size": stat_info.st_size if not is_dir else 0,
                            "mtime": stat_info.st_mtime,
                        })
                    except OSError:
                        continue
                self._send_json({"current_path": path, "items": items})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
            return

        return super().do_GET()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        
        # Endpoint pour sauvegarder un profil
        if parsed.path == "/api/profile/save":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8")
            try:
                payload = json.loads(raw_body)
                name = payload.get("name", "")
                if not name or len(name) < 3:
                    self._send_json({"error": "Nom de profil requis (min 3 caractères)"}, status=400)
                    return
                
                profile = BackupProfile(name)
                # Copier tous les champs du payload vers le profil
                for key in ["sources", "destination", "incremental", "compress", "encrypt", 
                           "password", "verify", "symlink_policy", "keep_last", "exclude", "include",
                           "resume", "incremental", "ignore_errors", "dry_run"]:
                    if key in payload:
                        profile.set(key, payload[key])
                
                profile.save()
                # Enregistrer comme dernier profil utilisé
                self.server._save_last_profile(name)
                self.server.last_profile = name
                self._send_json({"status": "saved", "name": name})
            except json.JSONDecodeError:
                self._send_json({"error": "Payload JSON invalide"}, status=400)
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return
        
        # Endpoint pour supprimer un profil
        if parsed.path == "/api/profile/delete":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8")
            try:
                payload = json.loads(raw_body)
                name = payload.get("name", "")
                if not name:
                    self._send_json({"error": "Nom de profil requis"}, status=400)
                    return
                
                profile = BackupProfile(name)
                if os.path.exists(profile.path):
                    os.remove(profile.path)
                    self._send_json({"status": "deleted", "name": name})
                else:
                    self._send_json({"error": "Profil non trouvé"}, status=404)
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return
        
        if parsed.path != "/api/start":
            return super().do_POST()

        length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(length).decode("utf-8")
        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            self._send_json({"status": "error", "message": "Payload JSON invalide"}, status=400)
            return

        if self.server.backup_thread and self.server.backup_thread.is_alive():
            self._send_json({"status": "error", "message": "Une sauvegarde est déjà en cours"}, status=409)
            return

        self.server.status_data.update({
            "status": "démarrage",
            "message": "Lancement de la sauvegarde...",
            "current_index": 0,
            "total_items": 0,
            "current_file": "",
            "bytes_processed": 0,
            "errors": [],
            "result": None,
        })

        self.server.backup_thread = threading.Thread(
            target=run_backup_from_web,
            args=(payload, self.server),
            daemon=True,
        )
        self.server.backup_thread.start()
        self._send_json({"status": "started"})

    def _send_json(self, data: dict, status: int = 200) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def create_web_progress_callback(server):
    """Renvoie un callback pour mettre à jour l'état du serveur."""

    def callback(**kwargs):
        errors = kwargs.get("errors", [])
        if errors and isinstance(errors, list):
            error_messages = [str(e[1]) if isinstance(e, tuple) else str(e) for e in errors[-5:]]
        else:
            error_messages = server.status_data.get("errors", [])
        
        server.status_data.update({
            "status": "en cours",
            "message": "Sauvegarde en cours",
            "current_index": kwargs.get("current_index", 0),
            "total_items": kwargs.get("total_items", 0),
            "current_file": kwargs.get("current_file", ""),
            "bytes_processed": kwargs.get("bytes_processed", 0),
            "errors": error_messages,
        })

    return callback


def run_backup_from_web(payload: dict, server: BackupWebServer) -> None:
    """Lance une sauvegarde à partir d'une requête web."""
    try:
        sources = payload.get("sources") or []
        if isinstance(sources, str):
            sources = [sources]
        if isinstance(sources, list):
            sources = [item.get("path") if isinstance(item, dict) else item for item in sources]
        sources = normalize_sources(sources)
        destination = payload.get("destination")
        if not sources or not destination:
            server.status_data.update({"status": "erreur", "message": "Sources et destination requises"})
            return

        backup_paths_with_progress(
            sources,
            destination,
            dry_run=bool(payload.get("dry_run")),
            ignore_errors=bool(payload.get("ignore_errors")),
            exclude_patterns=payload.get("exclude", []),
            include_patterns=payload.get("include", []),
            symlink_policy=payload.get("symlink", "follow"),
            verify=bool(payload.get("verify")),
            incremental=bool(payload.get("incremental")),
            keep_last=int(payload.get("keep_last", 0) or 0),
            compress=bool(payload.get("compress")),
            encrypt=bool(payload.get("encrypt")),
            password=payload.get("password"),
            remote_sftp=payload.get("remote_sftp"),
            resume=bool(payload.get("resume")),
            progress_callback=create_web_progress_callback(server),
            # 🚀 NOUVELLES FONCTIONNALITÉS COMPÉTITIVES
            email_alert=payload.get("email_alert"),
            bandwidth_limit=float(payload.get("bandwidth_limit", 0) or 0),
            deduplicate=bool(payload.get("deduplicate")),
            mirror=bool(payload.get("mirror")),
            comparison_report=payload.get("comparison_report"),
            versioning=int(payload.get("versioning", 0) or 0),
        )

        server.status_data.update({"status": "succès", "message": "Sauvegarde terminée avec succès"})
    except Exception as exc:
        logger.exception("Erreur pendant la sauvegarde web")
        server.status_data.update({"status": "erreur", "message": str(exc), "errors": [str(exc)]})


def run_web_gui() -> None:
    """Lance l'interface web dans le navigateur par défaut."""
    if not os.path.isdir(WEB_UI_DIR):
        raise FileNotFoundError(f"WEB UI non trouvée : {WEB_UI_DIR}")

    port = find_free_port()
    httpd = BackupWebServer(("127.0.0.1", port), BackupWebHandler, WEB_UI_DIR)
    url = f"http://127.0.0.1:{port}/backup_ui.html"
    logger.info("Lancement de l'interface web : %s", url)

    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def open_browser():
        time.sleep(1.0)
        try:
            webbrowser.open(url)
            logger.info("Navigateur ouvert : %s", url)
        except Exception as exc:
            logger.warning("Impossible d'ouvrir automatiquement le navigateur : %s", exc)
            print(f"Ouvrez manuellement : {url}")

    threading.Thread(target=open_browser, daemon=True).start()

    try:
        while not httpd.shutdown_requested:
            time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("Arrêt du serveur web demandé")
    finally:
        httpd.shutdown()
        logger.info("Serveur web arrêté")

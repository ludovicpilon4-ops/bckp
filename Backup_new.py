#!/usr/bin/env python3
"""
Point d'entrée simplifié de Backup Suite.
"""

import argparse
import logging
import os
import sys

# Ensure local module imports work regardless of current working directory.
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dependency_manager import ensure_runtime_dependencies

ensure_runtime_dependencies()

from backup_core import (
    BackupProfile,
    backup_paths_with_progress,
    choose_destination_interactive,
    choose_source_interactive,
    load_patterns,
    normalize_sources,
    restore_backup,
)
from backup_web import run_web_gui

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def parse_args():
    parser = argparse.ArgumentParser(description="Backup Suite - CLI et interface web légère")
    parser.add_argument("paths", nargs="*", help="Chemins source et destination à sauvegarder")
    parser.add_argument("--dry-run", action="store_true", help="Simuler sans copier")
    parser.add_argument("--interactive", action="store_true", help="Mode interactif avec dialogues graphiques")
    parser.add_argument("--gui", action="store_true", help="Ouvrir l'interface web dans le navigateur")
    parser.add_argument("--webgui", action="store_true", help="Alias de --gui")
    parser.add_argument("--ignore-errors", action="store_true", help="Continuer en cas d'erreur")
    parser.add_argument("--verify", action="store_true", help="Vérifier SHA256 après copie")
    parser.add_argument("--incremental", action="store_true", help="Sauvegarde incrémentale basée sur le manifeste")
    parser.add_argument("--keep-last", type=int, default=0, help="Conserver les N derniers backups")
    parser.add_argument("--compress", action="store_true", help="Compresser le backup en tar.gz")
    parser.add_argument("--encrypt", action="store_true", help="Chiffrer l'archive de backup")
    parser.add_argument("--password", help="Mot de passe de chiffrement/déchiffrement")
    parser.add_argument("--symlink", choices=["follow", "preserve", "skip"], default="follow", help="Gestion des liens symboliques")
    parser.add_argument("--resume", action="store_true", help="Reprendre les fichiers déjà copiés")
    parser.add_argument("--include", nargs="*", default=[], help="Motifs à inclure (glob)")
    parser.add_argument("--exclude", nargs="*", default=[], help="Motifs à exclure (glob)")
    parser.add_argument("--exclude-from", help="Fichier contenant motifs à exclure")
    parser.add_argument("--include-from", help="Fichier contenant motifs à inclure")
    parser.add_argument("--remote-sftp", help="URL SFTP de destination (sftp://user:pass@host/path)")
    parser.add_argument("--restore", action="store_true", help="Mode restauration")
    parser.add_argument("--restore-source", help="Archive ou dossier de sauvegarde à restaurer")
    parser.add_argument("--restore-destination", help="Dossier de destination pour la restauration")
    parser.add_argument("--log-file", help="Fichier de log")
    parser.add_argument("--profile", help="Charger un profil de sauvegarde existant")
    parser.add_argument("--save-profile", help="Sauvegarder les options actuelles dans un profil")
    return parser.parse_args()


def main():
    args = parse_args()

    if args.log_file:
        handler = logging.FileHandler(args.log_file, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logging.getLogger().addHandler(handler)

    if args.restore:
        if not args.restore_source or not args.restore_destination:
            logging.error("--restore nécessite --restore-source et --restore-destination")
            sys.exit(1)
        restore_backup(args.restore_source, args.restore_destination, decrypt=args.encrypt, password=args.password)
        sys.exit(0)

    profile = None
    profile_sources = []
    profile_destination = None
    if args.profile:
        profile = BackupProfile(args.profile)
        profile_sources = profile.config.get("sources") or []
        if isinstance(profile_sources, str):
            profile_sources = [profile_sources]
        profile_destination = profile.config.get("destination")

    if args.gui or args.webgui or (not args.profile and not args.source and not args.destination and not args.interactive):
        logging.info("Mode interface web activé")
        run_web_gui()
        return

    sources = []
    destination = None

    if args.interactive:
        sources = choose_source_interactive()
        if not sources:
            logging.error("Aucune source sélectionnée")
            sys.exit(1)
        destination = choose_destination_interactive()
        if not destination:
            logging.error("Aucune destination sélectionnée")
            sys.exit(1)
    else:
        if args.paths:
            if len(args.paths) == 1:
                sources = [args.paths[0]]
            else:
                sources = args.paths[:-1]
                destination = args.paths[-1]
        elif profile_sources:
            sources = profile_sources

        if profile_destination and not destination:
            destination = profile_destination

        if not sources or not destination:
            logging.error("Source et destination requises en mode CLI ou par profil")
            sys.exit(1)

    if profile:
        for key, value in profile.config.items():
            if key in ["sources", "destination"]:
                continue
            if getattr(args, key, None) is None:
                setattr(args, key, value)

    exclude_patterns = list(args.exclude or [])
    include_patterns = list(args.include or [])
    if args.exclude_from:
        exclude_patterns.extend(load_patterns(args.exclude_from))
    if args.include_from:
        include_patterns.extend(load_patterns(args.include_from))

    if args.encrypt and not args.password:
        logging.error("--encrypt nécessite --password")
        sys.exit(1)

    sources = normalize_sources(sources)
    if not sources:
        logging.error("Sources invalides après normalisation")
        sys.exit(1)

    backup_path = backup_paths_with_progress(
        sources,
        destination,
        dry_run=args.dry_run,
        ignore_errors=args.ignore_errors,
        exclude_patterns=exclude_patterns,
        include_patterns=include_patterns,
        symlink_policy=args.symlink,
        verify=args.verify,
        incremental=args.incremental,
        keep_last=args.keep_last,
        compress=args.compress,
        encrypt=args.encrypt,
        password=args.password,
        remote_sftp=args.remote_sftp,
        resume=args.resume,
    )

    if args.save_profile and args.profile:
        profile = BackupProfile(args.profile)
        profile.config = {
            "sources": sources,
            "destination": destination,
            "incremental": args.incremental,
            "verify": args.verify,
            "compress": args.compress,
            "encrypt": args.encrypt,
            "symlink": args.symlink,
            "keep_last": args.keep_last,
            "remote_sftp": args.remote_sftp,
        }
        profile.save()

    logging.info("Sauvegarde terminée : %s", backup_path)


if __name__ == "__main__":
    main()

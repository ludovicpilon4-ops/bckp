#!/usr/bin/env python3
"""
🎯 POINT D'ENTRÉE PRINCIPAL - Backup Suite Enterprise

Vue d'ensemble:
- Interface CLI pour sauvegardes planifiées ou manuelles
- Mode INTERACTIF avec interface graphique à checkboxes (super facile!)
- Interface web pour administration simplifiée
- Support de multiples modes: incremental, compression, chiffrement, surveillance

Flux principal:
1. Parsing des arguments CLI
2. Mode GUI/Web ou CLI mode
3. Sélection sources avec checkboxes (interactif) ou CLI
4. Validation et normalisation chemins
5. Exécution backup avec toutes les options

NOUVELLE INTERFACE - Checkboxes:
✓ Cases à cocher pour chaque dossier/fichier
✓ Boutons "Sélectionner tout" / "Désélectionner tout"
✓ Barre de recherche pour filtrer rapidement
✓ Tooltips pour voir les chemins complets
→ Voir CHECKBOX_INTERFACE_GUIDE.md pour guide complet

Exemples d'utilisation:
    # Mode INTERACTIF - Recommandé! (interface avec checkboxes)
    python3 Backup.py --interactive
    
    # Mode interactif + options avancées
    python3 Backup.py --interactive --compress --encrypt --password secret

    # Mode CLI avec multi-sources
    python3 Backup.py "/home/user/docs" "/home/user/images" /backup/dest 
    
    # Surveillance temps réel
    python3 Backup.py /home/user /backup --watch --email-alert admin@company.com
    
    # Sauvegarde compressée et chiffrée
    python3 Backup.py /data /backup --compress --encrypt --password securepass

Version: 1.07 (Avril 2026)
Features: 7 fonctionnalités compétitives FreeFileSync implémentées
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
    run_backup_with_gui_progress,
)
from backup_web import run_web_gui

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def parse_args():
    """
    Parse les arguments en ligne de commande avec validation complète.
    
    Arguments positionnels:
        source: Chemin source(s) à sauvegarder (optionnel si --interactive)
        destination: Chemin destination des backups (optionnel si --interactive)
    
    Options principales:
        --interactive: Mode graphique interactif (recommandé)
        --gui/--webgui: Interface web browser
        --dry-run: Simuler sans copier (validation avant exécution réelle)
    
    Sauvegarde (bases):
        --incremental: Sauvegarder seulement les changements
        --compress: Compresser en tar.gz (50-70% espace économisé)
        --encrypt: Chiffrer AES-256-GCM (requiert --password)
        --verify: Vérifier intégrité SHA256 après copie
    
    Nouvelles fonctionnalités compétitives:
        --email-alert: Notifications par email (ex: admin@company.com)
        --bandwidth-limit: Limiter vitesse MB/s (ex: 2.0 = 2 MB/s)
        --deduplicate: Détecter et rapporter fichiers dupliqués
        --watch: Surveillance temps réel avec sauvegarde automatique
        --watch-interval: Intervalle check segundes (défaut: 10)
        --mirror: Synchronisation bidirectionnelle (supprime fichiers obsolètes)
        --comparison-report: Rapport JSON détaillé avant sauvegarde
        --versioning: Garder N versions de chaque fichier
    
    Returns:
        argparse.Namespace: Arguments parsés et validés
    """
    parser = argparse.ArgumentParser(description="Backup Suite - CLI et interface web légère")
    parser.add_argument("paths", nargs="*", help="Chemins source(s) puis destination finale (dernier argument)")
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

    # 🚀 NOUVELLES FONCTIONNALITÉS COMPÉTITIVES (vs FreeFileSync)
    parser.add_argument("--email-alert", help="Adresse email pour notifications de fin/erreur")
    parser.add_argument("--bandwidth-limit", type=float, help="Limiter la vitesse en MB/s (ex: 5.0)")
    parser.add_argument("--deduplicate", action="store_true", help="Dédupliquer les fichiers identiques (SHA256)")
    parser.add_argument("--watch", action="store_true", help="Mode surveillance temps réel")
    parser.add_argument("--watch-interval", type=int, default=10, help="Intervalle surveillance en secondes (défaut: 10)")
    parser.add_argument("--mirror", action="store_true", help="Mode miroir bidirectionnel (supprime fichiers absents)")
    parser.add_argument("--comparison-report", help="Générer rapport détaillé de comparaison dans ce fichier JSON")
    parser.add_argument("--versioning", type=int, help="Garder N versions de chaque fichier (au lieu de backups complets)")

    return parser.parse_args()


def main():
    """
    Fonction principale - orchester tout le flux de sauvegarde.
    
    Workflow:
    1️⃣  Parse arguments CLI et configure logging
    2️⃣  Décide du mode: GUI/CLI/Interactif
    3️⃣  Sélectionne sources (multi-dossiers/fichiers supportés)
    4️⃣  Sélectionne destination
    5️⃣  Charge les profils et patterns d'exclusion/inclusion
    6️⃣  Valide les options (ex: --encrypt nécessite --password)
    7️⃣  Exécute le backup avec tous les modes activés
    8️⃣  Sauvegarde le profil si demandé
    
    Gestion d'erreurs:
    - Sorties propres si config invalide
    - Logging détaillé pour debugging
    - Messages d'erreur clairs en français
    
    Exit codes:
        0: Succès
        1: Erreur de configuration ou exécution
    """
    args = parse_args()

    # 🔹 ÉTAPE 1: Configuration du logging (fichier optionnel)
    # Permet de tracer toutes les opérations pour débogage/audit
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
        elif isinstance(profile_sources, list):
            profile_sources = [item.get("path") if isinstance(item, dict) else item for item in profile_sources]
        profile_sources = [item for item in profile_sources if item]
        profile_destination = profile.config.get("destination")

    # 🔹 ÉTAPE 2: Décider du mode d'exécution
    # Si GUI demandé ou aucun argument CLI utile → interface web
    if args.gui or args.webgui or (not args.profile and not args.paths and not args.interactive):
        logging.info("Mode interface web activé")
        run_web_gui()
        return

    # 🔹 ÉTAPE 3: Sélectionner les sources
    # Mode interactif: dialogue graphique pour choix multi-sources/fichiers
    # Mode CLI: utiliser les arguments passés en ligne de commande ou le profil

    sources = []
    destination = None

    # 🔹 INTERACTIVE MODE: Dialogue graphique complet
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
            if len(args.paths) < 2:
                logging.error("Au moins une source et une destination sont requises en mode CLI")
                sys.exit(1)
            sources = args.paths[:-1]
            destination = args.paths[-1]
        elif profile_sources:
            sources = profile_sources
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

    # 🔹 ÉTAPE 5: Charger les patterns d'inclusion/exclusion
    # Permet de filtrer quels fichiers/dossiers sauvegarder
    exclude_patterns = list(args.exclude or [])
    include_patterns = list(args.include or [])
    if args.exclude_from:
        exclude_patterns.extend(load_patterns(args.exclude_from))
    if args.include_from:
        include_patterns.extend(load_patterns(args.include_from))

    # 🔹 ÉTAPE 6: Validation des options critiques
    # Prévenir les erreurs courantes avant exécution
    if args.encrypt and not args.password:
        logging.error("--encrypt nécessite --password")
        sys.exit(1)

    # 🔹 ÉTAPE 7: Normaliser et valider les chemins sources
    # Élimine les chemins invalides/dupliqués
    sources = normalize_sources(sources)
    if not sources:
        logging.error("Sources invalides après normalisation")
        sys.exit(1)

    # 🔹 ÉTAPE 8: MODE SURVEILLANCE TEMPS RÉEL (si --watch activé)
    # Surveillance continue avec sauvegarde automatique dès changement
    # 🚀 FONCTIONNALITÉ COMPÉTITIVE
    if args.watch:
        from backup_core import watch_mode
        logging.info("Démarrage mode surveillance (Ctrl+C pour arrêter)")
        watch_mode(
            sources,
            destination,
            interval=args.watch_interval,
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
            email_alert=args.email_alert,
            bandwidth_limit=args.bandwidth_limit,
            deduplicate=args.deduplicate,
            mirror=args.mirror,
            comparison_report=args.comparison_report,
            versioning=args.versioning,
        )
        return

    # 🔹 ÉTAPE 9: EXÉCUTER LE BACKUP PRINCIPAL
    # Lance la sauvegarde avec toutes les options spécifiées
    backup_path = run_backup_with_gui_progress(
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
        # 🚀 NOUVELLES FONCTIONNALITÉS COMPÉTITIVES
        email_alert=args.email_alert,
        bandwidth_limit=args.bandwidth_limit,
        deduplicate=args.deduplicate,
        mirror=args.mirror,
        comparison_report=args.comparison_report,
        versioning=args.versioning,
    )

    # 🔹 ÉTAPE 10: Sauvegarder le profil (optionnel)
    # Permet de réutiliser la même configuration pour futurs backups
    if args.save_profile:
        profile = BackupProfile(args.save_profile)
        profile.config = {
            "sources": sources,
            "destination": destination,
            "incremental": args.incremental,
            "verify": args.verify,
            "compress": args.compress,
            "encrypt": args.encrypt,
            "password": args.password,
            "symlink_policy": args.symlink,
            "resume": args.resume,
            "ignore_errors": args.ignore_errors,
            "dry_run": args.dry_run,
            "keep_last": args.keep_last,
            "remote_sftp": args.remote_sftp,
            "exclude": exclude_patterns,
            "include": include_patterns,
            "email_alert": args.email_alert,
            "bandwidth_limit": args.bandwidth_limit,
            "deduplicate": args.deduplicate,
            "mirror": args.mirror,
            "comparison_report": args.comparison_report,
            "versioning": args.versioning,
            "watch": args.watch,
            "watch_interval": args.watch_interval,
        }
        profile.save()
        logging.info("Profil sauvegardé : %s", args.save_profile)

    # 🔹 SUCCÈS: Afficher le résultat
    logging.info("✅ Sauvegarde terminée avec succès : %s", backup_path)


if __name__ == "__main__":
    main()

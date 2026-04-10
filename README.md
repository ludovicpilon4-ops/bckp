# Suite de sauvegarde - FR

> Mise à jour 2026-04-08 : Implémentation complète des fonctionnalités compétitives vs FreeFileSync - V1.07
>
Outil de sauvegarde multi-langage production-ready avec interface graphique moderne, gestion avancée et rapports détaillés.

## 🎯 Caractéristiques principales

- ✅ **Interface graphique moderne** (Python) avec flux UX intuitif
- ✅ **Sauvegarde incrémentale** avec manifeste SHA256
- ✅ **Gestion automatique** des rotations et rétention
- ✅ **Compression & Chiffrement** (tar.gz + AES-256)
- ✅ **Transfer SFTP** pour sauvegardes cloud
- ✅ **Reporting détaillé** avec historique et statistiques
- ✅ **Multi-plateforme** (Python + Bash pour CLI)
- 🏆 **Fonctionnalités compétitives** vs FreeFileSync (email, throttling, dedup, mirror, versioning, watch)

## 🏗️ Architecture du projet

Le projet est organisé ainsi pour plus de clarté :

- `Backup.py`, `Backup_new.py`, `Backup_temp.py` : points d'entrée CLI
- `backup_core.py`, `backup_web.py`, `crypto_secure.py`, `dependency_manager.py` : cœur et helpers
- `docs/` : documentation utilisateur minimale et essentielles
- `docs/internal/` : documentation technique / notes de maintenance
- `tests/` : suite de tests `pytest`
- `logs/` : fichiers de logs et rapports
- `scripts/` : utilitaires et scripts de démarrage

## 🥇 Avantages Compétitifs vs FreeFileSync

Voici ce que demandent les utilisateurs FreeFileSync mais qui n'est pas disponible (ou très complexe à configure):

- ✅ **Detailed Comparison Report** `--comparison-report` : voir EXACTEMENT ce qui va changer avant de sync
- ✅ **Mirror Mode** `--mirror` : sync exact bidirectionnel avec suppression auto
- ✅ **File Versioning** `--versioning N` : garder N versions de chaque fichier
- ✅ **Real-time Watch Mode** `--watch` : monitoring continu et sync automatique
- ✅ **Email Alerts** `--email-alert` : notifications de fin/erreur par email
- ✅ **Bandwidth Throttling** `--bandwidth-limit` : limiter vitesse en MB/s
- ✅ **Deduplication** `--deduplicate` : identifier et économiser espace sur doublons

**Voir [docs/features.md](docs/features.md) pour la documentation complète**

## Notes de version

### V1.07 (2026-04-08) - Fonctionnalités Compétitives Révolutionnaires 🏆
- 🏆 **Email Alerts** : Notifications automatiques par email (`--email-alert`)
- 🏆 **Bandwidth Throttling** : Limitation de vitesse réseau (`--bandwidth-limit`)
- 🏆 **Deduplication** : Détection et reporting des fichiers dupliqués (`--deduplicate`)
- 🏆 **Real-Time Watch** : Surveillance continue avec sync automatique (`--watch`)
- 🏆 **Mirror Mode** : Synchronisation bidirectionnelle parfaite (`--mirror`)
- 🏆 **Comparison Reports** : Rapports détaillés avant sauvegarde (`--comparison-report`)
- 🏆 **File Versioning** : Versions multiples par fichier (`--versioning N`)
- 🔧 **Architecture étendue** : Nouvelles fonctions utilitaires et optimisations
- 📚 **Documentation complète** : Tous les guides mis à jour avec les nouvelles features

### V1.06 (2026-04-07) - GUI Révolutionnée 🎨
- 🎨 **GUI complètement redesignée** : interface moderne avec sections claires, couleurs cohérentes
- ❓ **Boutons d'information (?)** : tooltips explicatifs en français sous chaque fonctionnalité
- 🐛 **Corrections de bugs** : sélection d'arborescence corrigée, gestion des profils améliorée
- 📊 **Centralisation des features** : toutes les options disponibles dans une seule fenêtre
- 🔧 **Ergonomie améliorée** : layout plus intuitif, messages d'erreur clairs
- 💾 **Profils persistants** : sauvegarde et chargement des configurations utilisateur

### V1.05 (2025-04-03) - Interface & Expérience Utilisateur
- **Interface de progression améliorée** : bouton pause/reprendre, ETA, vitesse temps réel
- **Flux utilisateur optimisé** : options EN PREMIER, dialogues de confirmation clairs
- **Nouvelles fonctionnalités** : profils, historique, notifications, rapports détaillés
- **Documentation complète** : 6 fichiers Markdown avec guides détaillés

### V1.04 (Fonctionnalités avancées)
- Sauvegardes incrémentales (manifeste SHA256)
- Rétention des sauvegardes (suppression automatique des anciennes)
- Compression tar.gz + Chiffrement AES-256
- Upload SFTP + Gestion des liens symboliques
- Patterns d'inclusion/exclusion + Mode restauration
- Support complet Python (GUI) et Bash (CLI)

### V1.03 (Arborescence sélectionnable)
- Python : `--tree-select` -> GUI arborescence (cases à cocher + navigation)
- Bash : `--tree-select` -> console `fzf` multi-sélection

### V1.02 (Mode restauration)
- `--restore --restore-source <path> --restore-destination <path>`
- Compatible dossiers, tar.gz et .enc (avec --password)

### V1.01 (Ajout fonctionnalités avancées)
- `--incremental` pour sauvegardes basées sur MANIFEST.json
- `--keep-last N` pour rotation automatique des backups
- `--compress` pour archives tar.gz + `--encrypt --password` (XOR)
- `--remote-sftp` pour envoi vers serveur (requiert paramiko)
- `--resume` pour reprendre les sauvegardes interrompues
- `--symlink follow|preserve|skip` + patterns include/exclude
- GUI de progression avec checkbox prune vieille versions

### V1.00 (Release initiale)
- Backup de base depuis source vers destination
- `--dry-run`, `--verify`, `--ignore-errors`, `--exclude`, `--log-file`
- Génération de rapport d'erreurs ERRORS_YYYY-MM-DD_HH-MM-SS.txt

## 🚀 Démarrage rapide

### Mode Graphique (Recommandé pour débutants)
```bash
python Backup.py
```

> Lancer `python Backup.py` sans option ouvrira l'interface graphique par défaut. La fenêtre de configuration est maintenant scrollable et redimensionnable, avec les boutons d'action en bas toujours accessibles. Utilisez `--cli` pour exécuter le mode ligne de commande explicite.

```bash
python Backup.py --gui
```

**Interface moderne avec :**
- 📁 **Sélection des sources** : boutons pour choisir dossiers, fichiers ou explorer l'arborescence
- 🎯 **Destination** : choix simple du dossier de sauvegarde
- ⚙️ **Options avancées** : cases à cocher avec boutons d'aide (?) explicatifs en français
- 💾 **Profils** : sauvegardez et rechargez vos configurations préférées
- ✅ **Lancement** : bouton unique pour démarrer la sauvegarde avec progression en temps réel

### Mode CLI (Pour scripts et automation)
```bash
# Sauvegarde basique
python Backup.py /chemin/source /chemin/destination

# Avec options avancées
python Backup.py /source /dest --incremental --compress --encrypt --password "motdepasse"
```

## Options communes
- `--dry-run` : simulation sans modifier
- `--verify` : compare SHA256 source/destination
- `--ignore-errors` : continuer même si une erreur se produit
- `--exclude` : motifs d'exclusion (glob)
- `--include` : motifs d'inclusion (glob)
- `--log-file` : chemin du fichier de log
- `--tree-select` : sélection interactive de l'arborescence
- `--profile <name>` : charger un profil sauvegardé

## Raccourci direct GUI (sans terminal)
- Windows : double-cliquer `run_backup_gui.bat` ou le raccourci `.lnk` pointant vers ce fichier
- Linux/macOS : `chmod +x run_backup_gui.sh && ./run_backup_gui.sh`

## Export profil en script
- Depuis Python :
```python
from Backup import BackupProfile
profile = BackupProfile('default')
profile.export_as_batch('/source', '/dest')  # genere default_backup.bat
profile.export_as_sh('/source', '/dest')    # genere default_backup.sh
```
- Utilise la configuration suivante : incrémental, verify, compress, encrypt, resume, symlink, keep_last, password, remote_sftp

## Restauration
- `--restore --restore-source <path> --restore-destination <path>`
- `--encrypt + --password` pour archives chiffrées

## Sorties et journaux
- Fichiers d'erreur : ERRORS_YYYY-MM-DD_HH-MM-SS.txt
- Manifest de backup : MANIFEST.json dans chaque backup

## Notes
- Tous les arguments sont disponibles dans backup.py et backup_fr/Backup.py.
- La documentation du script est enrichie de commentaires ligne-par-ligne dans le code.
- Voir `backup_fr/features.md` pour un résumé par langage des fonctionnalités disponibles (GUI vs console).

## Avantage comparatif
- 🔥 Mise en production rapide avec GUI complète et mode CLI.
- 📦 Profils exportables en `.bat`/`.sh` (comme FreeFileSync), avantage UX & automatisation.
- 🧾 Historique et rapports intégrés (pas besoin de scripts complémentaires).
- 🚀 Concurrents typiques (Cobian, Duplicati, RSYNC pure) ne couvrent pas tous en un seul package.
- 🛡️ Support AES-256 + incrémental + retention + SFTP + pause/reprendre = package tout-en-un.


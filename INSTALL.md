# 📥 Guide d'Installation - Suite de Sauvegarde

> Mise à jour 2026-04-07 : correction du bug GUI, compatible avec les dernières options GUI.
>
## Système d'exploitation requis

- **Python 3.7+** (Windows/macOS/Linux)
- **Bash 4.0+** (Linux/macOS)

---

## Installation Python (Recommandé)

### Structure du projet

- `docs/` contient les guides utilisateur essentiels.
- `docs/internal/` contient les notes techniques et docs de maintenance.
- `tests/` contient la suite de tests `pytest`.
- `logs/` contient les fichiers de log et rapports générés.
- `scripts/` contient les utilitaires et les scripts auxiliaires.

### Windows

```powershell
# 1. Vérifier Python
python --version

# 2. Cloner ou télécharger le projet
git clone <repo-url>
cd backup_fr

# 3. Installer dépendances (optionnel)
pip install paramiko  # Pour SFTP
#    Le script Backup.py installe automatiquement les dépendances runtime manquantes à l'exécution.
#    Pour préinstaller toutes les dépendances runtime :
#    pip install -r requirements.txt

# 4. Lancer avec GUI
python Backup.py --gui

# 5. Ou mode interactif
python Backup.py --interactive
```

### macOS / Linux

```bash
# 1. Vérifier Python
python3 --version

# 2. Cloner le projet
git clone <repo-url>
cd backup_fr

# 3. Installer dépendances
pip3 install paramiko  # Pour SFTP

# 4. Rendre exécutable
chmod +x backup.sh

# 5. Lancer avec GUI
python3 Backup.py --gui

# 6. Ou lancer Bash directement
./backup.sh --help
```

---

## Installation Bash (Linux/macOS)

### Dépendances optionnelles

```bash
# fzf pour sélection interactive
sudo apt-get install fzf          # Ubuntu/Debian
brew install fzf                   # macOS

# Pour archivage complet
# tar, gzip, find déjà installés par défaut

# OpenSSL pour chiffrement
# Généralement déjà présent
openssl version
```

### Utilisation

```bash
# Rendre exécutable
chmod +x backup.sh

# Mode interactif
./backup.sh --interactive --tree-select

# Mode CLI pur
./backup.sh /source/dir /destination/dir --incremental --keep-last 5

# Mode dry-run (test)
./backup.sh /source /dest --dry-run --verbose
```

---

## Configuration initiale recommandée

### 1. Créer un profil par défaut

```bash
python3 Backup.py --gui
# → Dans le GUI, configurer les options
# → Sauvegarder comme profil "default"
```

### 2. Activer l'historique

L'historique est activé automatiquement et stocké dans `~/.backup_history.json`

Consulter l'historique :
```python
from Backup import BackupHistory
history = BackupHistory()
for entry in history.get_recent(5):
    print(entry)
```

### 3. Configurer les profils

Les profils sont stockés dans `~/.backup_profiles/`

Créer manuellement :
```json
{
  "incremental": true,
  "verify": true,
  "compress": true,
  "keep_last": 5,
  "symlink": "follow"
}
```

### 4. Planification automatique (Cron sur Linux)

```bash
# Éditer crontab
crontab -e

# Exemple : sauvegarder tous les jours à 2h du matin
0 2 * * * /usr/bin/python3 /path/to/backup_fr/Backup.py /home/user /backups/daily --incremental --keep-last 7 >> /var/log/backup.log 2>&1

# Sauvegarder tous les dimanche à minuit
0 0 * * 0 /path/to/backup_fr/Backup.py /home/user /backups/weekly --compress --keep-last 4
```

---

## Dépannage

### Erreur : "tkinter not found"

```bash
# Ubuntu/Debian
sudo apt-get install python3-tk

# Fedora
sudo dnf install python3-tkinter

# macOS
brew install python-tk@3.x
```

### Erreur : "Permission denied" (Bash)

```bash
chmod +x backup.sh
./backup.sh --help
```

### SFTP ne fonctionne pas (Python)

```bash
# Installer paramiko
pip3 install paramiko

# Ou utilisez OpenSSH
# Configurer clé SSH sans mot de passe pour automatisation
ssh-keygen -t rsa -f ~/.ssh/backup_key
```

### Profils not found

```bash
# Les profils sont dans ~/.backup_profiles/
ls ~/.backup_profiles/

# Créer manuellement si dossier n'existe pas
mkdir -p ~/.backup_profiles
```

---

## Mise à jour

```bash
# Vérifier la version
python3 Backup.py --version

# Télécharger dernière version
git pull origin main

# Ou télécharger ZIP depuis GitHub
```

---

## Support & Aide

```bash
# Aide générale
python3 Backup.py --help

# Aide d'une fonction spécifique
python3 Backup.py --help | grep incremental

# Mode verbose pour débogage
python3 Backup.py [args] --log-file debug.log

# Consulter les rapports d'erreur
ls *.txt  # ERRORS_*.txt, REPORT.json
```

---

## Checklist Post-Installation

- [ ] Python testé et fonctionne (GUI + CLI)
- [ ] Bash testé et fonctionne (serveurs)
- [ ] Dépendances optionnelles installées (fzf, paramiko si SFTP)
- [ ] Premier backup créé avec succès
- [ ] Profil par défaut sauvegardé
- [ ] Historique visible dans `~/.backup_history.json`
- [ ] Tâche/Cron planifiée (optionnel)
- [ ] Test de restauration performé

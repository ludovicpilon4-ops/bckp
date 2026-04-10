#!/usr/bin/env python3
"""
Test de lancement du programme Backup
"""
import sys
import os

# Ajouter le répertoire courant au path
sys.path.insert(0, os.path.dirname(__file__))

try:
    # Tester l'import de backup_core
    from backup_core import *
    with open('test_result.txt', 'a') as f:
        f.write('SUCCESS: backup_core imported\n')

    # Tester l'import de Backup
    import Backup
    with open('test_result.txt', 'a') as f:
        f.write('SUCCESS: Backup imported\n')

    with open('test_result.txt', 'a') as f:
        f.write('ALL IMPORTS SUCCESSFUL\n')

except Exception as e:
    with open('test_result.txt', 'a') as f:
        f.write(f'ERROR: {str(e)}\n')
        import traceback
        f.write(traceback.format_exc())
#!/usr/bin/env python3
"""
Test rapide du programme Backup
"""
import sys
import os

# Ajouter le répertoire au path
sys.path.insert(0, os.path.dirname(__file__))

try:
    # Test import backup_core
    from backup_core import *
    with open('test_success.txt', 'w') as f:
        f.write('backup_core imported successfully\n')

    # Test import Backup
    import Backup
    with open('test_success.txt', 'a') as f:
        f.write('Backup imported successfully\n')

    with open('test_success.txt', 'a') as f:
        f.write('ALL TESTS PASSED\n')

except Exception as e:
    with open('test_error.txt', 'w') as f:
        f.write(f'ERROR: {str(e)}\n')
        import traceback
        f.write(traceback.format_exc())
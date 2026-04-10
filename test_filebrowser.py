#!/usr/bin/env python3
"""
Test rapide de la nouvelle classe FileBrowserDialog
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

try:
    from backup_core import FileBrowserDialog
    print('✓ FileBrowserDialog importé avec succès')

    # Test basique d'importation des dépendances
    import tkinter as tk
    from datetime import datetime
    print('✓ Toutes les dépendances Tkinter disponibles')

    print('✓ Code prêt pour les tests')

except ImportError as e:
    print(f'✗ Erreur d\'importation: {e}')
    sys.exit(1)
except Exception as e:
    print(f'✗ Erreur générale: {e}')
    sys.exit(1)

print('✓ Test d\'importation réussi !')
#!/usr/bin/env python3
"""
Nettoyer complètement le fichier de tous les caractères non-ASCII
"""
import os

def clean_file():
    with open('backup_core.py', 'r', encoding='utf-8') as f:
        content = f.read()

    # Garder seulement les caractères ASCII
    clean_content = ''.join(char for char in content if ord(char) < 128)

    with open('backup_core.py', 'w', encoding='ascii') as f:
        f.write(clean_content)

    print('Fichier nettoyé de tous les caractères non-ASCII')

if __name__ == '__main__':
    clean_file()
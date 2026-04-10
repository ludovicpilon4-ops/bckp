#!/usr/bin/env python3
"""
Analyser le fichier backup_core.py pour trouver les erreurs de syntaxe
"""
import sys

def analyze_file():
    with open('backup_core.py', 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')

    # Chercher les triples guillemets
    in_docstring = False
    docstring_start = 0

    for i, line in enumerate(lines, 1):
        if '"""' in line:
            if not in_docstring:
                in_docstring = True
                docstring_start = i
                print(f'Docstring commence ligne {i}: {line.strip()}')
            else:
                in_docstring = False
                print(f'Docstring finit ligne {i}: {line.strip()}')
                print(f'  Durée: {i - docstring_start} lignes')
                print()

    # Vérifier s'il y a des docstrings non fermées
    if in_docstring:
        print(f'ERREUR: Docstring commencée ligne {docstring_start} non fermée!')

    # Chercher la ligne problématique
    for i, line in enumerate(lines, 1):
        if 'Envoie une notification' in line:
            print(f'Ligne {i} contient "Envoie une notification": {repr(line)}')
            break

if __name__ == '__main__':
    analyze_file()
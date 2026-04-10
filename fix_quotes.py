#!/usr/bin/env python3
"""
Script pour corriger les caractères problématiques dans backup_core.py
"""
import os

def fix_quotes():
    backup_file = 'backup_core.py'

    with open(backup_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Remplacer les guillemets français
    content = content.replace('«', '"')
    content = content.replace('»', '"')

    # Échapper les guillemets dans les docstrings
    lines = content.split('\n')
    in_docstring = False
    fixed_lines = []

    for line in lines:
        if '"""' in line:
            in_docstring = not in_docstring

        if in_docstring and '"' in line:
            # Échapper les guillemets dans les docstrings
            line = line.replace('"', '\\"')

        fixed_lines.append(line)

    content = '\n'.join(fixed_lines)

    with open(backup_file, 'w', encoding='utf-8') as f:
        f.write(content)

    print('Fichier corrigé')

if __name__ == '__main__':
    fix_quotes()
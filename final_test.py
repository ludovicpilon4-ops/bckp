#!/usr/bin/env python3
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

try:
    from backup_core import *
    with open('success.txt', 'w') as f:
        f.write('Import successful')
    print('SUCCESS')
except Exception as e:
    with open('error.txt', 'w') as f:
        f.write(f'Error: {e}')
    print(f'FAILED: {e}')
#!/usr/bin/env python3
"""
Test rapide des corrections pour Ctrl+C et l'interface interactive
"""
import sys
import os
import signal
import threading
import time

# Simuler l'arrêt
stop_flag = threading.Event()

def signal_handler(sig, frame):
    print('\nInterruption détectée (Ctrl+C). Arrêt du programme...')
    stop_flag.set()

signal.signal(signal.SIGINT, signal_handler)

def test_threading():
    """Test que le threading fonctionne"""
    print("Test du threading...")

    result = []
    result_ready = threading.Event()

    def mock_gui():
        nonlocal result
        try:
            # Simuler un délai
            time.sleep(2)
            if not stop_flag.is_set():
                result = ["test_path"]
                result_ready.set()
        except Exception as e:
            print(f"Erreur GUI: {e}")
            result_ready.set()

    gui_thread = threading.Thread(target=mock_gui, daemon=True)
    gui_thread.start()

    print("Thread lancé. Pressez Ctrl+C pour tester l'arrêt...")

    while not result_ready.is_set() and not stop_flag.is_set():
        time.sleep(0.1)

    if stop_flag.is_set():
        print("✓ Arrêt détecté correctement")
        return True
    else:
        print("✓ Résultat obtenu:", result)
        return True

if __name__ == "__main__":
    print("Test des corrections...")
    test_threading()
    print("Test terminé.")
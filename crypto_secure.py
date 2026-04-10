#!/usr/bin/env python3
"""
Module de chiffrement sécurisé pour Backup Suite
Utilise AES-256 avec PBKDF2 pour dérivations de clé
"""

import os
import hashlib
import hmac
import logging

try:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.backends import default_backend
    from cryptography.exceptions import InvalidKey
except ImportError as exc:
    raise ImportError(
        "Le module 'cryptography' est requis pour le chiffrement. "
        "Installez-le avec 'pip install cryptography'."
    ) from exc

logger = logging.getLogger(__name__)

class SecureCrypto:
    """Chiffrement sécurisé AES-256 avec PBKDF2"""

    # Paramètres de sécurité
    KEY_LENGTH = 32  # 256 bits
    SALT_LENGTH = 16  # 128 bits
    IV_LENGTH = 16    # 128 bits pour AES
    PBKDF2_ITERATIONS = 100000  # Nombre d'itérations (lent mais sécurisé)

    @staticmethod
    def derive_key(password: str, salt: bytes) -> bytes:
        """
        Dérive une clé cryptographique depuis un mot de passe
        Utilise PBKDF2 pour résister aux attaques par dictionnaire
        """
        if isinstance(password, str):
            password = password.encode('utf-8')

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=SecureCrypto.KEY_LENGTH,
            salt=salt,
            iterations=SecureCrypto.PBKDF2_ITERATIONS,
            backend=default_backend()
        )
        return kdf.derive(password)

    @staticmethod
    def generate_salt() -> bytes:
        """Génère un sel cryptographique aléatoire"""
        return os.urandom(SecureCrypto.SALT_LENGTH)

    @staticmethod
    def encrypt_data(data: bytes, password: str) -> bytes:
        """
        Chiffre des données avec AES-256-GCM
        Format: salt(16) + iv(16) + tag(16) + ciphertext
        """
        salt = SecureCrypto.generate_salt()
        key = SecureCrypto.derive_key(password, salt)
        iv = os.urandom(SecureCrypto.IV_LENGTH)

        # Chiffrement AES-GCM (authentifié)
        cipher = Cipher(algorithms.AES(key), modes.GCM(iv), backend=default_backend())
        encryptor = cipher.encryptor()

        ciphertext = encryptor.update(data) + encryptor.finalize()

        # Format: salt + iv + tag + ciphertext
        return salt + iv + encryptor.tag + ciphertext

    @staticmethod
    def decrypt_data(encrypted_data: bytes, password: str) -> bytes:
        """
        Déchiffre des données chiffrées avec AES-256-GCM
        """
        if len(encrypted_data) < SecureCrypto.SALT_LENGTH + SecureCrypto.IV_LENGTH + 16:
            raise ValueError("Données chiffrées invalides ou corrompues")

        # Extraire les composants
        salt = encrypted_data[:SecureCrypto.SALT_LENGTH]
        iv = encrypted_data[SecureCrypto.SALT_LENGTH:SecureCrypto.SALT_LENGTH + SecureCrypto.IV_LENGTH]
        tag = encrypted_data[SecureCrypto.SALT_LENGTH + SecureCrypto.IV_LENGTH:SecureCrypto.SALT_LENGTH + SecureCrypto.IV_LENGTH + 16]
        ciphertext = encrypted_data[SecureCrypto.SALT_LENGTH + SecureCrypto.IV_LENGTH + 16:]

        # Dériver la clé
        key = SecureCrypto.derive_key(password, salt)

        # Déchiffrement AES-GCM
        cipher = Cipher(algorithms.AES(key), modes.GCM(iv, tag), backend=default_backend())
        decryptor = cipher.decryptor()

        try:
            return decryptor.update(ciphertext) + decryptor.finalize()
        except InvalidKey:
            raise ValueError("Mot de passe incorrect ou données corrompues")

    @staticmethod
    def encrypt_file(source_path: str, password: str, target_path: str = None) -> str:
        """
        Chiffre un fichier entier avec AES-256
        """
        if target_path is None:
            target_path = source_path + ".aes"

        logger.info("Chiffrement AES-256 de %s vers %s", source_path, target_path)

        with open(source_path, 'rb') as f:
            data = f.read()

        encrypted_data = SecureCrypto.encrypt_data(data, password)

        with open(target_path, 'wb') as f:
            f.write(encrypted_data)

        logger.info("Fichier chiffré avec succès: %s", target_path)
        return target_path

    @staticmethod
    def decrypt_file(source_path: str, password: str, target_path: str = None) -> str:
        """
        Déchiffre un fichier chiffré avec AES-256
        """
        if target_path is None:
            if source_path.endswith('.aes'):
                target_path = source_path[:-4]
            else:
                target_path = source_path + '.dec'

        logger.info("Déchiffrement AES-256 de %s vers %s", source_path, target_path)

        with open(source_path, 'rb') as f:
            encrypted_data = f.read()

        try:
            decrypted_data = SecureCrypto.decrypt_data(encrypted_data, password)
        except ValueError as e:
            logger.error("Échec déchiffrement: %s", e)
            raise

        with open(target_path, 'wb') as f:
            f.write(decrypted_data)

        logger.info("Fichier déchiffré avec succès: %s", target_path)
        return target_path

    @staticmethod
    def hash_file_sha256(file_path: str) -> str:
        """
        Calcule le hash SHA256 d'un fichier
        Utilise chunking pour la mémoire
        """
        hash_obj = hashlib.sha256()
        with open(file_path, 'rb') as f:
            while chunk := f.read(8192):
                hash_obj.update(chunk)
        return hash_obj.hexdigest()

    @staticmethod
    def verify_file_integrity(file_path: str, expected_hash: str) -> bool:
        """
        Vérifie l'intégrité d'un fichier par rapport à son hash
        """
        actual_hash = SecureCrypto.hash_file_sha256(file_path)
        return hmac.compare_digest(actual_hash, expected_hash)


# Fonctions de compatibilité pour migration progressive
def encrypt_file_secure(source_path, password):
    """Fonction de compatibilité pour chiffrement sécurisé"""
    return SecureCrypto.encrypt_file(source_path, password)

def decrypt_file_secure(enc_path, password, dest_path=None):
    """Fonction de compatibilité pour déchiffrement sécurisé"""
    return SecureCrypto.decrypt_file(enc_path, password, dest_path)

# Fonctions legacy (à supprimer après migration)
def _simple_xor_stream(source_path, target_path, password, mode="encrypt"):
    """Fonction XOR legacy - DÉPRÉCIÉE ET NON SÉCURISÉE"""
    logger.warning("Utilisation de chiffrement XOR legacy - NON RECOMMANDÉ")
    if not password:
        raise ValueError("Password required for encryption/decryption")
    key = password.encode("utf-8")
    key_len = len(key)

    CHUNK_SIZE = 131072  # 128 KB

    with open(source_path, "rb") as fin, open(target_path, "wb") as fout:
        while True:
            chunk = fin.read(CHUNK_SIZE)
            if not chunk:
                break
            xored = bytes(c ^ key[i % key_len] for i, c in enumerate(chunk))
            fout.write(xored)
"""Cifra do arquivo inteiro com AES-256-GCM (contêiner próprio, em chunks).

Formato do contêiner (tudo em big-endian):

    magic       4 bytes  b"BGP1"
    versão      1 byte   0x01
    salt       16 bytes  aleatório  -> derivação da chave (Argon2id)
    nonce_pref  8 bytes  aleatório  -> nonce = nonce_pref || contador(4)
    chunk_size  4 bytes  tamanho do bloco em claro (padrão 1 MiB)
    --- a partir daqui: chunks cifrados ---
    chunk i     ciphertext || tag(16)   (até chunk_size + 16 bytes)

AAD de cada chunk = cabeçalho inteiro || contador(4) || flag_final(1).
Isso amarra o cabeçalho (salt, chunk_size, nonce_pref) e a ordem dos
blocos: alterar metadados, reordenar, truncar ou anexar blocos invalida
a autenticação do GCM.

A chave de 32 bytes é derivada com Argon2id (t=3, m=64 MiB, p=1) a
partir da senha do custodiante + salt do cabeçalho — os mesmos
parâmetros do derive_pepper() do privacy_masker.

Limitação explícita: é um contêiner próprio, NÃO é Crypt4GH (GA4GH).
Interoperar com Crypt4GH (X25519 + ChaCha20-Poly1305) fica no roadmap.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"BGP1"
VERSAO = 1
SALT_LEN = 16
NONCE_PREFIX_LEN = 8
CHUNK_SIZE = 1 << 20  # 1 MiB
TAG_LEN = 16
HEADER_LEN = 4 + 1 + SALT_LEN + NONCE_PREFIX_LEN + 4


def derive_chave(senha: str, salt: bytes) -> bytes:
    """Deriva a chave de 32 bytes com Argon2id (fallback PBKDF2-HMAC)."""
    try:
        from argon2.low_level import Type, hash_secret_raw  # type: ignore
    except Exception:
        return hashlib.pbkdf2_hmac("sha256", senha.encode(), salt, 600_000, dklen=32)
    return hash_secret_raw(
        secret=senha.encode(),
        salt=salt,
        time_cost=3,
        memory_cost=64 * 1024,
        parallelism=1,
        hash_len=32,
        type=Type.ID,
    )


def _nonce(pref: bytes, contador: int) -> bytes:
    return pref + contador.to_bytes(4, "big")


def _aad(header: bytes, contador: int, final: bool) -> bytes:
    return header + contador.to_bytes(4, "big") + (b"\x01" if final else b"\x00")


def cifrar(entrada: str | Path, saida: str | Path, senha: str,
           chunk_size: int = CHUNK_SIZE) -> dict:
    """Cifra um arquivo inteiro em AES-256-GCM (streaming, em chunks)."""
    if chunk_size < 1:
        raise ValueError("chunk_size deve ser >= 1")
    salt = os.urandom(SALT_LEN)
    pref = os.urandom(NONCE_PREFIX_LEN)
    header = MAGIC + bytes([VERSAO]) + salt + pref + chunk_size.to_bytes(4, "big")
    chave = derive_chave(senha, salt)
    aes = AESGCM(chave)

    n_chunks = 0
    with open(entrada, "rb") as fin, open(saida, "wb") as fout:
        fout.write(header)
        pendente = fin.read(chunk_size)
        while True:
            prox = fin.read(chunk_size)
            final = len(prox) == 0
            ct = aes.encrypt(_nonce(pref, n_chunks), pendente, _aad(header, n_chunks, final))
            fout.write(ct)
            n_chunks += 1
            if final:
                break
            pendente = prox
    return {"chunks": n_chunks, "chunk_size": chunk_size, "versao": VERSAO}


def decifrar(entrada: str | Path, saida: str | Path, senha: str) -> dict:
    """Decifra um contêiner produzido por cifrar(). Levanta ValueError se inválido."""
    with open(entrada, "rb") as fin:
        header = fin.read(HEADER_LEN)
        if len(header) != HEADER_LEN or header[:4] != MAGIC:
            raise ValueError("não é um contêiner BGP1 válido")
        versao = header[4]
        if versao != VERSAO:
            raise ValueError(f"versão não suportada: {versao}")
        salt = header[5:5 + SALT_LEN]
        pref = header[5 + SALT_LEN:5 + SALT_LEN + NONCE_PREFIX_LEN]
        chunk_size = int.from_bytes(header[HEADER_LEN - 4:], "big")
        if chunk_size < 1:
            raise ValueError("chunk_size inválido no cabeçalho")
        chave = derive_chave(senha, salt)
        aes = AESGCM(chave)

        bloco = chunk_size + TAG_LEN
        n_chunks = 0
        with open(saida, "wb") as fout:
            atual = fin.read(bloco)
            if len(atual) < TAG_LEN:
                raise ValueError("arquivo truncado (sem chunk)")
            while True:
                prox = fin.read(bloco)
                final = len(prox) == 0
                if len(prox) < TAG_LEN and not final:
                    raise ValueError("arquivo truncado")
                try:
                    claro = aes.decrypt(
                        _nonce(pref, n_chunks), atual, _aad(header, n_chunks, final)
                    )
                except InvalidTag as exc:
                    raise ValueError("autenticação falhou: senha errada ou arquivo alterado") from exc
                fout.write(claro)
                n_chunks += 1
                if final:
                    break
                atual = prox
    return {"chunks": n_chunks, "chunk_size": chunk_size, "versao": versao}

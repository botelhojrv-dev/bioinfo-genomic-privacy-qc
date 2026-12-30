import hashlib
import os

import pytest

from cifra import (
    HEADER_LEN,
    MAGIC,
    TAG_LEN,
    cifrar,
    decifrar,
    derive_chave,
)


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _arquivo(tmp_path, nome="dados.bin", n=1_000):
    p = tmp_path / nome
    p.write_bytes(os.urandom(n))
    return p


def test_roundtrip_basico(tmp_path):
    p = _arquivo(tmp_path)
    c = tmp_path / "dados.bgp"
    o = tmp_path / "dados.out"
    info = cifrar(p, c, "senha-forte", chunk_size=256)
    assert info["chunks"] == 4  # 1000 bytes / 256 = 4 chunks (o último com 232)
    decifrar(c, o, "senha-forte")
    assert _sha(p) == _sha(o)


def test_roundtrip_um_chunk(tmp_path):
    p = _arquivo(tmp_path, n=50)
    c = tmp_path / "x.bgp"
    o = tmp_path / "x.out"
    cifrar(p, c, "s", chunk_size=1024)
    decifrar(c, o, "s")
    assert _sha(p) == _sha(o)


def test_arquivo_vazio(tmp_path):
    p = tmp_path / "vazio.bin"
    p.write_bytes(b"")
    c = tmp_path / "v.bgp"
    o = tmp_path / "v.out"
    info = cifrar(p, c, "s")
    assert info["chunks"] == 1
    decifrar(c, o, "s")
    assert o.read_bytes() == b""


def test_cabecalho_magic_e_tamanho(tmp_path):
    p = _arquivo(tmp_path)
    c = tmp_path / "x.bgp"
    cifrar(p, c, "s", chunk_size=16)
    b = c.read_bytes()
    assert b[:4] == MAGIC
    assert b[4] == 1
    assert len(b) > HEADER_LEN


def test_senha_errada_falha(tmp_path):
    p = _arquivo(tmp_path)
    c = tmp_path / "x.bgp"
    cifrar(p, c, "certa")
    with pytest.raises(ValueError):
        decifrar(c, tmp_path / "o", "errada")


def test_chunk_alterado_falha(tmp_path):
    p = _arquivo(tmp_path, n=200)
    c = tmp_path / "x.bgp"
    cifrar(p, c, "s", chunk_size=64)
    b = bytearray(c.read_bytes())
    b[HEADER_LEN + 10] ^= 0x01  # fere o primeiro chunk
    c.write_bytes(bytes(b))
    with pytest.raises(ValueError):
        decifrar(c, tmp_path / "o", "s")


def test_cabecalho_alterado_falha(tmp_path):
    p = _arquivo(tmp_path, n=200)
    c = tmp_path / "x.bgp"
    cifrar(p, c, "s", chunk_size=64)
    b = bytearray(c.read_bytes())
    b[5] ^= 0xFF  # muda o salt -> chave errada e AAD errado
    c.write_bytes(bytes(b))
    with pytest.raises(ValueError):
        decifrar(c, tmp_path / "o", "s")


def test_truncamento_falha(tmp_path):
    p = _arquivo(tmp_path, n=500)
    c = tmp_path / "x.bgp"
    cifrar(p, c, "s", chunk_size=100)
    b = c.read_bytes()
    c.write_bytes(b[: HEADER_LEN + 100 + TAG_LEN + 5])  # último chunk pela metade
    with pytest.raises(ValueError):
        decifrar(c, tmp_path / "o", "s")


def test_arquivo_nao_e_contêiner(tmp_path):
    c = tmp_path / "lixo.bin"
    c.write_bytes(b"nao sou um container")
    with pytest.raises(ValueError):
        decifrar(c, tmp_path / "o", "s")


def test_chunk_size_invalido():
    with pytest.raises(ValueError):
        cifrar(__file__, "/tmp/x", "s", chunk_size=0)


def test_derive_chave_deterministica():
    s = b"sal-de-16-bytes"
    assert derive_chave("x", s) == derive_chave("x", s)
    assert derive_chave("x", s) != derive_chave("y", s)
    assert len(derive_chave("x", s)) == 32


def test_nao_deterministico_entre_execucoes(tmp_path):
    p = _arquivo(tmp_path)
    c1 = tmp_path / "a.bgp"
    c2 = tmp_path / "b.bgp"
    cifrar(p, c1, "s")
    cifrar(p, c2, "s")
    assert c1.read_bytes() != c2.read_bytes()  # salt e nonce aleatórios

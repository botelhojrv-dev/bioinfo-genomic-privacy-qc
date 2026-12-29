import pytest

from privacy_masker import (
    derive_pepper,
    mask_fasta,
    pseudonymize,
    scrub_header,
    mask_record_header,
)

PEPPER = b"segredo-de-teste-32-bytes-......."


def test_pseudonimo_deterministico():
    a = pseudonymize("amostra_001", PEPPER)
    b = pseudonymize("amostra_001", PEPPER)
    assert a == b
    assert a.startswith("PSN_")
    assert len(a) == 4 + 16


def test_pseudonimo_distinto_para_entradas_distintas():
    assert pseudonymize("amostra_001", PEPPER) != pseudonymize("amostra_002", PEPPER)


def test_pseudonimo_muda_com_pepper():
    assert pseudonymize("x", PEPPER) != pseudonymize("x", b"outro-segredo-qualquer-32bytes..")


def test_pepper_vazio_erro():
    with pytest.raises(ValueError):
        pseudonymize("x", b"")


def test_scrub_remove_cpf_e_paciente():
    h, removed = scrub_header("cpf=12345678900 paciente=Maria idade=34")
    assert "cpf" in removed and "paciente" in removed
    assert "12345678900" not in h
    assert "Maria" not in h
    assert "idade=34" not in h


def test_scrub_preserva_campos_nao_sensiveis():
    h, removed = scrub_header("run=abc placa=IL3")
    assert h == "run=abc placa=IL3"
    assert removed == []


def test_mask_record_header():
    res = mask_record_header("amostra_01 cpf=999 hospital=HC", PEPPER)
    assert res.pseudonym.startswith("PSN_")
    assert "cpf" in res.removed_fields
    assert "999" not in res.pseudonym
    assert "HC" not in res.pseudonym


def test_mask_fasta_preserva_sequencia(tmp_path):
    p = tmp_path / "in.fa"
    p.write_text(">amostra_01 paciente=Joao\nACGTACGT\n>amostra_02\nTTTTGGGG\n")
    out = tmp_path / "out.fa"
    stats = mask_fasta(str(p), str(out), PEPPER)
    assert stats["registros"] == 2
    texto = out.read_text()
    assert "Joao" not in texto
    assert "amostra_01" not in texto
    assert "ACGTACGT" in texto and "TTTTGGGG" in texto
    assert texto.count("PSN_") == 2


def test_derive_pepper_deterministico():
    s = b"sal-de-16-bytes"
    assert derive_pepper("senha-forte", s) == derive_pepper("senha-forte", s)
    assert derive_pepper("senha-forte", s) != derive_pepper("senha-fraca", s)
    assert len(derive_pepper("senha-forte", s)) == 32

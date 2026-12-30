import json

import pytest

import cli


def _fasta(tmp_path):
    p = tmp_path / "in.fa"
    p.write_text(
        '>amostra_01 idade=34 cidade="Ribeirão Preto - SP" cpf=123 run=abc\n'
        "ACGTACGT\n"
        ">amostra_02 idade=90 uf=BA\n"
        "TTTTGGGG\n"
    )
    return p


def test_cli_qc_json(tmp_path, capsys):
    p = _fasta(tmp_path)
    rc = cli.main(["qc", "--input", str(p), "--json"])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["registros"] == 2
    assert rep["formato"] == "fasta"


def test_cli_mask_com_pepper_hex(tmp_path, capsys):
    p = _fasta(tmp_path)
    out = tmp_path / "out.fa"
    man = tmp_path / "audit.jsonl"
    rc = cli.main([
        "mask", "--input", str(p), "--output", str(out),
        "--pepper-hex", "aa" * 32, "--manifest", str(man),
    ])
    assert rc == 0
    txt = out.read_text()
    assert "amostra_01" not in txt
    assert "faixa_etaria=30-34" in txt
    assert "regiao=Sudeste" in txt
    assert "regiao=Nordeste" in txt
    assert "123" not in txt
    assert "ACGTACGT" in txt
    assert man.exists()
    assert "pseudonimizacao" in man.read_text()


def test_cli_mask_com_passphrase_e_salt(tmp_path):
    p = _fasta(tmp_path)
    out = tmp_path / "out.fa"
    rc = cli.main([
        "mask", "--input", str(p), "--output", str(out),
        "--passphrase", "senha-teste", "--salt", "00" * 16,
    ])
    assert rc == 0
    assert out.read_text().count("PSN_") == 2


def test_cli_mask_erro_sem_chave(tmp_path, capsys, monkeypatch):
    p = _fasta(tmp_path)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    rc = cli.main(["mask", "--input", str(p), "--output", str(tmp_path / "o.fa")])
    assert rc == 1


def test_cli_kanon_violacao_retorna_2(tmp_path, capsys):
    meta = tmp_path / "meta.jsonl"
    linhas = [
        {"idade": 30, "cidade": "São Paulo"},
        {"idade": 31, "cidade": "Campinas - SP"},
        {"idade": 52, "cidade": "Curitiba"},
    ]
    meta.write_text("\n".join(json.dumps(x) for x in linhas) + "\n")
    rc = cli.main(["kanon", "--input", str(meta), "--k", "2", "--generalizar"])
    assert rc == 2
    saida = capsys.readouterr().out
    assert "atendido: não" in saida


def test_cli_kanon_suppress(tmp_path, capsys):
    meta = tmp_path / "meta.jsonl"
    linhas = [
        {"faixa_etaria": "30-34", "regiao": "Sudeste"},
        {"faixa_etaria": "30-34", "regiao": "Sudeste"},
        {"faixa_etaria": "50-54", "regiao": "Sul"},
    ]
    meta.write_text("\n".join(json.dumps(x) for x in linhas) + "\n")
    saida = tmp_path / "saida.jsonl"
    rc = cli.main(["kanon", "--input", str(meta), "--k", "2", "--suppress", str(saida)])
    assert rc == 2
    assert len(saida.read_text().strip().splitlines()) == 2


def test_cli_kanon_atendido_retorna_0(tmp_path):
    meta = tmp_path / "meta.jsonl"
    linhas = [{"faixa_etaria": "30-34", "regiao": "Sudeste"}] * 4
    meta.write_text("\n".join(json.dumps(x) for x in linhas) + "\n")
    assert cli.main(["kanon", "--input", str(meta), "--k", "4"]) == 0


def test_cli_kanon_de_fasta_com_generalizar(tmp_path, capsys):
    p = tmp_path / "in.fa"
    p.write_text(
        '>amostra_01 idade=34 cidade="Ribeirão Preto - SP"\nACGT\n'
        '>amostra_02 idade=35 cidade="Campinas - SP"\nACGT\n'
        '>amostra_03 idade=90 uf=BA\nACGT\n'
    )
    rc = cli.main(["kanon", "--input", str(p), "--de-fasta", "--k", "2", "--generalizar"])
    assert rc == 2
    saida = capsys.readouterr().out
    assert "registros: 3" in saida
    assert "atendido: não" in saida


def test_cli_kanon_de_fasta_atendido_retorna_0(tmp_path):
    p = tmp_path / "in.fa"
    p.write_text(
        ">a idade=30 uf=SP\nACGT\n>b idade=31 uf=RJ\nACGT\n"
        ">c idade=33 uf=MG\nACGT\n"
    )
    assert cli.main(["kanon", "--input", str(p), "--de-fasta", "--k", "3", "--generalizar"]) == 0


def test_cli_kanon_de_fasta_sem_pares(tmp_path):
    p = tmp_path / "in.fa"
    p.write_text(">so_um_id\nACGT\n")
    rc = cli.main(["kanon", "--input", str(p), "--de-fasta", "--k", "2"])
    assert rc == 2


# --- cifrar / decifrar ----------------------------------------------------

def test_cli_cifrar_decifrar_roundtrip(tmp_path, capsys):
    p = tmp_path / "in.fa"
    p.write_bytes(b">a\nACGT\n" * 100)
    c = tmp_path / "in.bgp"
    o = tmp_path / "in.out"
    assert cli.main(["cifrar", "-i", str(p), "-o", str(c), "--passphrase", "s", "--chunk-size", "128"]) == 0
    assert cli.main(["decifrar", "-i", str(c), "-o", str(o), "--passphrase", "s"]) == 0
    assert o.read_bytes() == p.read_bytes()
    saida = capsys.readouterr().out
    assert "chunks" in saida


def test_cli_cifrar_manifest(tmp_path):
    p = tmp_path / "in.fa"
    p.write_bytes(b"ACGT")
    c = tmp_path / "in.bgp"
    man = tmp_path / "audit.jsonl"
    assert cli.main(["cifrar", "-i", str(p), "-o", str(c), "--passphrase", "s", "--manifest", str(man)]) == 0
    assert "cifra" in man.read_text()


def test_cli_decifrar_senha_errada_retorna_1(tmp_path):
    p = tmp_path / "in.fa"
    p.write_bytes(b"ACGT")
    c = tmp_path / "in.bgp"
    cli.main(["cifrar", "-i", str(p), "-o", str(c), "--passphrase", "s"])
    assert cli.main(["decifrar", "-i", str(c), "-o", str(tmp_path / "o"), "--passphrase", "x"]) == 1

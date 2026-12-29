from manifest import Manifest


def test_manifest_encadeia_e_verifica(tmp_path):
    m = Manifest(tmp_path / "audit.jsonl")
    m.append("leitura", arquivo="a.fa", hash_arquivo="abc")
    m.append("pseudonimizacao", algoritmo="HMAC-SHA-256", campos=["cpf"])
    assert Manifest.verify(tmp_path / "audit.jsonl") is True


def test_manifest_detecta_tamper(tmp_path):
    m = Manifest(tmp_path / "audit.jsonl")
    m.append("leitura", arquivo="a.fa")
    m.append("pseudonimizacao", algoritmo="HMAC-SHA-256")
    p = tmp_path / "audit.jsonl"
    txt = p.read_text().replace("HMAC-SHA-256", "NONE")
    p.write_text(txt)
    assert Manifest.verify(p) is False

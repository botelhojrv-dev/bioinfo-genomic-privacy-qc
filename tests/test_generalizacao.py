import pytest

from generalizacao import (
    faixa_etaria,
    generalizar_registro,
    k_anonimato,
    regiao_de,
    suprimir_grupos_menores,
)


# --- faixa etária ---------------------------------------------------------

@pytest.mark.parametrize(
    "idade, esperado",
    [
        (0, "0-4"),
        (4, "0-4"),
        (5, "5-9"),
        (34, "30-34"),
        (89, "85-89"),
        (90, "90+"),
        (103, "90+"),
        ("42", "40-44"),
    ],
)
def test_faixa_etaria(idade, esperado):
    assert faixa_etaria(idade) == esperado


def test_faixa_etaria_negativa_erro():
    with pytest.raises(ValueError):
        faixa_etaria(-1)


def test_faixa_etaria_nao_numerica_erro():
    with pytest.raises(ValueError):
        faixa_etaria("trinta")


# --- região ---------------------------------------------------------------

@pytest.mark.parametrize(
    "local, esperado",
    [
        ("SP", "Sudeste"),
        ("sp", "Sudeste"),
        ("São Paulo", "Sudeste"),
        ("Ribeirão Preto - SP", "Sudeste"),
        ("Manaus", "Norte"),
        ("Amazonas", "Norte"),
        ("Curitiba", "Sul"),
        ("Salvador", "Nordeste"),
        ("Brasília", "Centro-Oeste"),
        ("amostra_SP_01", "Sudeste"),
        ("Lugar Nenhum", "ND"),
        ("", "ND"),
    ],
)
def test_regiao_de(local, esperado):
    assert regiao_de(local) == esperado


def test_regiao_nunca_devolve_valor_original():
    assert regiao_de("Rua das Flores, 123") == "ND"


# --- generalizar_registro -------------------------------------------------

def test_generalizar_registro_idade_e_local():
    r = generalizar_registro({"idade": 34, "cidade": "São Paulo", "run": "abc"})
    assert r["faixa_etaria"] == "30-34"
    assert r["regiao"] == "Sudeste"
    assert r["run"] == "abc"
    assert "idade" not in r and "cidade" not in r


def test_generalizar_registro_remove_identificadores():
    r = generalizar_registro({"cpf": "123", "nome": "Maria", "idade": 20})
    assert "cpf" not in r and "nome" not in r
    assert r["faixa_etaria"] == "20-24"


def test_generalizar_registro_idade_invalida_vira_nd():
    r = generalizar_registro({"idade": "desconhecida"})
    assert r["faixa_etaria"] == "ND"


# --- k-anonimato ----------------------------------------------------------

def _amostras():
    # 4 no grupo (30-34, Sudeste); 1 no grupo (40-44, Sul) -> viola k=2
    return [
        {"faixa_etaria": "30-34", "regiao": "Sudeste"},
        {"faixa_etaria": "30-34", "regiao": "Sudeste"},
        {"faixa_etaria": "30-34", "regiao": "Sudeste"},
        {"faixa_etaria": "30-34", "regiao": "Sudeste"},
        {"faixa_etaria": "40-44", "regiao": "Sul"},
    ]


def test_k_anonimato_detecta_grupo_pequeno():
    rel = k_anonimato(_amostras(), ["faixa_etaria", "regiao"], k=2)
    assert not rel.atendido
    assert rel.k_efetivo == 1
    assert ("40-44", "Sul") in rel.violacoes
    assert rel.grupos[("30-34", "Sudeste")] == 4


def test_k_anonimato_atendido_quando_todos_atingem_k():
    rel = k_anonimato(_amostras()[:4], ["faixa_etaria", "regiao"], k=4)
    assert rel.atendido
    assert rel.k_efetivo == 4


def test_k_anonimato_k_invalido():
    with pytest.raises(ValueError):
        k_anonimato(_amostras(), ["regiao"], k=1)


def test_k_anonimato_campo_ausente_conta_como_none():
    rel = k_anonimato([{"regiao": "Sul"}, {"x": 1}], ["regiao"], k=2)
    assert ("Sul",) in rel.violacoes
    assert (None,) in rel.violacoes


def test_suprimir_grupos_menores():
    ficam, removidos = suprimir_grupos_menores(
        _amostras(), ["faixa_etaria", "regiao"], k=2
    )
    assert len(ficam) == 4
    assert len(removidos) == 1
    assert removidos[0]["regiao"] == "Sul"


def test_pipeline_generalizar_e_verificar_k():
    brutos = [
        {"idade": 30, "cidade": "São Paulo"},
        {"idade": 31, "cidade": "Campinas - SP"},
        {"idade": 33, "cidade": "Santos - SP"},
        {"idade": 52, "cidade": "Curitiba"},
    ]
    gener = [generalizar_registro(r) for r in brutos]
    rel = k_anonimato(gener, ["faixa_etaria", "regiao"], k=2)
    assert rel.grupos[("30-34", "Sudeste")] == 3
    assert ("50-54", "Sul") in rel.violacoes


# --- generalizar_header (cabeçalho FASTA) ---------------------------------

def test_generalizar_header_idade_e_local():
    from generalizacao import generalizar_header

    h, rem = generalizar_header('amostra_01 idade=34 cidade="Ribeirão Preto - SP" run=abc')
    assert "faixa_etaria=30-34" in h
    assert "regiao=Sudeste" in h
    assert "run=abc" in h
    assert "Ribeirão" not in h
    assert rem == []


def test_generalizar_header_remove_cpf_e_preserva_id():
    from generalizacao import generalizar_header

    h, rem = generalizar_header("amostra_01 cpf=123 idade=90")
    assert h.startswith("amostra_01")
    assert "cpf" in rem
    assert "123" not in h
    assert "faixa_etaria=90+" in h


def test_generalizar_header_idade_invalida_vira_nd():
    from generalizacao import generalizar_header

    h, _ = generalizar_header("amostra_01 idade=muito")
    assert "faixa_etaria=ND" in h

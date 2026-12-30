"""Generalização de metadados quasi-identificadores (LGPD art. 12/13; GDPR art. 4(5)).

Complementa privacy_masker.py:

  - privacy_masker.py remove ou pseudonimiza campos sensíveis;
  - este módulo *generaliza* os campos que sozinhos não identificam, mas
    que combinados permitem reidentificação (quasi-identificadores):
    idade -> faixa etária, local -> região (IBGE), e verificação de
    k-anonimato sobre o conjunto generalizado.

A generalização reduz a granularidade (idade exata, cidade exata) sem
apagar a informação por completo — ao contrário do scrub, que descarta
o campo.

Limitação explícita: k-anonimato é uma propriedade do *conjunto* de
registros publicados. Se o conjunto tiver poucos registros ou os
quasi-identificadores forem muitos e correlacionados, k pode ser
insuficiente (ataques de homogeneidade, inferência por histórico).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from privacy_masker import _SENSITIVE_KEYS as _SENSIVEIS_HEADER

# ---------------------------------------------------------------------------
# Faixa etária
# ---------------------------------------------------------------------------

FAIXA_LARGURA = 5   # faixas de 5 anos: 0-4, 5-9, 10-14, ...
FAIXA_TETO = 90     # >= 90 anos vira "90+" (prática HIPAA Safe Harbor)


def faixa_etaria(idade: int | str, largura: int = FAIXA_LARGURA, teto: int = FAIXA_TETO) -> str:
    """Converte idade exata em faixa (ex.: 34 -> '30-34'; 92 -> '90+').

    Idades negativas ou não numéricas levantam ValueError.
    """
    try:
        n = int(str(idade).strip())
    except ValueError as exc:
        raise ValueError(f"idade inválida: {idade!r}") from exc
    if n < 0:
        raise ValueError(f"idade negativa: {n}")
    if n >= teto:
        return f"{teto}+"
    inicio = (n // largura) * largura
    return f"{inicio}-{inicio + largura - 1}"


# ---------------------------------------------------------------------------
# Região (IBGE) a partir de UF, nome de estado ou capital
# ---------------------------------------------------------------------------

UF_PARA_REGIAO: dict[str, str] = {
    # Norte
    "AC": "Norte", "AM": "Norte", "AP": "Norte", "PA": "Norte",
    "RO": "Norte", "RR": "Norte", "TO": "Norte",
    # Nordeste
    "AL": "Nordeste", "BA": "Nordeste", "CE": "Nordeste", "MA": "Nordeste",
    "PB": "Nordeste", "PE": "Nordeste", "PI": "Nordeste", "RN": "Nordeste",
    "SE": "Nordeste",
    # Centro-Oeste
    "DF": "Centro-Oeste", "GO": "Centro-Oeste", "MS": "Centro-Oeste",
    "MT": "Centro-Oeste",
    # Sudeste
    "ES": "Sudeste", "MG": "Sudeste", "RJ": "Sudeste", "SP": "Sudeste",
    # Sul
    "PR": "Sul", "RS": "Sul", "SC": "Sul",
}

# nome do estado (sem acento, minúsculo) -> UF
_ESTADO_PARA_UF: dict[str, str] = {
    "acre": "AC", "amapa": "AP", "amazonas": "AM", "para": "PA",
    "rondonia": "RO", "roraima": "RR", "tocantins": "TO",
    "alagoas": "AL", "bahia": "BA", "ceara": "CE", "maranhao": "MA",
    "paraiba": "PB", "pernambuco": "PE", "piaui": "PI", "rio grande do norte": "RN",
    "sergipe": "SE",
    "distrito federal": "DF", "goias": "GO", "mato grosso do sul": "MS",
    "mato grosso": "MT",
    "espirito santo": "ES", "minas gerais": "MG", "rio de janeiro": "RJ",
    "sao paulo": "SP",
    "parana": "PR", "rio grande do sul": "RS", "santa catarina": "SC",
}

# capital (sem acento, minúsculo) -> UF
_CAPITAL_PARA_UF: dict[str, str] = {
    "rio branco": "AC", "macapa": "AP", "manaus": "AM", "belem": "PA",
    "porto velho": "RO", "boa vista": "RR", "palmas": "TO",
    "maceio": "AL", "salvador": "BA", "fortaleza": "CE", "sao luis": "MA",
    "joao pessoa": "PB", "recife": "PE", "teresina": "PI", "natal": "RN",
    "aracaju": "SE",
    "brasilia": "DF", "goiania": "GO", "campo grande": "MS", "cuiaba": "MT",
    "vitoria": "ES", "belo horizonte": "MG", "rio de janeiro": "RJ",
    "sao paulo": "SP",
    "curitiba": "PR", "porto alegre": "RS", "florianopolis": "SC",
}

_REGIAO_NAO_CLASSIFICADA = "ND"

_ACENTOS = str.maketrans(
    "áàâãäéèêëíìîïóòôõöúùûüç",
    "aaaaaeeeeiiiiooooouuuuc",
)


def _normalizar(texto: str) -> str:
    return texto.translate(_ACENTOS).lower().strip()


def regiao_de(local: str) -> str:
    """Mapeia local (UF, nome de estado ou capital) para a macrorregião IBGE.

    Aceita, por exemplo: 'SP', 'sp', 'São Paulo', 'Ribeirão Preto - SP',
    'Manaus', 'Amazonas'. Retorna 'ND' (não classificado) se não reconhecer
    — nunca devolve o valor original, para não vazar o dado granular.
    """
    if not local:
        return _REGIAO_NAO_CLASSIFICADA
    bruto = str(local).strip()
    if not bruto:
        return _REGIAO_NAO_CLASSIFICADA

    # 1) sigla de UF isolada (2 letras)
    if len(bruto) == 2 and bruto.upper() in UF_PARA_REGIAO:
        return UF_PARA_REGIAO[bruto.upper()]

    norm = _normalizar(bruto)

    # 2) nome do estado ou capital (comparação exata após normalizar)
    if norm in _ESTADO_PARA_UF:
        return UF_PARA_REGIAO[_ESTADO_PARA_UF[norm]]
    if norm in _CAPITAL_PARA_UF:
        return UF_PARA_REGIAO[_CAPITAL_PARA_UF[norm]]

    # 3) nome do estado/capital embutido em texto livre (ex.: "Ribeirão Preto - SP")
    for nome, uf in _ESTADO_PARA_UF.items():
        if re.search(rf"\b{re.escape(nome)}\b", norm):
            return UF_PARA_REGIAO[uf]
    for nome, uf in _CAPITAL_PARA_UF.items():
        if re.search(rf"\b{re.escape(nome)}\b", norm):
            return UF_PARA_REGIAO[uf]

    # 4) sigla de UF maiúscula embutida como token (ex.: "amostra_SP_01")
    for token in re.findall(r"[A-Z]{2}", bruto):
        if token in UF_PARA_REGIAO:
            return UF_PARA_REGIAO[token]

    return _REGIAO_NAO_CLASSIFICADA


# ---------------------------------------------------------------------------
# Generalização de um registro de metadados
# ---------------------------------------------------------------------------

# campos que são generalizados (não apenas removidos)
_IDADE_KEYS = {"idade", "age"}
_LOCAL_KEYS = {
    "cidade", "city", "local", "localidade", "uf", "estado", "state",
    "regiao", "region", "municipio", "município", "endereco", "endereço",
    "address", "cep", "hospital_origem", "origem",
}
# campos que devem sair (reaproveita a lista do privacy_masker)
_REMOVER_KEYS = {
    "patient", "paciente", "nome", "name", "cpf", "rg", "dob", "nascimento",
    "birth", "sexo", "sex", "gender", "prontuario", "prontuário", "mrn",
    "telefone", "phone", "email", "coleta", "collection_date", "data", "date",
    "cnpj", "sus", "cns",
}


def generalizar_registro(registro: dict) -> dict:
    """Generaliza um registro de metadados (dict); retorna um novo dict.

    - idade/age -> faixa_etaria (string)
    - cidade/local/uf/... -> regiao (macrorregião IBGE, ou 'ND')
    - campos identificadores diretos -> removidos
    - demais campos -> preservados como estão
    """
    saida: dict = {}
    for chave, valor in registro.items():
        k = _normalizar(str(chave)).replace(" ", "_")
        if k in _REMOVER_KEYS:
            continue
        if k in _IDADE_KEYS:
            try:
                saida["faixa_etaria"] = faixa_etaria(valor)
            except ValueError:
                saida["faixa_etaria"] = "ND"
        elif k in _LOCAL_KEYS:
            saida["regiao"] = regiao_de(str(valor))
        else:
            saida[chave] = valor
    return saida


# ---------------------------------------------------------------------------
# k-anonimato
# ---------------------------------------------------------------------------


@dataclass
class RelatorioK:
    """Resultado da verificação de k-anonimato sobre um conjunto de registros."""

    k: int
    campos: tuple[str, ...]
    grupos: dict[tuple, int] = field(default_factory=dict)
    violacoes: list[tuple] = field(default_factory=list)

    @property
    def k_efetivo(self) -> int:
        """Menor tamanho de grupo observado (o k que o conjunto realmente garante)."""
        return min(self.grupos.values()) if self.grupos else 0

    @property
    def atendido(self) -> bool:
        return bool(self.grupos) and not self.violacoes


def k_anonimato(registros: list[dict], campos: list[str], k: int = 5) -> RelatorioK:
    """Verifica se cada combinação de `campos` (quasi-identificadores) tem >= k registros.

    `campos` deve conter chaves já generalizadas (ex.: 'faixa_etaria', 'regiao').
    Registros sem a chave contam como valor None (não são ignorados).
    """
    if k < 2:
        raise ValueError("k deve ser >= 2 (k-anonimato exige grupo mínimo de 2)")
    campos_t = tuple(campos)
    contagem: Counter = Counter()
    for r in registros:
        contagem[tuple(r.get(c) for c in campos_t)] += 1
    grupos = dict(contagem)
    violacoes = [g for g, n in grupos.items() if n < k]
    return RelatorioK(k=k, campos=campos_t, grupos=grupos, violacoes=violacoes)


def suprimir_grupos_menores(
    registros: list[dict], campos: list[str], k: int = 5
) -> tuple[list[dict], list[dict]]:
    """Remove registros cujo grupo (pelos `campos`) tem menos de k elementos.

    Retorna (registros_que_ficam, registros_suprimidos).
    Estratégia clássica de *supressão de célula*: quem não atinge k sai inteiro.
    """
    rel = k_anonimato(registros, campos, k)
    ficam, removidos = [], []
    for r in registros:
        chave = tuple(r.get(c) for c in campos)
        (removidos if chave in rel.violacoes else ficam).append(r)
    return ficam, removidos


# ---------------------------------------------------------------------------
# Generalização de cabeçalho FASTA/FASTQ (pares chave=valor)
# ---------------------------------------------------------------------------

_QVAL_RE = re.compile(r'(\w+)\s*[=:]\s*("[^"]*"|[^\s;|,]+)', re.UNICODE)


def generalizar_header(header: str) -> tuple[str, list[str]]:
    """Remove sensíveis e generaliza idade/local em pares chave=valor.

    Retorna (cabeçalho, chaves_removidas). `idade`/`age` viram
    `faixa_etaria=30-34`; `cidade`/`uf`/... viram `regiao=Sudeste`.

    Valores com espaço devem vir entre aspas: cidade="Ribeirão Preto - SP".
    """
    removidas: list[str] = []

    def _sub(m: "re.Match[str]") -> str:
        chave = m.group(1)
        valor = m.group(2).strip('"')
        k = chave.lower()
        if k in ("idade", "age"):
            try:
                return f"faixa_etaria={faixa_etaria(valor)}"
            except ValueError:
                return "faixa_etaria=ND"
        if k in ("cidade", "city", "local", "uf", "estado", "state",
                 "municipio", "município", "regiao", "region"):
            return f"regiao={regiao_de(valor)}"
        if k in _SENSIVEIS_HEADER:
            removidas.append(k)
            return ""
        return m.group(0)

    cleaned = _QVAL_RE.sub(_sub, header)
    cleaned = " ".join(cleaned.split()).strip(" ;|,")
    return cleaned, removidas



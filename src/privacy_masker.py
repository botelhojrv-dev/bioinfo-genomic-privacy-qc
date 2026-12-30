"""Pseudonimização determinística de identificadores genéticos.

Design:
  - HMAC-SHA-256 com *pepper* (segredo do custodiante) é a primitiva de
    pseudonimização. Mesma entrada + mesmo pepper => mesmo pseudônimo,
    o que permite correlação entre laboratórios por quem detém a chave
    (pseudonimização, LGPD art. 13; GDPR art. 4(5)).
  - Argon2id NÃO é usado aqui. Ele entra (opcionalmente) para derivar o
    pepper a partir de uma senha do custodiante — ver derive_pepper().

Limitação explícita: a sequência em si NÃO é anonimizada. Um genoma
contém o identificador por construção (beacon attack, inferência por
Y-STR). Este módulo protege *identificadores e metadados*, não o dado
genético.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field

_PSEUDONYM_LEN = 16  # hex chars => 64 bits de saída truncada


def derive_pepper(passphrase: str, salt: bytes) -> bytes:
    """Deriva um pepper de 32 bytes a partir de senha do custodiante.

    Usa Argon2id se disponível (argon2-cffi); caso contrário, cai para
    PBKDF2-HMAC-SHA-256 com 600k iterações (aviso registrado pelo chamador).
    """
    try:
        from argon2.low_level import hash_secret_raw, Type  # type: ignore
    except Exception:
        return hashlib.pbkdf2_hmac("sha256", passphrase.encode(), salt, 600_000, dklen=32)
    return hash_secret_raw(
        secret=passphrase.encode(),
        salt=salt,
        time_cost=3,
        memory_cost=64 * 1024,  # 64 MiB
        parallelism=1,
        hash_len=32,
        type=Type.ID,
    )


def pseudonymize(identifier: str, pepper: bytes) -> str:
    """Pseudônimo determinístico de um identificador.

    Retorna 16 caracteres hexadecimais (64 bits) prefixados por 'PSN_'.
    """
    if not pepper:
        raise ValueError("pepper vazio: pseudonimização sem segredo não é segura")
    digest = hmac.new(pepper, identifier.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"PSN_{digest[:_PSEUDONYM_LEN]}"


@dataclass
class MaskResult:
    pseudonym: str
    removed_fields: list[str] = field(default_factory=list)


# campos de metadado em header FASTA/FASTQ que devem sair (whitelist ao contrário)
_SENSITIVE_KEYS = (
    "patient", "paciente", "nome", "name", "cpf", "rg", "dob", "nascimento",
    "birth", "age", "idade", "sexo", "sex", "gender", "hospital",
    "prontuario", "prontuário", "mrn", "telefone", "phone", "email",
    "endereco", "endereço", "address", "cidade", "city", "cep", "coleta",
    "collection_date", "data", "date", "cnpj", "sus", "cns",
)

_KEY_RE = re.compile(r"(\w+)\s*[=:]\s*([^\s;|,]+)", re.UNICODE)


def scrub_header(header: str) -> tuple[str, list[str]]:
    """Remove pares chave=valor sensíveis de um cabeçalho.

    Retorna (cabeçalho_limpo, lista_de_chaves_removidas).
    """
    removed: list[str] = []

    def _sub(match: re.Match) -> str:
        key = match.group(1).lower()
        if key in _SENSITIVE_KEYS:
            removed.append(key)
            return ""
        return match.group(0)

    cleaned = _KEY_RE.sub(_sub, header)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ;|,")
    return cleaned, removed


def mask_record_header(header: str, pepper: bytes) -> MaskResult:
    """Pseudonimiza o ID do primeiro token e limpa metadados sensíveis."""
    token, _, rest = header.partition(" ")
    psn = pseudonymize(token, pepper)
    cleaned_rest, removed = scrub_header(rest)
    full = f"{psn} {cleaned_rest}".strip() if cleaned_rest else psn
    return MaskResult(pseudonym=full, removed_fields=removed)


def mask_fasta(path: str, out_path: str, pepper: bytes, generalizar: bool = True) -> dict:
    """Pseudonimiza todos os cabeçalhos de um FASTA preservando a sequência.

    Com ``generalizar=True`` (padrão), aplica antes a generalização de
    quasi-identificadores de ``generalizacao.generalizar_header``:
    idade→faixa etária e local→região (IBGE), e remove identificadores
    diretos. Com ``generalizar=False``, apenas faz o scrub de sensíveis.
    """
    stats = {"registros": 0, "campos_removidos": []}
    with open(path, encoding="utf-8") as fin, open(out_path, "w", encoding="utf-8") as fout:
        for line in fin:
            if not line.startswith(">"):
                fout.write(line)
                continue
            header = line[1:].rstrip("\r\n")
            removidos: list[str] = []
            if generalizar:
                from generalizacao import generalizar_header

                header, removidos = generalizar_header(header)
            res = mask_record_header(header, pepper)
            fout.write(">" + res.pseudonym + "\n")
            stats["registros"] += 1
            stats["campos_removidos"].extend(removidos + res.removed_fields)
    return stats

"""Interface de linha de comando — bioinfo-guardian.

Subcomandos:

  qc      relatório de qualidade de um FASTA/FASTQ (texto ou JSON)
  mask    pseudonimiza cabeçalhos + generaliza metadados (idade→faixa,
          local→região) e grava manifesto de auditoria opcional
  kanon   verifica k-anonimato de um JSONL de metadados (com supressão
          opcional dos grupos < k)

Uso:
  python -m cli qc --input amostras.fasta
  python -m cli mask --input in.fa --output out.fa --passphrase '...' \
      --salt 00112233445566778899aabbccddeeff --manifest audit.jsonl
  python -m cli kanon --input meta.jsonl --k 5 --suppress saida.jsonl
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

from cifra import cifrar, decifrar
from generalizacao import (
    _QVAL_RE,
    generalizar_header,
    generalizar_registro,
    k_anonimato,
    regiao_de,
    suprimir_grupos_menores,
)
from manifest import Manifest
from privacy_masker import derive_pepper, mask_fasta
from qc_sequences import iter_headers, qc_report, qc_seqkit


# ---------------------------------------------------------------------------
# Generalização de cabeçalho FASTA/FASTQ (idade→faixa, local→região)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Subcomandos
# ---------------------------------------------------------------------------


def _cmd_qc(args: argparse.Namespace) -> int:
    try:
        rep = qc_report(args.input)
    except (OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    if args.seqkit:
        try:
            rep["seqkit"] = qc_seqkit(args.input)
        except (FileNotFoundError, ValueError) as exc:
            print(f"aviso: {exc}", file=sys.stderr)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        for k, v in rep.items():
            print(f"{k}: {v}")
    return 0


def _cmd_mask(args: argparse.Namespace) -> int:
    pepper = _resolver_pepper(args)
    if pepper is None:
        return 1
    try:
        stats = mask_fasta(args.input, args.output, pepper)
    except (OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    print(f"registros pseudonimizados: {stats['registros']}")
    print(f"campos removidos: {sorted(set(stats['campos_removidos'])) or '—'}")
    if args.manifest:
        m = Manifest(args.manifest)
        m.append(
            "pseudonimizacao",
            algoritmo="HMAC-SHA-256",
            entrada=Path(args.input).name,
            registros=stats["registros"],
            campos_removidos=sorted(set(stats["campos_removidos"])),
        )
        print(f"manifesto: {args.manifest}")
    return 0


def _resolver_pepper(args: argparse.Namespace) -> bytes | None:
    if args.pepper_hex:
        try:
            return bytes.fromhex(args.pepper_hex)
        except ValueError:
            print("erro: --pepper-hex inválido (esperado hex)", file=sys.stderr)
            return None
    senha = args.passphrase
    if senha is None:
        if not sys.stdin.isatty():
            print("erro: informe --passphrase ou --pepper-hex", file=sys.stderr)
            return None
        senha = getpass.getpass("senha do custodiante: ")
    try:
        salt = bytes.fromhex(args.salt)
    except ValueError:
        print("erro: --salt deve ser hex (ex.: 32 caracteres hex = 16 bytes)",
              file=sys.stderr)
        return None
    return derive_pepper(senha, salt)


def _registros_de_fasta(caminho: Path) -> list[dict]:
    """Extrai os pares chave=valor de cada cabeçalho FASTA como um dict."""
    registros: list[dict] = []
    for header in iter_headers(caminho):
        pares = {k.lower(): v.strip('"') for k, v in _QVAL_RE.findall(header)}
        registros.append(pares)
    return registros


def _cmd_kanon(args: argparse.Namespace) -> int:
    caminho = Path(args.input)
    try:
        if args.de_fasta:
            registros = _registros_de_fasta(caminho)
        else:
            registros = [json.loads(ln) for ln in caminho.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    if args.generalizar:
        registros = [generalizar_registro(r) for r in registros]
    campos = args.campos.split(",") if args.campos else sorted(
        {c for r in registros for c in r}
    )
    rel = k_anonimato(registros, campos, k=args.k)
    print(f"registros: {len(registros)}")
    print(f"campos quasi-identificadores: {', '.join(campos)}")
    print(f"k exigido: {rel.k} | k efetivo: {rel.k_efetivo} | grupos: {len(rel.grupos)}")
    print(f"atendido: {'sim' if rel.atendido else 'não'}")
    if rel.violacoes:
        print(f"grupos < k ({len(rel.violacoes)}): {rel.violacoes[:10]}")
    if args.suppress:
        ficam, removidos = suprimir_grupos_menores(registros, campos, k=args.k)
        Path(args.suppress).write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in ficam) + "\n",
            encoding="utf-8",
        )
        print(f"suprimidos: {len(removidos)} -> {args.suppress}")
    return 0 if rel.atendido else 2




def _cmd_cifrar(args: argparse.Namespace) -> int:
    senha = _resolver_senha(args)
    if senha is None:
        return 1
    try:
        info = cifrar(args.input, args.output, senha, chunk_size=args.chunk_size)
    except (OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    print(f"chunks: {info['chunks']} | chunk_size: {info['chunk_size']} | versão: {info['versao']}")
    print(f"saída: {args.output}")
    if args.manifest:
        Manifest(args.manifest).append(
            "cifra", algoritmo="AES-256-GCM", entrada=Path(args.input).name,
            chunks=info["chunks"], chunk_size=info["chunk_size"],
        )
        print(f"manifesto: {args.manifest}")
    return 0


def _cmd_decifrar(args: argparse.Namespace) -> int:
    senha = _resolver_senha(args)
    if senha is None:
        return 1
    try:
        info = decifrar(args.input, args.output, senha)
    except (OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    print(f"chunks: {info['chunks']} | chunk_size: {info['chunk_size']} | versão: {info['versao']}")
    print(f"saída: {args.output}")
    return 0


def _resolver_senha(args: argparse.Namespace) -> str | None:
    senha = args.passphrase
    if senha is None:
        if not sys.stdin.isatty():
            print("erro: informe --passphrase", file=sys.stderr)
            return None
        senha = getpass.getpass("senha do custodiante: ")
    if not senha:
        print("erro: senha vazia", file=sys.stderr)
        return None
    return senha


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bioinfo-guardian",
        description="QC e pseudonimização de FASTA/FASTQ com generalização de metadados.",
    )
    sub = p.add_subparsers(dest="comando", required=True)

    qc = sub.add_parser("qc", help="relatório de qualidade de FASTA/FASTQ")
    qc.add_argument("--input", "-i", required=True)
    qc.add_argument("--json", action="store_true", help="saída em JSON")
    qc.add_argument("--seqkit", action="store_true",
                    help="anexa as métricas de `seqkit stats --json` (se disponível)")
    qc.set_defaults(func=_cmd_qc)

    mk = sub.add_parser("mask", help="pseudonimiza e generaliza cabeçalhos")
    mk.add_argument("--input", "-i", required=True)
    mk.add_argument("--output", "-o", required=True)
    mk.add_argument("--passphrase", help="senha do custodiante (deriva o pepper via Argon2id)")
    mk.add_argument("--salt", help="salt hex (16 bytes) para a derivação do pepper")
    mk.add_argument("--pepper-hex", dest="pepper_hex", help="pepper pronto em hex (dispensa senha)")
    mk.add_argument("--manifest", "-m", help="JSONL de auditoria (hash chain)")
    mk.set_defaults(func=_cmd_mask)

    kn = sub.add_parser("kanon", help="verifica k-anonimato de metadados em JSONL")
    kn.add_argument("--input", "-i", required=True)
    kn.add_argument("--campos", help="campos separados por vírgula (padrão: todos)")
    kn.add_argument("--k", type=int, default=5)
    kn.add_argument("--generalizar", action="store_true",
                    help="aplica idade→faixa e local→região antes de medir")
    kn.add_argument("--de-fasta", action="store_true",
                    help="lê cabeçalhos de um FASTA (pares chave=valor) em vez de JSONL")
    kn.add_argument("--suppress", help="grava JSONL só com os grupos >= k")
    kn.set_defaults(func=_cmd_kanon)

    ci = sub.add_parser("cifrar", help="cifra o arquivo inteiro (AES-256-GCM, em chunks)")
    ci.add_argument("--input", "-i", required=True)
    ci.add_argument("--output", "-o", required=True)
    ci.add_argument("--passphrase", help="senha do custodiante (Argon2id -> chave de 32 bytes)")
    ci.add_argument("--chunk-size", dest="chunk_size", type=int, default=1 << 20,
                    help="tamanho do bloco em claro, em bytes (padrão 1 MiB)")
    ci.add_argument("--manifest", "-m", help="JSONL de auditoria (hash chain)")
    ci.set_defaults(func=_cmd_cifrar)

    dc = sub.add_parser("decifrar", help="decifra um contêiner BGP1")
    dc.add_argument("--input", "-i", required=True)
    dc.add_argument("--output", "-o", required=True)
    dc.add_argument("--passphrase", help="senha do custodiante")
    dc.set_defaults(func=_cmd_decifrar)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

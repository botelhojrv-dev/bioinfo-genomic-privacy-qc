"""Controle de qualidade de sequências biológicas (FASTA/FASTQ).

Módulo de leitura em streaming e métricas básicas de QC. Deliberadamente
usa apenas a biblioteca padrão (gzip, statistics) para não criar
dependências no pipeline; Biopython fica disponível para validações
adicionais, mas não é exigido.

Métricas calculadas:
  - número de registros (reads ou contigs)
  - bases totais, comprimento médio, mínimo e máximo
  - conteúdo GC (%)
  - proporção de bases N (%)
  - Phred médio (somente FASTQ; FASTQ usa qualidade por base)
"""

from __future__ import annotations

import gzip
import json
import shutil
import statistics
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_PHRED_OFFSET = 33


@dataclass
class Record:
    """Um registro FASTA ou FASTQ."""

    id: str
    seq: str
    qual: str | None = None


def _open_text(path: str | Path) -> Iterator[str]:
    """Abre texto, transparente para .gz."""
    p = Path(path)
    opener = gzip.open if p.suffix == ".gz" else open
    with opener(p, "rt", encoding="utf-8") as fh:
        for line in fh:
            yield line.rstrip("\r\n")


def detect_format(path: str | Path) -> str:
    """Detecta 'fasta' ou 'fastq' pela primeira linha não vazia."""
    for line in _open_text(path):
        if not line.strip():
            continue
        if line.startswith(">"):
            return "fasta"
        if line.startswith("@"):
            return "fastq"
        raise ValueError(f"Formato não reconhecido: linha inicial {line[:20]!r}")
    raise ValueError("Arquivo vazio")


def iter_headers(path: str | Path) -> Iterator[str]:
    """Itera os cabeçalhos completos (sem o '>') de um FASTA.

    Diferente de iter_records(), preserva o texto inteiro do cabeçalho
    (não só o primeiro token) — é o que o `kanon --de-fasta` consome
    para extrair os pares chave=valor.
    """
    if detect_format(path) != "fasta":
        raise ValueError("iter_headers só suporta FASTA")
    for line in _open_text(path):
        if line.startswith(">"):
            yield line[1:].rstrip("\r\n")


def iter_records(path: str | Path) -> Iterator[Record]:
    """Itera registros FASTA/FASTQ em streaming."""
    fmt = detect_format(path)
    lines = (ln for ln in _open_text(path) if ln != "")

    if fmt == "fasta":
        header: str | None = None
        chunks: list[str] = []
        for line in lines:
            if line.startswith(">"):
                if header is not None:
                    yield Record(id=header, seq="".join(chunks))
                header = line[1:].split()[0] if line[1:].split() else ""
                chunks = []
            else:
                chunks.append(line.strip())
        if header is not None:
            yield Record(id=header, seq="".join(chunks))
        return

    # FASTQ: 4 linhas por registro (com possível wrapping no seq/qual — não suportado)
    buf: list[str] = []
    for line in lines:
        buf.append(line)
        if len(buf) == 4:
            if not buf[0].startswith("@"):
                raise ValueError(f"Registro FASTQ inválido: {buf[0]!r}")
            rid = buf[0][1:].split()[0] if buf[0][1:].split() else ""
            yield Record(id=rid, seq=buf[1].strip(), qual=buf[3].strip())
            buf = []
    if buf:
        raise ValueError("FASTQ truncado: registro incompleto no fim do arquivo")


def gc_fraction(seq: str) -> float:
    """Fração GC (0.0 a 1.0). Ignora bases ambíguas (N)."""
    seq = seq.upper()
    acgt = sum(seq.count(b) for b in "ACGT")
    if acgt == 0:
        return 0.0
    return sum(seq.count(b) for b in "GC") / acgt


def n_fraction(seq: str) -> float:
    if not seq:
        return 0.0
    return seq.upper().count("N") / len(seq)


def mean_phred(qual: str) -> float:
    """Phred médio a partir da string de qualidade (offset 33)."""
    if not qual:
        return 0.0
    return statistics.fmean(ord(c) - _PHRED_OFFSET for c in qual)


def qc_report(path: str | Path) -> dict:
    """Relatório resumido de qualidade de um arquivo FASTA/FASTQ."""
    fmt = detect_format(path)
    lengths: list[int] = []
    gc_vals: list[float] = []
    n_vals: list[float] = []
    phred_vals: list[float] = []
    n = 0

    for rec in iter_records(path):
        n += 1
        lengths.append(len(rec.seq))
        gc_vals.append(gc_fraction(rec.seq))
        n_vals.append(n_fraction(rec.seq))
        if rec.qual is not None:
            phred_vals.append(mean_phred(rec.qual))

    if n == 0:
        raise ValueError("Nenhum registro encontrado")

    report = {
        "formato": fmt,
        "registros": n,
        "bases_totais": sum(lengths),
        "comprimento_medio": statistics.fmean(lengths),
        "comprimento_min": min(lengths),
        "comprimento_max": max(lengths),
        "gc_pct": 100.0 * statistics.fmean(gc_vals),
        "n_pct": 100.0 * statistics.fmean(n_vals),
    }
    if phred_vals:
        report["phred_medio"] = statistics.fmean(phred_vals)
    return report


def qc_seqkit(path: str | Path) -> dict:
    """Métricas via `seqkit stats --json` (opcional; requer seqkit no PATH).

    Retorna o dicionário de `stats` do seqkit ou levanta FileNotFoundError
    se o binário não estiver disponível. Não é usado por qc_report().
    """
    exe = shutil.which("seqkit")
    if exe is None:
        raise FileNotFoundError("seqkit não encontrado no PATH")
    proc = subprocess.run(
        [exe, "stats", "--json", str(path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise ValueError(f"seqkit falhou: {proc.stderr.strip()[:200]}")
    dados = json.loads(proc.stdout)
    # seqkit devolve uma lista (uma entrada por arquivo)
    if isinstance(dados, list):
        dados = dados[0] if dados else {}
    return dados

import pytest

from qc_sequences import (
    detect_format,
    gc_fraction,
    iter_records,
    mean_phred,
    n_fraction,
    qc_report,
)

FASTA = ">seq1\nACGTACGT\n>seq2\nGGGGCCCC\n"
FASTQ = "@r1\nACGT\n+\nIIII\n@r2\nGGCC\n+\n!!!!\n"


def test_detect_format_fasta(tmp_path):
    p = tmp_path / "a.fa"
    p.write_text(FASTA)
    assert detect_format(p) == "fasta"


def test_detect_format_fastq(tmp_path):
    p = tmp_path / "a.fq"
    p.write_text(FASTQ)
    assert detect_format(p) == "fastq"


def test_detect_format_vazio(tmp_path):
    p = tmp_path / "vazio.fa"
    p.write_text("")
    with pytest.raises(ValueError):
        detect_format(p)


def test_gc_fraction():
    assert gc_fraction("GCGC") == 1.0
    assert gc_fraction("ATAT") == 0.0
    assert gc_fraction("ACGT") == 0.5
    assert gc_fraction("NNNN") == 0.0  # ambíguas ignoradas


def test_n_fraction():
    assert n_fraction("ACNG") == 0.25
    assert n_fraction("") == 0.0


def test_mean_phred():
    assert mean_phred("IIII") == 40.0  # 'I' = 73 - 33 = 40
    assert mean_phred("!!!!") == 0.0
    assert mean_phred("") == 0.0


def test_qc_report_fasta(tmp_path):
    p = tmp_path / "a.fa"
    p.write_text(FASTA)
    r = qc_report(p)
    assert r["formato"] == "fasta"
    assert r["registros"] == 2
    assert r["bases_totais"] == 16
    assert r["comprimento_medio"] == 8.0
    assert r["gc_pct"] == 75.0  # seq1 50% + seq2 100% (media dos registros)
    assert "phred_medio" not in r


def test_qc_report_fastq(tmp_path):
    p = tmp_path / "a.fq"
    p.write_text(FASTQ)
    r = qc_report(p)
    assert r["formato"] == "fastq"
    assert r["registros"] == 2
    assert r["phred_medio"] == pytest.approx(20.0)


def test_iter_records_fasta_multilinha(tmp_path):
    p = tmp_path / "a.fa"
    p.write_text(">s1 desc\nACGT\nACGT\n>s2\nTTTT\n")
    recs = list(iter_records(p))
    assert [r.id for r in recs] == ["s1", "s2"]
    assert recs[0].seq == "ACGTACGT"


def test_fastq_truncado(tmp_path):
    p = tmp_path / "a.fq"
    p.write_text("@r1\nACGT\n+\n")
    with pytest.raises(ValueError):
        list(iter_records(p))

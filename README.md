# bioinfo-genomic-privacy-qc

Controle de qualidade de sequências FASTA/FASTQ com **pseudonimização
criptográfica de identificadores e metadados** antes do compartilhamento
entre laboratórios.

Projeto independente — não faz parte do TCC `tcc-genetica-cripto`
(reaproveita padrões, não código).

## O que faz

1. **QC** (`src/qc_sequences.py`): lê FASTA/FASTQ (inclusive `.gz`) em
   streaming, detecta o formato e reporta registros, bases, comprimento,
   GC%, % de N e Phred médio (só FASTQ).
2. **Pseudonimização** (`src/privacy_masker.py`): HMAC-SHA-256 com
   *pepper* → `PSN_<16 hex>` por registro; remove pares `chave=valor`
   sensíveis do cabeçalho; `derive_pepper()` usa Argon2id (ou PBKDF2).
3. **Auditoria** (`src/manifest.py`): JSONL com hash encadeado de cada
   transformação (LGPD art. 37), verificável com `Manifest.verify()`.
4. **Generalização** (`src/generalizacao.py`): idade→faixa etária (0-4,
   5-9, …, 90+), local→macrorregião IBGE (Norte/Nordeste/Centro-Oeste/
   Sudeste/Sul) e verificação de **k-anonimato** sobre os
   quasi-identificadores (com supressão opcional dos grupos < k).
5. **CLI** (`src/cli.py`, `bioinfo-guardian`): `qc`, `mask` (já aplica a
   generalização) e `kanon`.

## O que NÃO faz

- Não anonimiza a sequência (o genoma contém o identificador).
- Não substitui `fastp`/`seqkit`/`MultiQC` — QC é didático/mínimo.
- Não guarda o mapeamento pseudônimo↔real (fica no lab de origem).

## Uso

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

```bash
# CLI
python src/cli.py qc   --input amostras.fasta --json
python src/cli.py mask --input in.fa --output out.fa \
    --passphrase 'senha' --salt 00112233445566778899aabbccddeeff \
    --manifest audit.jsonl
python src/cli.py kanon --input meta.jsonl --k 5 --generalizar --suppress ok.jsonl
python src/cli.py kanon --input in.fa --de-fasta --k 5 --generalizar   # direto do FASTA
```

```python
from qc_sequences import qc_report
from privacy_masker import derive_pepper, mask_fasta
from manifest import Manifest

print(qc_report("amostras.fasta"))
pepper = derive_pepper("minha-senha", b"salt-de-16-bytes")
stats = mask_fasta("entrada.fa", "saida.fa", pepper)
m = Manifest("audit.jsonl")
m.append("pseudonimizacao", algoritmo="HMAC-SHA-256", campos=stats["campos_removidos"])
```

## Estrutura

```
src/qc_sequences.py      QC FASTA/FASTQ
src/privacy_masker.py    pseudonimização + scrub de metadados
src/manifest.py          manifesto de auditoria (hash chain)
src/generalizacao.py     idade→faixa, local→região (IBGE), k-anonimato
src/cli.py               CLI bioinfo-guardian (qc / mask / kanon)
tests/                   63 testes com dados sintéticos
docs/LGPD_GDPR.md        mapeamento legal e limitações
```

## Roadmap

- [ ] Cifra do arquivo inteiro: AES-256-GCM / Crypt4GH (GA4GH)
- [ ] Seleção de conjunto mínimo de marcadores (23 STRs, indels)
- [x] Generalização de metadados (idade→faixa, local→região, k-anonimato)
- [x] CLI (`bioinfo-guardian mask --input ...`)
- [ ] Integração com `seqkit stats --json`

## Aviso

Este repositório usa **somente dados sintéticos**. Nunca commite FASTQ/FASTA
de pacientes ou dados identificáveis (LGPD art. 5º, II).

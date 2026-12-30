# Decisões de projeto — bioinfo-genomic-privacy-qc

Registro das decisões tomadas antes e durante a construção do esqueleto
(29/12/2026), para que o raciocínio não se perca. Serve também como
referência para a Fase 2 do TCC (`tcc-genetica-cripto`).

## 1. Objetivo e escopo

Ferramenta de **controle de qualidade** de sequências FASTA/FASTQ com
**pseudonimização criptográfica** de identificadores e metadados antes do
compartilhamento entre laboratórios, atendendo LGPD (art. 5º, II; 12; 13;
37; 46) e GDPR (art. 4(5); 9º; 32).

O escopo foi deliberadamente contido em **3 dias de trabalho** (29/12 a
03/01), porque em 04/01 começa a Fase 2 do TCC (23 STRs + indels + PQC).
Tudo o que não cabia nesse prazo foi para o roadmap.

## 2. Independência do TCC

Decisão: **dois projetos, dois diretórios, dois repositórios, dois ambientes**.

- Diretório irmão: `~/Projetos/bioinfo-genomic-privacy-qc/`
  (nunca dentro de `tcc-genetica-cripto/`).
- Repositório Git e remote próprios.
- `venv` próprio (`.venv/`); nada de `sys.path` apontando para o TCC.
- Dockerfile próprio (copiado como padrão do CKU, não compartilhado).
- Nenhum dado real compartilhado: só dados sintéticos nos testes.
- **Reaproveitamento de padrão, não de código**: a ideia (Argon2id + HMAC)
  herda do TCC, mas o código é independente; `argon2` vem do PyPI.

## 3. Decisões de design

### 3.1 Pseudonimizar, não "anonimizar"
A sequência em si não é anonimizada — o genoma contém o identificador
por construção (beacon attack, inferência por Y-STR, misturas).
O módulo protege *identificadores e metadados*. O README e o
`docs/LGPD_GDPR.md` dizem isso explicitamente.

### 3.2 HMAC-SHA-256 + pepper (não Argon2id) na pseudonimização
- Determinismo: mesma entrada + mesmo pepper => mesmo pseudônimo
  (`PSN_<16 hex>`), o que permite correlação entre laboratórios por quem
  detém a chave — exatamente o que a LGPD art. 13 define como
  pseudonimização.
- **Argon2id tem outro papel**: derivar o pepper de 32 bytes a partir de
  uma senha do custodiante (`derive_pepper`), com os mesmos parâmetros
  do TCC (t=3, m=64 MiB, p=1) — decidido na revisão do esqueleto.
- `requirements.txt` fixa `argon2-cffi>=23.1.0`. O fallback PBKDF2-HMAC
  (600k iterações) permanece como rede de segurança para quem rodar sem
  a dependência; se quisermos rigor total, remover o fallback depois.

### 3.3 Manifesto de auditoria (hash chain)
`src/manifest.py` grava JSONL com hash encadeado (cada linha referencia
o hash da anterior). Responde ao art. 37 da LGPD e permite `Manifest.verify()`
detectar alteração. ~40 linhas, custo desproporcionalmente baixo.

### 3.4 QC mínimo e didático
`qc_sequences.py` usa só biblioteca padrão (gzip, statistics) e cobre:
formato (FASTA/FASTQ), registros, bases, comprimento médio/min/max,
GC%, %N, Phred médio (só FASTQ — FASTA não tem qualidade).
Não substitui `fastp`/`seqkit`/`MultiQC`; a integração com
`seqkit stats --json` ficou no roadmap.
Decisão: `gc_pct` é a **média dos registros** (não ponderada por base) —
documentada no teste.

### 3.5 Estrutura escolhida (enxuta)
```
src/qc_sequences.py
src/privacy_masker.py
src/manifest.py
tests/test_qc.py
tests/test_masker.py
tests/test_manifest.py
docs/LGPD_GDPR.md
```
Descartados por ora (roadmap): `cifra.py` (AES-256-GCM/Crypt4GH),
`THREAT_MODEL.md` separado, CLI.

### 3.5.1 Generalização (30/12)
- Idade → faixa de 5 anos (`FAIXA_LARGURA = 5`), com teto `90+`
  (`FAIXA_TETO = 90`, inspirado no HIPAA Safe Harbor).
- Local → macrorregião IBGE (Norte/Nordeste/Centro-Oeste/Sudeste/Sul);
  aceita UF, nome de estado, capital, texto livre com a UF embutida.
  Não reconhecido → `ND` (nunca devolve o valor original).
- k-anonimato é verificado sobre os quasi-identificadores já
  generalizados (`faixa_etaria`, `regiao`); k mínimo = 2; violações
  podem ser suprimidas (`suprimir_grupos_menores`).
- `mask_fasta` passou a generalizar por padrão (`generalizar=True`);
  `generalizar=False` mantém o comportamento antigo (só scrub).

### 3.5.2 CLI (30/12)
`bioinfo-guardian` com subcomandos `qc`, `mask`, `kanon`.
- `mask`: pepper via `--pepper-hex` (pronto) ou `--passphrase` +
  `--salt` (hex, 16 bytes) → Argon2id; `--manifest` grava a entrada
  `pseudonimizacao` no hash chain.
- `kanon`: lê JSONL de metadados, mede k sobre `--campos` (padrão:
  todos), `--generalizar` aplica a generalização antes, `--suppress`
  grava só os grupos >= k. Exit code 0 se atendido, 2 se violado, 1 erro.
- `kanon --de-fasta` (30/12): lê os pares chave=valor dos cabeçalhos de
  um FASTA (via `qc_sequences.iter_headers`, que preserva o cabeçalho
  completo) em vez de JSONL — fecha o fluxo QC → mask → k sem conversão
  manual. Cabeçalho sem pares vira `{}` e cai no grupo `None`, contando
  como violação.

### 3.5.3 Cifra (30/12)
- Contêiner próprio **BGP1**: `magic(4) | versão(1) | salt(16) | nonce_pref(8) | chunk_size(4)`,
  seguido de chunks `ciphertext || tag(16)`.
- **AES-256-GCM em chunks** de 1 MiB (streaming); nonce = `nonce_pref || contador(4)`;
  AAD de cada chunk = cabeçalho inteiro || contador || flag_final.
  Alterar metadados, reordenar, truncar ou anexar blocos invalida a autenticação.
- Chave de 32 bytes via Argon2id (t=3, m=64 MiB, p=1) + salt do cabeçalho
  (`cifra.derive_chave`; fallback PBKDF2-HMAC 600k).
- NÃO é Crypt4GH: interoperar (X25519 + ChaCha20-Poly1305) fica no roadmap.
- CLI: `cifrar` (com `--chunk-size`, `--manifest`) e `decifrar`.

### 3.5.4 Miúdos (30/12)
- `biopython` removido do `requirements.txt` (nunca importado).
- `.dockerignore` criado (evita copiar `.venv/` e `.git/` na imagem).
- `qc_seqkit()` + `qc --seqkit`: usa `seqkit stats --json` se o binário existir;
  teste pulado (skip) quando não há seqkit — CI continua verde.
- `docker build` validado: imagem `bioinfo-privacy:latest` (235 MB), 68 testes + 1 skip dentro.

### 3.6 Nome
Mantido `bioinfo-genomic-privacy-qc` (descritivo, fácil de achar).
A alternativa lúdica "Bifröst" ficou como sugestão registrada.

### 3.7 Licença
MIT, Copyright (c) 2026 José Ricardo Vega Botelho.

## 4. Roadmap (próximos passos)

- [x] Cifra do arquivo inteiro: AES-256-GCM (contêiner BGP1) — Crypt4GH no roadmap
- [ ] Seleção de conjunto mínimo de marcadores (23 STRs, indels)
- [x] Generalização de metadados (idade→faixa, local→região, k-anonimato)
- [x] CLI (`bioinfo-guardian mask --input ...`)
- [x] Integração com `seqkit stats --json`
- [x] Auditar se `biopython` é realmente usado (ou remover do requirements)
- [x] Rodar `docker build -t bioinfo-privacy .` uma vez para validar a imagem
- [ ] CI (GitHub Actions) rodando pytest a cada push

## 5. Estado em 29/12/2026

- 21 testes passando (`.venv/bin/python -m pytest -q`).
- Argon2id ativo no venv: argon2-cffi 25.1.0; pepper de 32 bytes.
- Repositório público: https://github.com/botelhojrv-dev/bioinfo-genomic-privacy-qc
- Commits: `2104298` (esqueleto), `daea493` (LICENSE + Argon2id).
- Topics: bioinformatics, genomics, privacy, lgpd, gdpr, cryptography,
  argon2, pseudonymization, fasta, fastq, data-protection, python.

## 6. Referências normativas

- LGPD: Lei nº 13.709/2018 — arts. 5º II, 12, 13, 37, 46.
- GDPR: Regulamento (UE) 2016/679 — arts. 4(5), 9º, 32.
- GA4GH Crypt4GH (roadmap).
- Alerta NSA/CISA/ONCD (02/12/2026) e IN ITI nº 35 (PQC na ICP-Brasil) —
  contexto de motivação para a linha de pesquisa.

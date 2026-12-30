# Próxima sessão — estado e continuidade

Atualizado em 29/12/2026 (fim de sessão).

## Onde paramos

Esqueleto do projeto **pronto, testado e publicado**:

- 3 módulos funcionando: `qc_sequences.py`, `privacy_masker.py`, `manifest.py`
- 21 testes passando; CI (GitHub Actions) verde no commit `f32b470`
- Licença MIT, README, `docs/LGPD_GDPR.md`, `docs/DECISOES.md`
- Topics configurados; repositório público
- **Nada do roadmap foi implementado ainda — só o esqueleto.**

## Feito em 30/12

1. **Generalização de metadados** (`src/generalizacao.py`) — idade→faixa
   (0-4 … 90+), local→macrorregião IBGE, k-anonimato (`k_anonimato`,
   `suprimir_grupos_menores`), `generalizar_header` para cabeçalhos
   FASTA e `generalizar_registro` para metadados em dict.
2. **CLI** (`src/cli.py`, `bioinfo-guardian`) — subcomandos `qc`,
   `mask` (já generaliza por padrão; `generalizar=False` restaura o
   scrub antigo) e `kanon` (com `--generalizar` e `--suppress`).
3. `mask_fasta` ganhou o parâmetro `generalizar: bool = True`.

Da mesma sessão (30/12, tarde):

3. **Cifra** (`src/cifra.py`) — AES-256-GCM em chunks, contêiner BGP1,
   AAD amarrando cabeçalho+ordem; CLI `cifrar`/`decifrar`.
4. Miúdos: `biopython` removido, `.dockerignore`, `qc_seqkit()` +
   `qc --seqkit`, `docker build` validado (235 MB, 68 testes + 1 skip).
5. Testes: **83 passando + 1 skip** (sem seqkit neste ambiente).

## Próximo

- [ ] **Crypt4GH** (X25519 + ChaCha20-Poly1305, GA4GH) — interoperabilidade
- [ ] CI: verificar se o skip do seqkit aparece no GitHub Actions
- [ ] `README`: screenshot da CLI (agora com 5 subcomandos)

## Roadmap completo (caixas em aberto)

- [ ] Cifra do arquivo inteiro: AES-256-GCM / Crypt4GH (GA4GH)
- [ ] Seleção de conjunto mínimo de marcadores (23 STRs, indels)
- [x] Generalização de metadados (idade→faixa, local→região, k-anonimato)
- [x] CLI (`bioinfo-guardian mask --input ...`)
- [ ] Integração com `seqkit stats --json`
- [ ] Auditar se `biopython` é realmente usado (ou remover do requirements)
- [ ] Rodar `docker build -t bioinfo-privacy .` uma vez para validar a imagem
- [x] CI (GitHub Actions) rodando pytest a cada push

## Calendário

- **30/12 a 03/01**: continuar o bioinfo-genomic-privacy-qc (itens acima)
- **04/01/2027**: início da Fase 2 do TCC — 23 STRs + indels + PQC
  (projeto separado: `~/Projetos/tcc-genetica-cripto/`)

## Contexto que não pode se perder

- Projeto **independente** do TCC: diretório, repo, venv e Docker próprios.
  Reaproveitamento de padrão, não de código.
- Decisões de design completas em `docs/DECISOES.md`
  (HMAC-SHA-256 + pepper na pseudonimização; Argon2id deriva o pepper;
  manifest com hash chain; `gc_pct` = média dos registros).
- Repositório: https://github.com/botelhojrv-dev/bioinfo-genomic-privacy-qc
- Token do GitHub com escopo `workflow` (foi necessário para o CI).

## Como retomar

```bash
cd ~/Projetos/bioinfo-genomic-privacy-qc
git log --oneline -5
.venv/bin/python -m pytest -q
```

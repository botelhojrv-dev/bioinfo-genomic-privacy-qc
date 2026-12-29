# Mapeamento legal — LGPD e GDPR

Dado genético é **dado pessoal sensível** (LGPD art. 5º, II; GDPR art. 9º).
Este documento resume o que o pipeline atende e o que **não** atende.

## LGPD (Lei 13.709/2018)

| Artigo | Exigência | Como o pipeline responde |
|---|---|---|
| art. 5º, II | dado genético é sensível | trata identificadores e metadados como sensíveis; nunca os expõe |
| art. 12 | anonimização só descaracteriza se irreversível por meios razoáveis | o projeto **pseudonimiza** (art. 13), não promete anonimização |
| art. 13 | pseudonimização | HMAC-SHA-256 com *pepper* do custodiante; mapeamento fica no laboratório de origem |
| art. 37 | registro de operações de tratamento | `manifest.py` grava JSONL com hash encadeado de cada transformação |
| art. 46 | medidas de segurança | segredo (pepper) separado do dado; nenhum dado real no repositório |

## GDPR (Regulamento UE 2016/679)

| Artigo | Exigência | Como responde |
|---|---|---|
| art. 4(5) | pseudonimização | idem art. 13 LGPD |
| art. 9º | categoria especial (genético) | princípio de minimização de metadados |
| art. 32 | segurança do tratamento | HMAC com segredo, manifesto auditável |

## Limitações explícitas (threat model resumido)

- A **sequência não é anonimizada**. O genoma contém o identificador
  (ataques de *beacon*, inferência por Y-STR, misturas de amostras).
- O pepper é o ponto único de confiança: quem o tiver correlaciona pseudônimos.
- O `scrub` de cabeçalho é baseado em lista de chaves; metadado em texto
  livre fora do padrão `chave=valor` não é capturado — daí a whitelist no README.
- Nenhum dado real de paciente deve entrar no repositório; só sintético.

## Referências normativas

- LGPD: Lei nº 13.709/2018 (arts. 5º II, 12, 13, 37, 46).
- GDPR: Regulamento (UE) 2016/679 (arts. 4(5), 9º, 32).
- GA4GH: *Crypt4GH* (roadmap — cifra do arquivo inteiro).

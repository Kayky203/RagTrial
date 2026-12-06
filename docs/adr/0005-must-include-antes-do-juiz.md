# ADR-0005: Checagem determinística `must_include` antes do juiz

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

Fatos críticos como datas, nomes e números são fáceis de verificar deterministicamente. Delegar essa verificação ao juiz LLM introduz custo de API, não-determinismo e dependência do humor do modelo. Além disso, a mesma frase pode aparecer de formas diferentes ("03/2025" vs "março de 2025") — um match literal rejeita variantes semanticamente corretas.

## Decisão

Cada caso do dataset pode ter um campo `must_include: list[str | list[str]]`:

- **String:** o valor deve aparecer na resposta (match case/acento-insensitivo com normalização NFKD).
- **Lista de strings:** qualquer uma das alternativas satisfaz o critério (any-of).

A verificação ocorre antes da chamada ao juiz. Se algum item falhar, `correctness` é marcado como `False` deterministicamente e `faithfulness`/`relevance` ficam `null` (não avaliados — não é uma falha nesses critérios). A chamada ao juiz é pulada.

Formato do campo: introduzido na versão `v3` do dataset; `dataset_version` é registrado em `RunConfig`.

## Alternativas consideradas

- **Delegar ao juiz:** mais lento, custa quota, não-determinístico. Run-006 gerou falso negativo em f06 porque o juiz ora aprovava, ora reprovava "março de 2025".
- **Match por regex:** mais poderoso do que necessário; dificulta leitura e manutenção do dataset.
- **Ampliar `expected` para todas as variantes:** redundante, frágil e não resolve o problema de forma.
- **Remover `must_include` de casos com datas:** perde verificação determinística para fatos críticos.

## Consequências

### Ganhos
- Verificação de fatos críticos sem custo de API.
- Determinístico: o mesmo dataset gera o mesmo veredicto.
- Any-of aceita variações de forma ("03/2025" ou "março de 2025") sem relaxar o rigor.
- Fidelidade e relevância ficam `null` (não `false`) quando só a corretude falhou — evita penalizar o critério errado.

### Perdas
- `must_include` aumenta a carga de manutenção do dataset: cada item precisa cobrir variantes de forma.
- Match substring pode ter falsos positivos se a string esperada aparecer em um contexto errado.

## Evidências

- Implementação: `evals/dataset.py` (`normalize`, verificação de `must_include_missing`), `evals/run.py`.
- Schema: `backend/app/schemas.py` — `Case.must_include_missing: list[str | list[str]]`.
- Dataset: `evals/datasets/kayky.jsonl` — casos `f06` (datas) e outros com `must_include`.
- Commit: `feat(evals): must_include aceita alternativas (dataset v3)` (2026-12-01).
- Regressão que motivou: run-006, caso f06 — falso negativo por formato de data.

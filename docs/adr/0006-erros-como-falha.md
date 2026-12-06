# ADR-0006: Erros de pipeline contam como falha nas taxas de aprovação

- **Status:** Substituída por [ADR-0007](0007-erros-nao-sao-falha.md)
- **Data:** 2026-12-01

## Contexto

O runner de evals pode encontrar erros de infraestrutura durante uma execução: cota diária esgotada, timeout, bug no pipeline. Esses casos não têm veredito — o juiz não foi chamado. A questão é: como contabilizá-los na taxa de aprovação?

## Decisão (original)

Casos com erro eram contados como falha no denominador da taxa de aprovação. A lógica era: "um eval não pode parecer melhor quando o pipeline falha". `n_errors` era reportado separadamente.

## Por que foi substituída

Na prática, a cota gratuita do Gemini esgota no meio de uma execução. Um run que completou 15/26 casos com 15 aprovações aparecia com taxa de 15/26 ≈ 58% — como se 11 respostas fossem ruins, quando na verdade eram 11 casos sem veredito. Isso mascarava a qualidade real e tornava impossível comparar runs com números de erros diferentes.

A decisão foi substituída pela [ADR-0007](0007-erros-nao-sao-falha.md): erros são excluídos do denominador e reportados em `n_errors`; `--resume` converte erros em vereditos.

## Evidências

- Discussão em `docs/historico-de-decisoes.md` — seção "Erros são not failures (supersedes...)".

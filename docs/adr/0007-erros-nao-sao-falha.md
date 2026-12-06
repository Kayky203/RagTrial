# ADR-0007: Erros de pipeline não contam como falha nas taxas de aprovação

- **Status:** Aceita (substitui [ADR-0006](0006-erros-como-falha.md))
- **Data:** 2026-12-01

## Contexto

Um erro de pipeline (cota diária esgotada, timeout, bug) significa "sem veredito", não "resposta ruim". A versão anterior ([ADR-0006](0006-erros-como-falha.md)) contava erros como falha, o que misturava problemas de infraestrutura com problemas de qualidade e tornava impossível comparar runs com números de erros diferentes.

## Decisão

O schema de resultados distingue três contagens:

- `n_cases`: total de casos no dataset.
- `n_errors`: casos sem veredito (cota esgotada, bug no runner ou no juiz).
- `n_judged`: `n_cases - n_errors`; denominador das taxas de aprovação.

As taxas de aprovação (`correctness`, `faithfulness`, `relevance`, `refusal_ok`) são calculadas apenas sobre `n_judged`. Erros aparecem em `n_errors` e ficam visíveis no dashboard — não são escondidos.

O comando `evals/run.py --resume <nome>` reexecuta apenas os casos com erro, mantendo os já julgados intactos. Se a configuração mudou (modelo, prompt), o resume é recusado.

## Alternativas consideradas

- **Erros como falha (ADR-0006):** mistura infraestrutura com qualidade; runs com cota esgotada pareciam piores sem motivo.
- **Excluir silenciosamente:** taxa de aprovação inflada; run incompleto parece completo.

## Consequências

### Ganhos
- Taxa de aprovação reflete qualidade das respostas, não disponibilidade do serviço.
- `--resume` permite completar um run ao longo de dias com cota gratuita.
- `n_errors` explícito: runs incompletos são identificáveis.

### Perdas
- Um run com muitos erros e poucos julgados pode ter taxa de aprovação enganosamente alta por amostra pequena — `n_judged` deve ser verificado ao interpretar métricas.

## Evidências

- Schema: `backend/app/schemas.py` — `Stats.n_cases`, `Stats.n_errors`, `Stats.n_judged`.
- Implementação: `evals/run.py` — flag `--resume`; `backend/app/schemas.py::stats()`.
- Histórico: `docs/historico-de-decisoes.md` — seção "Erros são not failures".

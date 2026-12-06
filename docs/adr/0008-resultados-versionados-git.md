# ADR-0008: Resultados JSON versionados no repositório

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

Os runs de eval geram arquivos JSON em `evals/results/<corpus_id>/`. Por padrão, esses arquivos seriam adicionados ao `.gitignore` como saída gerada. Mas os resultados são a evidência primária do projeto: qual modelo, qual prompt e qual `top_k` produziram qual taxa de acerto.

## Decisão

Os arquivos `evals/results/kayky/` e `evals/results/empresa/` são rastreados pelo git. O `.gitignore` não ignora mais esse diretório (exceção explícita). Outros corpora ainda são ignorados por padrão (`evals/results/*/` exceto `kayky/` e `empresa/`).

O arquivo `evals/results/sample.json` é um fixture de teste — também versionado. Ele é gerado pelo pipeline Python e usado pela vitest para verificar que `metrics.ts` e `schemas.py::summarize()` produzem o mesmo resultado.

## Alternativas consideradas

- **Resultados fora do git, copiados manualmente:** dificulta reprodução; quem clona o projeto não consegue abrir o dashboard estático.
- **DVC / S3:** dependência extra desnecessária para arquivos de texto de dezenas de KB que mudam raramente.
- **Apenas o `index.json` versionado:** perde os detalhes por caso; não permite re-executar `compare.py` nem re-renderizar o drawer do case detail.

## Consequências

### Ganhos
- Dashboard funciona imediatamente após `git clone` + `npm run sync-data`.
- Histórico de runs é parte do repositório: rastreável via `git log`.
- `sample.json` garante que TS e Python concordam a cada `npm test`.

### Perdas
- Runs grandes (muitos casos, muitas runs) podem engordar o repositório ao longo do tempo.
- Resultado de um run incorreto vai para o git; requer um novo run para corrigir, não edição direta.

## Evidências

- `.gitignore`: entrada `evals/results/*/` com exceções para corpora rastreados.
- Dashboard: `frontend/scripts/sync-data.mjs` — copia `evals/results/<id>/` para `public/data/<id>/`.
- Commit: `chore(results): versiona resultados de evals no repositório` (2026-12-01).
- Fixture: `evals/results/sample.json` — usado por `frontend/src/lib/metrics.test.ts`.

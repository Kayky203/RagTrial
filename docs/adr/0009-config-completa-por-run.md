# ADR-0009: Configuração completa por run + `corpus_hash`

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

Para que dois runs sejam comparáveis, é necessário saber exatamente quais parâmetros foram usados em cada um: modelo, prompt, `top_k`, estratégia de chunking e corpus. Sem essa informação, uma diferença de taxa de aprovação pode vir de uma mudança de parâmetro esquecida, não de uma melhoria real.

## Decisão

Cada run armazena um `RunConfig` completo:

```
answer_model, judge_model, prompt_version, judge_prompt_version,
chunk_strategy, chunk_size, top_k, corpus_id, corpus_hash,
pdf_extract_mode, dataset_version
```

O `corpus_hash` é um SHA-256[:16] calculado sobre o conteúdo das fontes + estratégia de chunking (+ `pdf_extract_mode` quando há PDFs). Muda automaticamente ao adicionar ou editar um arquivo de fonte. `evals/compare.py` emite aviso visível quando os hashes diferem entre dois runs comparados.

`dataset_version` (string) identifica a versão do schema do dataset usada no run.

Nomes de modelo vêm apenas de variáveis de ambiente (`ANSWER_MODEL`, `JUDGE_MODEL`) — nunca hardcoded.

## Alternativas consideradas

- **Registrar apenas os campos que mudaram entre runs:** requer rastrear o "estado anterior", é frágil e dificulta a leitura de um run isolado.
- **Hash do índice em memória:** calculado de forma preguiçosa, não disponível no momento de salvar o run; seria preciso forçar a construção do índice antes de gravar.
- **`corpus_hash` em campo separado fora de `RunConfig`:** dificulta leitura no dashboard e exportação para `index.json`.

## Consequências

### Ganhos
- Um run é autocontido: todos os parâmetros para reproduzi-lo estão no JSON.
- `compare.py` detecta automaticamente mudanças de corpus e alerta o analista.
- `--resume` verifica que os campos derivados de env (modelos, rubrica) não mudaram — impede mistura de modelos em um mesmo run.

### Perdas
- `corpus_hash` depende do conteúdo do disco no momento do run; um arquivo editado sem um novo run produz hash desatualizado no run antigo (comportamento esperado — o run antigo é histórico).
- Runs muito antigos (antes de `corpus_hash`) carregam `corpus_hash=""` e não disparam o aviso de hash diferente no compare.

## Evidências

- Schema: `backend/app/schemas.py` — `RunConfig`.
- Implementação: `backend/app/rag.py::corpus_hash()`, `evals/run.py::execute()`.
- Compare: `evals/compare.py` — verificação de `corpus_hash` e `corpus_id`.
- Commit: `feat(corpus): projetos.md, corpus_hash em RunConfig...` (2026-12-01).

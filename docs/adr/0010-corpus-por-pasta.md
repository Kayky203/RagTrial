# ADR-0010: Um corpus por pasta com `corpus.json` e `{{subject}}`

- **Status:** Aceita
- **Data:** 2026-12-05

## Contexto

O projeto nasceu com um único corpus (kayky), com fontes em `backend/data/sources/` e dataset em `evals/datasets/kayky.jsonl`. Adicionar um segundo corpus (empresa) exigiria ou duplicar lógica ou criar uma abstração. A solução deve isolar completamente índice, dataset e resultados por corpus sem quebrar compatibilidade com runs existentes.

## Decisão

Cada corpus é uma pasta em `backend/data/<corpus_id>/` com dois elementos obrigatórios:

- `corpus.json`: metadados (`id`, `name`, `description`, `subject`, `suggested_questions`; `no_answer` opcional).
- `sources/`: arquivos `.md` e/ou `.pdf` que formam o corpus.

A API descobre os corpora disponíveis listando `backend/data/` e verificando a presença de `corpus.json` — adicionar um corpus não exige alteração de código.

Os prompts usam `{{subject}}` como único placeholder de nome do corpus. O campo `subject` em `corpus.json` alimenta esse placeholder. `no_answer` define a frase de recusa; se omitido, é gerado automaticamente a partir de `subject`.

`RunConfig.corpus_id` (padrão `"kayky"`) garante retrocompatibilidade: runs antigos sem `corpus_id` no JSON são carregados com `corpus_id="kayky"` pelo valor default do pydantic.

A CLI (`evals/run.py`, `evals/compare.py`, `evals/validate_dataset.py`) aceita `--corpus <id>` com padrão `kayky`.

## Alternativas consideradas

- **Corpus como variável de ambiente:** não permite múltiplos corpora simultâneos na mesma instância da API; config invisível no JSON do run.
- **Corpus como subdiretório dentro de `sources/`:** mistura arquivos de corpora distintos; dificulta `glob("*.md")` e `glob("*.pdf")`.
- **Script de migração separado:** pydantic default torna a migração transparente no load — sem código extra.
- **Um arquivo de prompt por corpus:** `{{subject}}` resolve sem proliferação de arquivos.

## Consequências

### Ganhos
- Adicionar um corpus = criar uma pasta; zero alteração de código.
- Isolamento total: índice, dataset e resultados em pastas separadas por `corpus_id`.
- `GET /corpora` lista todos os corpora disponíveis com metadados para o frontend.
- Retrocompatibilidade: runs kayky anteriores carregam sem migração.

### Perdas
- `corpus.json` é um arquivo extra por corpus a manter.
- O campo `subject` precisa ser escrito com cuidado — frases nominais como "a Vitta Distribuidora" funcionam gramaticalmente nos prompts; nomes próprios simples como "Kayky Souza" também.

## Evidências

- Estrutura: `backend/data/kayky/`, `backend/data/empresa/` (cada uma com `corpus.json` e `sources/`).
- Implementação: `backend/app/config.py::get_corpora()`, `get_corpus_meta()`.
- API: `backend/app/main.py` — endpoint `GET /corpora`.
- Commits: `refactor: abstração de corpus (kayky como corpus padrão)` (2026-12-05); `refactor: prompts agnósticos ao corpus ({{subject}})` (2026-12-05).

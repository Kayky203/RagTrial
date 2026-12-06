# Registros de Decisão de Arquitetura (ADRs)

Um ADR documenta uma decisão técnica significativa: o contexto que a motivou, o que foi decidido, as alternativas descartadas e as consequências. Serve de memória para quem entra no projeto e de base para revisar ou substituir a decisão no futuro.

## Índice

| Nº | Título | Status |
| :--- | :--- | :--- |
| [0001](0001-indice-em-memoria.md) | Índice em memória, sem banco vetorial | Aceita |
| [0002](0002-chunking-secao-cabecalho.md) | Chunking por seção e por cabeçalho `##` | Aceita |
| [0003](0003-prompts-versionados-imutaveis.md) | Prompts de resposta e rubrica versionados e imutáveis | Aceita |
| [0004](0004-juiz-llm-binario.md) | Juiz LLM binário por critério | Aceita |
| [0005](0005-must-include-antes-do-juiz.md) | Checagem determinística `must_include` antes do juiz | Aceita |
| [0006](0006-erros-como-falha.md) | Erros de pipeline contam como falha | Substituída por 0007 |
| [0007](0007-erros-nao-sao-falha.md) | Erros de pipeline não contam como falha | Aceita |
| [0008](0008-resultados-versionados-git.md) | Resultados JSON versionados no repositório | Aceita |
| [0009](0009-config-completa-por-run.md) | Configuração completa por run + `corpus_hash` | Aceita |
| [0010](0010-corpus-por-pasta.md) | Um corpus por pasta com `corpus.json` e `{{subject}}` | Aceita |
| [0011](0011-ingestao-pdf-pypdf-layout.md) | Ingestão de PDF com pypdf em modo layout | Aceita |
| [0012](0012-painel-estatico-modo-demo.md) | Painel estático com modo demo | Aceita |
| [0013](0013-top-k-8.md) | `top_k=8` como padrão do sistema | Substituída por 0014 |
| [0014](0014-top-k-12.md) | `top_k=12` como padrão do sistema | Aceita |

## Como adicionar um ADR

1. Nomeie o arquivo `NNNN-slug-em-kebab.md` com o próximo número sequencial.
2. Use o template: **Status / Data / Contexto / Decisão / Alternativas consideradas / Consequências / Evidências**.
3. Se a nova ADR substitui uma anterior, atualize o Status da antiga para `Substituída por ADR-NNNN` e adicione o link.
4. Registre a entrada na tabela acima.

# ADR-0015: Idioma da resposta via prompt, sem detecção em código

- **Status:** Aceita
- **Data:** 2026-12-08

## Contexto

O RAG responde perguntas em dois corpora (kayky e empresa). Usuários podem perguntar em inglês;
o prompt antigo (`answer_v2`) instruía responder sempre em português. O objetivo é suportar
perguntas inteiramente em inglês recebendo resposta em inglês, sem introduzir dependências nem
lógica de roteamento no backend.

## Decisão

Criar `answer_v4.md` (baseado em `answer_v2`) acrescentando uma regra de idioma via instrução no
system prompt: "responda no idioma da pergunta — inteiramente em inglês → inglês; caso contrário
→ português (pt-BR); a recusa também segue o idioma da pergunta."

Nenhuma detecção de idioma ocorre no backend antes de chamar o LLM. A inferência do idioma fica
inteiramente a cargo do modelo, que é capaz disso de forma robusta.

Para validação nos evals, `DatasetCase` ganha o campo opcional `expected_lang: "en" | "pt"`. O
runner aplica uma heurística determinística de stopwords (sem dependências extras) para detectar
o idioma da resposta gerada; idioma errado é registrado como falha de `correctness`, idêntico ao
caminho de `must_include`.

`answer_v2` permanece o default do sistema. `answer_v4` é selecionável via `--prompt-version
answer_v4`.

## Alternativas consideradas

- **Detecção de idioma no código antes do LLM (langdetect, fasttext):** adicionaria dependência
  e ponto de falha; a detecção pré-LLM não resolve o problema — só o prompt instrui o modelo
  a responder no idioma correto.
- **Prompt separado por idioma (`answer_v4_en.md`):** proliferação de arquivos; duplica regras
  comuns; um único template por versão é mais fácil de auditar.
- **Alterar `answer_v2.md`:** viola a imutabilidade de versões de prompt (ADR-0003); invalida
  comparações com runs anteriores.
- **Campo obrigatório `expected_lang` em todos os casos:** forçaria migração retroativa sem ganho;
  casos sem o campo simplesmente não passam pela checagem de idioma.

## Consequências

### Ganhos
- Suporte a EN sem nova dependência e sem lógica de roteamento no backend.
- Validação determinística de idioma nos evals: falha visível, sem chamar o juiz.
- Dataset v4 inclui casos EN para kayky e empresa, cobrindo fact, synthesis e no_answer.

### Perdas
- A checagem de idioma é sobre a resposta gerada (não a pergunta): se o modelo ignora a instrução,
  a falha aparece como `correctness=false` mas o motivo fica no campo `reason`.
- O suporte a EN só é transparente ao usuário quando o default do sistema é uma versão com
  a regra de idioma. Atualizado: `rag_prompt_version = "answer_v7"` a partir do branch
  `feat/padrao-v6` — o chat agora responde em EN por padrão sem configuração extra.
- `answer_v6` introduziu a regra de contrato diretamente no prompt compartilhado, o que degradou
  kayky em run-012 (regra de domínio irrelevante confundiu o modelo). `answer_v7` move as regras
  específicas de corpus para `corpus.json` via `{{regras_do_corpus}}`; a equivalência com v5/v6
  por corpus é provada por teste automatizado.

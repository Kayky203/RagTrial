# ADR-0004: Juiz LLM binário por critério

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

Para avaliar as respostas do pipeline RAG em escala, é necessário um método automático de julgamento. A avaliação humana de cada caso é inviável para iterar rapidamente. As métricas devem ser comparáveis entre runs.

## Decisão

O juiz é um LLM (configurado via `JUDGE_MODEL`) que recebe o caso como JSON e retorna um objeto JSON com quatro critérios booleanos:

- `correctness`: a resposta está factualmente correta em relação ao `expected`?
- `faithfulness`: a resposta se baseia apenas no contexto recuperado, sem inventar fatos?
- `relevance`: a resposta é relevante para a pergunta?
- `refusal_ok`: para casos `no_answer`, a recusa foi apropriada?

A rubrica é o system prompt (`judge_v1.md`). O caso (pergunta, expected, resposta, contextos, categoria) é enviado como mensagem do usuário em JSON. `json_mode=True` força output JSON válido. A resposta é validada pelo pydantic (`JudgeOutput`); se inválida, o juiz é chamado uma segunda vez com o erro como feedback (o prompt modificado contorna o cache do output inválido).

`refusal_ok` é forçado a `null` em código para categorias que não são `no_answer`, independentemente do que o modelo retornar.

## Alternativas consideradas

- **Escores Likert (1–5) com threshold:** mais ruidosos entre runs; o threshold é arbitrário. Binário é mais consistente e agrega diretamente em taxa de aprovação.
- **Critério único (score global):** perde a granularidade — uma resposta pode ser correta mas infiel; o critério composto esconde qual dimensão falhou.
- **LLM-juiz via HTTP (endpoint separado):** adicionaria latência de rede e um segundo processo para o runner.

## Consequências

### Ganhos
- Taxa de aprovação por critério é diretamente interpretável.
- Cada critério pode revelar problemas diferentes (fidelidade cai quando o corpus muda, relevância cai com prompts ruins).
- `refusal_ok` nulo para categorias não-`no_answer` é invariante garantido em código, não por confiança no modelo.

### Perdas
- Julgamento binário pode ser muito estrito para respostas "parcialmente corretas".
- Concordância com avaliador humano não foi medida sistematicamente (ver limitações no README).
- Uma categoria sem nenhum caso aplicável retorna `pass_rate=null`, não 0 — requer atenção ao interpretar o dashboard.

## Evidências

- Implementação: `backend/app/judge.py`.
- Schema: `backend/app/schemas.py` — `Judge`, `PassRate`, `Stats`.
- Rubrica: `backend/app/prompts/judge_v1.md`.
- Testes: `backend/tests/test_judge.py`.

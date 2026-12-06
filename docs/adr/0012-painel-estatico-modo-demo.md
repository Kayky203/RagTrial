# ADR-0012: Painel estático com modo demo

- **Status:** Aceita
- **Data:** 2026-12-01

## Contexto

O painel de evals e o chat precisam funcionar como portfólio publicável (GitHub Pages, sem servidor). Sem um backend ativo, o chat mostraria uma tela em branco com erro. Os resultados de evals são arquivos JSON em disco — não precisam de um servidor para serem exibidos.

## Decisão

**Painel de evals:** estático. `npm run sync-data` copia `evals/results/<id>/` para `frontend/public/data/<id>/` (gitignored). O app busca URLs relativas em `public/data/`. Deploy no GitHub Pages via `vite build` com `base: process.env.VITE_BASE ?? './'`.

**Chat (modo demo):** ao abrir a view Chat, o frontend chama `GET /health`. Se indisponível (timeout ou erro), serve as respostas de `demo-chat.json` — gerado por `sync-data.mjs` a partir do último run de evals. O banner "modo demo" fica visível. Se o backend estiver disponível, o modo demo é desligado automaticamente.

**Chat (modo ao vivo):** `VITE_API_URL=http://localhost:8000` em `frontend/.env.live`; ativado por `vite --mode live` (`npm run dev:live` ou `make frontend`).

## Alternativas consideradas

- **Servir resultados pelo FastAPI:** exige um servidor para uma view read-only; incompatível com deploy em Pages.
- **Importar JSON no bundle Vite:** rebuild por run, engorda o bundle; mudança de dados exige rebuild.
- **Hard-coding de Q&A de demonstração:** inventaria conteúdo; respostas não representariam o pipeline real.
- **Desabilitar o chat quando não há servidor:** inútil como portfólio — o visitante não veria nada.

## Consequências

### Ganhos
- Deploy zero-config em GitHub Pages com `npm run build`.
- Demo mostra respostas reais do pipeline, não inventadas.
- `make demo` funciona sem chave de API: `npm install && sync-data && npm run dev`.
- Hash routing: cada view, filtro e caso aberto é uma URL compartilhável sem rewrites de servidor.

### Perdas
- `sync-data` precisa ser rodado antes de `npm run dev` para ver dados atualizados.
- `demo-chat.json` fica desatualizado se evals não forem re-executados: o banner de demo deixa claro, mas as respostas podem ser de uma versão antiga do modelo.

## Evidências

- Implementação: `frontend/scripts/sync-data.mjs`, `frontend/src/views/ChatView.tsx` (modo demo).
- Config: `frontend/.env.live`, `frontend/vite.config.ts`.
- Makefile: targets `demo`, `frontend`, `sync`.
- Schema: `evals/results/<corpus_id>/index.json` — lido pelo dashboard na inicialização.

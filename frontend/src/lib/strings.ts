/** strings da UI centralizadas em pt-BR */

export const BRAND = {
  name: 'RagTrial',
  sub:  'RAG + Evals',
} as const

/** título do header por rota */
export const ROUTE_TITLE: Record<string, string> = {
  'chat':        'Teste o RAG',
  'visao-geral': 'Visão geral dos evals',
  'comparar':    'Comparar execuções',
  'casos':       'Casos de teste',
  'documentos':  'Documentos-fonte',
}

/** textos da view Chat */
export const CHAT = {
  label:     'RAG',
  welcome:   'Faça uma pergunta',
  subtitle:  'Cada resposta mostra os trechos usados. Confira nos Documentos.',
  msgLabel:  'RAG',
  demoLabel: 'resposta gravada',
  demoBanner:
    'Demo estática: respostas gravadas das perguntas sugeridas. O chat ao vivo roda localmente (veja o README).',
} as const

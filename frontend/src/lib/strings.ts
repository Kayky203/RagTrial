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

/** textos da seção de log de chat em Casos */
export const CHAT_LOG = {
  sectionTitle:  'Últimas perguntas do chat',
  helpText:
    'Perguntas feitas ao chat ao vivo nesta sessão. Diferentes dos casos do dataset: ' +
    'não têm resposta esperada nem veredito salvo. ' +
    'Avalie aqui para checar fidelidade e relevância, ou salve como novo caso.',
  noEntries:     'Nenhuma pergunta registrada ainda. Certifique-se de que CHAT_LOG=true no backend.',
  labelExpected: 'Resposta esperada (opcional)',
  placeholderExpected: 'Cole a resposta correta para avaliar também a correção…',
  btnJudge:      'Avaliar',
  btnSave:       'Salvar como caso',
  judging:       'Avaliando…',
  saving:        'Salvando…',
  saveSuccess:   (id: string) =>
    `Caso ${id} salvo. Rode evals.run para incluí-lo nas próximas runs.`,
  categoryLabel: 'Categoria',
  refFree:       'Checagem ao vivo (sem resposta esperada)',
  faithfulness:  'Fidelidade',
  relevance:     'Relevância',
  correctness:   'Correção',
  modelLabel:    'modelo',
} as const

/** textos da view Chat */
export const CHAT = {
  label:        'RAG',
  welcome:      'Faça uma pergunta',
  subtitle:     'Cada resposta mostra os trechos usados. Confira nos Documentos.',
  msgLabel:     'RAG',
  demoLabel:    'resposta gravada',
  demoNote:     'Demo estática: respostas gravadas. O chat ao vivo roda localmente (veja o README).',
  demoNextLabel: 'Escolha a próxima pergunta',
  demoEnd:      'Fim da demo.',
  demoEndLink:  'Veja todos os casos e vereditos',
} as const

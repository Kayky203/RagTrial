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

/** textos da seção de perguntas da sessão em Casos */
export const SESSION = {
  sectionTitle:  'Perguntas desta sessão',
  helpText:      'Não ficam salvas: somem ao recarregar a página.',
  btnJudge:      'Avaliar',
  judging:       'Avaliando…',
  refFree:       'Checagem sem gabarito',
  faithfulness:  'Fidelidade',
  relevance:     'Relevância',
  modelLabel:    'modelo',
} as const

/** textos da sidebar */
export const SIDEBAR = {
  chatSection:   'CHAT',
  evalsSection:  'EVOLUÇÃO DO RAG',
  evalsSubtext:  'Testes já executados',
  evalsTooltip:  'Resultados de runs salvas. O painel só lê o que já foi medido.',
} as const

/** textos da view Chat */
export const CHAT = {
  label:              'RAG',
  welcome:            'Faça uma pergunta',
  subtitle:           'Cada resposta mostra os trechos usados. Confira nos Documentos.',
  msgLabel:           'RAG',
  demoLabel:          'resposta gravada',
  demoNote:           'Demo estática: respostas gravadas. O chat ao vivo roda localmente (veja o README).',
  demoNextLabel:      'Escolha a próxima pergunta',
  demoEnd:            'Fim da demo.',
  demoEndLink:        'Veja todos os casos e vereditos',
  slowWarning:        'Ainda gerando… o modelo pode estar com alta demanda.',
  typingStatic:       '...',
  liveFallbackNotice:   '(resposta ao vivo indisponível — exibindo resposta gravada)',
  liveFallbackDefault:  'Sem resposta disponível no modo demo.',
  liveFooterCounting:   (remaining: number, limit: number) =>
    `Modo ao vivo: ${remaining} de ${limit} perguntas restantes hoje.`,
  liveSwitchLimit:      'Você usou suas perguntas ao vivo de hoje. Continue explorando as respostas gravadas.',
  liveSwitchFailure:    'O chat ao vivo está indisponível agora. Mostrando a demo gravada.',
} as const

import { createContext, useContext } from 'react'
import type { ChatContext } from './api'

export interface SessionVerdict {
  faithfulness: boolean
  relevance: boolean
  reason: string
}

export interface SessionTurn {
  id: string
  ts: string
  corpus: string
  question: string
  answer: string
  contexts: ChatContext[]
  model_used: string
  verdict?: SessionVerdict | null
}

export interface SessionCtx {
  turns: SessionTurn[]
  addTurn: (t: SessionTurn) => void
  updateVerdict: (id: string, v: SessionVerdict) => void
}

export const SessionContext = createContext<SessionCtx>({
  turns: [],
  addTurn: () => {},
  updateVerdict: () => {},
})

export function useSession(): SessionCtx {
  return useContext(SessionContext)
}

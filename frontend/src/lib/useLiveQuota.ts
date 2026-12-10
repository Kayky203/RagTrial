import { useReducer } from 'react'
import { CHAT } from './strings'

export type QuotaMode = 'pending' | 'live' | 'demo'

export interface QuotaState {
  mode: QuotaMode
  limit: number
  remaining: number
  notice: string | null
}

export type QuotaAction =
  | { type: 'init_live'; limit: number; remaining: number }
  | { type: 'init_demo' }
  | { type: 'answer'; remaining: number }
  | { type: 'switch_limit' }
  | { type: 'switch_failure' }

const INIT: QuotaState = { mode: 'pending', limit: 0, remaining: 0, notice: null }

export function quotaReducer(state: QuotaState, action: QuotaAction): QuotaState {
  switch (action.type) {
    case 'init_live':
      return { mode: 'live', limit: action.limit, remaining: action.remaining, notice: null }
    case 'init_demo':
      return { ...state, mode: 'demo', notice: null }
    case 'answer':
      // fonte única de verdade: servidor. nunca derivar localmente.
      if (action.remaining <= 0) {
        return { ...state, mode: 'demo', remaining: 0, notice: CHAT.liveSwitchLimit }
      }
      return { ...state, remaining: action.remaining }
    case 'switch_limit':
      return { ...state, mode: 'demo', remaining: 0, notice: CHAT.liveSwitchLimit }
    case 'switch_failure':
      return { ...state, mode: 'demo', notice: CHAT.liveSwitchFailure }
  }
}

export function useLiveQuota() {
  return useReducer(quotaReducer, INIT)
}

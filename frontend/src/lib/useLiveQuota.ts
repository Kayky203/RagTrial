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
  | { type: 'init_limit' }
  | { type: 'init_failure' }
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
    case 'init_limit':
      return { ...state, mode: 'demo', remaining: 0, notice: CHAT.demoLimitReached }
    case 'init_failure':
      return { ...state, mode: 'demo', notice: CHAT.demoApiDown }
    case 'answer':
      // fonte única de verdade: servidor. nunca derivar localmente.
      if (action.remaining <= 0) {
        return { ...state, mode: 'demo', remaining: 0, notice: CHAT.demoLimitReached }
      }
      return { ...state, remaining: action.remaining }
    case 'switch_limit':
      return { ...state, mode: 'demo', remaining: 0, notice: CHAT.demoLimitReached }
    case 'switch_failure':
      return { ...state, mode: 'demo', notice: CHAT.demoApiDown }
  }
}

export function useLiveQuota() {
  return useReducer(quotaReducer, INIT)
}

import { useCallback } from 'react'
import { useSearchParams } from 'react-router'

import type { Kind } from '../api/client'

const STORAGE_KEY = 'kind'
const KINDS: Kind[] = ['support', 'general', 'all']

function stored(): Kind | null {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    return KINDS.includes(v as Kind) ? (v as Kind) : null
  } catch {
    return null
  }
}

/** 전역 "지원사업만 / 일반공고 / 전체" 선택. URL(?kind=)이 우선이고 localStorage에 기억한다. */
export function useKind(): [Kind, (k: Kind) => void] {
  const [params, setParams] = useSearchParams()
  const fromUrl = params.get('kind') as Kind | null
  const kind: Kind = fromUrl && KINDS.includes(fromUrl) ? fromUrl : (stored() ?? 'support')

  const setKind = useCallback(
    (next: Kind) => {
      try {
        localStorage.setItem(STORAGE_KEY, next)
      } catch {
        /* 저장 불가 환경은 무시 */
      }
      setParams(
        (prev) => {
          const p = new URLSearchParams(prev)
          if (next === 'support') p.delete('kind')
          else p.set('kind', next)
          p.delete('page')
          return p
        },
        { replace: true },
      )
    },
    [setParams],
  )
  return [kind, setKind]
}

export const KIND_LABEL: Record<Kind, string> = {
  support: '지원사업',
  general: '일반공고',
  all: '전체',
}

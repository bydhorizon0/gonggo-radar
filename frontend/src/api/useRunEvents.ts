import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import type { CrawlResult, Run } from './client'

const FEED_SIZE = 30

interface RunStream {
  run: Run | null
  feed: CrawlResult[]
  connected: boolean
}

const EMPTY: RunStream = { run: null, feed: [], connected: false }

/** SSE(`/api/runs/{id}/events`)로 실행 진행 상황과 사이트별 결과를 실시간으로 받는다. */
export function useRunEvents(runId: number | null): RunStream {
  const qc = useQueryClient()
  // runId별로 상태를 보관해, runId가 바뀌면 이전 run의 데이터가 자연히 버려지게 한다.
  const [state, setState] = useState<RunStream & { runId: number | null }>({ ...EMPTY, runId: null })

  useEffect(() => {
    if (runId === null) return
    const source = new EventSource(`/api/runs/${runId}/events`)
    const patch = (fn: (s: RunStream) => Partial<RunStream>) =>
      setState((prev) => {
        const base = prev.runId === runId ? prev : { ...EMPTY, runId }
        return { ...base, ...fn(base) }
      })

    source.onopen = () => patch(() => ({ connected: true }))
    source.addEventListener('progress', (e) => {
      const run = JSON.parse((e as MessageEvent).data) as Run
      patch(() => ({ run }))
    })
    source.addEventListener('result', (e) => {
      const result = JSON.parse((e as MessageEvent).data) as CrawlResult
      // 재연결 시 같은 결과가 다시 올 수 있으므로 id로 중복을 거른다.
      patch((s) =>
        s.feed.some((r) => r.id === result.id) ? {} : { feed: [result, ...s.feed].slice(0, FEED_SIZE) },
      )
    })
    source.addEventListener('done', (e) => {
      const run = JSON.parse((e as MessageEvent).data) as Run
      patch(() => ({ run, connected: false }))
      source.close()
      // 수집이 끝나면 대시보드 전체 데이터를 새로 받는다.
      void qc.invalidateQueries()
    })
    source.onerror = () => patch(() => ({ connected: false }))

    return () => source.close()
  }, [runId, qc])

  return state.runId === runId ? state : EMPTY
}

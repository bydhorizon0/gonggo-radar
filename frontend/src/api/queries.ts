import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type ApplyStatus, type Kind, type RunParams, type SourceHealth } from './client'

const ACTIVE = new Set(['queued', 'running'])

export function useOverview(kind: Kind) {
  return useQuery({
    queryKey: ['overview', kind],
    queryFn: async () => unwrap(await api.GET('/api/stats/overview', { params: { query: { kind } } })),
  })
}

export function useTimeline(kind: Kind, days = 30) {
  return useQuery({
    queryKey: ['timeline', kind, days],
    queryFn: async () =>
      unwrap(await api.GET('/api/stats/timeline', { params: { query: { kind, days } } })),
  })
}

export function useBreakdown(by: 'region' | 'category' | 'kind', kind: Kind, days?: number) {
  return useQuery({
    queryKey: ['breakdown', by, kind, days],
    queryFn: async () =>
      unwrap(await api.GET('/api/stats/breakdown', { params: { query: { by, kind, days } } })),
  })
}

export function useClosingSoon(kind: Kind, days = 7) {
  return useQuery({
    queryKey: ['closing-soon', kind, days],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/announcements/closing-soon', { params: { query: { kind, days, limit: 8 } } }),
      ),
  })
}

export interface AnnouncementQuery {
  q?: string
  kind: Kind
  category?: string
  region?: string
  source_id?: number
  status?: ApplyStatus
  sort?: 'latest' | 'deadline'
  page: number
  size: number
}

export function useAnnouncements(query: AnnouncementQuery) {
  return useQuery({
    queryKey: ['announcements', query],
    queryFn: async () =>
      unwrap(await api.GET('/api/announcements', { params: { query } })),
    placeholderData: keepPreviousData,
  })
}

export function useFilters() {
  return useQuery({
    queryKey: ['filters'],
    queryFn: async () => unwrap(await api.GET('/api/meta/filters')),
    staleTime: 5 * 60_000,
  })
}

export function useSources(params: { q?: string; category?: string; region?: string; health?: SourceHealth }) {
  return useQuery({
    queryKey: ['sources', params],
    queryFn: async () => unwrap(await api.GET('/api/sources', { params: { query: params } })),
    placeholderData: keepPreviousData,
  })
}

export function useSource(id: number | null) {
  return useQuery({
    queryKey: ['source', id],
    enabled: id !== null,
    queryFn: async () =>
      unwrap(await api.GET('/api/sources/{source_id}', { params: { path: { source_id: id! } } })),
  })
}

export function useToggleSource() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, enabled }: { id: number; enabled: boolean }) =>
      unwrap(
        await api.PATCH('/api/sources/{source_id}', {
          params: { path: { source_id: id } },
          body: { enabled },
        }),
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['sources'] })
      void qc.invalidateQueries({ queryKey: ['source'] })
      void qc.invalidateQueries({ queryKey: ['overview'] })
    },
  })
}

/** 실행 이력. 대기/실행 중인 run이 있으면 3초마다 갱신한다. */
export function useRuns(limit = 20) {
  return useQuery({
    queryKey: ['runs', limit],
    queryFn: async () => unwrap(await api.GET('/api/runs', { params: { query: { limit } } })),
    refetchInterval: (q) => (q.state.data?.some((r) => ACTIVE.has(r.status)) ? 3000 : 30_000),
  })
}

export function useRun(id: number) {
  return useQuery({
    queryKey: ['run', id],
    queryFn: async () => unwrap(await api.GET('/api/runs/{run_id}', { params: { path: { run_id: id } } })),
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.status) ? 2000 : false),
  })
}

export function useRunResults(id: number, active: boolean) {
  return useQuery({
    queryKey: ['run-results', id],
    queryFn: async () =>
      unwrap(await api.GET('/api/runs/{run_id}/results', { params: { path: { run_id: id } } })),
    refetchInterval: active ? 3000 : false,
  })
}

export function useCreateRun() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (params: RunParams) => unwrap(await api.POST('/api/runs', { body: params })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['runs'] }),
  })
}

export function isActiveRun(status: string | undefined) {
  return status !== undefined && ACTIVE.has(status)
}

import createClient from 'openapi-fetch'

import type { components, paths } from './schema'

export const api = createClient<paths>({ baseUrl: '' })

type Schemas = components['schemas']
export type Announcement = Schemas['AnnouncementOut']
export type AnnouncementPage = Schemas['AnnouncementPage']
export type Overview = Schemas['Overview']
export type TimelinePoint = Schemas['TimelinePoint']
export type BreakdownItem = Schemas['BreakdownItem']
export type Source = Schemas['SourceOut']
export type SourceDetail = Schemas['SourceDetail']
export type SourceList = Schemas['SourceList']
export type SourceHealth = Schemas['SourceHealth']
export type Run = Schemas['RunOut']
export type RunDetail = Schemas['RunDetail']
export type RunParams = Schemas['RunParams']
export type CrawlResult = Schemas['CrawlResultOut']
export type FilterOptions = Schemas['FilterOptions']
export type Kind = Schemas['KindFilter']
export type ApplyStatus = Schemas['ApplyStatus']
export type ResultStatus = Schemas['ResultStatus']
export type RunStatus = Schemas['RunStatus']

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** openapi-fetch 응답에서 data를 꺼내고, 실패하면 ApiError를 던진다. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined) return result.data
  const detail = (result.error as { detail?: unknown } | undefined)?.detail
  const message = typeof detail === 'string' ? detail : `요청 실패 (${result.response.status})`
  throw new ApiError(result.response.status, message)
}

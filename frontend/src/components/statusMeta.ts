import {
  CheckCircle2,
  CircleDashed,
  CircleSlash,
  Clock3,
  Loader2,
  TriangleAlert,
  XCircle,
  type LucideIcon,
} from 'lucide-react'

import type { RunStatus, SourceHealth } from '../api/client'

type Tone = 'good' | 'warning' | 'critical' | 'neutral' | 'accent'
export interface StatusMeta {
  label: string
  tone: Tone
  icon: LucideIcon
  description?: string
}

export const HEALTH_META: Record<SourceHealth, StatusMeta> = {
  ok: { label: '정상', tone: 'good', icon: CheckCircle2, description: '최근 수집에서 공고를 가져옴' },
  empty: { label: '0건', tone: 'warning', icon: TriangleAlert, description: '페이지는 열렸지만 공고 0건 (셀렉터 점검 필요)' },
  error: { label: '오류', tone: 'critical', icon: XCircle, description: '접속/응답 오류' },
  unknown: { label: '미수집', tone: 'neutral', icon: CircleDashed, description: '아직 수집 이력 없음' },
  disabled: { label: '비활성', tone: 'neutral', icon: CircleSlash, description: '수집 대상에서 제외됨' },
}

export const RUN_META: Record<RunStatus, StatusMeta> = {
  queued: { label: '대기', tone: 'neutral', icon: Clock3 },
  running: { label: '실행 중', tone: 'accent', icon: Loader2 },
  completed: { label: '완료', tone: 'good', icon: CheckCircle2 },
  failed: { label: '실패', tone: 'critical', icon: XCircle },
}


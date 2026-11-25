import { Play, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'

import { ApiError, type RunParams } from '../api/client'
import { useCreateRun, useFilters } from '../api/queries'
import { Button, Select } from './ui'

/** "지금 수집" 대화상자: 범위를 골라 수집 작업을 큐에 넣는다. */
export function RunNowDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const navigate = useNavigate()
  const filters = useFilters()
  const createRun = useCreateRun()
  const [category, setCategory] = useState('')
  const [region, setRegion] = useState('')
  const [maxPages, setMaxPages] = useState('1')

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  const submit = () => {
    const params: RunParams = { max_pages: Number(maxPages) }
    if (category) params.category = category
    if (region) params.region = region
    createRun.mutate(params, {
      onSuccess: (run) => {
        onClose()
        void navigate(`/runs/${run.id}`)
      },
    })
  }

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      className="m-auto w-[min(92vw,420px)] rounded-xl border border-line bg-surface p-0 text-ink shadow-2xl backdrop:bg-black/40"
    >
      <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
        <h2 className="text-base font-semibold">지금 수집</h2>
        <button type="button" onClick={onClose} className="rounded-md p-1 text-ink-2 hover:bg-surface-2" aria-label="닫기">
          <X className="size-4" />
        </button>
      </div>
      <div className="flex flex-col gap-3 px-5 py-4 text-sm">
        <p className="text-xs leading-5 text-ink-2">
          수집 요청은 작업 큐에 등록되고, 크롤러 워커(<code className="rounded bg-surface-2 px-1">crawler worker</code>)가
          가져가 비동기로 실행합니다. 진행 상황은 실시간으로 표시됩니다.
        </p>
        <div className="grid grid-cols-[72px_1fr] items-center gap-x-3 gap-y-2.5">
          <span className="text-ink-2">기관 분류</span>
          <Select label="기관 분류" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">전체</option>
            {filters.data?.categories.map((c) => (
              <option key={c.key} value={c.key}>
                {c.key} ({c.count})
              </option>
            ))}
          </Select>
          <span className="text-ink-2">지역</span>
          <Select label="지역" value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="">전체</option>
            {filters.data?.regions.map((r) => (
              <option key={r.key} value={r.key}>
                {r.key} ({r.count})
              </option>
            ))}
          </Select>
          <span className="text-ink-2">최대 페이지</span>
          <Select label="최대 페이지" value={maxPages} onChange={(e) => setMaxPages(e.target.value)}>
            <option value="1">1페이지 (빠름)</option>
            <option value="2">2페이지</option>
            <option value="3">3페이지</option>
          </Select>
        </div>
        {createRun.error && (
          <p className="rounded-lg bg-critical-soft px-3 py-2 text-xs text-critical-ink" role="alert">
            {createRun.error instanceof ApiError ? createRun.error.message : '요청에 실패했습니다.'}
          </p>
        )}
      </div>
      <div className="flex justify-end gap-2 border-t border-line px-5 py-3">
        <Button variant="ghost" onClick={onClose}>
          취소
        </Button>
        <Button variant="primary" onClick={submit} loading={createRun.isPending}>
          <Play className="size-4" />
          수집 시작
        </Button>
      </div>
    </dialog>
  )
}

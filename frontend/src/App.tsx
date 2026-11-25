import { createBrowserRouter, Link, RouterProvider } from 'react-router'

import { Layout } from './components/Layout'
import { EmptyState, Skeleton } from './components/ui'

function NotFound() {
  return (
    <EmptyState title="페이지를 찾을 수 없습니다">
      <Link to="/" className="text-accent-ink hover:underline">
        개요로 이동
      </Link>
    </EmptyState>
  )
}

function PageFallback() {
  return <Skeleton className="h-64" />
}

// 페이지 단위 코드 분할: 차트 라이브러리는 차트가 있는 페이지에서만 받는다.
const router = createBrowserRouter([
  {
    element: <Layout />,
    hydrateFallbackElement: <PageFallback />,
    children: [
      { index: true, lazy: async () => ({ Component: (await import('./pages/OverviewPage')).OverviewPage }) },
      {
        path: 'announcements',
        lazy: async () => ({ Component: (await import('./pages/AnnouncementsPage')).AnnouncementsPage }),
      },
      { path: 'sources', lazy: async () => ({ Component: (await import('./pages/SourcesPage')).SourcesPage }) },
      { path: 'runs', lazy: async () => ({ Component: (await import('./pages/RunsPage')).RunsPage }) },
      { path: 'runs/:runId', lazy: async () => ({ Component: (await import('./pages/RunsPage')).RunDetailPage }) },
      { path: '*', Component: NotFound },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}

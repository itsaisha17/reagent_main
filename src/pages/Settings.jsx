import { useEffect, useState } from 'react'
import { LoaderCircle } from 'lucide-react'
import { Badge, Card } from '@/components/ui'
import { getConfig, apiError, API_URL } from '@/services/api'

const Row = ({ title, hint, children }) => (
  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 py-4 last:border-0">
    <div><div className="text-sm font-medium">{title}</div>{hint && <div className="text-xs text-slate-400">{hint}</div>}</div>
    {children}
  </div>
)

export default function Settings() {
  const [cfg, setCfg] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    getConfig()
      .then((d) => alive && setCfg(d))
      .catch((e) => alive && setError(apiError(e)))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [])

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
      <p className="mb-5 text-sm text-slate-400">Read from the agent via <span className="text-slate-300">GET /config</span>. These values are set on the server (environment variables) and are shown here read-only.</p>

      <Card className="!py-1">
        {loading ? (
          <div className="flex items-center gap-2 py-6 text-sm text-slate-400"><LoaderCircle size={16} className="animate-spin" />Loading config…</div>
        ) : error ? (
          <div className="py-6 text-sm text-red-400">{error}</div>
        ) : (
          <>
            <Row title="Agent mode" hint="Controls how failures are handled. The Workspace scenario switch overrides this per run.">
              <Badge tone="violet">{cfg.mode}</Badge>
            </Row>
            <Row title="Available modes" hint="baseline / rule / ml">
              <div className="flex flex-wrap gap-1.5">{cfg.modes.map((m) => <Badge key={m}>{m}</Badge>)}</div>
            </Row>
            <Row title="Model" hint={`Provider: ${cfg.provider}`}>
              <span className="font-mono text-sm text-slate-200">{cfg.model}</span>
            </Row>
            <Row title="Maximum recovery attempts" hint="Repairs allowed per question">
              <span className="font-medium">{cfg.max_retries}</span>
            </Row>
            <Row title="Query timeout" hint="Read-only SQL execution limit">
              <span className="font-medium">{cfg.timeout_s} s</span>
            </Row>
            <Row title="Failure injectors" hint="Available for the Recovered / Failed scenarios">
              <div className="flex flex-wrap gap-1.5">{cfg.injectors.map((i) => <Badge key={i} tone="violet">{i}</Badge>)}</div>
            </Row>
            <Row title="API endpoint" hint="The backend this UI talks to">
              <span className="font-mono text-sm text-slate-200">{API_URL}</span>
            </Row>
          </>
        )}
      </Card>
    </div>
  )
}

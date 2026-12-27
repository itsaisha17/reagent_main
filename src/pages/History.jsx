import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search, LoaderCircle } from 'lucide-react'
import { Badge, Button, Card, StatusBadge } from '@/components/ui'
import Modal from '@/components/ui/Modal'
import { runStatus, fmtMs, fmtTime } from '@/data/demo'
import { getRuns, apiError } from '@/services/api'

const FILTERS = [['all', 'All'], ['success', 'Success'], ['recovered', 'Recovered'], ['failed', 'Failed']]

export default function History() {
  const nav = useNavigate()
  const [runs, setRuns] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [q, setQ] = useState('')
  const [f, setF] = useState('all')
  const [sel, setSel] = useState(null)

  useEffect(() => {
    let alive = true
    getRuns(200)
      .then((d) => alive && setRuns(d))
      .catch((e) => alive && setError(apiError(e)))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [])

  const list = runs.filter(
    (r) => (f === 'all' || runStatus(r) === f) && r.question.toLowerCase().includes(q.toLowerCase()),
  )

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight">Activity History</h1>
      <p className="mb-5 text-sm text-slate-400">Every logged run, read from the agent's run log via <span className="text-slate-300">GET /runs</span>.</p>

      <div className="mb-4 flex flex-wrap gap-3">
        <div className="flex min-w-[200px] flex-1 items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3 focus-within:border-violet-400/70">
          <Search size={16} className="text-slate-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search questions…" className="w-full bg-transparent py-2.5 text-sm outline-none placeholder:text-slate-500" />
        </div>
        <div className="flex flex-wrap rounded-xl border border-white/10 bg-white/5 p-1">
          {FILTERS.map(([k, l]) => (
            <button key={k} onClick={() => setF(k)} className={`rounded-lg px-3 py-1.5 text-sm transition ${f === k ? 'bg-gradient-to-r from-violet-500 to-blue-500' : 'text-slate-400 hover:text-white'}`}>{l}</button>
          ))}
        </div>
      </div>

      <Card className="overflow-x-auto !p-0">
        {loading ? (
          <div className="flex items-center gap-2 p-10 text-slate-400"><LoaderCircle size={16} className="animate-spin" />Loading runs…</div>
        ) : error ? (
          <div className="p-10 text-red-400">{error}</div>
        ) : list.length === 0 ? (
          <div className="p-10 text-center text-slate-400">No runs match your search or filter.</div>
        ) : (
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="text-xs text-slate-400">
              <tr>{['Question', 'Mode', 'When', 'Status', 'Recovered', 'Retries', 'Injected', 'Time'].map((h) => <th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.run_id} onClick={() => setSel(r)} className="cursor-pointer border-t border-white/10 transition hover:bg-white/5">
                  <td className="max-w-[280px] truncate px-4 py-3 font-medium">{r.question}</td>
                  <td className="px-4 py-3"><Badge>{r.mode}</Badge></td>
                  <td className="px-4 py-3 text-slate-400">{fmtTime(r.timestamp_utc)}</td>
                  <td className="px-4 py-3"><StatusBadge s={runStatus(r)} /></td>
                  <td className="px-4 py-3">{r.recovered ? 'Yes' : 'No'}</td>
                  <td className="px-4 py-3 text-slate-400">{r.retry_count ?? 0}</td>
                  <td className="px-4 py-3 text-slate-400">{r.injector || '—'}</td>
                  <td className="px-4 py-3 text-slate-400">{fmtMs(r.total_time_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Modal open={!!sel} onClose={() => setSel(null)}>
        {sel && (
          <>
            <h3 className="text-lg font-semibold">{sel.question}</h3>
            <p className="mt-1 text-sm text-slate-400">{fmtTime(sel.timestamp_utc)}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <StatusBadge s={runStatus(sel)} />
              <Badge>Mode: {sel.mode}</Badge>
              {sel.injector && <Badge tone="violet">Injected: {sel.injector}</Badge>}
            </div>
            <dl className="mt-4 grid grid-cols-[130px_1fr] gap-x-3 gap-y-2 text-sm">
              <dt className="text-slate-400">Execution</dt><dd>{sel.execution_status}</dd>
              <dt className="text-slate-400">Recovered</dt><dd>{String(sel.recovered)}</dd>
              <dt className="text-slate-400">Retries</dt><dd>{sel.retry_count ?? 0}</dd>
              <dt className="text-slate-400">Total time</dt><dd>{fmtMs(sel.total_time_ms)}</dd>
            </dl>
            <div className="mt-5 flex justify-end gap-2">
              <Button onClick={() => setSel(null)}>Close</Button>
              <Button variant="pri" onClick={() => nav('/recovery', { state: { runId: sel.run_id } })}>View recovery timeline</Button>
            </div>
          </>
        )}
      </Modal>
    </div>
  )
}

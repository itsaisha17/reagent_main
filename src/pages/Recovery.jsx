import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Play, LoaderCircle, RefreshCw, AlertTriangle, Wrench, Check, X, Database } from 'lucide-react'
import { useApp } from '@/context/AppContext'
import { Badge, Button, Card, StatusBadge } from '@/components/ui'
import { runStatus, fmtMs, fmtTime } from '@/data/demo'
import { ask, getRun, getRuns, apiError } from '@/services/api'

const FAILURE_LABEL = {
  none: 'No failure detected', syntax_error: 'Syntax error', schema_error: 'Wrong table or column',
  timeout: 'Query timed out', incomplete_result: 'Incomplete result',
  wrong_aggregation: 'Wrong aggregation', other: 'Other failure',
}
const ACTION_LABEL = {
  none: 'No action', fix_syntax: 'Fix syntax', relink_schema: 'Re-link schema',
  simplify_query: 'Simplify query', review_filters: 'Review filters',
  review_aggregation: 'Review aggregation', regenerate: 'Regenerate',
}

const execTone = (s) => (s === 'success' ? 'green' : s === 'timeout' ? 'amber' : 'red')

function AttemptCard({ a, isLast }) {
  const problem = a.execution_status !== 'success' || a.validation_status === 'suspect'
  return (
    <div className="relative pl-10">
      <span className={`absolute left-0 top-1 grid size-6 place-items-center rounded-full text-white ${problem ? 'bg-red-500' : 'bg-emerald-500'}`}>
        {problem ? <X size={13} strokeWidth={3} /> : <Check size={13} strokeWidth={3} />}
      </span>
      {!isLast && <span className="absolute left-[11px] top-7 h-[calc(100%-1rem)] w-0.5 bg-white/10" />}

      <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <b className="text-sm">Attempt {a.attempt + 1}</b>
          <Badge tone={execTone(a.execution_status)}>{a.execution_status}</Badge>
          <Badge>retry {a.retry_count}</Badge>
          {a.sql_changed === false && <Badge tone="amber">SQL unchanged</Badge>}
          <span className="ml-auto text-xs text-slate-400">{fmtMs(a.execution_time_ms)} · {a.row_count} rows{a.truncated ? ' (truncated)' : ''}</span>
        </div>

        <pre className="mt-2 overflow-x-auto rounded-xl bg-black/40 p-3 font-mono text-xs text-cyan-200">{a.sql || '—'}</pre>

        {a.error && (
          <div className="mt-2 flex items-start gap-2 rounded-xl border border-red-400/30 bg-red-400/10 p-2.5 text-xs text-red-300">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" /><span className="break-all">{a.error}</span>
          </div>
        )}

        <div className="mt-2 text-xs text-slate-400">
          Validation: <span className="text-slate-200">{a.validation_status}</span>
          {a.validation_reason ? <> — {a.validation_reason}</> : null}
        </div>
        {!!a.validation_flags?.length && (
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {a.validation_flags.map((f) => <Badge key={f} tone="violet">{f}</Badge>)}
          </div>
        )}

        {(a.failure_type || a.recovery_action) && (
          <div className="mt-3 rounded-xl border border-amber-400/30 bg-amber-400/5 p-3 text-xs">
            <div className="mb-1 flex items-center gap-1.5 font-semibold text-amber-400"><Wrench size={13} /> Diagnosis</div>
            <div className="text-slate-300">
              {FAILURE_LABEL[a.failure_type] || a.failure_type || '—'} → <span className="text-amber-300">{ACTION_LABEL[a.recovery_action] || a.recovery_action || '—'}</span>
              {a.classifier_confidence != null && <> · confidence {a.classifier_confidence}</>}
              {a.diagnosis_time_ms != null && <> · {fmtMs(a.diagnosis_time_ms)}</>}
            </div>
            {a.classifier_error && <div className="mt-1 text-red-300">Classifier error: {a.classifier_error}</div>}
          </div>
        )}
      </div>
    </div>
  )
}

export default function Recovery() {
  const { state } = useLocation()
  const { toast } = useApp()
  const [list, setList] = useState([])
  const [selected, setSelected] = useState('')
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [running, setRunning] = useState(false)

  const loadList = useCallback(async (preferId) => {
    setLoading(true); setError(null)
    try {
      const runs = await getRuns(100)
      setList(runs)
      const id = preferId || runs[0]?.run_id || ''
      setSelected(id)
      if (!id) setDetail(null)
    } catch (e) {
      setError(apiError(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadList(state?.runId) }, [loadList, state])

  useEffect(() => {
    if (!selected) return
    let alive = true
    setDetail(null)
    getRun(selected).then((d) => alive && setDetail(d)).catch((e) => alive && setError(apiError(e)))
    return () => { alive = false }
  }, [selected])

  const replay = async () => {
    if (running) return
    setRunning(true)
    try {
      const question = detail?.question || list[0]?.question || 'How many orders were cancelled?'
      const record = await ask({ question, mode: 'rule', inject: 'syntax' })
      await loadList(record.run_id)
      toast(record.recovered ? 'Recovery successful' : 'Run finished (not recovered)')
    } catch (e) {
      toast('Recovery run failed: ' + apiError(e))
    } finally {
      setRunning(false)
    }
  }

  const status = runStatus(detail)

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h1 className="text-2xl font-bold tracking-tight">Recovery Center</h1>
          <p className="text-sm text-slate-400">The attempt-by-attempt timeline of a real run: each SQL, its error, the diagnosis and the recovery action.</p>
        </div>
        <Button variant="pri" onClick={replay} disabled={running}>
          {running ? <LoaderCircle size={15} className="animate-spin" /> : <Play size={15} />}
          {running ? 'Running…' : 'Run a recovery demo'}
        </Button>
      </div>

      {loading ? (
        <Card className="flex items-center gap-2 text-sm text-slate-400"><LoaderCircle size={16} className="animate-spin" />Loading runs…</Card>
      ) : error ? (
        <Card className="text-sm text-red-400">{error}</Card>
      ) : list.length === 0 ? (
        <Card className="py-10 text-center text-sm text-slate-400">
          <Database className="mx-auto mb-2" size={20} />
          No runs recorded yet. Ask a question on the AI Workspace, or press “Run a recovery demo”.
        </Card>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">Run</span>
            <select value={selected} onChange={(e) => setSelected(e.target.value)}
              className="min-w-0 flex-1 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm outline-none focus:border-violet-400/70 sm:max-w-md [&>option]:text-black">
              {list.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {runStatus(r)} · {r.mode}{r.injector ? `/${r.injector}` : ''} · {r.question.slice(0, 48)}
                </option>
              ))}
            </select>
            <Button onClick={() => loadList(selected)} aria-label="Refresh"><RefreshCw size={15} />Refresh</Button>
          </div>

          {!detail ? (
            <Card className="flex items-center gap-2 text-sm text-slate-400"><LoaderCircle size={16} className="animate-spin" />Loading run…</Card>
          ) : (
            <>
              <Card>
                <div className="mb-3 flex flex-wrap items-center gap-2">
                  <h3 className="text-lg font-semibold">{detail.question}</h3>
                  <StatusBadge s={status} />
                  <Badge>Mode: {detail.mode}</Badge>
                  {detail.injector && <Badge tone="violet">Injected: {detail.injector}</Badge>}
                  {detail.retries_exhausted && <Badge tone="red">Retries exhausted</Badge>}
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-6">
                  <div><div className="text-xs text-slate-400">Attempts</div><div className="font-medium">{detail.attempts?.length ?? 0}</div></div>
                  <div><div className="text-xs text-slate-400">Retries used</div><div className="font-medium">{detail.retry_count ?? 0} / {detail.max_retries}</div></div>
                  <div><div className="text-xs text-slate-400">Recovered</div><div className="font-medium">{String(detail.recovered)}</div></div>
                  <div><div className="text-xs text-slate-400">Execution</div><div className="font-medium">{detail.execution_status}</div></div>
                  <div><div className="text-xs text-slate-400">Total time</div><div className="font-medium">{fmtMs(detail.total_time_ms)}</div></div>
                  <div><div className="text-xs text-slate-400">When</div><div className="font-medium">{fmtTime(detail.timestamp_utc)}</div></div>
                </div>
              </Card>

              <div>
                <div className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">Attempt timeline</div>
                <div className="space-y-4">
                  {(detail.attempts || []).map((a, i) => (
                    <motion.div key={i} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 6) * 0.05 }}>
                      <AttemptCard a={a} isLast={i === (detail.attempts.length - 1)} />
                    </motion.div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}

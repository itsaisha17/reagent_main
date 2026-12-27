import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion, animate } from 'framer-motion'
import { Send, Sparkles, Upload, MessageSquare, LoaderCircle } from 'lucide-react'
import { Badge, Card, StatusBadge } from '@/components/ui'
import { SAMPLE_QUESTIONS, runStatus, fmtTime } from '@/data/demo'
import { getRuns, apiError } from '@/services/api'

function Count({ to }) {
  const [n, setN] = useState(0)
  useEffect(() => { const c = animate(0, to, { duration: 0.9, onUpdate: (v) => setN(Math.round(v)) }); return () => c.stop() }, [to])
  return <>{n}</>
}

export default function Overview() {
  const nav = useNavigate()
  const [text, setText] = useState('')
  const [runs, setRuns] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let alive = true
    getRuns(50)
      .then((data) => alive && setRuns(data))
      .catch((e) => alive && setError(apiError(e)))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [])

  const go = () => text.trim() && nav('/workspace', { state: { prompt: text.trim() } })
  const count = (s) => runs.filter((r) => runStatus(r) === s).length
  const kpis = [
    ['Total runs', runs.length],
    ['Successful', count('success')],
    ['Recovered', count('recovered')],
    ['Failed', count('failed')],
  ]

  return (
    <div className="space-y-6">
      <div className="grid items-center gap-6 md:grid-cols-[1.4fr_1fr]">
        <div>
          <h1 className="bg-gradient-to-r from-white via-cyan-300 to-violet-400 bg-clip-text text-4xl font-bold leading-tight tracking-tight text-transparent md:text-5xl">
            Ask your data anything. Watch it recover.
          </h1>
          <p className="mt-3 max-w-lg text-slate-400">ReAgent turns natural-language business questions into SQL, runs them against the sales database, validates the result and repairs its own failures.</p>
        </div>
        <div className="relative mx-auto hidden size-52 place-items-center md:grid" aria-hidden="true">
          <motion.span className="absolute size-52 rounded-full border border-dashed border-white/15" animate={{ rotate: -360 }} transition={{ duration: 28, repeat: Infinity, ease: 'linear' }} />
          <motion.span className="absolute size-36 rounded-full border border-violet-400/50" animate={{ rotate: 360 }} transition={{ duration: 14, repeat: Infinity, ease: 'linear' }} />
          <span className="grid size-16 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-blue-500 text-2xl font-bold shadow-[0_0_40px_-4px_#8B5CF6]">R</span>
          <motion.span className="absolute left-6 top-10 size-2.5 rounded-full bg-cyan-300 shadow-[0_0_14px_#22D3EE]" animate={{ y: [0, -12, 0] }} transition={{ duration: 4, repeat: Infinity }} />
        </div>
      </div>

      <div className="flex items-end gap-2 rounded-2xl border border-white/10 bg-[#10162b] p-3 shadow-xl focus-within:border-violet-400/70">
        <textarea rows={1} value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go() } }}
          placeholder="Ask a business question, e.g. “What is the total revenue by region?”"
          className="max-h-36 flex-1 resize-none bg-transparent px-2 py-2 text-[15px] outline-none placeholder:text-slate-500" />
        <button onClick={go} className="grid size-10 place-items-center rounded-xl bg-gradient-to-r from-violet-500 to-blue-500 transition hover:scale-105" aria-label="Ask"><Send size={17} /></button>
      </div>

      <div>
        <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Try a sample question</div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {SAMPLE_QUESTIONS.map((q) => (
            <motion.button key={q} whileHover={{ y: -3 }} whileTap={{ scale: 0.98 }} onClick={() => setText(q)}
              className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/5 p-4 text-left transition hover:border-violet-400/60">
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-violet-500/15 text-violet-300"><MessageSquare size={18} /></span>
              <b className="text-sm font-medium">{q}</b>
            </motion.button>
          ))}
        </div>
        <p className="mt-2 text-xs text-slate-500">Clicking a question fills the box above — then press Enter to run it.</p>
      </div>

      <div className="flex flex-col items-center gap-1 rounded-2xl border-[1.5px] border-dashed border-white/15 p-7 text-center text-sm text-slate-500">
        <Upload className="text-slate-500" />
        <b className="text-slate-300">Document upload — future work</b>
        ReAgent answers questions about the SQL database only. PDF and document analysis is not implemented yet.
      </div>

      <div>
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Overview <Badge>Live · GET /runs</Badge></div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {kpis.map(([l, v]) => (
            <Card key={l} className="transition hover:-translate-y-1 hover:border-violet-400/50">
              <div className="text-xs text-slate-400">{l}</div>
              <div className="text-3xl font-bold"><Count to={v} /></div>
            </Card>
          ))}
        </div>
      </div>

      <div>
        <div className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">Recent activity</div>
        <Card className="divide-y divide-white/10 !p-2">
          {loading ? (
            <div className="flex items-center gap-2 px-3 py-6 text-sm text-slate-400"><LoaderCircle size={16} className="animate-spin" />Loading runs…</div>
          ) : error ? (
            <div className="px-3 py-6 text-sm text-red-400">{error}</div>
          ) : runs.length === 0 ? (
            <div className="px-3 py-6 text-sm text-slate-400"><Sparkles size={14} className="mr-1 inline" />No runs yet — ask a question to create one.</div>
          ) : (
            runs.slice(0, 4).map((r) => (
              <button key={r.run_id} onClick={() => nav('/recovery', { state: { runId: r.run_id } })}
                className="flex w-full items-center gap-3 px-3 py-3 text-left transition hover:bg-white/5">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium">{r.question}</div>
                  <div className="text-xs text-slate-400">{r.mode}{r.injector ? ` · injected ${r.injector}` : ''} · {fmtTime(r.timestamp_utc)}</div>
                </div>
                <StatusBadge s={runStatus(r)} />
              </button>
            ))
          )}
        </Card>
      </div>
    </div>
  )
}

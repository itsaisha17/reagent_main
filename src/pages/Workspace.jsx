import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Send, Sparkles, User, LoaderCircle, RotateCcw } from 'lucide-react'
import { useApp } from '@/context/AppContext'
import { useAgentRun } from '@/hooks/useAgentRun'
import { getScenario } from '@/services/api'
import ResultCard from '@/components/results/ResultCard'
import { Badge, Button } from '@/components/ui'

export default function Workspace() {
  const { state } = useLocation()
  const nav = useNavigate()
  const { scenario, toast } = useApp()
  const { runs, askQuestion, busy } = useAgentRun()
  const [text, setText] = useState('')
  const bottom = useRef(null)
  const started = useRef(false)

  useEffect(() => {
    if (state?.prompt && !started.current) {
      started.current = true
      askQuestion(state.prompt)
      window.history.replaceState({}, '')
    }
  }, [state, askQuestion])

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [runs])

  const submit = () => {
    const q = text.trim()
    if (!q) return toast('Type a question first')
    setText('')
    askQuestion(q)
  }

  const scn = getScenario(scenario)

  return (
    <div className="flex min-h-[calc(100vh-130px)] flex-col">
      <div className="flex-1 space-y-6 pb-6">
        {runs.length === 0 && (
          <div className="mx-auto mt-16 max-w-md text-center">
            <span className="mx-auto mb-3 grid size-14 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-blue-500 shadow-[0_0_30px_-4px_#8B5CF6]"><Sparkles /></span>
            <h3 className="text-lg font-semibold">Ask a question about the sales data</h3>
            <p className="mt-1 text-sm text-slate-400">
              ReAgent writes SQL, runs it, validates the result and recovers from failures. Use the Success / Recovered / Failed switch at the top to choose how the next run behaves.
            </p>
          </div>
        )}

        {runs.map((r) => (
          <div key={r.id} className="space-y-3">
            <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="flex justify-end gap-2">
              <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-gradient-to-r from-violet-500 to-blue-500 px-4 py-2.5 text-sm">{r.question}</div>
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-white/10"><User size={15} /></span>
            </motion.div>

            <div className="flex gap-3">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-blue-500 text-xs font-bold">R</span>
              <div className="min-w-0 flex-1 space-y-3">
                {r.status === 'running' && (
                  <div className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-slate-300">
                    <LoaderCircle size={18} className="animate-spin text-cyan-300" />
                    Running the agent… <Badge tone="violet">Scenario: {getScenario(r.scenario).label}</Badge>
                  </div>
                )}

                {r.status === 'error' && (
                  <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="rounded-2xl border border-red-400/40 bg-red-400/10 p-4">
                    <b>The run could not complete.</b>
                    <p className="mt-1 text-sm text-slate-300">{r.error}</p>
                    <div className="mt-3"><Button onClick={() => askQuestion(r.question, r.scenario)}><RotateCcw size={15} />Retry</Button></div>
                  </motion.div>
                )}

                {r.status === 'done' && r.record && (
                  <>
                    {r.record.recovered && (
                      <motion.div initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} className="flex items-start gap-3 rounded-2xl border border-emerald-400/40 bg-emerald-400/10 p-4">
                        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-emerald-500">✓</span>
                        <div className="text-sm">
                          <b>Recovered automatically</b>
                          <p className="mt-1 text-slate-300">
                            The first query failed and ReAgent repaired it after {r.record.retry_count} retry attempt(s).
                          </p>
                        </div>
                      </motion.div>
                    )}
                    <ResultCard
                      record={r.record}
                      onAgain={() => askQuestion(r.question, r.scenario)}
                      onRecovery={() => nav('/recovery', { state: { runId: r.record.run_id } })}
                    />
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
        <div ref={bottom} />
      </div>

      <div className="sticky bottom-0 bg-gradient-to-t from-[#070914] via-[#070914]/95 to-transparent pt-3">
        <div className="flex items-end gap-2 rounded-2xl border border-white/10 bg-[#10162b] p-3 shadow-xl focus-within:border-violet-400/70">
          <textarea
            rows={1} value={text} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }}
            placeholder="Ask a business question, e.g. “What is the total revenue by region?”"
            className="max-h-36 flex-1 resize-none bg-transparent px-1 py-2 text-[15px] outline-none placeholder:text-slate-500"
          />
          <button onClick={submit} disabled={busy} className="grid size-10 place-items-center rounded-xl bg-gradient-to-r from-violet-500 to-blue-500 transition hover:scale-105 disabled:opacity-40" aria-label="Ask"><Send size={17} /></button>
        </div>
        <p className="mt-2 text-xs text-slate-500">Next run: <span className="text-slate-300">{scn.label}</span> — {scn.hint}</p>
      </div>
    </div>
  )
}

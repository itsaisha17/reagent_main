import { motion } from 'framer-motion'
import { Copy, Download, RotateCcw, ShieldCheck, Table2, Code2 } from 'lucide-react'
import { Badge, Button, Card, StatusBadge } from '@/components/ui'
import { useApp } from '@/context/AppContext'
import { runStatus, fmtMs } from '@/data/demo'

export default function ResultCard({ record, onAgain, onRecovery }) {
  const { toast } = useApp()
  const status = runStatus(record)
  const columns = record?.columns || []
  const rows = record?.result_preview || []
  const colCount = columns.length || (rows[0]?.length ?? 0)

  const text = [
    `Question: ${record?.question}`,
    `Mode: ${record?.mode}${record?.injector ? ` · injector: ${record.injector}` : ''}`,
    '',
    `Answer: ${record?.answer ?? '—'}`,
    '',
    'SQL:',
    record?.final_sql ?? '—',
  ].join('\n')

  const copy = async () => {
    try { await navigator.clipboard.writeText(text); toast('Result copied') } catch { toast('Copy failed') }
  }
  const download = () => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    a.download = `reagent-${record?.run_id ?? 'run'}.txt`
    a.click()
    toast('Download started')
  }

  return (
    <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}>
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h4 className="text-base font-semibold">Result</h4>
          <StatusBadge s={status} />
          <Badge>Mode: {record?.mode}</Badge>
          {record?.injector && <Badge tone="violet">Injected: {record.injector}</Badge>}
        </div>

        <p className="text-sm text-slate-200">{record?.answer || 'No answer was produced.'}</p>

        <div className="mt-4">
          <div className="mb-1.5 flex items-center gap-2 text-sm font-medium"><Table2 size={15} /> Result table</div>
          {rows.length === 0 ? (
            <p className="text-sm text-slate-400">The query returned no rows.</p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-white/10">
              <table className="w-full text-left text-sm">
                <thead className="bg-white/5 text-xs text-slate-400">
                  <tr>
                    {Array.from({ length: colCount }).map((_, c) => (
                      <th key={c} className="px-3 py-2 font-medium">{columns[c] ?? `Column ${c + 1}`}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, i) => (
                    <tr key={i} className="border-t border-white/10">
                      {row.map((cell, c) => <td key={c} className="px-3 py-2">{String(cell)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-1 text-xs text-slate-500">Showing up to 5 rows (the API returns a preview).</p>
        </div>

        <div className="mt-4">
          <div className="mb-1.5 flex items-center gap-2 text-sm font-medium"><Code2 size={15} /> SQL</div>
          <pre className="overflow-x-auto rounded-xl bg-black/40 p-3 font-mono text-xs text-cyan-200">{record?.final_sql || '—'}</pre>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-slate-400 sm:grid-cols-4">
          <div>Retries: <span className="text-slate-200">{record?.retry_count ?? 0}</span></div>
          <div>Total time: <span className="text-slate-200">{fmtMs(record?.total_time_ms)}</span></div>
          <div>LLM calls: <span className="text-slate-200">{record?.llm_calls ?? '—'}</span></div>
          <div>Validation: <span className="text-slate-200">{record?.validation_status ?? '—'}</span></div>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <Button onClick={copy}><Copy size={15} />Copy result</Button>
          <Button onClick={download}><Download size={15} />Download .txt</Button>
          {onRecovery && (
            <Button onClick={onRecovery}><ShieldCheck size={15} />Recovery timeline</Button>
          )}
          {onAgain && <Button onClick={onAgain}><RotateCcw size={15} />Run again</Button>}
        </div>
      </Card>
    </motion.div>
  )
}

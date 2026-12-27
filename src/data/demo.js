// Sample natural-language business questions the agent can actually answer on the
// sales database (customers, products, orders, order_items).
export const SAMPLE_QUESTIONS = [
  'What is the total revenue by region?',
  'How many orders were cancelled?',
  'Which products sell the most units?',
  'What is the average order value?',
  'How many customers are in each region?',
  'What is the total revenue for completed orders?',
]

// One label per run outcome, derived from a real run record.
export function runStatus(run) {
  if (!run) return 'idle'
  if (run.recovered) return 'recovered'
  if (run.execution_status && run.execution_status !== 'success') return 'failed'
  if (run.retries_exhausted) return 'failed'
  return 'success'
}

export const STATUS_LABEL = { success: 'Success', recovered: 'Recovered', failed: 'Failed', running: 'Running', idle: '—' }

export const fmtMs = (ms) =>
  ms == null ? '—' : ms >= 1000 ? (ms / 1000).toFixed(2) + ' s' : Math.round(ms) + ' ms'

export const fmtTime = (iso) => {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString()
}

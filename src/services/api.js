import axios from 'axios'

// The ReAgent FastAPI backend (uvicorn reagent.api:app --reload --port 8000).
// Its CORS default allows http://localhost:5173 and http://localhost:3000.
export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export const client = axios.create({ baseURL: API_URL, timeout: 120000 })

/*
  The UI's three scenarios are not simulations: each one maps to a real run with
  different mode/inject values, exactly as the agent's recovery loop expects.

  success   -> no failure injected, so the first query is the answer
  recovered -> rule mode repairs a syntax error on the first query
  failed    -> baseline mode cannot repair the same error
*/
export const SCENARIOS = [
  { key: 'success', label: 'Success', mode: null, inject: null, hint: 'No failure is injected.' },
  { key: 'recovered', label: 'Recovered', mode: 'rule', inject: 'syntax', hint: 'rule mode repairs an injected syntax error.' },
  { key: 'failed', label: 'Failed', mode: 'baseline', inject: 'syntax', hint: 'baseline mode cannot repair the same error.' },
]
export const DEFAULT_SCENARIO = 'success'
export const getScenario = (key) => SCENARIOS.find((s) => s.key === key) || SCENARIOS[0]

export async function getConfig() {
  const { data } = await client.get('/config')
  return data
}

export async function getRuns(limit = 50) {
  const { data } = await client.get('/runs', { params: { limit } })
  return data
}

export async function getRun(runId) {
  const { data } = await client.get(`/runs/${runId}`)
  return data
}

export async function ask({ question, mode = null, inject = null }) {
  const body = { question }
  if (mode) body.mode = mode
  if (inject) body.inject = inject
  const { data } = await client.post('/ask', body)
  return data
}

// Turn an axios error into a short, human-readable message for the UI.
export function apiError(err) {
  const detail = err?.response?.data?.detail ?? err?.response?.data
  if (typeof detail === 'string') return detail
  if (detail) return JSON.stringify(detail)
  if (err?.code === 'ERR_NETWORK') return `Cannot reach the ReAgent API at ${API_URL}.`
  return err?.message || 'Request failed'
}

import { useState, useCallback } from 'react'
import { useApp } from '@/context/AppContext'
import { ask, getScenario, apiError } from '@/services/api'

const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`

// Real runs against POST /ask. Each entry keeps the question, the scenario used
// and the full run record returned by the agent.
export function useAgentRun() {
  const { scenario, toast } = useApp()
  const [runs, setRuns] = useState([])
  const busy = runs.some((r) => r.status === 'running')

  const askQuestion = useCallback(async (question, scenarioKey = scenario) => {
    const scn = getScenario(scenarioKey)
    const id = uid()
    setRuns((p) => [...p, { id, question, scenario: scn.key, status: 'running', record: null, error: null }])
    try {
      const record = await ask({ question, mode: scn.mode, inject: scn.inject })
      setRuns((p) => p.map((r) => (r.id === id ? { ...r, status: 'done', record } : r)))
      return record
    } catch (err) {
      const error = apiError(err)
      setRuns((p) => p.map((r) => (r.id === id ? { ...r, status: 'error', error } : r)))
      toast('Run failed: ' + error)
      return null
    }
  }, [scenario, toast])

  return { runs, askQuestion, busy, clear: () => setRuns([]) }
}

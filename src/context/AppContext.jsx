import { createContext, useContext, useCallback, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { DEFAULT_SCENARIO } from '@/services/api'

const Ctx = createContext(null)
export const useApp = () => useContext(Ctx)

export function AppProvider({ children }) {
  // Which real run the next question triggers (see SCENARIOS in services/api.js).
  const [scenario, setScenario] = useState(DEFAULT_SCENARIO)
  const [msg, setMsg] = useState('')

  const toast = useCallback((m) => { setMsg(m); setTimeout(() => setMsg(''), 2600) }, [])

  return (
    <Ctx.Provider value={{ scenario, setScenario, toast }}>
      {children}
      <AnimatePresence>
        {msg && (
          <motion.div
            initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }}
            className="fixed bottom-6 left-1/2 z-50 -translate-x-1/2 rounded-xl border border-white/10 bg-[#121830] px-4 py-2 text-sm shadow-xl"
          >
            {msg}
          </motion.div>
        )}
      </AnimatePresence>
    </Ctx.Provider>
  )
}

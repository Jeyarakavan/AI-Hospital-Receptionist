import { createContext, useCallback, useContext, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Alert, Dialog } from './kit'
import { Form } from './form'

const ActionContext = createContext(null)
/** const { run, toast, ask } = useActions() */
export const useActions = () => useContext(ActionContext)

export function ActionProvider({ children }) {
  const queries = useQueryClient()
  const [toasts, setToasts] = useState([])
  const [question, setQuestion] = useState(null)
  const next = useRef(0)

  const toast = useCallback((text, tone = 'good') => {
    const id = ++next.current
    setToasts((t) => [...t, { id, text, tone }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === 'bad' ? 9000 : 4500)
  }, [])

  /** Ask in a dialog. Resolves with the form values, or null when cancelled. */
  const ask = useCallback((options) => new Promise((resolve) => {
    setQuestion({ ...options, done: (v) => { setQuestion(null); resolve(v) } })
  }), [])

  /**
   * Run a change, refresh the page data, and say what happened.
   * `call(extra)` is called again with the user's answer when a safety check needs one:
   * overrideKey 'reason' asks for a written reason, and true only asks for confirmation.
   */
  const run = useCallback(async (call, { done, overrideKey, confirmLabel = 'Continue anyway', quiet } = {}) => {
    try {
      const result = await call({})
      await queries.invalidateQueries()
      if (done) toast(done)
      return result ?? true // Some changes send nothing back.
    } catch (error) {
      if (error.warnings && overrideKey) {
        const needsReason = overrideKey.startsWith('reason:')
        const key = overrideKey.replace('reason:', '')
        const answer = await ask({
          title: 'Check before you continue', warnings: error.warnings, submit: confirmLabel,
          fields: needsReason ? [{ name: 'reason', label: 'Why is it safe to continue?', required: true, type: 'textarea', hint: 'This is saved in the record with your name.' }] : [],
        })
        if (!answer) return null
        return run(() => call({ [key]: needsReason ? answer.reason : true }), { done, quiet })
      }
      if (quiet) throw error
      toast(error.warnings?.join(' ') || error.message, 'bad')
      return null
    }
  }, [ask, queries, toast])

  return (
    <ActionContext.Provider value={{ run, toast, ask }}>
      {children}
      {question && (
        <Dialog title={question.title} onClose={() => question.done(null)}>
          <div className="space-y-4">
            {question.warnings?.map((w) => <Alert key={w} tone="warn">{w}</Alert>)}
            {question.text && <p>{question.text}</p>}
            <Form fields={question.fields || []} initial={question.initial} submit={question.submit} look={question.look}
              onSubmit={async (v) => question.done(v)} onCancel={() => question.done(null)} />
          </div>
        </Dialog>
      )}
      <div className="no-print pointer-events-none fixed inset-x-3 bottom-3 z-50 flex flex-col items-center gap-2" aria-live="polite">
        {toasts.map((t) => (
          <p key={t.id} className={`pointer-events-auto max-w-lg rounded-md px-4 py-3 font-bold text-white shadow-lg ${t.tone === 'bad' ? 'bg-red' : 'bg-ink'}`}>{t.text}</p>
        ))}
      </div>
    </ActionContext.Provider>
  )
}

export const reasonField = (label = 'Reason') => [{ name: 'reason', label, required: true, maxLength: 255 }]

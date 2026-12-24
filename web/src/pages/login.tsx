import { useState, type FormEvent } from 'react'
import { useAuth } from '../auth'
import { Field } from '../ui'

export function LoginPage() {
  const { login, expired } = useAuth()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await login(String(form.get('username')).trim(), String(form.get('password')))
    } catch (reason) {
      const message = (reason as Error).message
      setError(message === 'Invalid username or password.' ? 'Incorrect username or password.' : message)
      setBusy(false)
    }
  }
  return (
    <div className="login">
      <form className="card" onSubmit={submit}>
        <img src="/icon.svg" alt="" width="44" />
        <h1>IoT Data Delivery Control</h1>
        <p className="note">Sign in to view telemetry and delivery status.</p>
        {expired && !error && <div className="error-box" role="alert">Your session has ended. Please sign in again.</div>}
        {error && <div className="error-box" role="alert">{error}</div>}
        <Field label="Username"><input name="username" autoComplete="username" required minLength={2} autoFocus /></Field>
        <Field label="Password"><input name="password" type="password" autoComplete="current-password" required /></Field>
        <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </div>
  )
}

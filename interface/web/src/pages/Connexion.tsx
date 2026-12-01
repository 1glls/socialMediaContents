import { useState } from 'react'
import { api } from '../lib/api'
import { Bouton, Carte, Erreur } from '../ui'

export default function Connexion({ onOk }: { onOk: () => void }) {
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const valider = async (e: React.FormEvent) => {
    e.preventDefault()
    setEnvoi(true); setErreur('')
    try { await api('/api/connexion', { method: 'POST', json: { code } }); onOk() }
    catch { setErreur('Code incorrect. Il s’affiche dans le terminal au lancement de « python -m interface ».') }
    finally { setEnvoi(false) }
  }
  return (
    <div className="grid min-h-screen place-items-center px-4">
      <Carte className="w-full max-w-sm p-8">
        <div className="mb-6 grid h-11 w-11 place-items-center rounded-xl bg-zinc-900">
          <svg viewBox="0 0 24 24" className="h-5 w-5"><path d="M8 5.5l11 6.5-11 6.5z" fill="#F2C46D" /></svg>
        </div>
        <h1 className="text-[20px] font-semibold tracking-[-0.01em]">Studio CMCI Belgique</h1>
        <p className="mt-1 text-[13.5px] text-zinc-500">Saisis le code d’accès affiché sur le PC.</p>
        <form onSubmit={valider} className="mt-6 space-y-4">
          <input autoFocus inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} placeholder="0000-0000"
            className="h-12 w-full rounded-lg border border-zinc-200 bg-white px-4 text-center font-mono text-[18px] tracking-[.25em] outline-none focus:border-zinc-400 focus:ring-4 focus:ring-or/20 dark:border-white/10 dark:bg-white/[.04]" />
          {erreur && <Erreur texte={erreur} />}
          <Bouton variante="principal" className="w-full" disabled={!code || envoi}>{envoi ? 'Vérification…' : 'Entrer'}</Bouton>
        </form>
      </Carte>
    </div>
  )
}

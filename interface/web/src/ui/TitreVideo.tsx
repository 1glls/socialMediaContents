import { Check, Pencil, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '../lib/api'

const champ = 'h-9 rounded-lg border border-zinc-200 bg-white px-3 text-[14px] outline-none transition focus:border-zinc-400 focus:ring-4 focus:ring-or/15 dark:border-white/10 dark:bg-white/[.03]'

type Valeurs = { evenement: string; jour: string; orateur: string }

/** Titre d'une vidéo (événement · jour) modifiable sur place, avec l'orateur ; enregistré dans textes.yaml. */
export function TitreVideo({ id, titre, valeurs, onEnregistre, className = 'text-[26px] font-semibold tracking-[-0.02em]' }:
  { id: string; titre: string; valeurs: Valeurs; onEnregistre?: () => void; className?: string }) {
  const [edition, setEdition] = useState<Valeurs | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const enregistrer = async () => {
    if (!edition) return
    setEnvoi(true); setErreur('')
    try {
      await api(`/api/videos/${id}/titre`, { method: 'PUT', json: edition })
      setEdition(null); onEnregistre?.()
    } catch (e) { setErreur((e as Error).message) } finally { setEnvoi(false) }
  }
  if (!edition) return (
    <span className="group inline-flex items-center gap-2">
      <span className={className}>{titre}</span>
      <button type="button" title="Modifier le titre (événement, jour, orateur)" onClick={() => setEdition({ ...valeurs })}
        className="rounded-md p-1 text-zinc-400 opacity-60 transition hover:bg-zinc-100 hover:text-zinc-900 group-hover:opacity-100 dark:hover:bg-white/[.06] dark:hover:text-white">
        <Pencil className="h-4 w-4" />
      </button>
    </span>
  )
  const maj = (k: keyof Valeurs) => (e: React.ChangeEvent<HTMLInputElement>) => setEdition({ ...edition, [k]: e.target.value })
  return (
    <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); enregistrer() }}
      onKeyDown={(e) => { if (e.key === 'Escape') setEdition(null) }}>
      <input autoFocus value={edition.evenement} onChange={maj('evenement')} placeholder="Événement (CPJ 2026)" className={`${champ} w-44`} />
      <input value={edition.jour} onChange={maj('jour')} placeholder="Jour (Jour 3)" className={`${champ} w-28`} />
      <input value={edition.orateur} onChange={maj('orateur')} placeholder="Orateur (vide = masqué)" className={`${champ} w-52`} />
      <button type="submit" disabled={envoi} title="Enregistrer" className="grid h-9 w-9 place-items-center rounded-lg bg-zinc-900 text-white disabled:opacity-50 dark:bg-white dark:text-zinc-900"><Check className="h-4 w-4" /></button>
      <button type="button" onClick={() => setEdition(null)} title="Annuler (Échap)" className="grid h-9 w-9 place-items-center rounded-lg text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/[.06]"><X className="h-4 w-4" /></button>
      {erreur && <span className="text-[12.5px] text-red-600">{erreur}</span>}
    </form>
  )
}

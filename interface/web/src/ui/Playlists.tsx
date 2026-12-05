import clsx from 'clsx'
import { Check, ListVideo, Loader2, Plus, RefreshCw, Search, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../lib/api'
import { Bouton, Erreur, Segmente } from '.'

/** Playlist de la chaîne, telle que /api/publication/playlists la décrit. */
export type Playlist = { id: string; titre: string; visibilite: string; videos: number; miniature: string | null }

const VISIBILITES = [{ v: 'public', l: 'Publique' }, { v: 'unlisted', l: 'Non répertoriée' }, { v: 'private', l: 'Privée' }] as const
type Visibilite = (typeof VISIBILITES)[number]['v']
export const libelleVisibilite = (v: string) => VISIBILITES.find((x) => x.v === v)?.l ?? v

/** Playlists de la chaîne, chargées une fois (le serveur les garde 10 min), relues à la demande ou après une création. */
export function usePlaylists(actif: boolean) {
  const [liste, setListe] = useState<Playlist[] | null>(null)
  const [erreur, setErreur] = useState('')
  const [charge, setCharge] = useState(false)
  const charger = async (actualiser = false) => {
    setCharge(true); setErreur('')
    try { setListe((await api<{ playlists: Playlist[] }>(`/api/publication/playlists${actualiser ? '?actualiser=1' : ''}`)).playlists) }
    catch (e) { setErreur((e as Error).message) } finally { setCharge(false) }
  }
  useEffect(() => { if (actif && liste === null) charger() }, [actif])   // eslint-disable-line react-hooks/exhaustive-deps
  return { liste: liste ?? [], charge, erreur, charger, ajouter: (p: Playlist) => setListe([...(liste ?? []), p]) }
}

/** Noms des playlists choisies, pour une ligne de chapitre. */
export const nomsPlaylists = (ids: string[], liste: Playlist[]) =>
  ids.map((id) => liste.find((p) => p.id === id)?.titre ?? 'playlist inconnue').join(', ')

/** Fenêtre de choix : plusieurs playlists cochées, recherche, création d'une nouvelle playlist.
 *  `fixes` : playlists déjà attribuées qu'on ne peut plus retirer d'ici (vidéo déjà envoyée). */
export function ChoixPlaylists({ sujet, pl, valeur, fixes = [], note, onValider, onFermer }: {
  sujet: string; pl: ReturnType<typeof usePlaylists>; valeur: string[]; fixes?: string[]; note?: string
  onValider: (ids: string[]) => Promise<void> | void; onFermer: () => void
}) {
  const [choix, setChoix] = useState<string[]>([...new Set([...fixes, ...valeur])])
  const [filtre, setFiltre] = useState('')
  const [nouveau, setNouveau] = useState<{ titre: string; visibilite: Visibilite } | null>(null)
  const [occupe, setOccupe] = useState(false)
  const [msg, setMsg] = useState('')
  useEffect(() => {
    const echap = (e: KeyboardEvent) => { if (e.key === 'Escape') onFermer() }
    window.addEventListener('keydown', echap)
    return () => window.removeEventListener('keydown', echap)
  }, [onFermer])

  const basculer = (id: string) => !fixes.includes(id) && setChoix(choix.includes(id) ? choix.filter((x) => x !== id) : [...choix, id])
  const visibles = pl.liste.filter((p) => p.titre.toLowerCase().includes(filtre.trim().toLowerCase()))
  const creer = async () => {
    if (!nouveau?.titre.trim()) return
    setOccupe(true); setMsg('')
    try {
      const r = await api<{ playlist: Playlist }>('/api/publication/playlists', { method: 'POST', json: nouveau })
      pl.ajouter(r.playlist); setChoix([...choix, r.playlist.id]); setNouveau(null); setFiltre('')
    } catch (e) { setMsg((e as Error).message) } finally { setOccupe(false) }
  }
  const valider = async () => {
    setOccupe(true); setMsg('')
    try { await onValider(choix.filter((id) => !fixes.includes(id))) } catch (e) { setMsg((e as Error).message); setOccupe(false) }
  }

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-zinc-950/50 p-0 sm:items-center sm:p-4" onClick={onFermer}>
      <div className="flex max-h-[88vh] w-full max-w-lg flex-col overflow-hidden rounded-t-2xl bg-white shadow-xl sm:rounded-2xl dark:bg-zinc-900"
        onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3 border-b border-zinc-100 p-4 dark:border-white/[.06]">
          <div>
            <div className="flex items-center gap-2 text-[15px] font-semibold"><ListVideo className="h-4 w-4 text-or-fonce dark:text-or" />Playlists</div>
            <div className="mt-0.5 text-[12.5px] text-zinc-500">{sujet}</div>
          </div>
          <button type="button" onClick={onFermer} className="rounded p-1 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/[.06]" title="Fermer"><X className="h-4 w-4" /></button>
        </div>

        <div className="flex items-center gap-2 px-4 pt-3">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
            <input value={filtre} onChange={(e) => setFiltre(e.target.value)} placeholder="Chercher une playlist"
              className="h-9 w-full rounded-lg border border-zinc-200 bg-white pl-8 pr-2 text-[13px] dark:border-white/10 dark:bg-white/[.04]" />
          </div>
          <Bouton taille="sm" variante="fantome" disabled={pl.charge} onClick={() => pl.charger(true)} title="Relire les playlists de la chaîne">
            <RefreshCw className={clsx('h-3.5 w-3.5', pl.charge && 'animate-spin')} /></Bouton>
        </div>

        <div className="mt-2 min-h-[120px] flex-1 overflow-y-auto px-2">
          {pl.erreur && <div className="p-2"><Erreur texte={pl.erreur} /></div>}
          {pl.charge && !pl.liste.length && <div className="flex items-center gap-2 p-4 text-[13px] text-zinc-500"><Loader2 className="h-4 w-4 animate-spin" />Lecture des playlists…</div>}
          {!pl.charge && !pl.erreur && !visibles.length && <p className="p-4 text-[13px] text-zinc-500">{filtre ? 'Aucune playlist ne correspond.' : 'Aucune playlist sur la chaîne pour le moment.'}</p>}
          {visibles.map((p) => {
            const coche = choix.includes(p.id), fixe = fixes.includes(p.id)
            return (
              <button key={p.id} type="button" onClick={() => basculer(p.id)} disabled={fixe}
                className={clsx('flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left transition-colors',
                  coche ? 'bg-or-pale/60 dark:bg-or/[.08]' : 'hover:bg-zinc-50 dark:hover:bg-white/[.03]', fixe && 'cursor-default opacity-70')}>
                <span className={clsx('flex h-4 w-4 shrink-0 items-center justify-center rounded border',
                  coche ? 'border-[#B8862E] bg-[#B8862E] text-white' : 'border-zinc-300 dark:border-white/20')}>{coche && <Check className="h-3 w-3" />}</span>
                <span className="aspect-video w-14 shrink-0 overflow-hidden rounded bg-zinc-100 dark:bg-white/[.04]">
                  {p.miniature && <img src={p.miniature} alt="" className="h-full w-full object-cover" loading="lazy" />}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[13.5px] font-medium">{p.titre}</span>
                  <span className="block text-[11.5px] text-zinc-500">{libelleVisibilite(p.visibilite)} · {p.videos} vidéo{p.videos > 1 ? 's' : ''}{fixe ? ' · déjà dedans' : ''}</span>
                </span>
              </button>
            )
          })}
        </div>

        <div className="border-t border-zinc-100 p-4 dark:border-white/[.06]">
          {nouveau ? (
            <div className="space-y-2">
              <input value={nouveau.titre} autoFocus maxLength={150} placeholder="Titre de la nouvelle playlist"
                onChange={(e) => setNouveau({ ...nouveau, titre: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter') creer() }}
                className="h-9 w-full rounded-lg border border-zinc-200 bg-white px-3 text-[13px] dark:border-white/10 dark:bg-white/[.04]" />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Segmente valeur={nouveau.visibilite} onChange={(v) => setNouveau({ ...nouveau, visibilite: v })} choix={[...VISIBILITES]} />
                <div className="flex gap-1.5">
                  <Bouton taille="sm" variante="fantome" onClick={() => setNouveau(null)} disabled={occupe}>Annuler</Bouton>
                  <Bouton taille="sm" variante="principal" onClick={creer} disabled={occupe || !nouveau.titre.trim()}>
                    {occupe ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}Créer</Bouton>
                </div>
              </div>
            </div>
          ) : (
            <Bouton taille="sm" variante="fantome" onClick={() => setNouveau({ titre: filtre.trim(), visibilite: 'public' })}>
              <Plus className="h-3.5 w-3.5" />Nouvelle playlist</Bouton>
          )}
          {note && <p className="mt-3 text-[12px] text-zinc-500">{note}</p>}
          {msg && <div className="mt-3"><Erreur texte={msg} /></div>}
          <div className="mt-3 flex items-center justify-end gap-2">
            <Bouton variante="fantome" onClick={onFermer} disabled={occupe}>Annuler</Bouton>
            <Bouton variante="principal" onClick={valider} disabled={occupe || !!nouveau}>
              {occupe && !nouveau ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
              Valider{choix.length - fixes.length > 0 ? ` (${choix.length - fixes.length})` : ''}</Bouton>
          </div>
        </div>
      </div>
    </div>,
    document.body)
}

import clsx from 'clsx'
import { CalendarClock, Loader2, Lock } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { fichier } from '../lib/api'
import { Carte, Segmente } from '.'

/** Chapitre envoyé (ou en cours d'envoi), tel que /api/publication le décrit, avec sa vidéo source. */
export type Element = { video: string; source: string; id: number; titre: string; miniature: string | null
                        youtube_id: string | null; etat: string | null; publish_at: string | null; publie_le?: string | null }

type Filtre = 'toutes' | 'publiees' | 'programmees'
type Datee = { e: Element; t: Date; passe: boolean }

const DATE_H = 84                        // hauteur du bloc date au-dessus de l'axe (px)
const AXE_H = 28                         // rangée de l'axe (losanges)
const cleJour = (d: Date) => d.toLocaleDateString('fr-CA')
const heure = (d: Date) => d.toLocaleTimeString('fr-BE', { hour: '2-digit', minute: '2-digit' })

/** Date d'une vidéo sur la frise : publiée → date de publication lue sur YouTube ; programmée → date de sortie. */
function dateDe(e: Element, maintenant: Date): Datee | null {
  if (e.etat === 'public') {
    const iso = e.publie_le || e.publish_at
    return iso ? { e, t: new Date(iso), passe: true } : null
  }
  if (e.etat !== 'supprimée ou introuvable' && e.publish_at && new Date(e.publish_at) > maintenant)
    return { e, t: new Date(e.publish_at), passe: false }
  return null
}

/** Frise des publications : une colonne par jour, la date au-dessus de l'axe, les vidéos juste en dessous,
 *  le repère « aujourd'hui » entre ce qui est publié et ce qui est programmé. */
export function Calendrier({ elements, enCours }: { elements: Element[]; enCours: Element[] }) {
  const [filtre, setFiltre] = useState<Filtre>('toutes')
  const defile = useRef<HTMLDivElement>(null)
  const repere = useRef<HTMLDivElement>(null)
  const maintenant = new Date()
  const datees = elements.map((e) => dateDe(e, maintenant)).filter((x): x is Datee => !!x)
  const publiees = datees.filter((d) => d.passe), programmees = datees.filter((d) => !d.passe)
  const sansDate = elements.filter((e) => e.etat === 'private' && (!e.publish_at || new Date(e.publish_at) <= maintenant))
  const visibles = filtre === 'publiees' ? publiees : filtre === 'programmees' ? programmees : datees

  const jours = new Map<string, Datee[]>()
  for (const d of [...visibles].sort((a, b) => a.t.getTime() - b.t.getTime()))
    jours.set(cleJour(d.t), [...(jours.get(cleJour(d.t)) ?? []), d])
  const colonnes = [...jours.entries()]
  const avant = colonnes.filter(([, v]) => v.every((d) => d.passe))
  const apres = colonnes.filter(([, v]) => v.some((d) => !d.passe))
  const prochain = apres[0]?.[0]

  useEffect(() => {                                        // aujourd'hui vers le tiers gauche de la frise
    if (defile.current && repere.current)
      defile.current.scrollLeft = Math.max(0, repere.current.offsetLeft - (defile.current.clientWidth < 640 ? 8 : defile.current.clientWidth / 3))
  }, [filtre, colonnes.length])

  return (
    <Carte className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 p-5 pb-2">
        <div className="flex items-center gap-2 text-[16px] font-semibold"><CalendarClock className="h-4 w-4 text-or-fonce dark:text-or" />Calendrier de publication</div>
        <Segmente valeur={filtre} onChange={setFiltre} choix={[
          { v: 'toutes', l: `Toutes (${datees.length})` },
          { v: 'publiees', l: `Déjà publiées (${publiees.length})` },
          { v: 'programmees', l: `Programmées (${programmees.length})` }]} />
      </div>

      <div ref={defile} className="overflow-x-auto pb-4">
        <div className="relative flex min-w-full w-max items-start px-6 pt-4">
          {/* axe */}
          <div className="pointer-events-none absolute left-0 right-0 h-px bg-zinc-300 dark:bg-white/20" style={{ top: 16 + DATE_H + AXE_H / 2 }} />
          {avant.map(([k, v]) => <Colonne key={k} cle={k} videos={v} />)}
          <Aujourdhui ref={repere} enCours={enCours} vide={!colonnes.length}
            texte={!colonnes.length ? (filtre === 'publiees' ? 'Aucune vidéo publiée pour le moment.' : 'Aucune sortie programmée pour le moment.')
                   : !apres.length && filtre !== 'publiees' ? 'Aucune sortie programmée après aujourd’hui.' : ''} />
          {apres.map(([k, v]) => <Colonne key={k} cle={k} videos={v} prochain={k === prochain} />)}
        </div>
      </div>

      {sansDate.length > 0 && filtre !== 'publiees' && (
        <div className="border-t border-zinc-100 px-5 py-3 dark:border-white/[.05]">
          <div className="mb-2 flex items-center gap-1.5 text-[12.5px] font-medium text-zinc-500"><Lock className="h-3.5 w-3.5" />Privées sans date : à publier ou programmer dans Studio</div>
          <div className="flex flex-wrap gap-2">
            {sansDate.map((e) => (
              <a key={`${e.video}-${e.id}`} href={e.youtube_id ? `https://studio.youtube.com/video/${e.youtube_id}/edit` : undefined} target="_blank" rel="noreferrer"
                className="flex max-w-xs items-center gap-2 rounded-lg bg-zinc-50 py-1 pl-1 pr-3 text-[12.5px] hover:bg-zinc-100 dark:bg-white/[.03] dark:hover:bg-white/[.06]">
                <span className="aspect-video w-12 shrink-0 overflow-hidden rounded bg-zinc-100 dark:bg-white/[.04]">{e.miniature && <img src={fichier(e.miniature)} alt="" className="h-full w-full object-cover" loading="lazy" />}</span>
                <span className="truncate">{e.titre}</span>
              </a>
            ))}
          </div>
        </div>
      )}
    </Carte>
  )
}

function Colonne({ cle, videos, prochain }: { cle: string; videos: Datee[]; prochain?: boolean }) {
  const d = new Date(`${cle}T12:00:00`)
  const passe = videos.every((v) => v.passe)
  return (
    <div className="flex w-[184px] shrink-0 flex-col items-center px-2">
      <div className="flex flex-col items-center justify-end text-center" style={{ height: DATE_H }}>
        <span className="text-[11px] capitalize text-zinc-500">{d.toLocaleDateString('fr-BE', { weekday: 'long' })}</span>
        <span className={clsx('font-serif text-[40px] leading-none', prochain ? 'text-or-fonce dark:text-or' : passe ? 'text-zinc-400 dark:text-zinc-500' : 'text-zinc-800 dark:text-zinc-100')}>{d.getDate()}</span>
        <span className="mt-1.5 text-[10px] uppercase tracking-[.2em] text-zinc-500">{d.toLocaleDateString('fr-BE', { month: 'short', year: 'numeric' }).replace('.', '')}</span>
      </div>
      <div className="flex items-center justify-center" style={{ height: AXE_H }}>
        <span className={clsx('h-3 w-3 rotate-45',
          prochain ? 'h-3.5 w-3.5 bg-or shadow-[0_0_14px_3px_rgba(242,196,109,.55)]' : passe ? 'bg-emerald-500/70' : 'bg-or-fonce/70 dark:bg-or/60')} />
      </div>
      <div className="mt-2 flex w-full flex-col gap-2.5">
        {videos.map((v) => <CarteVideo key={`${v.e.video}-${v.e.id}`} v={v} />)}
      </div>
    </div>
  )
}

const Aujourdhui = ({ ref, enCours, texte, vide }: { ref: React.Ref<HTMLDivElement>; enCours: Element[]; texte: string; vide: boolean }) => (
  <div ref={ref} className={clsx('relative flex shrink-0 flex-col items-center px-3', vide || texte ? 'w-[230px]' : 'w-[120px]')}>
    <div className="flex flex-col items-center justify-end pb-1.5" style={{ height: DATE_H }}>
      <span className="text-[10.5px] font-semibold uppercase tracking-[.2em] text-terre">Aujourd’hui</span>
      <span className="text-[11px] text-zinc-500">{new Date().toLocaleDateString('fr-BE', { day: 'numeric', month: 'short' })}</span>
    </div>
    <div className="flex items-center justify-center" style={{ height: AXE_H }}>
      <span className="h-14 w-[2px] rounded-full bg-terre shadow-[0_0_8px_rgba(180,83,42,.6)]" />
    </div>
    {texte && <p className="mt-4 text-center text-[12.5px] italic text-zinc-500">{texte}</p>}
    {enCours.length > 0 && (
      <div className="mt-4 flex w-[168px] flex-col gap-2.5">
        {enCours.map((e) => <CarteVideo key={`${e.video}-${e.id}`} v={{ e, t: new Date(), passe: false }} envoi />)}
      </div>
    )}
  </div>
)

function CarteVideo({ v, envoi }: { v: Datee; envoi?: boolean }) {
  const { e } = v
  const contenu = (
    <>
      <div className="relative aspect-video w-full overflow-hidden rounded-md bg-zinc-100 dark:bg-white/[.04]">
        {e.miniature && <img src={fichier(e.miniature)} alt="" className={clsx('h-full w-full object-cover', v.passe && 'opacity-80')} loading="lazy" />}
        <span className={clsx('absolute left-1.5 top-1.5 flex items-center gap-1 rounded px-1.5 py-0.5 text-[10.5px] font-semibold tabular-nums',
          envoi ? 'bg-terre text-white' : v.passe ? 'bg-emerald-600/90 text-white' : 'bg-zinc-950/75 text-white')}>
          {envoi ? <><Loader2 className="h-3 w-3 animate-spin" />envoi en cours</> : v.passe ? `publiée · ${heure(v.t)}` : heure(v.t)}
        </span>
      </div>
      <div className="mt-1.5 line-clamp-2 text-center text-[12.5px] leading-snug text-zinc-800 dark:text-zinc-200">{e.titre}</div>
      <div className="truncate text-center text-[10.5px] text-zinc-500">{e.source} · ch. {e.id}</div>
    </>
  )
  return e.youtube_id
    ? <a href={`https://studio.youtube.com/video/${e.youtube_id}/edit`} target="_blank" rel="noreferrer" title={`${e.titre}\nOuvrir dans YouTube Studio`}
        className="block rounded-lg p-1 transition-colors hover:bg-zinc-50 dark:hover:bg-white/[.04]">{contenu}</a>
    : <div className="rounded-lg p-1">{contenu}</div>
}

import clsx from 'clsx'
import { CalendarClock, CalendarDays, Check, ExternalLink, Hourglass, ListVideo, Lock, Pencil, Plus, RefreshCw, Send, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, fichier, useApi, useFlux } from '../lib/api'
import { date, etatYoutube } from '../lib/format'
import { Badge, Bouton, Carte, Chargement, EnTete, Erreur, Ligne, Segmente, Vide } from '../ui'
import { Calendrier, type Element } from '../ui/Calendrier'
import { ChoixPlaylists, nomsPlaylists, usePlaylists } from '../ui/Playlists'
import { TitreVideo } from '../ui/TitreVideo'

type Pub = {
  reglages: { mode: Mode; delai_heures: number; planifier: boolean; heure: string; fuseau: string; par_jour: number; premier_jour: string; playlist_visibilite: string; playlists_auto: boolean }
  youtube: { connecte: boolean; chaine?: string; expiration?: string; actualisation?: { erreur?: string } }
  quota: { jour: number; par_video: number }
  videos: { id: string; titre: string; evenement: string; jour: string; orateur: string; films: number; publies: number
            chapitres: { id: number; titre: string; youtube_titre: string; film: string | null; miniature: string | null
                         youtube_id: string | null; etat_youtube: string | null; publish_at: string | null; publie_le: string | null; publier: unknown; playlists: string[] }[] }[]
}

type Mode = 'delai' | 'calendrier' | 'dates' | 'prive'
const MODES: { v: Mode; l: string }[] = [{ v: 'delai', l: 'Privé puis public' }, { v: 'calendrier', l: 'Calendrier' },
  { v: 'prive', l: 'Privé seulement' }]

/** Date ISO (UTC) → « AAAA-MM-JJTHH:MM » à l'heure du fuseau de la chaîne (valeur d'un champ datetime-local). */
function versLocal(iso: string | Date, fuseau: string): string {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: fuseau, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(iso)).map((x) => [x.type, x.value]))
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`
}
const jourSuivant = (j: string) => new Date(Date.UTC(+j.slice(0, 4), +j.slice(5, 7) - 1, +j.slice(8, 10) + 1)).toISOString().slice(0, 10)

/** Date proposée pour un chapitre : premier jour à partir de demain qui n'a pas encore `parJour` sorties
 *  (déjà planifiées ou choisies), à l'heure habituelle de la chaîne. */
function proposer(prises: string[], r: Pub['reglages']): string {
  const compte: Record<string, number> = {}
  for (const d of prises) compte[d.slice(0, 10)] = (compte[d.slice(0, 10)] ?? 0) + 1
  let j = jourSuivant(versLocal(new Date(), r.fuseau).slice(0, 10))
  if (r.premier_jour && r.premier_jour > j) j = r.premier_jour
  while ((compte[j] ?? 0) >= Math.max(1, r.par_jour)) j = jourSuivant(j)
  return `${j}T${r.heure || '18:00'}`
}
/** Date choisie encore acceptable (YouTube refuse une sortie passée ; marge de 15 min, comme le serveur). */
const dateValide = (v: string | undefined, fuseau: string) => !!v && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(v)
  && v > versLocal(new Date(Date.now() + 15 * 60_000), fuseau)
const champDate = 'rounded-md border border-zinc-200 bg-white px-2 py-1 text-[13px] tabular-nums dark:border-white/10 dark:bg-white/[.04]'

export default function Publication() {
  const { donnees: d, erreur, charge, recharger } = useApi<Pub>('/api/publication', 30000)
  const nav = useNavigate()
  const { flux } = useFlux()
  // envois en cours (étape « publication », détail « chapitre N · envoi ») : la page se recharge à chaque chapitre
  // envoyé et à la fin de chaque envoi ou synchronisation, pour que le calendrier suive sans attendre
  const envois = (flux?.actives ?? []).filter((a) => a.pipeline === 'publication' && a.actif && !a.termine)
    .map((a) => ({ video: a.video, id: Number(/chapitre (\d+) · envoi/.exec(a.detail ?? '')?.[1]) }))
    .filter((a) => a.id > 0)
  const signature = envois.map((a) => `${a.video}:${a.id}`).join('|') + '#' + (flux?.taches ?? [])
    .filter((t) => /^(Envoi|Synchronisation) YouTube/.test(t.titre)).map((t) => `${t.id}:${t.etat}`).join('|')
  useEffect(() => { if (flux) recharger() }, [signature])   // eslint-disable-line react-hooks/exhaustive-deps
  const [elements, enCours] = useMemo(() => {
    const source = (v: Pub['videos'][number]) => [v.evenement, v.jour].filter(Boolean).join(' · ') || v.titre
    const el = (v: Pub['videos'][number], c: Pub['videos'][number]['chapitres'][number]): Element => ({
      video: v.id, source: source(v), id: c.id, titre: c.youtube_titre || c.titre, miniature: c.miniature,
      youtube_id: c.youtube_id, etat: c.etat_youtube, publish_at: c.publish_at, publie_le: c.publie_le })
    const tous = (d?.videos ?? []).flatMap((v) => v.chapitres.filter((c) => c.youtube_id).map((c) => el(v, c)))
    const courants = envois.flatMap((a) => {
      const v = d?.videos.find((x) => x.id === a.video), c = v?.chapitres.find((x) => x.id === a.id)
      return v && c && !c.youtube_id ? [el(v, c)] : []
    })
    return [tous, courants]
  }, [d, signature])                                          // eslint-disable-line react-hooks/exhaustive-deps
  const [envoi, setEnvoi] = useState('')
  const [msg, setMsg] = useState('')
  const [choix, setChoix] = useState<Record<string, number[]>>({})          // chapitres cochés, par vidéo
  const [dates, setDates] = useState<Record<string, Record<number, string>>>({})   // sortie choisie sur la ligne, par vidéo
  const [edition, setEdition] = useState<{ video: string; id: number; valeur: string } | null>(null)   // chapitre envoyé
  const [enregistre, setEnregistre] = useState(false)
  const [listes, setListes] = useState<Record<string, Record<number, string[]>>>({})   // playlists choisies, par vidéo
  // fenêtre des playlists : chapitres en attente (`ids`) ou chapitre déjà envoyé (`envoye`)
  const [fenetre, setFenetre] = useState<{ video: string; ids: number[]; envoye?: number } | null>(null)
  const playlists = usePlaylists(!!d?.youtube.connecte)
  const [modeChoisi, setMode] = useState<Mode | null>(null)                 // null = réglage de la chaîne
  const [delaiChoisi, setDelai] = useState<number | null>(null)
  const mode = modeChoisi ?? d?.reglages.mode ?? 'delai'
  const delai = delaiChoisi ?? d?.reglages.delai_heures ?? 48
  const delaiValide = Number.isFinite(delai) && delai >= 1 && delai <= 720
  const [synchro, setSynchro] = useState<string | null>(null)              // '' = toutes les vidéos, sinon son id
  const [info, setInfo] = useState('')
  const synchroniser = async (video?: string) => {
    setSynchro(video ?? ''); setMsg(''); setInfo('')
    try {
      const r = await api<{ etats: { videos?: number; trouvees?: number; erreur?: string }; tache: unknown }>(
        '/api/publication/synchroniser', { method: 'POST', json: video ? { video } : {} })
      recharger()
      if (r.etats?.erreur) setMsg(`Statuts non relus : ${r.etats.erreur}`)
      else {
        const n = r.etats?.videos ?? 0, manque = n - (r.etats?.trouvees ?? n)
        setInfo(`État aligné sur YouTube Studio : ${n} vidéo${n > 1 ? 's' : ''} relue${n > 1 ? 's' : ''}`
          + (manque > 0 ? `, dont ${manque} supprimée${manque > 1 ? 's' : ''} ou introuvable${manque > 1 ? 's' : ''}` : '')
          + (r.tache ? '. Les titres corrigés dans Studio sont repris en tâche de fond (page Suivi).' : '.'))
      }
    } catch (e) { setMsg((e as Error).message) } finally { setSynchro(null) }
  }
  const envoyer = async (id: string, titre: string, ids: number[]) => {
    setEnvoi(id); setMsg('')
    const liste = [...ids].sort((a, b) => a - b)
    const choisies = Object.fromEntries(liste.filter((sid) => dates[id]?.[sid]).map((sid) => [sid, dates[id][sid]]))
    const avecDate = Object.entries(choisies).map(([sid, v]) => `${sid} le ${v.replace('T', ' à ')}`)
    const rangees = Object.fromEntries(liste.filter((sid) => listes[id]?.[sid]?.length).map((sid) => [sid, listes[id][sid]]))
    const sortie = liste.length === avecDate.length ? avecDate.join(', ')
      : (mode === 'delai' ? `public après ${delai} h` : mode === 'calendrier' ? 'calendrier' : 'privé')
        + (avecDate.length ? ` (${avecDate.join(', ')})` : '')
    try {
      await api('/api/taches', { method: 'POST', json: {
        titre: `Envoi YouTube · ${titre} · chapitre${liste.length > 1 ? 's' : ''} ${liste.join(', ')} · ${sortie}`,
        demande: { source: `outputs/${id}`, sorties: ['publication'], options: {
          SECTIONS: liste.join(','), 'publication.mode': mode, ...(mode === 'delai' ? { 'publication.delai_heures': delai } : {}),
          ...(avecDate.length ? { 'publication.dates': choisies } : {}),
          ...(Object.keys(rangees).length ? { 'publication.playlists': rangees } : {}) } } } })
      nav('/suivi')
    } catch (e) { setMsg((e as Error).message) } finally { setEnvoi('') }
  }
  const changerDate = async (video: string, id: number, valeur: string | null) => {
    setEnregistre(true); setMsg(''); setInfo('')
    try {
      await api('/api/publication/date', { method: 'POST', json: { video, chapitre: id, date: valeur } })
      setEdition(null); recharger()
      setInfo(valeur ? `Chapitre ${id} : sortie le ${valeur.replace('T', ' à ')}.` : `Chapitre ${id} : reste privé, sans date de sortie.`)
    } catch (e) { setMsg((e as Error).message) } finally { setEnregistre(false) }
  }
  const ajouterPlaylists = async (video: string, id: number, ids: string[]) => {
    if (!ids.length) { setFenetre(null); return }
    await api('/api/publication/playlists/ajouter', { method: 'POST', json: { video, chapitre: id, playlists: ids } })
    setFenetre(null); recharger(); playlists.charger(true)
    setInfo(`Chapitre ${id} ajouté à ${ids.length} playlist${ids.length > 1 ? 's' : ''}.`)
  }
  if (charge && !d) return <Chargement />
  if (erreur) return <Erreur texte={erreur} />
  if (!d) return null
  const r = d.reglages
  const parJour = Math.floor(d.quota.jour / d.quota.par_video)
  const maintenant = new Date()
  const planifiees = d.videos.flatMap((v) => v.chapitres).filter((c) => c.youtube_id && c.etat_youtube !== 'public'
    && c.publish_at && new Date(c.publish_at) > maintenant).map((c) => versLocal(c.publish_at!, r.fuseau))
  const toutesChoisies = () => Object.values(dates).flatMap((x) => Object.values(x))
  return (
    <>
      <EnTete titre="Publication YouTube" sous="Les vidéos partent toujours en privé ; tu relis dans YouTube Studio avant leur sortie."
        actions={<Bouton disabled={!d.youtube.connecte || synchro !== null} onClick={() => synchroniser()}
          title="Aligne l'interface sur YouTube Studio : statut (privé, planifié, public, supprimé), date de sortie et titres corrigés">
          <RefreshCw className={clsx('h-4 w-4', synchro === '' && 'animate-spin')} />Synchroniser avec YouTube</Bouton>} />
      <div className="grid gap-4 md:grid-cols-3">
        <Carte className="p-5">
          <div className="flex items-center gap-2 text-[13px] text-zinc-500">{mode === 'delai' ? <Hourglass className="h-4 w-4" /> : mode === 'calendrier' ? <CalendarClock className="h-4 w-4" /> : <Lock className="h-4 w-4" />}Mode des prochains envois</div>
          <div className="mt-2"><Segmente valeur={mode} choix={MODES} onChange={setMode} /></div>
          {mode === 'delai' && (
            <label className="mt-3 flex items-center gap-2 text-[13px]">Public
              <input type="number" min={1} max={720} step={1} value={Number.isFinite(delai) ? delai : ''} onChange={(e) => setDelai(e.target.valueAsNumber)}
                className="w-20 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[13px] dark:border-white/10 dark:bg-white/[.04]" />
              h après l’envoi</label>
          )}
          <p className="mt-2 text-[12.5px] text-zinc-500">{mode === 'delai'
            ? `Envoyé en privé, puis publié automatiquement ${delai} h plus tard${r.par_jour ? ` (${r.par_jour} par jour au plus : plusieurs chapitres sont espacés)` : ''}. Tu peux changer la date dans Studio.`
            : mode === 'calendrier' ? `Privé, puis public ${r.par_jour} par jour à ${r.heure} (${r.fuseau})${r.premier_jour ? `, à partir du ${date(r.premier_jour)}` : ''}.`
            : mode === 'dates' ? 'Privé, sans date pour les chapitres dont tu n’as pas choisi la sortie.'
            : 'Reste privé jusqu’à ce que tu le publies dans Studio.'}
            {' '}Une date choisie sur la ligne d’un chapitre (champ « Sortie ») passe avant ce mode.
            {(modeChoisi || delaiChoisi) && <> <button type="button" className="underline" onClick={() => { setMode(null); setDelai(null) }}>Revenir au réglage de la chaîne</button></>}</p>
          {mode === 'delai' && !delaiValide && <p className="mt-1 text-[12.5px] text-red-600">Délai entre 1 et 720 heures.</p>}
        </Carte>
        <Carte className="p-5">
          <div className="text-[13px] text-zinc-500">Chaîne</div>
          <div className="mt-2 text-[17px] font-semibold">{d.youtube.connecte ? (d.youtube.chaine || 'Connectée') : 'Non connectée'}</div>
          <p className="mt-1 text-[12.5px] text-zinc-500">{d.youtube.connecte ? (d.youtube.actualisation?.erreur ? `Statuts non relus : ${d.youtube.actualisation.erreur}` : 'Statuts relus toutes les 10 min, ou tout de suite avec « Synchroniser ».') : 'Lance « python -m montage.publication » une fois sur le PC.'}</p>
        </Carte>
        <Carte className="p-5">
          <div className="text-[13px] text-zinc-500">Quota gratuit</div>
          <div className="mt-2 text-[17px] font-semibold">≈ {parJour} vidéos par jour</div>
          <p className="mt-1 text-[12.5px] text-zinc-500">{d.quota.jour.toLocaleString('fr-BE')} unités ; au-delà, l’envoi reprend le lendemain.</p>
        </Carte>
      </div>
      <p className="mt-3 text-[12.5px] text-zinc-500">Mode par défaut et autres réglages dans <code>data/montage_chaine.yaml</code> (bloc <code>publication</code>), ou par traitement à l’étape Options.</p>
      {msg && <div className="mt-4"><Erreur texte={msg} /></div>}
      {info && <div className="mt-4 rounded-lg bg-emerald-50 px-4 py-2.5 text-[13px] text-emerald-800 dark:bg-emerald-400/10 dark:text-emerald-300">{info}</div>}

      <div className="mt-6"><Calendrier elements={elements} enCours={enCours} /></div>

      <div className="mt-8 space-y-5">
        {d.videos.length === 0 && <Vide titre="Aucun film monté" texte="Les films apparaissent ici après le montage, prêts à être envoyés." />}
        {d.videos.map((v) => {
          const enAttente = v.chapitres.filter((c) => c.film && !c.youtube_id).map((c) => c.id)
          const attente = enAttente.length
          const coches = (choix[v.id] ?? []).filter((x) => enAttente.includes(x))
          const datesV = dates[v.id] ?? {}
          const cocher = (ids: number[]) => setChoix({ ...choix, [v.id]: ids })
          const basculer = (sid: number) => cocher(coches.includes(sid) ? coches.filter((x) => x !== sid) : [...coches, sid])
          const choisir = (sid: number, val: string) => {          // une date choisie coche le chapitre
            setDates({ ...dates, [v.id]: { ...datesV, [sid]: val } })
            if (val && !coches.includes(sid)) cocher([...coches, sid])
          }
          const listesV = listes[v.id] ?? {}
          const datesManquantes = coches.some((sid) => datesV[sid] && !dateValide(datesV[sid], r.fuseau))
          const jours = Math.ceil(coches.length / parJour)
          return (
            <Carte key={v.id} className="overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 p-5">
                <div>
                  <TitreVideo id={v.id} titre={v.titre} valeurs={{ evenement: v.evenement, jour: v.jour, orateur: v.orateur }} onEnregistre={recharger} className="text-[16px] font-semibold" />
                  <div className="text-[12.5px] text-zinc-500">{v.films} films · {v.publies} envoyés · {attente} en attente</div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {v.publies > 0 && (
                    <Bouton taille="sm" variante="fantome" disabled={!d.youtube.connecte || synchro !== null} onClick={() => synchroniser(v.id)}
                      title="Statuts et titres corrigés dans YouTube Studio pour cette vidéo">
                      <RefreshCw className={clsx('h-3.5 w-3.5', synchro === v.id && 'animate-spin')} />Synchroniser</Bouton>
                  )}
                  {attente > 0 && <>
                    <Bouton taille="sm" variante="fantome" disabled={!coches.length || !d.youtube.connecte} onClick={() => setFenetre({ video: v.id, ids: coches })}
                      title="Mêmes playlists pour tous les chapitres cochés"><ListVideo className="h-3.5 w-3.5" />Playlists</Bouton>
                    <Bouton taille="sm" variante="fantome" onClick={() => cocher(enAttente)}>Tout cocher</Bouton>
                    <Bouton taille="sm" variante="fantome" onClick={() => setChoix({ ...choix, [v.id]: [] })} disabled={!coches.length}>Aucun</Bouton>
                  </>}
                  <Bouton variante="principal" disabled={!coches.length || !d.youtube.connecte || envoi === v.id || (mode === 'delai' && !delaiValide) || datesManquantes} onClick={() => envoyer(v.id, v.titre, coches)}>
                    <Send className="h-4 w-4" />{coches.length ? `Envoyer ${coches.length} chapitre${coches.length > 1 ? 's' : ''}` : 'Coche les chapitres à envoyer'}
                  </Bouton>
                </div>
              </div>
              {datesManquantes && (
                <div className="mx-5 mb-4 rounded-lg bg-red-50 px-4 py-2.5 text-[12.5px] text-red-700 dark:bg-red-400/10 dark:text-red-300">
                  Une date de sortie choisie est passée ou trop proche : choisis une date à venir (au moins 15 min), ou vide le champ.
                </div>
              )}
              {coches.length > parJour && (
                <div className="mx-5 mb-4 rounded-lg bg-or-pale px-4 py-2.5 text-[12.5px] text-or-fonce dark:bg-or/10 dark:text-or">
                  {coches.length} chapitres cochés : environ {parJour} partent aujourd’hui (quota gratuit), les autres à la relance des jours suivants ({jours} jours en tout). L’envoi suit l’ordre des chapitres.
                </div>
              )}
              <div className="divide-y divide-zinc-100 border-t border-zinc-100 dark:divide-white/[.04] dark:border-white/[.05]">
                {v.chapitres.map((c) => {
                  const coche = coches.includes(c.id), possible = !!c.film && !c.youtube_id
                  return (
                  <label key={c.id} className={clsx('flex items-center gap-4 px-5 py-3 transition-colors', possible ? 'cursor-pointer hover:bg-zinc-50 dark:hover:bg-white/[.02]' : 'opacity-70', coche && 'bg-or-pale/50 dark:bg-or/[.06]')}>
                    <input type="checkbox" checked={coche} disabled={!possible} onChange={() => basculer(c.id)}
                      className="h-4 w-4 shrink-0 accent-[#B8862E] disabled:opacity-30" />
                    <div className="aspect-video w-24 shrink-0 overflow-hidden rounded-md bg-zinc-100 dark:bg-white/[.04]">{c.miniature && <img src={fichier(c.miniature)} alt="" className="h-full w-full object-cover" loading="lazy" />}</div>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13.5px] font-medium">{c.youtube_titre || c.titre}</div>
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-zinc-500">Chapitre {c.id}
                        {possible && <>
                          <span>· Sortie</span>
                          <input type="datetime-local" value={datesV[c.id] ?? ''} title={`Date et heure de sortie (heure de ${r.fuseau}) ; vide = selon le mode choisi en haut`}
                            onFocus={(e) => { if (!datesV[c.id]) { e.preventDefault(); choisir(c.id, proposer([...planifiees, ...toutesChoisies()], r)) } }}
                            onChange={(e) => choisir(c.id, e.target.value)}
                            className={clsx(champDate, 'py-0.5 text-[12.5px]', datesV[c.id] && !dateValide(datesV[c.id], r.fuseau) && 'border-red-400 dark:border-red-400/60',
                              !datesV[c.id] && 'text-zinc-400')} />
                          {datesV[c.id]
                            ? <button type="button" onClick={(e) => { e.preventDefault(); choisir(c.id, '') }} title="Effacer : sortie selon le mode choisi en haut"
                                className="rounded p-0.5 hover:bg-zinc-100 dark:hover:bg-white/[.06]"><X className="h-3.5 w-3.5" /></button>
                            : <span className="italic">selon le mode</span>}
                        </>}
                        {(possible || c.youtube_id) && <>
                          <span>· Playlists</span>
                          {(() => {
                            const ids = possible ? listesV[c.id] ?? [] : c.playlists
                            const noms = nomsPlaylists(ids, playlists.liste)
                            return possible || d.youtube.connecte ? (
                              <button type="button" disabled={!d.youtube.connecte}
                                onClick={(e) => { e.preventDefault(); setFenetre(possible ? { video: v.id, ids: [c.id] } : { video: v.id, ids: [], envoye: c.id }) }}
                                title={possible ? 'Playlists où ranger ce chapitre à l’envoi' : 'Ajouter ce chapitre à d’autres playlists'}
                                className="inline-flex max-w-[22rem] items-center gap-1 rounded-md border border-zinc-200 px-1.5 py-0.5 text-[12px] hover:bg-zinc-50 disabled:opacity-50 dark:border-white/10 dark:hover:bg-white/[.04]">
                                {!possible && <Plus className="h-3 w-3 shrink-0" />}
                                <span className={clsx('truncate', !ids.length && 'italic text-zinc-400')}>{ids.length ? noms : possible ? 'aucune' : 'ajouter'}</span>
                              </button>
                            ) : <span className="truncate">{ids.length ? noms : 'aucune'}</span>
                          })()}
                        </>}
                      </div>
                    </div>
                    {c.youtube_id ? (() => {
                      const modifiable = c.etat_youtube === 'private' && !!d.youtube.connecte
                      const ouvert = edition?.video === v.id && edition.id === c.id
                      if (ouvert) return (
                        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                          <input type="datetime-local" value={edition.valeur} autoFocus title={`Heure de ${r.fuseau}`}
                            onChange={(e) => setEdition({ ...edition, valeur: e.target.value })} className={champDate} />
                          <Bouton taille="sm" variante="principal" disabled={enregistre || !dateValide(edition.valeur, r.fuseau)}
                            onClick={() => changerDate(v.id, c.id, edition.valeur)}><Check className="h-3.5 w-3.5" />Programmer</Bouton>
                          <Bouton taille="sm" variante="fantome" disabled={enregistre} onClick={() => changerDate(v.id, c.id, null)}
                            title="Reste privé, sans date : tu le publies toi-même dans Studio"><Lock className="h-3.5 w-3.5" />Sans date</Bouton>
                          <Bouton taille="sm" variante="fantome" disabled={enregistre} onClick={() => setEdition(null)} title="Annuler"><X className="h-3.5 w-3.5" /></Bouton>
                        </div>
                      )
                      return (
                        <div className="flex shrink-0 items-center gap-1.5">
                          <a href={`https://studio.youtube.com/video/${c.youtube_id}/edit`} target="_blank" rel="noreferrer">
                            <Badge ton={c.etat_youtube === 'public' ? 'ok' : 'info'}>{etatYoutube(c.etat_youtube, c.publish_at)}{c.publish_at && c.etat_youtube !== 'public' ? ` · ${date(c.publish_at, true)}` : ''} <ExternalLink className="h-3 w-3" /></Badge>
                          </a>
                          {modifiable && (
                            <Bouton taille="sm" variante="fantome" title="Choisir la date et l’heure de sortie"
                              onClick={() => setEdition({ video: v.id, id: c.id, valeur: c.publish_at && new Date(c.publish_at) > maintenant
                                ? versLocal(c.publish_at, r.fuseau) : proposer([...planifiees, ...toutesChoisies()], r) })}>
                              {c.publish_at && new Date(c.publish_at) > maintenant ? <Pencil className="h-3.5 w-3.5" /> : <CalendarDays className="h-3.5 w-3.5" />}
                              {c.publish_at && new Date(c.publish_at) > maintenant ? 'Date' : 'Programmer'}</Bouton>
                          )}
                        </div>
                      )
                    })() : <Badge>en attente</Badge>}
                  </label>
                  )
                })}
              </div>
            </Carte>
          )
        })}
      </div>
      {fenetre && (() => {
        const v = d.videos.find((x) => x.id === fenetre.video)
        if (!v) return null
        if (fenetre.envoye !== undefined) {
          const c = v.chapitres.find((x) => x.id === fenetre.envoye)
          return <ChoixPlaylists sujet={`Chapitre ${fenetre.envoye} · ${c?.youtube_titre || c?.titre || ''} (déjà envoyé : ajout seulement, 50 unités de quota par playlist)`}
            pl={playlists} valeur={[]} fixes={c?.playlists ?? []} onFermer={() => setFenetre(null)}
            onValider={(ids) => ajouterPlaylists(v.id, fenetre.envoye!, ids)} />
        }
        const lv = listes[v.id] ?? {}
        return <ChoixPlaylists sujet={fenetre.ids.length > 1 ? `${fenetre.ids.length} chapitres cochés : ${fenetre.ids.sort((a, b) => a - b).join(', ')}` : `Chapitre ${fenetre.ids[0]}`}
          pl={playlists} valeur={fenetre.ids.length === 1 ? lv[fenetre.ids[0]] ?? [] : [...new Set(fenetre.ids.flatMap((sid) => lv[sid] ?? []))]}
          note="Le chapitre y est rangé à son envoi (50 unités de quota par playlist), en plus de la playlist de sa série."
          onFermer={() => setFenetre(null)}
          onValider={(ids) => {
            const nv = { ...lv, ...Object.fromEntries(fenetre.ids.map((sid) => [sid, ids])) }
            setListes({ ...listes, [v.id]: nv })
            if (ids.length) setChoix({ ...choix, [v.id]: [...new Set([...(choix[v.id] ?? []), ...fenetre.ids])] })
            setFenetre(null)
          }} />
      })()}
      <Carte className="mt-6 p-5"><Ligne libelle="Playlists des séries">{r.playlists_auto ? `créées automatiquement (${r.playlist_visibilite})` : 'désactivées'}</Ligne></Carte>
    </>
  )
}

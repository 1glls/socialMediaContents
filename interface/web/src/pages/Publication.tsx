import clsx from 'clsx'
import { CalendarClock, ExternalLink, Lock, Send } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, fichier, useApi } from '../lib/api'
import { date, etatYoutube } from '../lib/format'
import { Badge, Bouton, Carte, Chargement, EnTete, Erreur, Ligne, Vide } from '../ui'
import { TitreVideo } from '../ui/TitreVideo'

type Pub = {
  reglages: { planifier: boolean; heure: string; fuseau: string; par_jour: number; premier_jour: string; playlist_visibilite: string; playlists_auto: boolean }
  youtube: { connecte: boolean; chaine?: string; expiration?: string; actualisation?: { erreur?: string } }
  quota: { jour: number; par_video: number }
  videos: { id: string; titre: string; evenement: string; jour: string; orateur: string; films: number; publies: number
            chapitres: { id: number; titre: string; youtube_titre: string; film: string | null; miniature: string | null
                         youtube_id: string | null; etat_youtube: string | null; publish_at: string | null; publier: unknown }[] }[]
}

export default function Publication() {
  const { donnees: d, erreur, charge, recharger } = useApi<Pub>('/api/publication', 30000)
  const nav = useNavigate()
  const [envoi, setEnvoi] = useState('')
  const [msg, setMsg] = useState('')
  const [choix, setChoix] = useState<Record<string, number[]>>({})          // chapitres cochés, par vidéo
  const envoyer = async (id: string, titre: string, ids: number[]) => {
    setEnvoi(id); setMsg('')
    const liste = [...ids].sort((a, b) => a - b)
    try {
      await api('/api/taches', { method: 'POST', json: {
        titre: `Envoi YouTube · ${titre} · chapitre${liste.length > 1 ? 's' : ''} ${liste.join(', ')}`,
        demande: { source: `outputs/${id}`, sorties: ['publication'], options: { SECTIONS: liste.join(',') } } } })
      nav('/suivi')
    } catch (e) { setMsg((e as Error).message) } finally { setEnvoi('') }
  }
  if (charge && !d) return <Chargement />
  if (erreur) return <Erreur texte={erreur} />
  if (!d) return null
  const r = d.reglages
  const parJour = Math.floor(d.quota.jour / d.quota.par_video)
  return (
    <>
      <EnTete titre="Publication YouTube" sous="Les vidéos partent toujours en privé ; tu relis et publies dans YouTube Studio." />
      <div className="grid gap-4 md:grid-cols-3">
        <Carte className="p-5">
          <div className="flex items-center gap-2 text-[13px] text-zinc-500">{r.planifier ? <CalendarClock className="h-4 w-4" /> : <Lock className="h-4 w-4" />}Mode d’envoi</div>
          <div className="mt-2 text-[17px] font-semibold">{r.planifier ? 'Privé, sortie planifiée' : 'Privé, sans date'}</div>
          <p className="mt-1 text-[12.5px] text-zinc-500">{r.planifier ? `${r.par_jour} par jour à ${r.heure} (${r.fuseau})${r.premier_jour ? `, à partir du ${date(r.premier_jour)}` : ''}` : 'Reste privé jusqu’à ce que tu le publies dans Studio.'}</p>
        </Carte>
        <Carte className="p-5">
          <div className="text-[13px] text-zinc-500">Chaîne</div>
          <div className="mt-2 text-[17px] font-semibold">{d.youtube.connecte ? (d.youtube.chaine || 'Connectée') : 'Non connectée'}</div>
          <p className="mt-1 text-[12.5px] text-zinc-500">{d.youtube.connecte ? (d.youtube.actualisation?.erreur ? `Statuts non relus : ${d.youtube.actualisation.erreur}` : 'Statuts relus sur YouTube toutes les 10 min.') : 'Lance « python -m montage.publication » une fois sur le PC.'}</p>
        </Carte>
        <Carte className="p-5">
          <div className="text-[13px] text-zinc-500">Quota gratuit</div>
          <div className="mt-2 text-[17px] font-semibold">≈ {parJour} vidéos par jour</div>
          <p className="mt-1 text-[12.5px] text-zinc-500">{d.quota.jour.toLocaleString('fr-BE')} unités ; au-delà, l’envoi reprend le lendemain.</p>
        </Carte>
      </div>
      <p className="mt-3 text-[12.5px] text-zinc-500">Réglages dans <code>data/montage_chaine.yaml</code> (bloc <code>publication</code>), ou par traitement à l’étape Options.</p>
      {msg && <div className="mt-4"><Erreur texte={msg} /></div>}

      <div className="mt-8 space-y-5">
        {d.videos.length === 0 && <Vide titre="Aucun film monté" texte="Les films apparaissent ici après le montage, prêts à être envoyés." />}
        {d.videos.map((v) => {
          const enAttente = v.chapitres.filter((c) => c.film && !c.youtube_id).map((c) => c.id)
          const attente = enAttente.length
          const coches = (choix[v.id] ?? []).filter((x) => enAttente.includes(x))
          const basculer = (sid: number) => setChoix({ ...choix, [v.id]: coches.includes(sid) ? coches.filter((x) => x !== sid) : [...coches, sid] })
          const jours = Math.ceil(coches.length / parJour)
          return (
            <Carte key={v.id} className="overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 p-5">
                <div>
                  <TitreVideo id={v.id} titre={v.titre} valeurs={{ evenement: v.evenement, jour: v.jour, orateur: v.orateur }} onEnregistre={recharger} className="text-[16px] font-semibold" />
                  <div className="text-[12.5px] text-zinc-500">{v.films} films · {v.publies} envoyés · {attente} en attente</div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {attente > 0 && <>
                    <Bouton taille="sm" variante="fantome" onClick={() => setChoix({ ...choix, [v.id]: enAttente })}>Tout cocher</Bouton>
                    <Bouton taille="sm" variante="fantome" onClick={() => setChoix({ ...choix, [v.id]: [] })} disabled={!coches.length}>Aucun</Bouton>
                  </>}
                  <Bouton variante="principal" disabled={!coches.length || !d.youtube.connecte || envoi === v.id} onClick={() => envoyer(v.id, v.titre, coches)}>
                    <Send className="h-4 w-4" />{coches.length ? `Envoyer ${coches.length} chapitre${coches.length > 1 ? 's' : ''}` : 'Coche les chapitres à envoyer'}
                  </Bouton>
                </div>
              </div>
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
                    <div className="min-w-0 flex-1"><div className="truncate text-[13.5px] font-medium">{c.youtube_titre || c.titre}</div><div className="text-[12px] text-zinc-500">Chapitre {c.id}</div></div>
                    {c.youtube_id ? (
                      <a href={`https://studio.youtube.com/video/${c.youtube_id}/edit`} target="_blank" rel="noreferrer" className="shrink-0">
                        <Badge ton={c.etat_youtube === 'public' ? 'ok' : 'info'}>{etatYoutube(c.etat_youtube, c.publish_at)}{c.publish_at && c.etat_youtube !== 'public' ? ` · ${date(c.publish_at, true)}` : ''} <ExternalLink className="h-3 w-3" /></Badge>
                      </a>
                    ) : <Badge>en attente</Badge>}
                  </label>
                  )
                })}
              </div>
            </Carte>
          )
        })}
      </div>
      <Carte className="mt-6 p-5"><Ligne libelle="Playlists des séries">{r.playlists_auto ? `créées automatiquement (${r.playlist_visibilite})` : 'désactivées'}</Ligne></Carte>
    </>
  )
}

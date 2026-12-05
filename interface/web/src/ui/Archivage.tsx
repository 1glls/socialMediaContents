import clsx from 'clsx'
import { Archive, ArchiveRestore, HardDrive, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, useApi } from '../lib/api'
import { Badge, Bouton, Carte, Chargement, Interrupteur } from '.'

type Ligne = { id: string; titre: string; chapitres: number; films: number; publies: number; en_cours: boolean
               pc: { go: number; films: number; source_go: number }
               archive: { elements: number; go: number; date: string } }
type Stockage = { monte: boolean; etiquette: string; libre_go?: number; pc_libre_go: number; videos: Ligne[] }

const go = (n: number) => `${n.toLocaleString('fr-BE', { maximumFractionDigits: 1 })} Go`

/** Archivage des gros fichiers (films, rendus, audio, et la source si on veut) sur le disque SAVE, vidéo par vidéo
 *  ou toutes les vidéos entièrement publiées d'un coup. Textes, miniatures et sous-titres restent sur le PC. */
export function Archivage() {
  const { donnees: s, erreur, recharger } = useApi<Stockage>('/api/stockage', 60000)
  const [source, setSource] = useState(false)
  const [envoi, setEnvoi] = useState('')
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null)

  const aLiberer = (v: Ligne) => v.pc.go + (source ? v.pc.source_go : 0)
  const publiee = (v: Ligne) => v.films > 0 && v.publies >= v.films
  const pretes = (s?.videos ?? []).filter((v) => publiee(v) && aLiberer(v) >= 0.05 && !v.en_cours)

  const lancer = async (ids: string[], restaurer = false) => {
    const lignes = (s?.videos ?? []).filter((v) => ids.includes(v.id))
    const total = lignes.reduce((n, v) => n + (restaurer ? v.archive.go : aLiberer(v)), 0)
    const nonPublies = lignes.filter((v) => !publiee(v) && v.pc.films > 0)
    const question = restaurer
      ? `Remettre sur le PC les fichiers archivés de « ${lignes.map((v) => v.titre).join(' », « ')} » (${go(total)}) ?\n\nPC : ${go(s?.pc_libre_go ?? 0)} libres.`
      : `Déplacer vers ${s?.etiquette ?? 'SAVE'} les gros fichiers de « ${lignes.map((v) => v.titre).join(' », « ')} » (${go(total)}) ?\n\n`
        + `Films, rendus et audio${source ? ', et la vidéo source' : ''} partent sur le disque d’archive ; textes, miniatures et sous-titres restent ici.`
        + (nonPublies.length ? `\n\nAttention : ${nonPublies.map((v) => v.titre).join(', ')} a encore des films non publiés (il faudra restaurer avant l’envoi).` : '')
    if (!confirm(question)) return
    setEnvoi(ids.length === 1 ? ids[0] : '*'); setMessage(null)
    try {
      await api('/api/stockage/archiver', { method: 'POST', json: { videos: ids, source: !restaurer && source, restaurer } })
      setMessage({ ok: true, texte: `${restaurer ? 'Restauration' : 'Archivage'} lancé (${ids.length} vidéo${ids.length > 1 ? 's' : ''}). Avancement dans Suivi.` })
    } catch (e) { setMessage({ ok: false, texte: (e as Error).message }) }
    finally { setEnvoi(''); setTimeout(recharger, 1500) }
  }

  const monter = async () => {
    try { await api('/api/stockage/monter', { method: 'POST' }); recharger() }
    catch (e) { setMessage({ ok: false, texte: (e as Error).message }) }
  }

  return (
    <Carte className="mt-6 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 pb-3 pt-5">
        <div>
          <h2 className="titre-section flex items-center gap-2"><Archive className="h-3.5 w-3.5" />Archivage</h2>
          {s && <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-zinc-500">
            <span className="flex items-center gap-1"><HardDrive className="h-3.5 w-3.5" />PC : <b className={clsx('font-medium', s.pc_libre_go < 5 ? 'text-red-600 dark:text-red-400' : s.pc_libre_go < 15 ? 'text-amber-600' : 'text-zinc-700 dark:text-zinc-300')}>{go(s.pc_libre_go)} libres</b></span>
            <span className="flex items-center gap-1"><HardDrive className="h-3.5 w-3.5" />{s.etiquette} : {s.monte
              ? <b className="font-medium text-zinc-700 dark:text-zinc-300">{go(s.libre_go ?? 0)} libres</b>
              : <button onClick={monter} className="text-amber-700 underline-offset-2 hover:underline dark:text-amber-300">démonté · remonter</button>}</span>
          </p>}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-[13px] text-zinc-600 dark:text-zinc-300"
            title="La vidéo d'origine (data/) part aussi sur le disque d'archive : plus de place libérée">
            <Interrupteur actif={source} onChange={setSource} />avec la vidéo source
          </label>
          <Bouton variante="principal" taille="sm" disabled={!pretes.length || !!envoi} onClick={() => lancer(pretes.map((v) => v.id))}
            title="Toutes les vidéos dont chaque film est déjà sur YouTube">
            {envoi === '*' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Archive className="h-4 w-4" />}
            Archiver les vidéos publiées{pretes.length ? ` (${pretes.length} · ${go(pretes.reduce((n, v) => n + aLiberer(v), 0))})` : ''}
          </Bouton>
        </div>
      </div>
      {message && (
        <div className={clsx('mx-5 mb-3 rounded-lg px-3 py-2 text-[13px]', message.ok ? 'bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-300')}>
          {message.texte} {message.ok && <Link to="/suivi" className="font-medium underline underline-offset-2">Voir le suivi</Link>}
        </div>
      )}
      {erreur ? <p className="px-5 pb-5 text-[13px] text-red-600">{erreur}</p> : !s ? <div className="pb-5"><Chargement /></div> : (
        <div className="divide-y divide-zinc-100 border-t border-zinc-100 dark:divide-white/[.05] dark:border-white/[.05]">
          {s.videos.map((v) => {
            const libre = aLiberer(v)
            return (
              <div key={v.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 text-[13.5px]">
                <div className="w-full min-w-0 sm:w-auto sm:flex-1">
                  <Link to={`/videos/${v.id}`} className="font-medium hover:underline">{v.titre}</Link>
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-zinc-500">
                    <span>sur le PC : <b className="font-medium text-zinc-700 dark:text-zinc-300">{go(v.pc.go)}</b>{v.pc.films ? ` · ${v.pc.films} film${v.pc.films > 1 ? 's' : ''}` : ''}</span>
                    {v.pc.source_go > 0 && <span>source : {go(v.pc.source_go)}</span>}
                    {v.archive.elements > 0 && <span>sur SAVE : {go(v.archive.go)} (le {v.archive.date})</span>}
                  </div>
                </div>
                <div className="ml-auto flex items-center gap-2">
                  {v.en_cours ? <Badge ton="actif" point>traitement en cours</Badge>
                    : publiee(v) ? <Badge ton="ok">tout publié</Badge>
                    : v.films > 0 ? <Badge ton="attention">{v.publies}/{v.films} publiés</Badge> : null}
                  {v.archive.elements > 0 && (
                    <Bouton variante="fantome" taille="sm" disabled={!!envoi || v.en_cours} onClick={() => lancer([v.id], true)}>
                      <ArchiveRestore className="h-4 w-4" />Restaurer
                    </Bouton>
                  )}
                  <Bouton taille="sm" disabled={libre < 0.05 || !!envoi || v.en_cours} onClick={() => lancer([v.id])}
                    title={libre < 0.05 ? 'Rien de lourd sur le PC pour cette vidéo' : `Libère ${go(libre)} sur le PC`}>
                    {envoi === v.id ? <Loader2 className="h-4 w-4 animate-spin" /> : <Archive className="h-4 w-4" />}Archiver
                  </Bouton>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </Carte>
  )
}

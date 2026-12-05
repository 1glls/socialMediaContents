import clsx from 'clsx'
import { Archive, ArchiveRestore, ArrowLeft, ArrowRight, BookOpen, ChevronDown, ClipboardCheck, Download, ExternalLink, PencilLine, Play, RefreshCw, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, fichier, useApi } from '../lib/api'
import { duree, etatYoutube, horloge } from '../lib/format'
import type { Chapitre, Detail } from '../lib/types'
import { Badge, Barre, Bouton, Carte, Chargement, EnTete, Erreur } from '../ui'
import { Corrections, nbProblemes } from '../ui/Corrections'
import { TitreVideo } from '../ui/TitreVideo'

function CarteChapitre({ c, video, corriger, onCorriger, onEnregistre }:
  { c: Chapitre; video: string; corriger: boolean; onCorriger: () => void; onEnregistre: () => void }) {
  const [ouvert, setOuvert] = useState(false)
  const n = nbProblemes(c)
  const [lecture, setLecture] = useState(false)
  return (
    <Carte id={`chapitre-${c.id}`} className="scroll-mt-6 overflow-hidden">
      <div className="flex flex-col gap-4 p-4 sm:flex-row">
        <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-lg bg-zinc-100 dark:bg-white/[.04] sm:w-[220px]">
          {lecture && c.film ? <video src={fichier(c.film)} controls autoPlay className="h-full w-full bg-black" />
            : c.miniature ? <img src={fichier(c.miniature)} alt="" className="h-full w-full object-cover" loading="lazy" />
            : <div className="grid h-full place-items-center text-[12px] text-zinc-400">pas encore de miniature</div>}
          {c.film && !lecture && (
            <button onClick={() => setLecture(true)} className="absolute inset-0 grid place-items-center bg-black/0 transition hover:bg-black/30">
              <span className="grid h-11 w-11 place-items-center rounded-full bg-white/90 shadow"><Play className="ml-0.5 h-5 w-5 text-zinc-900" fill="currentColor" /></span>
            </button>
          )}
          <span className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-white">{duree(c.duree_s, true)}</span>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[12px] font-medium tabular-nums text-zinc-400">#{c.id} · {horloge(c.debut)}</span>
            {c.a_reprendre ? <Badge ton="attention">à reprendre : {c.a_reprendre}</Badge> : c.titre ? <Badge ton="ok">textes</Badge> : null}
            {c.film && <Badge ton="ok">{c.film_archive ? 'film archivé (SAVE)' : 'film'}</Badge>}
            {c.youtube_id ? <a href={`https://youtu.be/${c.youtube_id}`} target="_blank" rel="noreferrer"><Badge ton="info">YouTube · {etatYoutube(c.etat_youtube, c.publish_at)} <ExternalLink className="h-3 w-3" /></Badge></a> : null}
            {c.publier === false || c.publier === 'False' ? <Badge>non publié</Badge> : null}
            {n > 0 && <Badge ton="attention">{n} à corriger</Badge>}
          </div>
          <h3 className="mt-1.5 text-[15.5px] font-semibold leading-snug">{c.youtube_titre || c.titre || c.titre_section}</h3>
          {c.titre && c.youtube_titre && c.titre !== c.youtube_titre && <div className="text-[12.5px] text-zinc-500">Titre court : {c.titre}</div>}
          <p className="mt-1.5 line-clamp-2 text-[13px] leading-relaxed text-zinc-500 dark:text-zinc-400">{c.theme}</p>
          {c.alerte && <div className="mt-2 flex items-center gap-1.5 text-[12.5px] text-amber-700 dark:text-amber-300"><TriangleAlert className="h-3.5 w-3.5" />{c.alerte}</div>}
          <div className="mt-2 flex items-center gap-4">
            <button onClick={() => setOuvert(!ouvert)} className="flex items-center gap-1 text-[12.5px] font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-white">
              Détails<ChevronDown className={clsx('h-4 w-4 transition', ouvert && 'rotate-180')} />
            </button>
            <button onClick={onCorriger} className={clsx('flex items-center gap-1 text-[12.5px] font-medium',
              corriger ? 'text-zinc-900 dark:text-white' : n > 0 ? 'text-amber-700 hover:text-amber-900 dark:text-amber-300' : 'text-zinc-500 hover:text-zinc-900 dark:hover:text-white')}>
              <PencilLine className="h-3.5 w-3.5" />{corriger ? 'Fermer les corrections' : 'Corriger'}
            </button>
          </div>
        </div>
      </div>
      {ouvert && (
        <div className="grid gap-5 border-t border-zinc-100 bg-zinc-50/60 p-4 text-[13px] dark:border-white/[.05] dark:bg-white/[.015] md:grid-cols-2">
          <div className="space-y-3">
            {c.miniature_texte && <div><div className="text-[11.5px] font-medium uppercase tracking-wider text-zinc-400">Miniature</div>{c.miniature_texte}</div>}
            {c.extrait_texte && <div><div className="text-[11.5px] font-medium uppercase tracking-wider text-zinc-400">Extrait d’ouverture</div><span className="italic">« {c.extrait_texte} »</span></div>}
            {c.verset_ref && <div className="flex items-center gap-1.5"><BookOpen className="h-3.5 w-3.5 text-zinc-400" />{c.verset_ref}</div>}
            {c.youtube_description && <div><div className="text-[11.5px] font-medium uppercase tracking-wider text-zinc-400">Description</div><p className="whitespace-pre-line leading-relaxed">{c.youtube_description}</p></div>}
          </div>
          <div className="space-y-3">
            {c.chapitres_youtube && <div><div className="text-[11.5px] font-medium uppercase tracking-wider text-zinc-400">Chapitres YouTube</div><pre className="whitespace-pre-wrap font-sans leading-relaxed">{c.chapitres_youtube}</pre></div>}
            <div className="flex flex-wrap gap-2">
              {c.film && <a href={fichier(c.film)} download><Bouton taille="sm"><Download className="h-3.5 w-3.5" />Film</Bouton></a>}
              {c.miniature && <a href={fichier(c.miniature)} download><Bouton taille="sm"><Download className="h-3.5 w-3.5" />Miniature</Bouton></a>}
              {c.sous_titres && <a href={fichier(c.sous_titres)} download><Bouton taille="sm"><Download className="h-3.5 w-3.5" />Sous-titres</Bouton></a>}
            </div>
          </div>
        </div>
      )}
      {corriger && <Corrections video={video} c={c} onEnregistre={onEnregistre} />}
    </Carte>
  )
}

export default function Video() {
  const { id } = useParams()
  const nav = useNavigate()
  const { donnees: v, erreur, charge, recharger } = useApi<Detail>(`/api/videos/${id}`, 15000)
  const [corriger, setCorriger] = useState<number | null>(null)
  const ouvrirCorrections = (sid: number) => {
    setCorriger(sid)
    setTimeout(() => document.getElementById(`chapitre-${sid}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
  }
  const archiver = async (restaurer: boolean) => {
    const source = !restaurer && confirm('Archiver aussi la vidéo source (data/) ?\n\nOK = oui (plus de place libérée) · Annuler = seulement films, rendus et audio')
    if (!restaurer && !confirm(`Déplacer les gros fichiers de « ${v?.titre} » vers le disque SAVE ?`)) return
    try { await api(`/api/videos/${id}/archiver`, { method: 'POST', json: { restaurer, source } }); nav('/suivi') }
    catch (e) { alert((e as Error).message) }
  }
  if (charge && !v) return <Chargement />
  if (erreur) return <Erreur texte={erreur} />
  if (!v) return null
  const s = v.sorties
  const aCorriger = v.chapitres_detail.filter((c) => nbProblemes(c) > 0)
  const etapes = [
    ['Transcription', s.transcription ? 1 : 0], ['Chapitres', s.themes ? 1 : 0], ['Textes', s.textes / Math.max(1, v.chapitres)],
    ['Sous-titres', s.sous_titres / Math.max(1, v.chapitres)], ['Films', s.films / Math.max(1, v.chapitres)], ['Publiés', s.publies / Math.max(1, v.chapitres)],
  ] as const
  return (
    <>
      <Link to="/" className="mb-4 inline-flex items-center gap-1.5 text-[13px] text-zinc-500 hover:text-zinc-900 dark:hover:text-white"><ArrowLeft className="h-4 w-4" />Tableau de bord</Link>
      <EnTete titre={<TitreVideo id={v.id} titre={v.titre} valeurs={{ evenement: v.evenement, jour: v.jour, orateur: v.orateur }} onEnregistre={recharger} />} sous={[v.orateur, duree(v.duree_s, true), `${v.chapitres} chapitres`, v.modele_themes && `thèmes : ${({ openai: 'modèle local (Ollama)', none: 'résumé extractif', transformers: 'modèle sur GPU', anthropic: 'Claude' } as Record<string, string>)[v.modele_themes] ?? v.modele_themes}`].filter(Boolean).join(' · ')}
        actions={<>
          {s.themes && <Bouton onClick={() => nav(`/videos/${v.id}/validation`)} title="Thèmes des chapitres et corrections de la transcription"><ClipboardCheck className="h-4 w-4" />Validation</Bouton>}
          <Bouton onClick={() => archiver(false)} title="Films, rendus et audio partent sur le disque SAVE ; textes et miniatures restent ici"><Archive className="h-4 w-4" />Archiver</Bouton>
          {v.archive.elements > 0 && <Bouton variante="fantome" onClick={() => archiver(true)}><ArchiveRestore className="h-4 w-4" />Restaurer</Bouton>}
          <Bouton variante="principal" onClick={() => nav(`/nouveau?source=outputs/${v.id}&sorties=films`)}><RefreshCw className="h-4 w-4" />Traiter</Bouton>
        </>} />
      {v.archive.elements > 0 && (
        <Carte className="mb-6 flex flex-wrap items-center justify-between gap-3 p-4 text-[13px]">
          <span className="flex items-center gap-2"><Archive className="h-4 w-4 text-or-fonce dark:text-or" />{v.archive.elements} éléments archivés sur SAVE ({v.archive.go.toLocaleString('fr-BE')} Go) le {v.archive.date}</span>
          <span className="truncate text-[12px] text-zinc-500">{v.archive.dossier}</span>
        </Carte>
      )}

      {(v.a_valider?.length ?? 0) > 0 && (
        <Link to={`/videos/${v.id}/validation`} className="mb-6 block">
          <Carte className="flex flex-wrap items-center justify-between gap-3 border-amber-300 bg-amber-50/60 p-5 dark:border-amber-500/30 dark:bg-amber-500/[.05]">
            <span className="flex items-center gap-2 text-[14.5px] font-medium"><ClipboardCheck className="h-5 w-5 text-amber-700 dark:text-amber-300" />
              Le montage attend ta validation : chapitres {v.a_valider!.join(', ')}</span>
            <span className="flex items-center gap-1 text-[13.5px] font-medium text-amber-800 dark:text-amber-200">Valider <ArrowRight className="h-4 w-4" /></span>
          </Carte>
        </Link>
      )}

      {v.progression?.actif && (
        <Carte className="mb-6 p-5"><div className="mb-2 flex justify-between text-[13.5px]"><span className="font-medium">En cours · {v.progression.etapes.find((e) => e.etat === 'en_cours')?.libelle}</span><span className="tabular-nums">{Math.round(v.progression.pourcentage)} %</span></div><Barre valeur={v.progression.pourcentage} active /></Carte>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {etapes.map(([l, f]) => (
          <Carte key={l} className="p-4">
            <div className="text-[12.5px] text-zinc-500">{l}</div>
            <div className="mt-2 text-[18px] font-semibold tabular-nums">{Math.round(100 * Math.min(1, f))} %</div>
            <div className="mt-2"><Barre valeur={100 * f} taille="sm" ton={f >= 1 ? 'ok' : 'or'} /></div>
          </Carte>
        ))}
      </div>

      {(v.rapport.priorite.length > 0 || v.rapport.textes.length > 0 || v.a_reprendre.length > 0 || aCorriger.length > 0) && (
        <Carte className="mt-6 border-amber-200 bg-amber-50/50 p-5 dark:border-amber-500/20 dark:bg-amber-500/[.04]">
          <h2 className="mb-2 flex items-center gap-2 text-[14px] font-semibold text-amber-800 dark:text-amber-200"><TriangleAlert className="h-4 w-4" />À regarder à la publication</h2>
          <ul className="space-y-1 text-[13px] text-amber-900/80 dark:text-amber-100/80">
            {v.a_reprendre.length > 0 && <li>Textes à reprendre (brouillon simple) : chapitres {v.a_reprendre.join(', ')} — <code>/rediger {v.id} {v.a_reprendre.join(',')}</code> dans Claude Code.</li>}
            {v.rapport.priorite.length > 0 && <li>Contrôle technique : chapitres {v.rapport.priorite.join(', ')}.</li>}
            {v.rapport.textes.map((t) => <li key={t}>{t}</li>)}
          </ul>
          {aCorriger.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-amber-200/70 pt-3 text-[13px] dark:border-amber-500/15">
              <span className="text-amber-900/80 dark:text-amber-100/80">Corriger à la main :</span>
              {aCorriger.map((c) => (
                <Bouton key={c.id} taille="sm" onClick={() => ouvrirCorrections(c.id)} title={c.youtube_titre || c.titre || ''}>
                  <PencilLine className="h-3.5 w-3.5" />Chapitre {c.id} · {nbProblemes(c)}
                </Bouton>
              ))}
            </div>
          )}
        </Carte>
      )}

      <h2 className="titre-section mb-3 mt-8">Chapitres</h2>
      <div className="space-y-3">{v.chapitres_detail.map((c) => <CarteChapitre key={c.id} c={c} video={v.id} corriger={corriger === c.id}
        onCorriger={() => setCorriger(corriger === c.id ? null : c.id)} onEnregistre={recharger} />)}</div>

      {v.fichiers.length > 0 && (
        <>
          <h2 className="titre-section mb-3 mt-8">Fichiers du découpage</h2>
          <Carte className="divide-y divide-zinc-100 dark:divide-white/[.05]">
            {v.fichiers.map((f) => (
              <a key={f.nom} href={fichier(f.chemin)} target="_blank" rel="noreferrer" className="flex items-center justify-between px-4 py-3 text-[13.5px] hover:bg-zinc-50 dark:hover:bg-white/[.02]">
                <span className="font-mono text-[12.5px]">{f.nom}</span><span className="text-[12px] tabular-nums text-zinc-500">{(f.taille / 1024).toFixed(0)} Ko</span>
              </a>
            ))}
          </Carte>
        </>
      )}
    </>
  )
}

import clsx from 'clsx'
import { ArrowLeft, ArrowRight, BookPlus, Check, CheckCircle2, CloudOff, CloudUpload, Loader2, NotebookPen, PencilLine, Play, RotateCcw, Square, TextCursorInput, TriangleAlert, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, useApi } from '../lib/api'
import type { ChapitreValidation, ElementValidation, PageValidation } from '../lib/types'
import { Badge, Bouton, Carte, Chargement, EnTete, Erreur } from '../ui'

/** Validation manuelle avant le rendu : thème de chaque chapitre (Analyste) et mots douteux de la transcription
 *  (glossaire, orthographe, Correcteur), avec le passage autour et l'écoute. Pensée pour le téléphone. */

type Choix = { decision: 'accepte' | 'refuse' | 'manuel'; texte: string; retenir: boolean; note: string }
/** Passage autour d'un mot douteux réécrit à la main (fautes que le lexique ne voit pas : mot connu mais faux). */
type Contexte = { gauche?: string; droite?: string }
type Brouillon = { theme: string; short_title: string; description: string; choix: Record<number, Choix>; contextes: Record<number, Contexte> }

const ORIGINES: Record<ElementValidation['origine'], { l: string; ton: 'ok' | 'info' | 'attention' | 'neutre' }> = {
  glossaire: { l: 'Glossaire', ton: 'ok' }, orthographe: { l: 'Orthographe', ton: 'ok' },
  correcteur: { l: 'Agent Correcteur', ton: 'info' }, garde: { l: 'Mot inconnu gardé', ton: 'attention' },
  repete: { l: 'Mot répété (langues ?)', ton: 'attention' }, sans_reponse: { l: 'Mot inconnu', ton: 'attention' },
  main: { l: 'Passage corrigé à la main', ton: 'info' },
}
// 16 px : en dessous, l'iPhone zoome dans le champ au toucher
const champ = 'w-full rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-[16px] leading-snug outline-none transition focus:border-zinc-400 focus:ring-4 focus:ring-or/15 dark:border-white/10 dark:bg-white/[.03] sm:text-[14.5px]'
const corrige = (e: ElementValidation) => !!e.propose
const mots = (t: string) => t.split(/\s+/).filter(Boolean)          // \s : aussi l'espace insécable avant ? ! : ;
const memes = (a: string, b: string) => mots(a).join(' ') === mots(b).join(' ')
/** Passages réellement modifiés (ce qui part au serveur à la validation). */
function contextesModifies(c: ChapitreValidation, b: Brouillon) {
  const out: Record<number, Contexte> = {}
  for (const e of c.elements) {
    const x = b.contextes[e.i]
    if (!x) continue
    const m: Contexte = {}
    if (x.gauche != null && !memes(x.gauche, e.gauche)) m.gauche = x.gauche
    if (x.droite != null && !memes(x.droite, e.droite)) m.droite = x.droite
    if (m.gauche != null || m.droite != null) out[e.i] = m
  }
  return out
}

/** Différence mot à mot (plus longue sous-suite commune) : pour montrer ce qui a changé dans un passage. */
function difference(avant: string, apres: string) {
  const a = mots(avant), b = mots(apres)
  const L = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--)
    L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1])
  const out: { t: string; k: 'egal' | 'ajout' | 'retrait' }[] = []
  let i = 0, j = 0
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) { out.push({ t: a[i], k: 'egal' }); i++; j++ }
    else if (j < b.length && (i >= a.length || L[i][j + 1] >= L[i + 1][j])) out.push({ t: b[j++], k: 'ajout' })
    else out.push({ t: a[i++], k: 'retrait' })
  }
  return out
}

function Passage({ avant, apres }: { avant: string; apres: string }) {
  return <>{difference(avant, apres).map((x, k) => (
    <span key={k}>{k > 0 && ' '}{x.k === 'egal' ? x.t
      : x.k === 'ajout' ? <span className="rounded bg-emerald-50 px-0.5 font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200">{x.t}</span>
      : <span className="rounded bg-red-50 px-0.5 text-red-700 line-through dark:bg-red-500/15 dark:text-red-300">{x.t}</span>}</span>))}</>
}

/** Point de départ d'un chapitre : ce qui est enregistré, puis le brouillon sauvegardé par-dessus (reprise). */
function depart(c: ChapitreValidation): Brouillon {
  const base: Omit<Brouillon, 'contextes'> = {
    theme: c.theme, short_title: c.short_title, description: c.description,
    choix: Object.fromEntries(c.elements.map((e) => [e.i, {
      decision: e.decision ?? 'accepte', texte: e.propose ?? e.mot, retenir: false, note: e.note ?? '',
    }])),
  }
  const br = c.brouillon as Partial<Brouillon> | null
  if (!br) return { ...base, contextes: {} }
  const choix = { ...base.choix }
  for (const [i, x] of Object.entries(br.choix ?? {})) if (choix[Number(i)]) choix[Number(i)] = { ...choix[Number(i)], ...x }
  return { theme: br.theme ?? base.theme, short_title: br.short_title ?? base.short_title, description: br.description ?? base.description, choix,
    contextes: br.contextes ?? {} }
}

const heure = (t: number) => new Date(t * 1000).toLocaleTimeString('fr-BE', { hour: '2-digit', minute: '2-digit' })

/** Un seul lecteur pour toute la page : quelques secondes autour du mot. */
function useEcoute(video: string) {
  const audio = useRef<HTMLAudioElement | null>(null)
  const [charge, setCharge] = useState(false)
  useEffect(() => () => audio.current?.pause(), [])
  const [joue, setJoue] = useState<string | null>(null)
  const jouer = (cle: string, debut: number | null, fin: number | null) => {
    audio.current?.pause()
    if (joue === cle) { setJoue(null); return }
    if (debut == null || fin == null) return
    const a = new Audio(`/api/videos/${video}/ecoute?debut=${debut}&fin=${fin}`)
    audio.current = a
    setJoue(cle); setCharge(true)
    a.oncanplay = () => setCharge(false)
    a.onended = () => setJoue(null)
    a.onerror = () => { setJoue(null); setCharge(false); alert('Écoute impossible (audio archivé ?)') }
    a.play().catch(() => { setJoue(null); setCharge(false) })
  }
  return { joue, charge, jouer }
}

function CarteMot({ e, choix, onChoix, contexte, onContexte, ecoute }:
  { e: ElementValidation; choix: Choix; onChoix: (c: Choix) => void; contexte: Contexte | undefined
    onContexte: (c: Contexte | undefined) => void; ecoute: ReturnType<typeof useEcoute> }) {
  const o = ORIGINES[e.origine]
  const enCours = ecoute.joue === `mot-${e.i}`
  const passageEnCours = ecoute.joue === `passage-${e.i}`
  const gauche = contexte?.gauche ?? e.gauche, droite = contexte?.droite ?? e.droite
  const passageModifie = !memes(gauche, e.gauche) || !memes(droite, e.droite)
  const [edition, setEdition] = useState(false)
  const [noteOuverte, setNoteOuverte] = useState(!!choix.note)
  const noteChangee = choix.note.trim() !== (e.note_glossaire ?? '').trim()
  const final = choix.decision === 'manuel' ? choix.texte : choix.decision === 'accepte' && e.propose ? e.propose : e.mot
  const change = final !== e.mot
  // retenir : une correction → rubrique corrections du glossaire ; un mot gardé → mots admis
  const peutRetenir = (!(choix.decision === 'accepte' && e.origine === 'glossaire') || (!!choix.note.trim() && noteChangee))
    && (change || /^\S+$/.test(e.mot)) && !(e.origine === 'main' && /\s/.test(e.mot))
  const bouton = (actif: boolean) => clsx('flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-[14px] font-medium transition',
    actif ? 'border-zinc-900 bg-zinc-900 text-white dark:border-or dark:bg-or dark:text-zinc-950'
      : 'border-zinc-200 bg-white text-zinc-700 active:bg-zinc-100 dark:border-white/10 dark:bg-white/[.03] dark:text-zinc-200')
  return (
    <div className="rounded-2xl border border-zinc-200 bg-white p-4 dark:border-white/[.08] dark:bg-white/[.02]">
      <div className="flex items-center justify-between gap-2">
        <Badge ton={o.ton}>{o.l}</Badge>
        {e.debut != null && (
          <button type="button" onClick={() => ecoute.jouer(`mot-${e.i}`, e.debut, e.fin)} title="Écouter le mot"
            className={clsx('flex h-11 items-center gap-2 rounded-full px-4 text-[13.5px] font-medium',
              enCours ? 'bg-or text-zinc-950' : 'bg-zinc-100 text-zinc-700 dark:bg-white/[.07] dark:text-zinc-200')}>
            {enCours ? (ecoute.charge ? <Loader2 className="h-4 w-4 animate-spin" /> : <Square className="h-3.5 w-3.5" fill="currentColor" />)
              : <Play className="h-4 w-4" fill="currentColor" />}
            {enCours ? 'Arrêter' : 'Écouter'}
          </button>
        )}
      </div>
      {(() => {
        const leMot = <>
          <span className={clsx('rounded px-1 font-semibold', change ? 'bg-red-50 text-red-700 line-through decoration-2 dark:bg-red-500/15 dark:text-red-300' : 'bg-amber-100 text-amber-900 dark:bg-amber-500/20 dark:text-amber-100')}>{e.mot}</span>
          {change && <> <span className="rounded bg-emerald-50 px-1 font-semibold text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200">{final}</span></>}
          {e.ponctuation[1]}</>
        if (!edition) return (
          <p className="mt-3 text-[16px] leading-relaxed text-zinc-600 dark:text-zinc-300 sm:text-[15px]">
            {e.gauche && <>…<Passage avant={e.gauche} apres={gauche} /> </>}
            {leMot}{e.droite && <> <Passage avant={e.droite} apres={droite} />…</>}
          </p>)
        return (
          <div className="mt-3 space-y-2 rounded-xl bg-zinc-50 p-3 dark:bg-white/[.03]">
            <p className="text-[13px] text-zinc-500">Corrige les fautes du texte autour (mot connu mais faux, mot coupé…). Seuls les mots changés sont retenus ; le mot surligné se corrige avec les boutons plus bas.</p>
            {e.gauche && <textarea value={gauche} rows={3} aria-label="Texte avant le mot" autoCapitalize="off" spellCheck
              onChange={(x) => onContexte({ ...contexte, gauche: x.target.value })} className={champ} />}
            <div className="text-[16px] sm:text-[15px]">{leMot}</div>
            {e.droite && <textarea value={droite} rows={3} aria-label="Texte après le mot" autoCapitalize="off" spellCheck
              onChange={(x) => onContexte({ ...contexte, droite: x.target.value })} className={champ} />}
            <div className="flex flex-wrap gap-2">
              {e.passage && (
                <button type="button" onClick={() => ecoute.jouer(`passage-${e.i}`, e.passage![0], e.passage![1])}
                  className={clsx('flex min-h-[44px] items-center gap-2 rounded-full px-4 text-[13.5px] font-medium',
                    passageEnCours ? 'bg-or text-zinc-950' : 'bg-white text-zinc-700 ring-1 ring-zinc-200 dark:bg-white/[.07] dark:text-zinc-200 dark:ring-white/10')}>
                  {passageEnCours ? (ecoute.charge ? <Loader2 className="h-4 w-4 animate-spin" /> : <Square className="h-3.5 w-3.5" fill="currentColor" />)
                    : <Play className="h-4 w-4" fill="currentColor" />}
                  {passageEnCours ? 'Arrêter' : 'Écouter tout le passage'}
                </button>)}
              {passageModifie && (
                <button type="button" onClick={() => onContexte(undefined)}
                  className="flex min-h-[44px] items-center gap-2 rounded-full px-4 text-[13.5px] font-medium text-zinc-600 ring-1 ring-zinc-200 dark:text-zinc-300 dark:ring-white/10">
                  <RotateCcw className="h-4 w-4" />Texte transcrit</button>)}
              <button type="button" onClick={() => setEdition(false)}
                className="ml-auto flex min-h-[44px] items-center gap-2 rounded-full bg-zinc-900 px-4 text-[13.5px] font-medium text-white dark:bg-or dark:text-zinc-950">
                <Check className="h-4 w-4" />Terminé</button>
            </div>
          </div>)
      })()}
      {!edition && (
        <button type="button" onClick={() => setEdition(true)}
          className="mt-1 flex min-h-[40px] items-center gap-2 text-[14px] font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-white">
          <TextCursorInput className="h-4 w-4" />{passageModifie ? 'Passage corrigé : modifier' : 'Corriger le passage autour'}
        </button>)}
      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
        {corrige(e) ? (<>
          <button type="button" className={bouton(choix.decision === 'accepte')} onClick={() => onChoix({ ...choix, decision: 'accepte' })}>
            <Check className="h-4 w-4" />« {e.propose} »</button>
          <button type="button" className={bouton(choix.decision === 'refuse')} onClick={() => onChoix({ ...choix, decision: 'refuse' })}>
            <X className="h-4 w-4" />Garder « {e.mot} »</button>
        </>) : (
          <button type="button" className={clsx(bouton(choix.decision !== 'manuel'), 'sm:col-span-2')} onClick={() => onChoix({ ...choix, decision: 'accepte' })}>
            <Check className="h-4 w-4" />« {e.mot} » est juste</button>
        )}
        <button type="button" className={bouton(choix.decision === 'manuel')}
          onClick={() => onChoix({ ...choix, decision: 'manuel', texte: choix.texte || e.propose || e.mot })}>
          <PencilLine className="h-4 w-4" />Ma correction</button>
      </div>
      {choix.decision === 'manuel' && (
        <input autoFocus value={choix.texte} onChange={(x) => onChoix({ ...choix, texte: x.target.value })}
          placeholder="Le mot juste, tel qu'il doit s'écrire" className={clsx(champ, 'mt-2')} autoCapitalize="off" />
      )}
      {noteOuverte ? (
        <div className="mt-3">
          <label className="flex items-center gap-2 text-[14px] font-medium text-zinc-700 dark:text-zinc-200">
            <NotebookPen className="h-4 w-4 text-zinc-400" />Note sur le sens de « {final} »
          </label>
          <textarea value={choix.note} onChange={(x) => onChoix({ ...choix, note: x.target.value })} rows={2} maxLength={300}
            placeholder="Ex. : parler en langues pendant la prière ; mot juste, à ne pas traduire ni corriger"
            className={clsx(champ, 'mt-1.5')} />
          <div className="mt-1 flex justify-between gap-3 text-[12.5px] text-zinc-400">
            <span>{e.note_glossaire && !noteChangee ? 'Note déjà au glossaire.' : 'Gardée pour ce chapitre ; « Retenir » la donne aussi aux agents des prochaines vidéos.'}</span>
            <span className="shrink-0 tabular-nums">{choix.note.length} / 300</span>
          </div>
        </div>
      ) : (
        <button type="button" onClick={() => setNoteOuverte(true)}
          className="mt-3 flex min-h-[40px] items-center gap-2 text-[14px] font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-white">
          <NotebookPen className="h-4 w-4" />Ajouter une note sur le sens
        </button>
      )}
      {peutRetenir && (
        <label className="mt-2 flex min-h-[40px] cursor-pointer items-center gap-3 text-[14px] text-zinc-600 dark:text-zinc-300">
          <input type="checkbox" checked={choix.retenir} onChange={(x) => onChoix({ ...choix, retenir: x.target.checked })} className="h-5 w-5 shrink-0 accent-[#D98A2B]" />
          <BookPlus className="h-4 w-4 shrink-0 text-zinc-400" />
          <span>{change ? <>Retenir « {e.mot} » → « {final} » pour les prochaines vidéos</> : <>Retenir « {e.mot} » comme mot juste (glossaire)</>}
            {choix.note.trim() && noteChangee ? ', avec la note' : ''}</span>
        </label>
      )}
    </div>
  )
}

function Chapitre({ c, b, setB, video }: { c: ChapitreValidation; b: Brouillon; setB: (b: Brouillon) => void; video: string }) {
  const ecoute = useEcoute(video)
  const trop = b.short_title.length > c.titre_max
  return (
    <div className="space-y-5">
      <Carte className="p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[13px] font-medium tabular-nums text-zinc-500">Chapitre {c.id} · {c.horaire}</span>
          {c.valide ? <Badge ton="ok">validé</Badge> : <Badge ton="attention">à valider</Badge>}
        </div>
        <h2 className="mt-3 text-[13px] font-semibold uppercase tracking-wider text-zinc-400">Thème (agent Analyste)</h2>
        {c.methode && c.methode !== 'llm' && (
          <div className="mt-2 flex items-start gap-2 rounded-xl bg-amber-50 p-3 text-[14px] text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />L’Analyste n’a pas réussi : ce thème est une phrase prise telle quelle dans la transcription. Réécris-le.
          </div>
        )}
        <label className="mt-3 block text-[14px] font-medium">Titre court
          <input value={b.short_title} onChange={(x) => setB({ ...b, short_title: x.target.value })} className={clsx(champ, 'mt-1.5', trop && 'border-red-400')} />
          <span className={clsx('mt-1 block text-right text-[12.5px] tabular-nums', trop ? 'text-red-600' : 'text-zinc-400')}>{b.short_title.length} / {c.titre_max}</span>
        </label>
        <label className="mt-1 block text-[14px] font-medium">Thème
          <textarea value={b.theme} onChange={(x) => setB({ ...b, theme: x.target.value })} rows={3} className={clsx(champ, 'mt-1.5')} />
        </label>
        <label className="mt-3 block text-[14px] font-medium">Description
          <textarea value={b.description} onChange={(x) => setB({ ...b, description: x.target.value })} rows={5} className={clsx(champ, 'mt-1.5')} />
        </label>
      </Carte>

      <div>
        <h2 className="mb-1 px-1 text-[13px] font-semibold uppercase tracking-wider text-zinc-400">
          Transcription · {c.elements.length} mot{c.elements.length > 1 ? 's' : ''} à vérifier
        </h2>
        <p className="mb-3 px-1 text-[13.5px] text-zinc-500">Ce que tu valides ici sert à l’extrait, aux textes et aux sous-titres. Une autre faute dans le texte autour d’un mot ? « Corriger le passage autour ».</p>
        {!c.correction_faite ? <Carte className="p-4 text-[14px] text-zinc-500">La correction de la transcription n’a pas encore tourné pour ce chapitre : lance la suite du montage (bouton en haut de la page). Le chapitre pourra être validé ensuite.</Carte>
          : !c.elements.length ? <Carte className="p-4 text-[14px] text-zinc-500">Aucun mot douteux dans ce chapitre.</Carte>
          : <div className="space-y-3">{c.elements.map((e) => (
            <CarteMot key={e.i} e={e} choix={b.choix[e.i]} ecoute={ecoute}
              onChoix={(x) => setB({ ...b, choix: { ...b.choix, [e.i]: x } })}
              contexte={b.contextes[e.i]}
              onContexte={(x) => {
                const { [e.i]: _, ...autres } = b.contextes
                setB({ ...b, contextes: x ? { ...autres, [e.i]: x } : autres })
              }} />))}</div>}
      </div>
    </div>
  )
}

export default function Validation() {
  const { id } = useParams()
  const { donnees: p, erreur, charge, recharger } = useApi<PageValidation>(`/api/videos/${id}/validation`)
  const [cour, setCour] = useState<number | null>(null)
  const [brouillons, setBrouillons] = useState<Record<number, Brouillon>>({})
  // sauvegarde progressive : chaque changement part au PC ~1 s après la dernière frappe (et en quittant la page)
  const aEnvoyer = useRef<Record<number, Brouillon>>({})
  const minuterie = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [sauve, setSauve] = useState<{ etat: 'encours' | 'ok' | 'erreur'; t?: number } | null>(null)
  const envoyer = async (garder = false) => {
    if (minuterie.current) { clearTimeout(minuterie.current); minuterie.current = null }
    const lot = aEnvoyer.current
    aEnvoyer.current = {}
    const ids = Object.keys(lot)
    if (!ids.length) return
    setSauve({ etat: 'encours' })
    try {
      let maj = 0
      for (const sid of ids)
        maj = (await api<{ maj: number }>(`/api/videos/${id}/validation/${sid}/brouillon`, { method: 'PUT', json: lot[Number(sid)], keepalive: garder })).maj
      setSauve({ etat: 'ok', t: maj })
    } catch {
      aEnvoyer.current = { ...lot, ...aEnvoyer.current }       // on réessaie au prochain changement
      setSauve({ etat: 'erreur' })
    }
  }
  const modifier = (sid: number, nb: Brouillon) => {
    setBrouillons((x) => ({ ...x, [sid]: nb }))
    aEnvoyer.current[sid] = nb
    if (minuterie.current) clearTimeout(minuterie.current)
    minuterie.current = setTimeout(() => envoyer(), 1000)
  }
  useEffect(() => {
    const partir = () => { if (document.visibilityState === 'hidden') envoyer(true) }
    document.addEventListener('visibilitychange', partir)
    window.addEventListener('pagehide', partir)
    return () => { document.removeEventListener('visibilitychange', partir); window.removeEventListener('pagehide', partir); envoyer(true) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const [envoi, setEnvoi] = useState(false)
  const [message, setMessage] = useState<{ ton: 'ok' | 'erreur'; texte: string } | null>(null)

  const chapitres = p?.chapitres ?? []
  useEffect(() => {                                    // premier chapitre à valider (ou le premier tout court)
    if (p && cour == null) setCour((chapitres.find((c) => c.demande && !c.valide) ?? chapitres.find((c) => !c.valide) ?? chapitres[0])?.id ?? null)
  }, [p]) // eslint-disable-line react-hooks/exhaustive-deps
  const c = chapitres.find((x) => x.id === cour)
  const b = useMemo(() => (c ? brouillons[c.id] ?? depart(c) : null), [c, brouillons])
  const faits = chapitres.filter((x) => x.valide).length

  const aller = (sid: number) => { setCour(sid); setMessage(null); window.scrollTo({ top: 0, behavior: 'smooth' }) }
  const valider = async () => {
    if (!c || !b) return
    if (b.short_title.length > c.titre_max) { setMessage({ ton: 'erreur', texte: `Titre court trop long (${c.titre_max} caractères au plus).` }); return }
    const vide = c.elements.find((e) => b.choix[e.i]?.decision === 'manuel' && !b.choix[e.i].texte.trim())
    if (vide) { setMessage({ ton: 'erreur', texte: `Écris ta correction pour « ${vide.mot} ».` }); return }
    setEnvoi(true); setMessage(null)
    delete aEnvoyer.current[c.id]                       // validé : son brouillon ne doit pas repartir après
    await envoyer()
    try {
      const r = await api<{ restants: number[]; retenus: string[]; reprise: boolean; attente: boolean }>(
        `/api/videos/${id}/validation/${c.id}`, { method: 'POST', json: {
          theme: { theme: b.theme, short_title: b.short_title, description: b.description },
          decisions: Object.fromEntries(Object.entries(b.choix).map(([i, x]) => [i, x])),
          contextes: contextesModifies(c, b) } })
      setBrouillons(({ [c.id]: _, ...reste }) => reste)
      await recharger()
      const suivant = chapitres.find((x) => !x.valide && x.id !== c.id && r.restants.includes(x.id))
      const retenus = r.retenus.length ? ` Retenu au glossaire : ${r.retenus.join(', ')}.` : ''
      if (suivant) { aller(suivant.id); setMessage({ ton: 'ok', texte: `Chapitre ${c.id} validé.${retenus}` }) }
      else setMessage({ ton: 'ok', texte: (r.reprise ? 'Tout est validé : le montage reprend.' : `Chapitre ${c.id} validé.`) + retenus })
    } catch (e) { setMessage({ ton: 'erreur', texte: (e as Error).message }) }
    setEnvoi(false)
  }
  const continuer = async (tous = false) => {
    setEnvoi(true)
    try {
      await api(`/api/videos/${id}/validation/continuer`, { method: 'POST', json: { tous } }); await recharger()
      setMessage({ ton: 'ok', texte: tous ? 'Suite du montage lancée (voir Suivi) : les chapitres apparaîtront ici à valider après leur correction.' : 'Le montage est lancé (voir Suivi).' })
    }
    catch (e) { setMessage({ ton: 'erreur', texte: (e as Error).message }) }
    setEnvoi(false)
  }

  if (charge && !p) return <Chargement />
  if (erreur) return <Erreur texte={erreur} />
  if (!p || !c || !b) return null
  const toutValide = p.demandes.length > 0 && p.restants.length === 0 && p.a_traiter.length === 0
  const bloque = p.correction_requise && !c.correction_faite
  const idx = chapitres.findIndex((x) => x.id === c.id)

  return (
    <div className="pb-40 lg:pb-24">
      <Link to={`/videos/${id}`} className="mb-4 inline-flex min-h-[40px] items-center gap-1.5 text-[14px] text-zinc-500 hover:text-zinc-900 dark:hover:text-white"><ArrowLeft className="h-4 w-4" />Fiche de la vidéo</Link>
      <EnTete titre="Validation" sous={`${p.titre} · ${faits} / ${chapitres.length} chapitres validés. Vérifie les thèmes et les corrections de la transcription avant le rendu.`} />

      {p.a_traiter.length > 0 && (
        <Carte className="mb-5 border-sky-300 p-4 dark:border-sky-500/30">
          <div className="text-[14.5px] font-medium">
            {p.a_traiter.length === 1 ? `Le chapitre ${p.a_traiter[0]} n’est` : `Les chapitres ${p.a_traiter.join(', ')} ne sont`} pas encore passés par la correction de la transcription.
          </div>
          {p.en_file
            ? <p className="mt-1.5 text-[14px] text-zinc-600 dark:text-zinc-300">Un montage de cette vidéo est dans la file (voir Suivi) : après la correction (≈ 3 min par chapitre), il s’arrêtera et ces chapitres apparaîtront ici à valider.</p>
            : <>
              <p className="mt-1.5 text-[14px] text-zinc-600 dark:text-zinc-300">Lance la suite du montage : correction (≈ 3 min par chapitre), puis arrêt pour ta validation ici. Ce qui est déjà fait (chapitres validés, films) est gardé.</p>
              <Bouton variante="principal" className="mt-3 min-h-[48px] w-full justify-center sm:w-auto" disabled={envoi} onClick={() => continuer(true)}>
                Lancer la suite du montage<ArrowRight className="h-4 w-4" /></Bouton>
            </>}
        </Carte>
      )}

      {toutValide && (
        <Carte className="mb-5 flex flex-wrap items-center justify-between gap-3 border-emerald-300 p-4 dark:border-emerald-500/30">
          <span className="flex items-center gap-2 text-[14.5px] font-medium text-emerald-800 dark:text-emerald-200"><CheckCircle2 className="h-5 w-5" />
            Tout est validé.{p.attente ? ' Le montage reprend dans la file d’attente.' : ''}</span>
          {!p.attente && !p.en_file && <Bouton variante="principal" disabled={envoi} onClick={() => continuer()}>Continuer le montage<ArrowRight className="h-4 w-4" /></Bouton>}
        </Carte>
      )}

      {/* chapitres : défilement horizontal sur le téléphone */}
      <div className="-mx-4 mb-5 flex snap-x gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0">
        {chapitres.map((x) => (
          <button key={x.id} type="button" onClick={() => aller(x.id)}
            className={clsx('flex min-h-[44px] shrink-0 snap-start items-center gap-1.5 rounded-full border px-4 text-[14px] font-medium tabular-nums',
              x.id === c.id ? 'border-zinc-900 bg-zinc-900 text-white dark:border-or dark:bg-or dark:text-zinc-950'
                : x.valide ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200'
                : p.correction_requise && !x.correction_faite ? 'border-dashed border-zinc-300 bg-transparent text-zinc-400 dark:border-white/15 dark:text-zinc-500'
                : 'border-zinc-200 bg-white text-zinc-700 dark:border-white/10 dark:bg-white/[.03] dark:text-zinc-200')}
            title={x.valide ? 'validé' : p.correction_requise && !x.correction_faite ? 'pas encore corrigé : lance la suite du montage' : 'à valider'}>
            {x.valide && <Check className="h-4 w-4" />}{x.id}
            {!x.valide && (x.brouillon || brouillons[x.id]) && <span title="commencé : brouillon enregistré" className="h-1.5 w-1.5 rounded-full bg-or" />}
            {!x.valide && x.elements.length > 0 && <span className="text-[12px] opacity-70">· {x.elements.length}</span>}
          </button>
        ))}
      </div>

      <Chapitre key={c.id} c={c} b={b} video={p.video} setB={(nb) => modifier(c.id, nb)} />

      {/* barre d'action : au-dessus de la navigation du téléphone */}
      <div className="fixed inset-x-0 bottom-[calc(58px+env(safe-area-inset-bottom))] z-20 border-t border-zinc-200/80 bg-white/95 px-4 py-3 backdrop-blur dark:border-white/[.06] dark:bg-[#17130F]/95 lg:bottom-0 lg:left-[248px]">
        <div className="mx-auto flex max-w-[1240px] flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          {message ? <span className={clsx('text-[13.5px]', message.ton === 'ok' ? 'text-emerald-700 dark:text-emerald-300' : 'text-red-600 dark:text-red-400')}>{message.texte}</span>
            : sauve ? <span className={clsx('flex items-center gap-1.5 text-[13px]', sauve.etat === 'erreur' ? 'text-red-600 dark:text-red-400' : 'text-zinc-500')}>
                {sauve.etat === 'encours' ? <><Loader2 className="h-3.5 w-3.5 animate-spin" />Enregistrement…</>
                  : sauve.etat === 'ok' ? <><CloudUpload className="h-3.5 w-3.5" />Brouillon enregistré à {heure(sauve.t!)} : tu peux reprendre plus tard, ici ou sur le PC</>
                  : <><CloudOff className="h-3.5 w-3.5" />Pas enregistré (PC injoignable) : nouvel essai à ta prochaine modification</>}</span>
            : c.brouillon && !c.valide ? <span className="flex items-center gap-1.5 text-[13px] text-zinc-500"><CloudUpload className="h-3.5 w-3.5" />Repris du brouillon du {new Date(c.brouillon.maj * 1000).toLocaleString('fr-BE', { dateStyle: 'short', timeStyle: 'short' })}</span>
            : <span className="hidden text-[13px] text-zinc-500 sm:block">Chapitre {c.id} · {idx + 1} sur {chapitres.length}</span>}
          <div className="flex gap-2">
            {idx < chapitres.length - 1 && <Bouton className="min-h-[48px] shrink-0" onClick={() => aller(chapitres[idx + 1].id)}>Suivant<ArrowRight className="h-4 w-4" /></Bouton>}
            <Bouton variante="principal" className="min-h-[48px] flex-1 justify-center text-[15px] sm:flex-none" disabled={envoi || bloque} onClick={valider}>
              {envoi ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
              {bloque ? `Chapitre ${c.id} pas encore corrigé` : c.valide ? `Revalider le chapitre ${c.id}` : `Valider le chapitre ${c.id}`}
            </Bouton>
          </div>
        </div>
      </div>
    </div>
  )
}

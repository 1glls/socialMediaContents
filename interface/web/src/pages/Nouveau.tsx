import clsx from 'clsx'
import { Check, ChevronDown, ChevronLeft, ChevronRight, FolderOpen, HardDrive, Link2, Loader2, MemoryStick, RotateCcw, Rocket, Timer, Upload } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, useApi, useFlux } from '../lib/api'
import { duree } from '../lib/format'
import type { Analyse, Fiche, Module, Option, Plan, Sortie } from '../lib/types'
import { Badge, Bouton, Carte, Chargement, EnTete, Erreur, Icone, Interrupteur, Segmente } from '../ui'

type Mode = 'fichier' | 'lien' | 'envoi' | 'existant'
const ETAPES = ['Source', 'Sorties', 'Options', 'Résumé']

const champ = 'h-10 w-full rounded-lg border border-zinc-200 bg-white px-3 text-[14px] outline-none transition focus:border-zinc-400 focus:ring-4 focus:ring-or/15 dark:border-white/10 dark:bg-white/[.03]'

function Progression({ etape, aller }: { etape: number; aller: (i: number) => void }) {
  return (
    <ol className="mb-8 flex items-center gap-2 overflow-x-auto">
      {ETAPES.map((l, i) => (
        <li key={l} className="flex items-center gap-2">
          <button onClick={() => i < etape && aller(i)} disabled={i > etape}
            className={clsx('flex items-center gap-2.5 rounded-full py-1 pl-1 pr-3.5 text-[13.5px] font-medium transition',
              i === etape ? 'bg-zinc-900 text-white dark:bg-white dark:text-zinc-900' : i < etape ? 'text-zinc-700 hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-white/[.06]' : 'text-zinc-400')}>
            <span className={clsx('grid h-6 w-6 place-items-center rounded-full text-[12px]',
              i === etape ? 'bg-white/15 dark:bg-zinc-900/10' : i < etape ? 'bg-emerald-500 text-white' : 'bg-zinc-100 dark:bg-white/[.06]')}>
              {i < etape ? <Check className="h-3.5 w-3.5" /> : i + 1}
            </span>{l}
          </button>
          {i < ETAPES.length - 1 && <span className="h-px w-6 bg-zinc-200 dark:bg-white/10" />}
        </li>
      ))}
    </ol>
  )
}

// ----------------------------------------------------------------------------------------------- étape 1 : source
function EtapeSource({ mode, setMode, source, setSource, analyse, setAnalyse, choisies, setChoisies }: {
  mode: Mode; setMode: (m: Mode) => void; source: string; setSource: (s: string) => void
  analyse: Analyse | null; setAnalyse: (a: Analyse | null) => void; choisies: number[]; setChoisies: (c: number[]) => void
}) {
  const locales = useApi<{ fichiers: { chemin: string; nom: string; dossier: string; taille_mo: number; duree_s: number | null }[] }>('/api/sources/locales')
  const cat = useApi<{ videos: Fiche[] }>('/api/catalogue')
  const [lien, setLien] = useState(mode === 'lien' ? source : '')
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState<number | null>(null)
  const [filtre, setFiltre] = useState('')

  const analyser = async (src: string) => {
    setEnCours(true); setErreur(''); setAnalyse(null)
    try {
      const a = await api<Analyse>('/api/sources/analyser', { method: 'POST', json: { source: src } })
      if (a.erreur) setErreur(a.erreur)
      else { setAnalyse(a); setSource(src); setChoisies(a.entrees.filter((e) => e.disponible !== false).map((e) => e.index)) }
    } catch (e) { setErreur((e as Error).message) } finally { setEnCours(false) }
  }

  const envoyer = (f: File) => {
    const fd = new FormData(); fd.append('fichier', f)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/sources/envoi')
    xhr.upload.onprogress = (e) => e.lengthComputable && setEnvoi(Math.round(100 * e.loaded / e.total))
    xhr.onload = () => {
      setEnvoi(null)
      if (xhr.status < 300) { const r = JSON.parse(xhr.responseText); analyser(r.chemin); setMode('fichier') }
      else setErreur(JSON.parse(xhr.responseText || '{}').detail ?? 'Envoi impossible')
    }
    xhr.onerror = () => { setEnvoi(null); setErreur('Envoi interrompu') }
    xhr.send(fd)
  }

  return (
    <div className="space-y-5">
      <Segmente<Mode> valeur={mode} onChange={(m) => { setMode(m); setAnalyse(null); setErreur('') }} choix={[
        { v: 'fichier', l: <span className="flex items-center gap-2"><HardDrive className="h-4 w-4" />Fichier du PC</span> },
        { v: 'lien', l: <span className="flex items-center gap-2"><Link2 className="h-4 w-4" />Lien YouTube</span> },
        { v: 'envoi', l: <span className="flex items-center gap-2"><Upload className="h-4 w-4" />Envoyer un fichier</span> },
        { v: 'existant', l: <span className="flex items-center gap-2"><FolderOpen className="h-4 w-4" />Vidéo déjà traitée</span> },
      ]} />

      {mode === 'fichier' && (
        <Carte className="overflow-hidden">
          <div className="border-b border-zinc-100 p-3 dark:border-white/[.05]">
            <input value={filtre} onChange={(e) => setFiltre(e.target.value)} placeholder="Filtrer les vidéos de data/…" className={champ} />
          </div>
          {locales.charge ? <div className="px-5"><Chargement /></div> : (
            <ul className="max-h-[360px] divide-y divide-zinc-100 overflow-y-auto dark:divide-white/[.04]">
              {(locales.donnees?.fichiers ?? []).filter((f) => f.chemin.toLowerCase().includes(filtre.toLowerCase())).map((f) => (
                <li key={f.chemin}>
                  <button onClick={() => analyser(f.chemin)} className={clsx('flex w-full items-center justify-between gap-4 px-4 py-3 text-left transition hover:bg-zinc-50 dark:hover:bg-white/[.03]',
                    source === f.chemin && 'bg-or-pale/60 dark:bg-or/10')}>
                    <span className="min-w-0">
                      <span className="block truncate text-[14px] font-medium">{f.nom}</span>
                      <span className="text-[12px] text-zinc-500">{f.dossier ? `data/${f.dossier}` : 'data'}</span>
                    </span>
                    <span className="shrink-0 text-right text-[12.5px] tabular-nums text-zinc-500">{duree(f.duree_s, true)}<br />{f.taille_mo} Mo</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Carte>
      )}

      {mode === 'lien' && (
        <Carte className="p-5">
          <label className="text-[13px] font-medium">Lien d’une vidéo ou d’une playlist YouTube</label>
          <div className="mt-2 flex gap-2">
            <input value={lien} onChange={(e) => setLien(e.target.value)} placeholder="https://www.youtube.com/watch?v=… ou /playlist?list=…" className={champ}
              onKeyDown={(e) => e.key === 'Enter' && lien && analyser(lien)} />
            <Bouton variante="principal" onClick={() => analyser(lien)} disabled={!lien || enCours}>{enCours ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Analyser'}</Bouton>
          </div>
          <p className="mt-2 text-[12.5px] text-zinc-500">Pour une playlist, tu choisiras ensuite les vidéos à traiter. Le téléchargement se fait au lancement.</p>
        </Carte>
      )}

      {mode === 'envoi' && (
        <Carte className="p-5">
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-zinc-200 px-6 py-12 text-center transition hover:border-zinc-300 hover:bg-zinc-50 dark:border-white/10 dark:hover:bg-white/[.02]">
            <Upload className="h-7 w-7 text-zinc-400" strokeWidth={1.5} />
            <span className="mt-3 text-[14px] font-medium">Choisir une vidéo ou un audio</span>
            <span className="mt-1 text-[12.5px] text-zinc-500">Elle est copiée dans data/envois/ sur le PC, puis traitée comme un fichier local.</span>
            <input type="file" accept="video/*,audio/*" className="hidden" onChange={(e) => e.target.files?.[0] && envoyer(e.target.files[0])} />
          </label>
          {envoi !== null && <div className="mt-4"><div className="mb-1 text-[12.5px] text-zinc-500">Envoi… {envoi} %</div><div className="h-2 overflow-hidden rounded-full bg-zinc-100 dark:bg-white/10"><div className="h-full bg-or transition-all" style={{ width: `${envoi}%` }} /></div></div>}
        </Carte>
      )}

      {mode === 'existant' && (
        <Carte className="overflow-hidden">
          <ul className="divide-y divide-zinc-100 dark:divide-white/[.04]">
            {(cat.donnees?.videos ?? []).map((v) => (
              <li key={v.id}>
                <button onClick={() => { setSource(`outputs/${v.id}`); setAnalyse({ type: 'fichier', titre: v.titre, duree_s: v.duree_s, entrees: [], source: `outputs/${v.id}` }) }}
                  className={clsx('flex w-full items-center justify-between gap-4 px-4 py-3 text-left transition hover:bg-zinc-50 dark:hover:bg-white/[.03]', source === `outputs/${v.id}` && 'bg-or-pale/60 dark:bg-or/10')}>
                  <span><span className="block text-[14px] font-medium">{v.titre}</span><span className="text-[12px] text-zinc-500">{v.chapitres} chapitres · {duree(v.duree_s, true)}</span></span>
                  <span className="text-[12px] text-zinc-500">{v.sorties.films ? `${v.sorties.films} films` : v.sorties.textes ? 'textes prêts' : v.sorties.themes ? 'chapitres prêts' : 'transcription'}</span>
                </button>
              </li>
            ))}
          </ul>
        </Carte>
      )}

      {enCours && <Chargement texte="Analyse de la source…" />}
      {erreur && <Erreur texte={erreur} />}

      {analyse && !enCours && (
        <Carte className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex min-w-0 gap-4">
              {analyse.miniature && <img src={analyse.miniature} className="h-16 w-28 shrink-0 rounded-lg object-cover" alt="" />}
              <div className="min-w-0">
                <div className="flex items-center gap-2"><Badge ton="info">{{ video: 'Vidéo YouTube', playlist: 'Playlist', fichier: 'Fichier', dossier: 'Dossier' }[analyse.type ?? 'fichier']}</Badge></div>
                <div className="mt-1.5 truncate text-[15px] font-semibold">{analyse.titre}</div>
                <div className="text-[12.5px] text-zinc-500">{[analyse.auteur, analyse.duree_s ? duree(analyse.duree_s) : null, analyse.entrees.length ? `${analyse.entrees.length} vidéos` : null].filter(Boolean).join(' · ')}</div>
              </div>
            </div>
          </div>
          {analyse.entrees.length > 0 && (
            <div className="mt-5">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[13px] font-medium">{choisies.length} vidéo(s) à traiter</span>
                <span className="flex gap-1">
                  <Bouton taille="sm" variante="fantome" onClick={() => setChoisies(analyse.entrees.map((e) => e.index))}>Tout</Bouton>
                  <Bouton taille="sm" variante="fantome" onClick={() => setChoisies([])}>Aucune</Bouton>
                </span>
              </div>
              <ul className="max-h-[340px] divide-y divide-zinc-100 overflow-y-auto rounded-lg border border-zinc-100 dark:divide-white/[.04] dark:border-white/[.05]">
                {analyse.entrees.map((e) => {
                  const on = choisies.includes(e.index)
                  return (
                    <li key={e.index}>
                      <label className={clsx('flex cursor-pointer items-center gap-3 px-3 py-2.5 hover:bg-zinc-50 dark:hover:bg-white/[.02]', e.disponible === false && 'opacity-40')}>
                        <input type="checkbox" checked={on} disabled={e.disponible === false} className="h-4 w-4 accent-zinc-900 dark:accent-[#F2C46D]"
                          onChange={() => setChoisies(on ? choisies.filter((x) => x !== e.index) : [...choisies, e.index].sort((a, b) => a - b))} />
                        <span className="w-6 text-right text-[12px] tabular-nums text-zinc-400">{e.index}</span>
                        <span className="min-w-0 flex-1 truncate text-[13.5px]">{e.titre}</span>
                        <span className="text-[12px] tabular-nums text-zinc-500">{duree(e.duree_s, true)}</span>
                      </label>
                    </li>
                  )
                })}
              </ul>
            </div>
          )}
        </Carte>
      )}
    </div>
  )
}

// ----------------------------------------------------------------------------------------------- étape 2 : sorties
function fermeture(ids: string[], cat: Sortie[]) {
  const par = Object.fromEntries(cat.map((s) => [s.id, s]))
  const vu = new Set<string>(), pile = [...ids]
  while (pile.length) { const s = pile.pop()!; if (par[s] && !vu.has(s)) { vu.add(s); pile.push(...par[s].depend) } }
  return cat.filter((s) => vu.has(s.id)).map((s) => s.id)
}

function EtapeSorties({ cat, modules, choisies, setChoisies, fiche, forcer, setForcer }: {
  cat: Sortie[]; modules: Module[]; choisies: string[]; setChoisies: (s: string[]) => void
  fiche: Fiche | null; forcer: string[]; setForcer: (f: string[]) => void
}) {
  const inclus = fermeture(choisies, cat)
  const deja = (id: string) => {
    if (!fiche) return false
    const s = fiche.sorties as Record<string, unknown>
    return id !== 'publication' && !!s[id]
  }
  return (
    <div className="space-y-8">
      {(['decoupage', 'montage'] as const).map((p) => (
        <div key={p}>
          <h3 className="titre-section mb-3">{p === 'decoupage' ? 'Pipeline 1 · Découpage' : 'Pipeline 2 · Montage et publication'}</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {cat.filter((s) => s.pipeline === p).map((s) => {
              const on = choisies.includes(s.id), auto = !on && inclus.includes(s.id), fait = deja(s.id)
              return (
                <Carte key={s.id} className={clsx('relative cursor-pointer p-4 transition-all',
                  on ? 'border-zinc-900 ring-1 ring-zinc-900 dark:border-or dark:ring-or' : auto ? 'border-zinc-300 dark:border-white/20' : 'hover:border-zinc-300 dark:hover:border-white/15')}
                  onClick={() => setChoisies(on ? choisies.filter((x) => x !== s.id) : [...choisies, s.id])}>
                  <div className="flex items-start gap-3">
                    <div className={clsx('grid h-9 w-9 shrink-0 place-items-center rounded-lg', on || auto ? 'bg-zinc-900 text-or dark:bg-or/15' : 'bg-zinc-100 text-zinc-500 dark:bg-white/[.06]')}>
                      <Icone nom={s.icone} className="h-[18px] w-[18px]" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[14.5px] font-semibold">{s.libelle}</span>
                        {auto && <Badge>inclus (nécessaire)</Badge>}
                        {fait && (on || auto) && !forcer.includes(s.id) && <Badge ton="ok">déjà fait · réutilisé</Badge>}
                        {fait && forcer.includes(s.id) && <Badge ton="attention">sera refait</Badge>}
                      </div>
                      <p className="mt-1 text-[13px] leading-relaxed text-zinc-500 dark:text-zinc-400">{s.description}</p>
                      <div className="mt-2 flex flex-wrap gap-1">{s.fichiers.map((f) => <code key={f} className="rounded bg-zinc-100 px-1.5 py-0.5 text-[11px] text-zinc-600 dark:bg-white/[.06] dark:text-zinc-300">{f}</code>)}</div>
                      {fait && (on || auto) && (
                        <button className="mt-3 flex items-center gap-1.5 text-[12.5px] font-medium text-zinc-600 hover:text-zinc-900 dark:text-zinc-300 dark:hover:text-white"
                          onClick={(e) => { e.stopPropagation(); setForcer(forcer.includes(s.id) ? forcer.filter((x) => x !== s.id) : [...forcer, s.id]) }}>
                          <RotateCcw className="h-3.5 w-3.5" />{forcer.includes(s.id) ? 'Garder l’existant' : 'Refaire'}
                        </button>
                      )}
                    </div>
                    <span className={clsx('grid h-5 w-5 shrink-0 place-items-center rounded-full border', on ? 'border-zinc-900 bg-zinc-900 text-white dark:border-or dark:bg-or dark:text-zinc-900' : 'border-zinc-300 dark:border-white/20')}>
                      {on && <Check className="h-3 w-3" strokeWidth={3} />}
                    </span>
                  </div>
                </Carte>
              )
            })}
          </div>
        </div>
      ))}
      <div>
        <h3 className="titre-section mb-3">Bientôt</h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {modules.map((m) => (
            <div key={m.id} className="flex items-start gap-3 rounded-[var(--radius-carte)] border border-dashed border-zinc-200 p-4 opacity-70 dark:border-white/10">
              <Icone nom={m.icone} className="mt-0.5 h-[18px] w-[18px] text-zinc-400" />
              <div><div className="text-[13.5px] font-medium">{m.libelle}</div><div className="text-[12px] text-zinc-500">{m.place}</div></div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// ----------------------------------------------------------------------------------------------- étape 3 : options
function Controle({ o, valeur, onChange, modeles }: { o: Option; valeur: unknown; onChange: (v: unknown) => void; modeles: string[] }) {
  const v = valeur ?? o.defaut
  switch (o.type) {
    case 'bool': return <Interrupteur actif={!!v} onChange={onChange} />
    case 'choix':
      return (o.choix!.length <= 4
        ? <Segmente valeur={String(v)} onChange={onChange} choix={o.choix!.map((c) => ({ v: c, l: c }))} />
        : <select value={String(v)} onChange={(e) => onChange(e.target.value)} className={clsx(champ, 'w-auto')}>{o.choix!.map((c) => <option key={c}>{c}</option>)}</select>)
    case 'modele_ollama':
      return <select value={String(v)} onChange={(e) => onChange(e.target.value)} className={clsx(champ, 'w-auto min-w-[220px]')}>
        {[...new Set([String(o.defaut), ...modeles])].map((m) => <option key={m}>{m}</option>)}</select>
    case 'entier': case 'decimal':
      return <input type="number" value={String(v)} min={o.min} max={o.max} step={o.pas ?? (o.type === 'entier' ? 1 : 0.01)}
        onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))} className={clsx(champ, 'w-32 tabular-nums')} />
    case 'texte_long':
      return <textarea value={String(v ?? '')} rows={3} onChange={(e) => onChange(e.target.value)} className={clsx(champ, 'h-auto py-2 leading-relaxed')} />
    case 'heure': return <input type="time" value={String(v ?? '')} onChange={(e) => onChange(e.target.value)} className={clsx(champ, 'w-36')} />
    case 'date': return <input type="date" value={String(v ?? '')} onChange={(e) => onChange(e.target.value)} className={clsx(champ, 'w-44')} />
    default: return <input value={String(v ?? '')} onChange={(e) => onChange(e.target.value)} className={champ} placeholder={o.type === 'chapitres' ? 'ex. 1-4,7' : ''} />
  }
}

function EtapeOptions({ groupesActifs, valeurs, setValeurs }: { groupesActifs: string[]; valeurs: Record<string, unknown>; setValeurs: (v: Record<string, unknown>) => void }) {
  const cat = useApi<{ groupes: Record<string, string>; options: Option[] }>('/api/options')
  const { flux } = useFlux()
  const [avance, setAvance] = useState(false)
  const modeles = flux?.systeme.ollama.installes.map((m) => m.nom) ?? []
  if (!cat.donnees) return <Chargement />
  const groupes = Object.keys(cat.donnees.groupes).filter((g) => groupesActifs.includes(g))
  if (!groupes.length) return <Carte className="p-6 text-[14px] text-zinc-500">Aucune option pour ces sorties : les réglages par défaut s’appliquent.</Carte>
  const modifiees = Object.keys(valeurs).length
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13.5px] text-zinc-500">Les valeurs affichées sont les réglages actuels du projet. Ne change que ce qui compte pour ce traitement.</p>
        <label className="flex items-center gap-2.5 text-[13.5px] font-medium">Options avancées <Interrupteur actif={avance} onChange={setAvance} /></label>
      </div>
      {modifiees > 0 && <div className="flex items-center gap-3 text-[13px]"><Badge ton="actif">{modifiees} option(s) modifiée(s)</Badge><button className="text-zinc-500 underline-offset-2 hover:underline" onClick={() => setValeurs({})}>tout remettre par défaut</button></div>}
      {groupes.map((g) => {
        const opts = cat.donnees!.options.filter((o) => o.groupe === g && o.niveau !== 'cache' && (avance || o.niveau === 'courant' || o.id in valeurs))
        if (!opts.length) return null
        return (
          <Carte key={g} className="p-5">
            <h3 className="mb-1 text-[15px] font-semibold">{cat.donnees!.groupes[g]}</h3>
            <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
              {opts.map((o) => (
                <div key={o.id} className="grid gap-3 py-4 md:grid-cols-[1fr_minmax(0,1.1fr)] md:gap-8">
                  <div>
                    <div className="flex items-center gap-2 text-[14px] font-medium">{o.libelle}
                      {o.niveau === 'avance' && <Badge>avancé</Badge>}
                      {o.id in valeurs && <button onClick={() => { const c = { ...valeurs }; delete c[o.id]; setValeurs(c) }} title="Remettre la valeur par défaut" className="text-zinc-400 hover:text-zinc-700"><RotateCcw className="h-3.5 w-3.5" /></button>}
                    </div>
                    <p className="mt-1 text-[12.5px] leading-relaxed text-zinc-500 dark:text-zinc-400">{o.aide}</p>
                  </div>
                  <div className="flex items-start md:justify-end">
                    <div className="w-full md:w-auto md:min-w-[260px] md:max-w-[420px] [&>input]:w-full">
                      <Controle o={o} valeur={valeurs[o.id]} modeles={modeles} onChange={(v) => {
                        const c = { ...valeurs }
                        if (v === o.defaut || (v === '' && (o.defaut === '' || o.defaut == null))) delete c[o.id]; else c[o.id] = v
                        setValeurs(c)
                      }} />
                      <div className="mt-1 text-[11.5px] text-zinc-400">par défaut : {String(o.defaut ?? '—') || '—'}</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </Carte>
        )
      })}
    </div>
  )
}

// ----------------------------------------------------------------------------------------------- étape 4 : résumé
function EtapeResume({ plan, titre, setTitre }: { plan: Plan | null; titre: string; setTitre: (t: string) => void }) {
  const [voir, setVoir] = useState(false)
  if (!plan) return <Chargement texte="Préparation du plan…" />
  const e = plan.estimation
  return (
    <div className="space-y-5">
      <Carte className="p-5">
        <label className="text-[13px] font-medium">Nom du traitement</label>
        <input value={titre} onChange={(x) => setTitre(x.target.value)} className={clsx(champ, 'mt-2')} />
      </Carte>
      <div className="grid gap-4 sm:grid-cols-3">
        <Carte className="p-5"><div className="flex items-center gap-2 text-[13px] text-zinc-500"><Timer className="h-4 w-4" />Durée estimée</div><div className="mt-2 text-[24px] font-semibold tracking-[-0.02em]">{duree(e.temps_s, true)}</div><div className="mt-1 text-[12px] text-zinc-500">d’après les mesures sur ce PC</div></Carte>
        <Carte className="p-5"><div className="flex items-center gap-2 text-[13px] text-zinc-500"><HardDrive className="h-4 w-4" />Disque nécessaire</div><div className="mt-2 text-[24px] font-semibold tracking-[-0.02em]">{e.disque_go.toLocaleString('fr-BE')} Go</div><div className={clsx('mt-1 text-[12px]', (e.disque_libre_go ?? 99) < e.disque_go + 1 ? 'text-red-500' : 'text-zinc-500')}>{e.disque_libre_go?.toLocaleString('fr-BE')} Go libres</div></Carte>
        <Carte className="p-5"><div className="flex items-center gap-2 text-[13px] text-zinc-500"><MemoryStick className="h-4 w-4" />Mémoire au plus fort</div><div className="mt-2 text-[24px] font-semibold tracking-[-0.02em]">≈ {e.ram_go.toLocaleString('fr-BE')} Go</div><div className="mt-1 text-[12px] text-zinc-500">sur {e.ram_disponible_go?.toLocaleString('fr-BE')} Go</div></Carte>
      </div>
      {plan.alertes.map((a) => <div key={a} className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-[13.5px] text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">{a}</div>)}
      <Carte className="p-5">
        <h3 className="titre-section mb-3">Ce qui va se passer</h3>
        <ol className="space-y-2">
          {plan.plan.etapes.map((x, i) => (
            <li key={x.sortie} className="flex items-center gap-3 text-[14px]">
              <span className="grid h-6 w-6 place-items-center rounded-full bg-zinc-100 text-[12px] font-medium tabular-nums dark:bg-white/[.06]">{i + 1}</span>
              <span className="flex-1">{x.libelle}</span>
              {x.reutilise ? <Badge ton="ok">réutilisé</Badge> : <Badge ton="actif">calculé</Badge>}
            </li>
          ))}
        </ol>
        <button onClick={() => setVoir(!voir)} className="mt-4 flex items-center gap-1.5 text-[12.5px] font-medium text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200">
          <ChevronDown className={clsx('h-4 w-4 transition', voir && 'rotate-180')} />Commandes lancées
        </button>
        {voir && <pre className="mt-2 overflow-x-auto rounded-lg bg-zinc-950 p-4 text-[12px] leading-relaxed text-zinc-200">{plan.plan.commandes.map((c) => `# ${c.libelle}\n${c.argv.slice(1).map((a) => (/\s/.test(a) ? `"${a}"` : a)).join(' ')}`).join('\n\n')}</pre>}
      </Carte>
    </div>
  )
}

// ----------------------------------------------------------------------------------------------- assistant
export default function Nouveau() {
  const [params] = useSearchParams()
  const nav = useNavigate()
  const sorties = useApi<{ sorties: Sortie[]; modules: Module[] }>('/api/sorties')
  const cat = useApi<{ videos: Fiche[] }>('/api/catalogue')
  const [etape, setEtape] = useState(0)
  const [mode, setMode] = useState<Mode>(params.get('source')?.startsWith('outputs/') ? 'existant' : 'fichier')
  const [source, setSource] = useState(params.get('source') ?? '')
  const [analyse, setAnalyse] = useState<Analyse | null>(null)
  const [items, setItems] = useState<number[]>([])
  const [choisies, setChoisies] = useState<string[]>(params.get('sorties')?.split(',') ?? ['themes'])
  const [forcer, setForcer] = useState<string[]>([])
  const [valeurs, setValeurs] = useState<Record<string, unknown>>({})
  const [plan, setPlan] = useState<Plan | null>(null)
  const [titre, setTitre] = useState('')
  const [erreur, setErreur] = useState('')
  const [lance, setLance] = useState(false)
  const pret = useRef(false)

  const fiche = useMemo(() => source.startsWith('outputs/') ? cat.donnees?.videos.find((v) => `outputs/${v.id}` === source) ?? null : null, [source, cat.donnees])
  useEffect(() => {
    if (!pret.current && fiche) { pret.current = true; setAnalyse({ type: 'fichier', titre: fiche.titre, duree_s: fiche.duree_s, entrees: [], source }) }
  }, [fiche, source])

  const cats = sorties.donnees?.sorties ?? []
  const inclus = fermeture(choisies, cats)
  // options utiles : seulement celles des sorties qui seront calculées (pas celles réutilisées telles quelles)
  const reutilise = (id: string) => !!fiche && id !== 'publication' && !!(fiche.sorties as Record<string, unknown>)[id] && !forcer.includes(id)
  const groupes = [...new Set(cats.filter((s) => inclus.includes(s.id) && !reutilise(s.id)).flatMap((s) => s.groupes))]
  const playlist = analyse?.type === 'playlist'
  const demande = {
    source: playlist ? analyse?.url ?? source : source, sorties: choisies, forcer, options: valeurs,
    playlist_items: playlist ? items.join(',') : undefined,
    duree_s: playlist ? analyse?.entrees.filter((e) => items.includes(e.index)).reduce((a, e) => a + (e.duree_s ?? 0), 0) : analyse?.duree_s,
  }

  useEffect(() => {
    if (etape !== 3) return
    setPlan(null); setErreur('')
    setTitre(titre || (analyse?.titre ?? 'Traitement'))
    api<Plan>('/api/plan', { method: 'POST', json: { demande } }).then(setPlan).catch((e) => setErreur(e.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [etape])

  const peutContinuer = etape === 0 ? !!analyse && (!playlist || items.length > 0) : etape === 1 ? choisies.length > 0 : true
  const lancer = async () => {
    setLance(true); setErreur('')
    try { await api('/api/taches', { method: 'POST', json: { demande, titre } }); nav('/suivi') }
    catch (e) { setErreur((e as Error).message); setLance(false) }
  }

  return (
    <>
      <EnTete titre="Nouveau traitement" sous="Choisis une source, les résultats voulus et les options : le reste s’enchaîne tout seul." />
      <Progression etape={etape} aller={setEtape} />
      {etape === 0 && <EtapeSource mode={mode} setMode={setMode} source={source} setSource={setSource} analyse={analyse} setAnalyse={setAnalyse} choisies={items} setChoisies={setItems} />}
      {etape === 1 && (sorties.donnees ? <EtapeSorties cat={cats} modules={sorties.donnees.modules} choisies={choisies} setChoisies={setChoisies} fiche={fiche} forcer={forcer} setForcer={setForcer} /> : <Chargement />)}
      {etape === 2 && <EtapeOptions groupesActifs={groupes} valeurs={valeurs} setValeurs={setValeurs} />}
      {etape === 3 && <EtapeResume plan={plan} titre={titre} setTitre={setTitre} />}
      {erreur && <div className="mt-4"><Erreur texte={erreur} /></div>}

      <div className="sticky bottom-[72px] z-10 mt-8 flex items-center justify-between gap-3 rounded-xl border border-zinc-200/80 bg-white/90 p-3 shadow-lg backdrop-blur dark:border-white/10 dark:bg-[#1B1611]/90 lg:bottom-4">
        <Bouton variante="fantome" onClick={() => setEtape(etape - 1)} disabled={etape === 0}><ChevronLeft className="h-4 w-4" />Retour</Bouton>
        <span className="hidden text-[12.5px] text-zinc-500 sm:block">{analyse ? `${analyse.titre}${playlist ? ` · ${items.length} vidéo(s)` : ''}` : 'Aucune source choisie'}</span>
        {etape < 3
          ? <Bouton variante="principal" onClick={() => setEtape(etape + 1)} disabled={!peutContinuer}>Continuer<ChevronRight className="h-4 w-4" /></Bouton>
          : <Bouton variante="principal" onClick={lancer} disabled={!plan || lance || !plan.plan.commandes.length}><Rocket className="h-4 w-4" />{lance ? 'Lancement…' : 'Lancer'}</Bouton>}
      </div>
    </>
  )
}

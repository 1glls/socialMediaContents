import { Bot, Clapperboard, HardDrive, ListVideo, MonitorPlay as Youtube } from 'lucide-react'
import { GraduationCap, RotateCcw, Ruler, Smartphone } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, useApi, useFlux } from '../lib/api'
import { Badge, Bouton, Carte, Chargement, EnTete, Ligne } from '../ui'

type R = {
  agents: { defaut: Record<string, unknown>; roles: Record<string, Record<string, unknown>> }
  chaine: Record<string, Record<string, unknown> | string>
  series: { cle: string; titre_court: string; episodes: number; playlist?: string }[]
}

const bloc = (v: unknown) => (v && typeof v === 'object' ? (v as Record<string, unknown>) : {})
const txt = (v: unknown) => (typeof v === 'boolean' ? (v ? 'oui' : 'non') : v == null || v === '' ? '—' : String(v))

type Correction = { video: string; chapitre: number; vues: number | null; propose: { titre: string; description: string }
                    publie: { titre: string; description: string }; titre_modifie: boolean; description_modifiee: boolean }
type Appr = { resume: { maj?: string; videos_chaine?: number; appariees?: number; titres_modifies?: number; descriptions_modifiees?: number }
              regles: string; corrections: Correction[] }

function Acces() {
  const { flux } = useFlux()
  const r = flux?.systeme.reseau
  if (!r) return null
  return (
    <Carte className="p-5">
      <h2 className="mb-1 flex items-center gap-2 text-[15px] font-semibold"><Smartphone className="h-4 w-4 text-zinc-400" />Accès depuis le GSM</h2>
      <p className="mb-3 text-[12.5px] text-zinc-500">L’interface démarre avec le PC. Le GSM la trouve tant que le PC est allumé (pastille « PC en ligne »).</p>
      <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
        <Ligne libelle="Wi-Fi de la maison"><span className="font-mono text-[12.5px]">http://{r.wifi}:8765</span></Ligne>
        <Ligne libelle="Partout (Tailscale)">
          {r.tailscale ? <span className="font-mono text-[12.5px]">http://{r.tailscale}:8765</span>
            : r.tailscale_installe ? <span className="text-amber-700 dark:text-amber-300">installé, non connecté (sudo tailscale up)</span>
            : <span className="text-zinc-500">pas encore installé</span>}
        </Ligne>
      </div>
      {!r.tailscale && (
        <ol className="mt-4 list-decimal space-y-1.5 pl-5 text-[12.5px] leading-relaxed text-zinc-600 dark:text-zinc-300">
          <li>Sur le PC : <code className="rounded bg-zinc-100 px-1 dark:bg-white/[.06]">curl -fsSL https://tailscale.com/install.sh | sh</code> puis <code className="rounded bg-zinc-100 px-1 dark:bg-white/[.06]">sudo tailscale up</code> (crée un compte gratuit).</li>
          <li>Sur le GSM : application Tailscale, même compte.</li>
          <li>Pour l’application installable et l’écran hors ligne : <code className="rounded bg-zinc-100 px-1 dark:bg-white/[.06]">sudo tailscale serve --bg 8765</code>, puis ouvrir l’adresse https://… affichée et « Ajouter à l’écran d’accueil ».</li>
        </ol>
      )}
    </Carte>
  )
}

type Limite = { cle: string; groupe: string; libelle: string; aide: string; type: 'entier' | 'intervalle' | 'decimal'
                defaut: number | [number, number]; min: number; max: number; valeur: number | [number, number] }
const egal = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)
// 16 px : en dessous, l'iPhone zoome dans le champ au toucher
const nombre = 'h-11 w-[84px] rounded-lg border border-zinc-200 bg-white px-2.5 text-center text-[16px] tabular-nums outline-none focus:border-zinc-400 focus:ring-4 focus:ring-or/15 dark:border-white/10 dark:bg-white/[.03] sm:text-[14px]'

/** Limites des textes (data/limites.yaml) : demandées aux agents et contrôlées par le code. */
function Limites() {
  const { donnees, recharger } = useApi<{ limites: Limite[] }>('/api/limites')
  const [vals, setVals] = useState<Record<string, number | [number, number]>>({})
  const [etat, setEtat] = useState<{ ton: 'ok' | 'erreur'; texte: string } | null>(null)
  useEffect(() => { if (donnees) setVals(Object.fromEntries(donnees.limites.map((l) => [l.cle, l.valeur]))) }, [donnees])
  if (!donnees) return null
  const modifiees = donnees.limites.filter((l) => vals[l.cle] !== undefined && !egal(vals[l.cle], l.valeur))
  const groupes = [...new Set(donnees.limites.map((l) => l.groupe))]
  const lire = (t: string) => (t === '' ? NaN : Number(t.replace(',', '.')))
  const sauver = async () => {
    try {
      await api('/api/limites', { method: 'PUT', json: { valeurs: Object.fromEntries(modifiees.map((l) => [l.cle, vals[l.cle]])) } })
      await recharger(); setEtat({ ton: 'ok', texte: 'Enregistré : valable pour les prochains traitements.' })
    } catch (e) { setEtat({ ton: 'erreur', texte: (e as Error).message }) }
  }
  return (
    <Carte className="mt-5 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-[15px] font-semibold"><Ruler className="h-4 w-4 text-zinc-400" />Limites des textes</h2>
          <p className="mt-1 max-w-2xl text-[12.5px] leading-relaxed text-zinc-500">Chaque valeur est <b>demandée</b> aux agents dans leurs consignes et <b>contrôlée</b> par le code (une réponse hors limite leur est renvoyée), puis vérifiée dans le rapport et à la validation. <code>data/limites.yaml</code></p>
        </div>
        <span className="flex items-center gap-2">
          {etat && <span className={etat.ton === 'ok' ? 'text-[12.5px] text-emerald-700 dark:text-emerald-300' : 'text-[12.5px] text-red-600 dark:text-red-400'}>{etat.texte}</span>}
          <Bouton variante="principal" className="min-h-[44px]" disabled={!modifiees.length} onClick={sauver}>Enregistrer{modifiees.length ? ` (${modifiees.length})` : ''}</Bouton>
        </span>
      </div>
      <div className="mt-4 grid gap-6 lg:grid-cols-2">
        {groupes.map((g) => (
          <div key={g}>
            <h3 className="mb-1 text-[13.5px] font-semibold">{g}</h3>
            <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
              {donnees.limites.filter((l) => l.groupe === g).map((l) => {
                const v = vals[l.cle] ?? l.valeur
                const change = !egal(v, l.valeur)
                const pas = l.type === 'decimal' ? 0.05 : 1
                return (
                  <div key={l.cle} className="py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[13.5px] font-medium">{l.libelle}</span>
                      <span className="flex items-center gap-1.5">
                        {l.type === 'intervalle' ? (<>
                          <input type="number" inputMode="numeric" min={l.min} max={l.max} value={Number.isNaN((v as number[])[0]) ? '' : (v as number[])[0]} className={nombre}
                            onChange={(e) => setVals({ ...vals, [l.cle]: [lire(e.target.value), (v as number[])[1]] })} aria-label={`${l.libelle} : minimum`} />
                          <span className="text-[13px] text-zinc-400">à</span>
                          <input type="number" inputMode="numeric" min={l.min} max={l.max} value={Number.isNaN((v as number[])[1]) ? '' : (v as number[])[1]} className={nombre}
                            onChange={(e) => setVals({ ...vals, [l.cle]: [(v as number[])[0], lire(e.target.value)] })} aria-label={`${l.libelle} : maximum`} />
                        </>) : (
                          <input type="number" inputMode={l.type === 'decimal' ? 'decimal' : 'numeric'} step={pas} min={l.min} max={l.max}
                            value={Number.isNaN(v as number) ? '' : (v as number)} className={nombre}
                            onChange={(e) => setVals({ ...vals, [l.cle]: lire(e.target.value) })} aria-label={l.libelle} />
                        )}
                        {!egal(v, l.defaut) && (
                          <button type="button" title={`Revenir au défaut (${Array.isArray(l.defaut) ? l.defaut.join(' à ') : l.defaut})`}
                            onClick={() => setVals({ ...vals, [l.cle]: l.defaut })}
                            className="grid h-11 w-11 place-items-center rounded-lg text-zinc-400 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-white/[.06] dark:hover:text-white">
                            <RotateCcw className="h-4 w-4" /></button>
                        )}
                      </span>
                    </div>
                    <p className="mt-1 text-[12px] leading-relaxed text-zinc-500">
                      {l.aide}{l.aide ? ' ' : ''}Défaut : {Array.isArray(l.defaut) ? `${l.defaut[0]} à ${l.defaut[1]}` : String(l.defaut).replace('.', ',')} · de {l.min} à {l.max}.
                      {change && <span className="ml-1 font-medium text-or-fonce dark:text-or">Modifié, non enregistré.</span>}
                    </p>
                  </div>
                )
              })}
            </div>
          </div>
        ))}
      </div>
    </Carte>
  )
}

function Apprentissage() {
  const { donnees, recharger } = useApi<Appr>('/api/apprentissage')
  const nav = useNavigate()
  const [texte, setTexte] = useState('')
  const [etat, setEtat] = useState('')
  useEffect(() => { if (donnees) setTexte(donnees.regles) }, [donnees])
  if (!donnees) return null
  const r = donnees.resume
  const lancer = async (regles: boolean) => { await api('/api/apprentissage', { method: 'POST', json: { regles } }); nav('/suivi') }
  const sauver = async () => { await api('/api/apprentissage/regles', { method: 'PUT', json: { texte } }); setEtat('Enregistré'); recharger(); setTimeout(() => setEtat(''), 2000) }
  return (
    <Carte className="mt-5 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-[15px] font-semibold"><GraduationCap className="h-4 w-4 text-zinc-400" />Apprentissage de tes corrections</h2>
          <p className="mt-1 max-w-2xl text-[12.5px] leading-relaxed text-zinc-500">Tes titres et descriptions publiés sur YouTube servent d’exemples aux IA (les plus proches de chaque chapitre), et tes corrections sont résumées en règles de style ajoutées à leurs consignes.</p>
        </div>
        <div className="flex gap-2">
          <Bouton taille="sm" onClick={() => lancer(false)} title="Relit la chaîne et les propositions des IA (aucun token)">Relire la chaîne</Bouton>
          <Bouton taille="sm" variante="principal" onClick={() => lancer(true)} title="Relit la chaîne puis Claude réécrit les règles (~10k tokens)">Mettre à jour les règles</Bouton>
        </div>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-4">
        {[['Vidéos sur la chaîne', r.videos_chaine], ['Appariées à un chapitre', r.appariees], ['Titres corrigés', r.titres_modifies], ['Descriptions corrigées', r.descriptions_modifiees]].map(([l, n]) => (
          <div key={String(l)} className="rounded-lg bg-zinc-50 px-3 py-2.5 dark:bg-white/[.03]"><div className="text-[12px] text-zinc-500">{l}</div><div className="text-[20px] font-semibold tabular-nums">{n ?? '—'}</div></div>
        ))}
      </div>
      <div className="mt-1.5 text-[11.5px] text-zinc-400">Dernière lecture : {r.maj ?? 'jamais'}</div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <div>
          <div className="mb-2 flex items-center justify-between"><h3 className="text-[13.5px] font-semibold">Règles de style (modifiables)</h3>
            <span className="flex items-center gap-2">{etat && <Badge ton="ok">{etat}</Badge>}<Bouton taille="sm" onClick={sauver} disabled={texte === donnees.regles}>Enregistrer</Bouton></span></div>
          <textarea value={texte} onChange={(e) => setTexte(e.target.value)} rows={16}
            className="w-full rounded-lg border border-zinc-200 bg-white p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-zinc-400 dark:border-white/10 dark:bg-white/[.03]" />
        </div>
        <div>
          <h3 className="mb-2 text-[13.5px] font-semibold">Tes corrections ({donnees.corrections.length})</h3>
          <div className="max-h-[370px] space-y-2.5 overflow-y-auto pr-1">
            {donnees.corrections.map((c) => (
              <div key={c.video + c.chapitre} className="rounded-lg border border-zinc-100 p-3 text-[12.5px] dark:border-white/[.05]">
                <div className="mb-1 text-[11.5px] text-zinc-400">{c.video} · chapitre {c.chapitre}{c.vues != null ? ` · ${c.vues} vues` : ''}</div>
                {c.titre_modifie && <><div className="text-zinc-400 line-through decoration-zinc-300">{c.propose.titre}</div><div className="font-medium">{c.publie.titre}</div></>}
                {c.description_modifiee && <div className="mt-1 text-zinc-500">Description corrigée : <span className="text-zinc-700 dark:text-zinc-300">{c.publie.description.slice(0, 160)}…</span></div>}
              </div>
            ))}
          </div>
        </div>
      </div>
    </Carte>
  )
}

export default function Reglages() {
  const { donnees: d } = useApi<R>('/api/reglages')
  const { flux } = useFlux()
  const o = flux?.systeme.ollama
  if (!d) return <Chargement />
  const c = d.chaine
  return (
    <>
      <EnTete titre="Réglages" sous="Valeurs actuelles du projet. On les modifie par traitement (étape Options), dans les fichiers indiqués, ou ici pour les limites des textes." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Acces />
        <Carte className="p-5">
          <h2 className="mb-1 flex items-center gap-2 text-[15px] font-semibold"><HardDrive className="h-4 w-4 text-zinc-400" />Modèles installés (Ollama)</h2>
          <p className="mb-3 text-[12.5px] text-zinc-500">Un seul modèle local sert aux deux pipelines. {o?.version && `Ollama ${o.version}.`}</p>
          <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
            {(o?.installes ?? []).map((m) => (
              <div key={m.nom} className="flex items-center justify-between py-2.5 text-[13.5px]">
                <span className="font-medium">{m.nom}</span>
                <span className="flex items-center gap-2 text-[12.5px] text-zinc-500">{[m.parametres, m.quantification, `${m.taille_go} Go`].filter(Boolean).join(' · ')}
                  {o?.charges.some((x) => x.nom === m.nom) && <Badge ton="actif" point>chargé</Badge>}</span>
              </div>
            ))}
            {!o?.actif && <p className="py-2 text-[13px] text-red-500">Ollama ne répond pas.</p>}
          </div>
        </Carte>

        <Carte className="p-5">
          <h2 className="mb-1 flex items-center gap-2 text-[15px] font-semibold"><Bot className="h-4 w-4 text-zinc-400" />Agents des textes</h2>
          <p className="mb-3 text-[12.5px] text-zinc-500"><code>agents/modeles.yaml</code></p>
          <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
            <Ligne libelle="Modèle">{txt(d.agents.defaut?.modele)}</Ligne>
            <Ligne libelle="Contexte">{txt(d.agents.defaut?.num_ctx)} tokens</Ligne>
            {Object.entries(d.agents.roles ?? {}).map(([r, v]) => <Ligne key={r} libelle={r[0].toUpperCase() + r.slice(1)}>température {txt(bloc(v).temperature ?? d.agents.defaut?.temperature)}</Ligne>)}
            <Ligne libelle="Repli">Claude sans fenêtre (abonnement)</Ligne>
          </div>
        </Carte>

        <Carte className="p-5">
          <h2 className="mb-1 flex items-center gap-2 text-[15px] font-semibold"><Clapperboard className="h-4 w-4 text-zinc-400" />Chaîne et montage</h2>
          <p className="mb-3 text-[12.5px] text-zinc-500"><code>data/montage_chaine.yaml</code></p>
          <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
            <Ligne libelle="Chaîne">{txt(bloc(c.chaine).pseudo)}</Ligne>
            <Ligne libelle="Début de vidéo">{txt(c.ouverture)}</Ligne>
            <Ligne libelle="Ending">{txt(bloc(c.gabarits).ending_duree)} s</Ligne>
            <Ligne libelle="Voix / musique">{txt(bloc(c.son).voix_lufs)} / {txt(bloc(c.son).musique_lufs)} LUFS</Ligne>
            <Ligne libelle="Sous-titres incrustés">{txt(bloc(c.sous_titres).actifs)} · {txt(bloc(c.sous_titres).car_par_ligne)} car./ligne</Ligne>
            <Ligne libelle="Filigrane">{txt(bloc(c.habillage).filigrane)}</Ligne>
            <Ligne libelle="Hashtags">{txt(bloc(c.chaine).hashtags)}</Ligne>
          </div>
        </Carte>

        <Carte className="p-5">
          <h2 className="mb-1 flex items-center gap-2 text-[15px] font-semibold"><Youtube className="h-4 w-4 text-zinc-400" />Publication</h2>
          <p className="mb-3 text-[12.5px] text-zinc-500"><code>data/montage_chaine.yaml</code> · bloc publication</p>
          <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
            {Object.entries(bloc(c.publication)).map(([k, v]) => <Ligne key={k} libelle={k.replace(/_/g, ' ')}>{txt(v)}</Ligne>)}
          </div>
        </Carte>
      </div>

      <Carte className="mt-5 p-5">
        <h2 className="mb-1 flex items-center gap-2 text-[15px] font-semibold"><ListVideo className="h-4 w-4 text-zinc-400" />Séries</h2>
        <p className="mb-3 text-[12.5px] text-zinc-500"><code>data/series.yaml</code> : thèmes qui reviennent d’une vidéo à l’autre</p>
        <div className="grid gap-x-8 sm:grid-cols-2">
          {d.series.map((s) => <Ligne key={s.cle} libelle={s.titre_court || s.cle}>{s.episodes} partie{s.episodes > 1 ? 's' : ''}{s.playlist ? ' · playlist' : ''}</Ligne>)}
        </div>
      </Carte>
      <Limites />
      <Apprentissage />
    </>
  )
}

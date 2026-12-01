import clsx from 'clsx'
import { BookPlus, Check, Clapperboard, Image, Info, RotateCcw, Save, TriangleAlert, Type } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import type { Chapitre } from '../lib/types'
import { Bouton } from './index'

/** Champs de textes.yaml modifiables, dans l'ordre d'affichage ; `ligne` = une seule ligne, sinon zone de texte. */
const CHAMPS: { k: keyof Chapitre; l: string; aide: string; ligne?: boolean; rare?: boolean }[] = [
  { k: 'miniature_texte', l: 'Texte de la miniature', aide: '2 ou 3 mots en gros, qui complètent le titre YouTube', ligne: true },
  { k: 'titre', l: 'Titre (intro, bandeau)', aide: '60 caractères au plus ; se voit dans le film', ligne: true },
  { k: 'youtube_titre', l: 'Titre YouTube', aide: '45 à 90 caractères', ligne: true },
  { k: 'extrait_texte', l: 'Extrait d’ouverture (sous-titré en grand)', aide: 'phrase de l’orateur qui ouvre la vidéo' },
  { k: 'youtube_description', l: 'Description YouTube', aide: '2 à 4 phrases' },
  { k: 'chapitres_youtube', l: 'Chapitres YouTube', aide: 'une ligne « MM:SS Titre » par sous-partie' },
  { k: 'surtitre', l: 'Surtitre', aide: 'petite ligne dorée ; vide = automatique', ligne: true, rare: true },
  { k: 'bandeau', l: 'Bandeau', aide: 'titre court du bandeau ; vide = titre', ligne: true, rare: true },
  { k: 'accroche', l: 'Accroche', aide: 'opening animé seulement', ligne: true, rare: true },
  { k: 'mot_fort', l: 'Mot doré', aide: 'opening animé seulement', ligne: true, rare: true },
]
const REFAIRE: Record<string, { l: string; duree: string; icone: typeof Image }> = {
  film: { l: 'Refaire le film', duree: '≈ 7 min', icone: Clapperboard },
  miniature: { l: 'Refaire la miniature', duree: '≈ 3 min', icone: Image },
  textes: { l: 'Refaire le texte YouTube', duree: '≈ 1 min', icone: Type },
}
const zone = 'w-full rounded-lg border bg-white px-3 py-2 text-[13.5px] outline-none transition focus:border-zinc-400 focus:ring-4 focus:ring-or/15 dark:bg-white/[.03]'
const mmss = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`

export const nbProblemes = (c: Chapitre) =>
  (c.problemes?.filter((p) => p.type === 'texte').length ?? 0) + Object.keys(c.douteux ?? {}).length
  + (c.sous_titres_douteux?.length ? 1 : 0)

function MotsDouteux({ mots, onGlossaire }: { mots: string[]; onGlossaire: (m: string) => void }) {
  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12px]">
      {mots.map((m) => (
        <span key={m} className="inline-flex items-center gap-1 rounded-full bg-amber-50 py-0.5 pl-2.5 pr-1 text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
          « {m} » douteux
          <button type="button" onClick={() => onGlossaire(m)} title="Le mot est juste (nom propre, sigle) : l'ajouter au glossaire de la chaîne"
            className="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 hover:bg-amber-100 dark:hover:bg-amber-500/20">
            <BookPlus className="h-3 w-3" />c’est juste
          </button>
        </span>
      ))}
    </div>
  )
}

/** Corrections manuelles d'un chapitre : problèmes détectés, textes, lignes de sous-titres douteuses, puis rendu. */
export function Corrections({ video, c, onEnregistre }: { video: string; c: Chapitre; onEnregistre: () => void }) {
  const depart = useMemo(() => Object.fromEntries(CHAMPS.map(({ k }) => [k, String(c[k] ?? '').trim()])), [c])
  const [valeurs, setValeurs] = useState<Record<string, string>>(depart)
  const [lignes, setLignes] = useState<Record<number, string>>({})
  const [tous, setTous] = useState(false)
  const [envoi, setEnvoi] = useState(false)
  const [message, setMessage] = useState<{ ton: 'ok' | 'erreur'; texte: string } | null>(null)
  const [refaire, setRefaire] = useState<string | null>(null)
  const [lance, setLance] = useState(false)

  const problemes = c.problemes ?? []
  const douteux = c.douteux ?? {}
  const signale = (k: string) => k in douteux || problemes.some((p) => p.champ === k)
  const modifies = CHAMPS.filter(({ k }) => valeurs[k as string] !== depart[k as string]).length
    + Object.entries(lignes).filter(([i, t]) => t !== c.sous_titres_douteux?.find((x) => x.i === +i)?.texte).length
  const visibles = CHAMPS.filter(({ k, rare }) => tous || !rare || signale(k as string) || depart[k as string])

  const glossaire = async (mot: string) => {
    try {
      await api('/api/glossaire', { method: 'POST', json: { mot } })
      setMessage({ ton: 'ok', texte: `« ${mot} » ajouté au glossaire : il ne sera plus signalé.` }); onEnregistre()
    } catch (e) { setMessage({ ton: 'erreur', texte: (e as Error).message }) }
  }
  const enregistrer = async () => {
    setEnvoi(true); setMessage(null)
    try {
      const champs = Object.fromEntries(CHAMPS.filter(({ k }) => valeurs[k as string] !== depart[k as string]).map(({ k }) => [k, valeurs[k as string]]))
      const r = await api<{ modifies: string[]; refaire: string | null }>(`/api/videos/${video}/chapitres/${c.id}`,
        { method: 'PUT', json: { champs, sous_titres: lignes } })
      setRefaire((prec) => (r.refaire === 'film' || prec === 'film') ? 'film' : (r.refaire === 'miniature' || prec === 'miniature') ? 'miniature' : r.refaire ?? prec)
      setLignes({}); setLance(false)
      setMessage({ ton: 'ok', texte: r.modifies.length ? `Enregistré dans textes.yaml${r.modifies.includes('sous_titres') ? ' et sous_titres.srt' : ''}.` : 'Rien n’a changé.' })
      onEnregistre()
    } catch (e) { setMessage({ ton: 'erreur', texte: (e as Error).message }) } finally { setEnvoi(false) }
  }
  const relancer = async () => {
    if (!refaire) return
    setEnvoi(true)
    try {
      await api(`/api/videos/${video}/refaire`, { method: 'POST', json: { sections: [c.id], quoi: refaire } })
      setLance(true); setRefaire(null)
    } catch (e) { setMessage({ ton: 'erreur', texte: (e as Error).message }) } finally { setEnvoi(false) }
  }

  if (!c.corrigeable) return <div className="p-4 text-[13px] text-zinc-500">Les textes de ce chapitre ne sont pas encore rédigés (étape Textes).</div>
  const R = refaire ? REFAIRE[refaire] : null
  return (
    <div className="space-y-5 border-t border-zinc-100 bg-zinc-50/60 p-4 dark:border-white/[.05] dark:bg-white/[.015]">
      {problemes.length > 0 && (
        <div>
          <div className="mb-1.5 text-[11.5px] font-medium uppercase tracking-wider text-zinc-400">Problèmes détectés</div>
          <ul className="space-y-1 text-[13px]">
            {problemes.map((p, i) => (
              <li key={i} className={clsx('flex gap-2', p.type === 'technique' ? 'text-zinc-500' : 'text-amber-800 dark:text-amber-200')}>
                {p.type === 'technique' ? <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" /> : <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />}
                <span>{p.message}{p.type === 'technique' && ' (technique : à vérifier dans le film)'}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {c.youtube_id && (
        <div className="flex gap-2 rounded-lg bg-sky-50 p-3 text-[12.5px] text-sky-800 dark:bg-sky-500/10 dark:text-sky-200">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          Déjà envoyé sur YouTube : ces corrections ne partent pas seules. Corrige aussi dans YouTube Studio, ou supprime
          la vidéo en ligne et retire-la du manifest pour un nouvel envoi.
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {visibles.map(({ k, l, aide, ligne }) => {
          const cle = k as string
          const v = valeurs[cle] ?? ''
          const prop = {
            value: v, onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setValeurs({ ...valeurs, [cle]: e.target.value }),
            className: clsx(zone, signale(cle) ? 'border-amber-300 dark:border-amber-500/40' : 'border-zinc-200 dark:border-white/10',
              v !== depart[cle] && 'ring-2 ring-or/30'),
          }
          return (
            <label key={cle} className={clsx('block', !ligne && 'md:col-span-2')}>
              <span className="mb-1 flex items-baseline justify-between gap-2 text-[12.5px]">
                <span className="font-medium">{l}</span><span className="truncate text-zinc-400">{aide}</span>
              </span>
              {ligne ? <input {...prop} /> : <textarea rows={cle === 'youtube_description' || cle === 'chapitres_youtube' ? 4 : 2} {...prop} />}
              {douteux[cle] && <MotsDouteux mots={douteux[cle]} onGlossaire={glossaire} />}
            </label>
          )
        })}
      </div>
      {!tous && CHAMPS.some(({ k, rare }) => rare && !visibles.find((x) => x.k === k)) && (
        <button type="button" onClick={() => setTous(true)} className="text-[12.5px] font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-white">
          Autres champs (surtitre, bandeau, accroche, mot doré)
        </button>
      )}

      {(c.sous_titres_douteux?.length ?? 0) > 0 && (
        <div>
          <div className="mb-1.5 flex items-baseline justify-between gap-2">
            <span className="text-[11.5px] font-medium uppercase tracking-wider text-zinc-400">Sous-titres douteux ({c.sous_titres_douteux!.length})</span>
            <span className="text-[12px] text-zinc-400">mots absents du dictionnaire : souvent une faute de transcription, parfois de l’anglais voulu</span>
          </div>
          <div className="space-y-2">
            {c.sous_titres_douteux!.map((x) => (
              <div key={x.i} className="flex gap-3">
                <span className="w-16 shrink-0 pt-2 text-[12px] tabular-nums text-zinc-400">{mmss(x.debut)}</span>
                <div className="min-w-0 flex-1">
                  <textarea rows={x.texte.includes('\n') ? 2 : 1} value={lignes[x.i] ?? x.texte}
                    onChange={(e) => setLignes({ ...lignes, [x.i]: e.target.value })}
                    className={clsx(zone, 'border-zinc-200 dark:border-white/10', lignes[x.i] !== undefined && lignes[x.i] !== x.texte && 'ring-2 ring-or/30')} />
                  <MotsDouteux mots={x.mots} onGlossaire={glossaire} />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-4 dark:border-white/[.05]">
        <Bouton variante="principal" taille="sm" disabled={envoi || modifies === 0} onClick={enregistrer}>
          <Save className="h-3.5 w-3.5" />Enregistrer{modifies > 0 && ` (${modifies})`}
        </Bouton>
        {modifies > 0 && (
          <Bouton variante="fantome" taille="sm" onClick={() => { setValeurs(depart); setLignes({}) }}><RotateCcw className="h-3.5 w-3.5" />Annuler</Bouton>
        )}
        {R && (
          <Bouton taille="sm" disabled={envoi} onClick={relancer} title="Lance un traitement limité à ce chapitre (file d'attente)">
            <R.icone className="h-3.5 w-3.5" />{R.l} ({R.duree})
          </Bouton>
        )}
        {lance && <span className="inline-flex items-center gap-1.5 text-[12.5px] text-emerald-700 dark:text-emerald-300"><Check className="h-3.5 w-3.5" />Lancé : <Link to="/suivi" className="underline">voir le suivi</Link></span>}
        {message && <span className={clsx('text-[12.5px]', message.ton === 'ok' ? 'text-zinc-500' : 'text-red-600')}>{message.texte}</span>}
      </div>
    </div>
  )
}

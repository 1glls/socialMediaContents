import clsx from 'clsx'
import { Bot, Check, ChevronDown, CircleAlert, ClipboardCheck, Clock3, Cpu, FileText, ListOrdered, Loader2, RotateCcw, Square, Terminal, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, reessayer, useFlux } from '../lib/api'
import { chargeCpu, depuis, duree, go, heureDe } from '../lib/format'
import type { Execution, Systeme, Tache } from '../lib/types'
import { Badge, Barre, Bouton, Carte, EnTete, Ligne, Vide } from '../ui'

const ETATS: Record<Tache['etat'], { l: string; ton: 'actif' | 'neutre' | 'ok' | 'erreur' | 'attention' }> = {
  en_cours: { l: 'En cours', ton: 'actif' }, en_attente: { l: 'En attente', ton: 'neutre' }, fini: { l: 'Terminé', ton: 'ok' },
  echec: { l: 'Échec', ton: 'erreur' }, annule: { l: 'Annulé', ton: 'attention' }, a_valider: { l: 'À valider', ton: 'attention' },
}

/** Vidéo (dossier de outputs/) de la commande en cours d'un traitement. */
export const videoDe = (t: Tache) => {
  const argv = t.commandes[Math.min(t.index, t.commandes.length - 1)]?.argv ?? []
  return argv.map((a) => a.match(/^outputs\/([^/]+)\/?$/)?.[1]).find(Boolean) ?? t.projet?.split('/').pop() ?? ''
}

function Frise({ ex }: { ex: Execution }) {
  return (
    <ol className="relative space-y-1">
      {ex.etapes.map((s, i) => (
        <li key={s.nom} className="relative flex gap-3 pb-3">
          {i < ex.etapes.length - 1 && <span className={clsx('absolute left-[11px] top-7 h-[calc(100%-18px)] w-px', s.etat === 'fait' ? 'bg-emerald-300 dark:bg-emerald-500/40' : 'bg-zinc-200 dark:bg-white/10')} />}
          <span className={clsx('z-[1] mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full border text-[11px]',
            s.etat === 'fait' && 'border-emerald-500 bg-emerald-500 text-white',
            s.etat === 'en_cours' && 'border-or bg-or-pale text-or-fonce dark:bg-or/15 dark:text-or',
            s.etat === 'echec' && 'border-red-500 bg-red-500 text-white',
            s.etat === 'attente' && 'border-amber-500 bg-amber-500 text-white',
            s.etat === 'a_venir' && 'border-zinc-200 bg-white text-zinc-400 dark:border-white/10 dark:bg-transparent')}>
            {s.etat === 'fait' ? <Check className="h-3.5 w-3.5" strokeWidth={3} /> : s.etat === 'en_cours' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : s.etat === 'echec' ? <X className="h-3.5 w-3.5" /> : s.etat === 'attente' ? <Clock3 className="h-3.5 w-3.5" /> : i + 1}
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex items-center justify-between gap-3">
              <span className={clsx('text-[14px]', s.etat === 'a_venir' ? 'text-zinc-400' : 'font-medium')}>{s.libelle}</span>
              <span className="shrink-0 text-[12px] tabular-nums text-zinc-500">{s.duree != null ? duree(s.duree, true) : ''}</span>
            </div>
            {s.etat === 'en_cours' && (
              <div className="mt-2 space-y-1.5">
                {s.n ? <Barre valeur={100 * s.fraction} taille="sm" active /> : <Barre valeur={100} taille="sm" active ton="neutre" />}
                <div className="flex justify-between gap-3 text-[12.5px] text-zinc-500">
                  <span className="truncate">{s.detail || 'en cours…'}</span>
                  {s.n ? <span className="shrink-0 tabular-nums">{s.i ?? 0} / {s.n}</span> : null}
                </div>
              </div>
            )}
          </div>
        </li>
      ))}
    </ol>
  )
}

function Modeles({ ex, sys }: { ex?: Execution; sys?: Systeme }) {
  const inf = ex?.infos ?? {}
  const charge = sys?.ollama.charges ?? []
  const lignes: [string, string][] = []
  if (inf.whisper) lignes.push(['Transcription', `Whisper ${inf.whisper}`])
  if (inf.vecteurs) lignes.push(['Sujets', String(inf.vecteurs)])
  if (inf.modele) lignes.push(['Modèle local', `${inf.modele}${inf.contexte ? ` · contexte ${inf.contexte}` : ''}`])
  if (inf.claude_chapitres) lignes.push(['Repli Claude', `${inf.claude_chapitres} chapitre(s) · ${inf.claude_tokens ?? 0} tokens`])
  if (inf.tokens_locaux || inf.tokens_claude)
    lignes.push(['Tokens', `${Number(inf.tokens_locaux ?? 0).toLocaleString('fr-BE')} local · ${Number(inf.tokens_claude ?? 0).toLocaleString('fr-BE')} Claude`])
  if (inf.encodeur) lignes.push(['Encodage', String(inf.encodeur)])
  return (
    <div>
      <h3 className="titre-section mb-2 flex items-center gap-2"><Bot className="h-3.5 w-3.5" />Modèles</h3>
      <div className="divide-y divide-zinc-100 dark:divide-white/[.05]">
        {lignes.map(([a, b]) => <Ligne key={a} libelle={a}>{b}</Ligne>)}
        {charge.map((m) => <Ligne key={m.nom} libelle="En mémoire (Ollama)"><span className="text-or-fonce dark:text-or">{m.nom} · {m.memoire_go} Go</span></Ligne>)}
        {!lignes.length && !charge.length && <p className="py-2 text-[13px] text-zinc-500">Aucun modèle chargé pour l’instant.</p>}
      </div>
    </div>
  )
}

function Machine({ sys }: { sys?: Systeme }) {
  if (!sys) return null
  const m = sys.memoire
  const pct = 100 * m.utilise_mo / m.total_mo
  return (
    <div>
      <h3 className="titre-section mb-3 flex items-center gap-2"><Cpu className="h-3.5 w-3.5" />Machine</h3>
      <div className="space-y-3 text-[13px]">
        <div><div className="mb-1 flex justify-between"><span className="text-zinc-500">Mémoire</span><span className="tabular-nums">{go(m.utilise_mo)} / {go(m.total_mo)}</span></div><Barre valeur={pct} taille="sm" ton={pct > 90 ? 'erreur' : 'neutre'} /></div>
        <div><div className="mb-1 flex justify-between"><span className="text-zinc-500">Swap</span><span className="tabular-nums">{go(m.swap_utilise_mo)}</span></div><Barre valeur={100 * m.swap_utilise_mo / Math.max(1, m.swap_total_mo)} taille="sm" ton="neutre" /></div>
        <div className="flex justify-between"><span className="text-zinc-500">Disque libre</span><span className="tabular-nums">{sys.disque.libre_go.toLocaleString('fr-BE')} Go</span></div>
        <div title={`Charge moyenne sur 1 minute : ${sys.processeur.charge[0]?.toLocaleString('fr-BE')} tâches pour ${sys.processeur.coeurs} cœurs logiques. 100 % = processeur entièrement occupé (normal pendant Whisper, le modèle local ou l'encodage).`}>
          <div className="mb-1 flex justify-between"><span className="text-zinc-500">Processeur</span><span className="tabular-nums">{chargeCpu(sys.processeur.charge, sys.processeur.coeurs)} % occupé</span></div>
          <Barre valeur={chargeCpu(sys.processeur.charge, sys.processeur.coeurs)} taille="sm" ton="neutre" />
        </div>
        <div className="flex justify-between"><span className="text-zinc-500">Mise en veille</span><span>{sys.veille.actif ? 'bloquée' : 'normale'}</span></div>
      </div>
    </div>
  )
}

function Journal({ id }: { id: string }) {
  const [texte, setTexte] = useState('')
  const [filtre, setFiltre] = useState('')
  const bas = useRef<HTMLPreElement>(null)
  useEffect(() => {
    let vivant = true
    const lire = () => api<{ journal: string }>(`/api/taches/${id}/journal?lignes=400`).then((r) => vivant && setTexte(r.journal)).catch(() => {})
    lire(); const t = setInterval(lire, 3000)
    return () => { vivant = false; clearInterval(t) }
  }, [id])
  useEffect(() => { if (!filtre) bas.current?.scrollTo(0, bas.current.scrollHeight) }, [texte, filtre])
  const lignes = texte.split('\n').filter((l) => !filtre || l.toLowerCase().includes(filtre.toLowerCase()))
  return (
    <div className="mt-3">
      <input value={filtre} onChange={(e) => setFiltre(e.target.value)} placeholder="Filtrer le journal (ex. chapitre 3, erreur, essai)…"
        className="mb-2 h-9 w-full rounded-lg border border-zinc-200 bg-white px-3 text-[13px] outline-none dark:border-white/10 dark:bg-white/[.03]" />
      <pre ref={bas} className="max-h-[360px] overflow-auto rounded-lg bg-zinc-950 p-4 font-mono text-[11.5px] leading-[1.6] text-zinc-300">
        {lignes.map((l, i) => <div key={i} className={clsx(/erreur|error|traceback|échec/i.test(l) && 'text-red-400', /\bok\b/.test(l) && 'text-emerald-400', l.startsWith('$ ') && 'text-or')}>{l}</div>)}
      </pre>
    </div>
  )
}

const avorte = (t: Tache) => t.etat === 'echec' || t.etat === 'annule'

function CarteTache({ t, sys, ouverte }: { t: Tache; sys?: Systeme; ouverte?: boolean }) {
  const [journal, setJournal] = useState(t.etat === 'en_cours' || !!ouverte)
  const [envoi, setEnvoi] = useState(false)
  const relancer = async () => { setEnvoi(true); await reessayer(t.id); setEnvoi(false) }
  const nav = useNavigate()
  const ex = t.executions[t.executions.length - 1]
  const actif = t.etat === 'en_cours'
  const annuler = async () => { if (confirm(actif ? 'Arrêter ce traitement ? Ce qui est déjà fait est gardé.' : 'Retirer ce traitement de la liste ?')) await api(`/api/taches/${t.id}`, { method: 'DELETE' }) }
  return (
    <Carte className="p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2"><Badge ton={ETATS[t.etat].ton} point={actif}>{ETATS[t.etat].l}</Badge>
            <span className="text-[12.5px] text-zinc-500">{t.commandes.length > 1 ? `commande ${Math.min(t.index + 1, t.commandes.length)} / ${t.commandes.length} · ` : ''}{t.commandes[Math.min(t.index, t.commandes.length - 1)]?.libelle}{(t.tentatives ?? 1) > 1 ? ` · tentative ${t.tentatives}` : ''}</span></div>
          <h2 className="mt-2 truncate text-[18px] font-semibold tracking-[-0.01em]">{t.titre}</h2>
          <div className="mt-0.5 truncate text-[12.5px] text-zinc-500">{t.source}</div>
        </div>
        <div className="flex gap-2">
          {t.projet && <Bouton taille="sm" onClick={() => nav(`/videos/${t.projet!.split('/').pop()}`)}><FileText className="h-3.5 w-3.5" />Fiche</Bouton>}
          {t.etat === 'a_valider' && videoDe(t) && <Bouton taille="sm" variante="principal" onClick={() => nav(`/videos/${videoDe(t)}/validation`)}>
            <ClipboardCheck className="h-3.5 w-3.5" />Valider</Bouton>}
          {avorte(t) && <Bouton taille="sm" variante={t.etat === 'echec' ? 'principal' : 'secondaire'} disabled={envoi} onClick={relancer}
            title="Relance ce traitement à partir de la commande qui s'est arrêtée (les commandes déjà finies ne sont pas refaites)">
            <RotateCcw className="h-3.5 w-3.5" />Réessayer</Bouton>}
          {(actif || t.etat === 'en_attente' || t.etat === 'a_valider') ? <Bouton taille="sm" variante="danger" onClick={annuler}><Square className="h-3.5 w-3.5" />Arrêter</Bouton>
            : <Bouton taille="sm" variante="fantome" onClick={annuler}><Trash2 className="h-3.5 w-3.5" /></Bouton>}
        </div>
      </div>

      <div className="mt-5">
        <div className="mb-2 flex items-end justify-between">
          <span className="text-[30px] font-semibold leading-none tracking-[-0.03em] tabular-nums">{Math.round(t.pourcentage)}<span className="text-[16px] text-zinc-400"> %</span></span>
          <span className="flex items-center gap-1.5 text-[12.5px] text-zinc-500"><Clock3 className="h-3.5 w-3.5" />
            {actif ? `écoulé ${duree(ex?.ecoule_s ?? (Date.now() / 1000 - (t.debut ?? 0)), true)}${ex?.reste_s ? ` · reste ≈ ${duree(ex.reste_s, true)}` : ''}`
              : t.fin ? `fini à ${heureDe(t.fin)} · ${duree((t.fin ?? 0) - (t.debut ?? t.cree), true)}` : `créé ${depuis(t.cree)}`}</span>
        </div>
        <Barre valeur={t.pourcentage} taille="lg" active={actif} ton={t.etat === 'echec' ? 'erreur' : t.etat === 'fini' ? 'ok' : 'or'} />
        {t.message && <div className={clsx('mt-3 flex items-center gap-2 text-[13px]', t.etat === 'echec' ? 'text-red-600 dark:text-red-400' : 'text-zinc-500')}><CircleAlert className="h-4 w-4" />{t.message}</div>}
        {ex?.erreur && <div className="mt-3 text-[13px] text-red-600 dark:text-red-400">{ex.erreur}</div>}
      </div>

      {ex && (actif || t.etat === 'echec' || t.etat === 'a_valider') && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_300px]">
          <div><h3 className="titre-section mb-3">Étapes · {ex.pipeline}</h3><Frise ex={ex} /></div>
          <div className="space-y-6 rounded-xl bg-zinc-50 p-4 dark:bg-white/[.02]"><Modeles ex={ex} sys={sys} /><Machine sys={sys} /></div>
        </div>
      )}

      <button onClick={() => setJournal(!journal)} className="mt-5 flex items-center gap-2 text-[13px] font-medium text-zinc-500 hover:text-zinc-900 dark:hover:text-white">
        <Terminal className="h-4 w-4" />Journal<ChevronDown className={clsx('h-4 w-4 transition', journal && 'rotate-180')} />
      </button>
      {journal && <Journal id={t.id} />}
    </Carte>
  )
}

function CarteExterne({ ex, sys }: { ex: Execution & { video: string }; sys?: Systeme }) {
  return (
    <Carte className="p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2"><Badge ton="actif" point>En cours</Badge><Badge>lancé en ligne de commande</Badge></div>
      <h2 className="mt-2 text-[18px] font-semibold">{ex.video} · {ex.pipeline}</h2>
      <div className="mt-4 mb-2 flex items-end justify-between">
        <span className="text-[30px] font-semibold leading-none tabular-nums">{Math.round(ex.pourcentage)}<span className="text-[16px] text-zinc-400"> %</span></span>
        <span className="text-[12.5px] text-zinc-500">écoulé {duree(ex.ecoule_s, true)}{ex.reste_s ? ` · reste ≈ ${duree(ex.reste_s, true)}` : ''}</span>
      </div>
      <Barre valeur={ex.pourcentage} taille="lg" active />
      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_300px]">
        <Frise ex={ex} />
        <div className="space-y-6 rounded-xl bg-zinc-50 p-4 dark:bg-white/[.02]"><Modeles ex={ex} sys={sys} /><Machine sys={sys} /></div>
      </div>
    </Carte>
  )
}

function CarteProcessus({ e, sys }: { e: { pid: number; commande: string; debut: number | null; video: string }; sys?: Systeme }) {
  const etapes = e.commande.match(/--etapes (\S+)/)?.[1] ?? (e.commande.includes('--tout') ? 'toutes les étapes' : '')
  return (
    <Carte className="p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2"><Badge ton="actif" point>En cours</Badge><Badge>lancé en ligne de commande</Badge></div>
      <h2 className="mt-2 text-[18px] font-semibold">{e.video || 'Calcul'}{e.commande.includes('-m montage') ? ' · montage' : e.commande.includes('-m decoupage') ? ' · découpage' : ''}</h2>
      <div className="mt-1 text-[12.5px] text-zinc-500">{etapes && `${etapes} · `}{e.debut ? `depuis ${duree(Date.now() / 1000 - e.debut, true)} (lancé à ${heureDe(e.debut)})` : ''}</div>
      <div className="mt-4"><Barre valeur={100} active ton="neutre" /></div>
      <p className="mt-3 text-[12.5px] leading-relaxed text-zinc-500">Ce calcul a démarré avant le suivi détaillé : son avancement étape par étape s’affichera pour les prochains lancements. Le traitement suivant attendra qu’il soit fini.</p>
      <code className="mt-3 block overflow-x-auto rounded-lg bg-zinc-100 px-3 py-2 text-[11.5px] text-zinc-600 dark:bg-white/[.05] dark:text-zinc-300">{e.commande}</code>
      <div className="mt-5 grid gap-6 rounded-xl bg-zinc-50 p-4 dark:bg-white/[.02] sm:grid-cols-2"><Modeles sys={sys} /><Machine sys={sys} /></div>
    </Carte>
  )
}

/** Tâches en attente, dans l'ordre où elles passeront (une seule à la fois). */
function FileAttente({ file, avant }: { file: Tache[]; avant: number }) {
  const nav = useNavigate()
  const retirer = async (t: Tache) => { if (confirm(`Retirer « ${t.titre} » de la file d'attente ?`)) await api(`/api/taches/${t.id}`, { method: 'DELETE' }) }
  let cumul = avant
  return (
    <Carte className="divide-y divide-zinc-100 dark:divide-white/[.05]">
      {file.map((t, i) => {
        const debut = cumul
        cumul += t.estimation?.temps_s ?? 0
        const cmd = t.commandes[Math.min(t.index, t.commandes.length - 1)]
        return (
          <div key={t.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 sm:px-5">
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-zinc-100 text-[12.5px] font-semibold tabular-nums text-zinc-600 dark:bg-white/[.06] dark:text-zinc-300">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-[14.5px] font-medium">{t.titre}</div>
              <div className="truncate text-[12.5px] text-zinc-500">
                {t.commandes.length > 1 ? `${t.commandes.length - t.index} commande${t.commandes.length - t.index > 1 ? 's' : ''} · ` : ''}{cmd?.libelle}
                {t.estimation?.temps_s ? ` · durée ≈ ${duree(t.estimation.temps_s, true)}` : ''}
                {debut > 0 ? ` · démarre dans ≈ ${duree(debut, true)}` : i === 0 ? ' · démarre dès que possible' : ''}
                {` · ajouté ${depuis(t.cree)}`}{(t.tentatives ?? 1) > 1 ? ` · tentative ${t.tentatives}` : ''}
              </div>
              {t.message && <div className="mt-0.5 truncate text-[12.5px] text-amber-700 dark:text-amber-300">{t.message}</div>}
            </div>
            <div className="flex shrink-0 gap-2">
              {t.projet && <Bouton taille="sm" variante="fantome" onClick={() => nav(`/videos/${t.projet!.split('/').pop()}`)} title="Fiche de la vidéo"><FileText className="h-3.5 w-3.5" /></Bouton>}
              <Bouton taille="sm" variante="fantome" onClick={() => retirer(t)} title="Retirer de la file"><Trash2 className="h-3.5 w-3.5" /></Bouton>
            </div>
          </div>
        )
      })}
    </Carte>
  )
}

export default function Suivi() {
  const { flux, connecte } = useFlux()
  const nav = useNavigate()
  const taches = flux?.taches ?? []
  const actives = taches.filter((t) => t.etat === 'en_cours' || t.etat === 'en_attente' || t.etat === 'a_valider')
  const enCours = actives.filter((t) => t.etat === 'en_cours')
  const aValider = actives.filter((t) => t.etat === 'a_valider')
  const file = actives.filter((t) => t.etat === 'en_attente')
  const resteCourant = enCours[0]?.executions.at(-1)?.reste_s ?? 0
  const passees = taches.filter((t) => !actives.includes(t)).slice().reverse()
  const dernier = passees[0] && avorte(passees[0]) ? passees[0] : null
  const historique = dernier ? passees.slice(1) : passees
  return (
    <>
      <EnTete titre="Suivi" sous={connecte ? 'Mise à jour en direct toutes les 2 secondes.' : 'Connexion au serveur…'}
        actions={<Bouton variante="principal" onClick={() => nav('/nouveau')}>Nouveau traitement</Bouton>} />
      <div className="space-y-5">
        {(flux?.actives ?? []).map((ex) => <CarteExterne key={ex.video + ex.debut} ex={ex} sys={flux?.systeme} />)}
        {(flux?.externes ?? []).map((e) => <CarteProcessus key={e.pid} e={e} sys={flux?.systeme} />)}
        {enCours.map((t) => <CarteTache key={t.id} t={t} sys={flux?.systeme} />)}
        {file.length > 0 && (
          <div>
            <h2 className="titre-section mb-3 flex items-center gap-2"><ListOrdered className="h-3.5 w-3.5" />File d’attente · {file.length} tâche{file.length > 1 ? 's' : ''}</h2>
            <FileAttente file={file} avant={resteCourant} />
          </div>
        )}
        {aValider.length > 0 && <h2 className="titre-section pt-2">À valider</h2>}
        {aValider.map((t) => <CarteTache key={t.id} t={t} sys={flux?.systeme} />)}
        {!actives.length && !flux?.actives?.length && !flux?.externes?.length && <Vide titre="Aucun calcul en cours" texte="Les traitements lancés ici ou en ligne de commande apparaissent automatiquement." action={<Bouton variante="principal" onClick={() => nav('/nouveau')}>Lancer un traitement</Bouton>} />}
      </div>
      {dernier && (
        <div className="mt-10">
          <h2 className="titre-section mb-3">Dernier traitement avorté</h2>
          <CarteTache key={dernier.id} t={dernier} sys={flux?.systeme} ouverte />
        </div>
      )}
      {historique.length > 0 && (
        <div className="mt-10">
          <h2 className="titre-section mb-3">Historique</h2>
          <div className="space-y-3">{historique.map((t) => <CarteTache key={t.id} t={t} sys={flux?.systeme} />)}</div>
        </div>
      )}
    </>
  )
}

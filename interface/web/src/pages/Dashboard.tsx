import clsx from 'clsx'
import { ArrowRight, Clapperboard, ClipboardCheck, Clock3, Cpu, Film, Layers3, Plus, RotateCcw, Sparkles, MonitorPlay as Youtube } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link, useNavigate } from 'react-router-dom'
import { api, reessayer, useApi, useFlux } from '../lib/api'
import { chargeCpu, compact, date, duree, go, nombre } from '../lib/format'
import type { Fiche, Totaux } from '../lib/types'
import { Archivage } from '../ui/Archivage'
import { Badge, Barre, Bouton, Carte, Chargement, EnTete, Erreur, Jauge, Ligne, Tuile, Vide } from '../ui'

function Pastille({ ok, partiel, libelle }: { ok: boolean; partiel?: boolean; libelle: string }) {
  return (
    <span title={libelle} className={clsx('inline-block h-2.5 w-2.5 rounded-full',
      ok ? 'bg-emerald-500' : partiel ? 'bg-amber-400' : 'bg-zinc-200 dark:bg-white/10')} />
  )
}

function EtatsSorties({ v }: { v: Fiche }) {
  const s = v.sorties, n = v.chapitres || 1
  const items = [
    { l: 'Transcription', ok: s.transcription },
    { l: 'Chapitres et thèmes', ok: s.themes },
    { l: `Textes YouTube (${s.textes}/${v.chapitres}${v.a_reprendre.length ? `, ${v.a_reprendre.length} à reprendre` : ''})`, ok: s.textes >= n && !v.a_reprendre.length, partiel: s.textes > 0 },
    { l: `Sous-titres (${s.sous_titres}/${v.chapitres})`, ok: s.sous_titres >= n, partiel: s.sous_titres > 0 },
    { l: `Films (${s.films}/${v.chapitres})`, ok: s.films >= n, partiel: s.films > 0 },
    { l: `Publiés (${s.publies}/${v.chapitres})`, ok: s.publies >= n, partiel: s.publies > 0 },
  ]
  return <div className="flex items-center gap-1.5">{items.map((x) => <Pastille key={x.l} libelle={x.l} ok={x.ok} partiel={x.partiel} />)}</div>
}

export default function Dashboard() {
  const { donnees, erreur, charge } = useApi<{ videos: Fiche[]; totaux: Totaux }>('/api/catalogue', 30000)
  const { flux } = useFlux()
  const nav = useNavigate()
  const sys = flux?.systeme
  const t = donnees?.totaux
  const tache = flux?.taches.find((x) => x.etat === 'en_cours')
  const ext = flux?.actives?.[0]
  const brut = flux?.externes?.[0]
  const enFile = flux?.taches.some((x) => x.etat === 'en_cours' || x.etat === 'en_attente')
  const derniere = flux?.taches.filter((x) => x.etat !== 'en_cours' && x.etat !== 'en_attente').at(-1)
  const avortee = !enFile && derniere && (derniere.etat === 'echec' || derniere.etat === 'annule') ? derniere : null

  const graphe = (donnees?.videos ?? []).slice().reverse().map((v) => ({
    nom: v.titre.replace('CPJ 2026 · ', ''), Chapitres: v.chapitres, Films: v.sorties.films, Publiés: v.sorties.publies,
  }))

  return (
    <>
      <EnTete titre="Tableau de bord" sous="Ce qui a été traité, monté et publié, et l’état de la machine."
        actions={<Bouton variante="principal" onClick={() => nav('/nouveau')}><Plus className="h-4 w-4" />Nouveau traitement</Bouton>} />

      {!tache && !ext && brut && (
        <Link to="/suivi" className="mb-6 block">
          <Carte className="flex flex-wrap items-center justify-between gap-3 p-5 transition-colors hover:border-zinc-300 dark:hover:border-white/15">
            <div className="flex items-center gap-3"><Badge ton="actif" point>En cours</Badge><span className="text-[14.5px] font-medium">{brut.video || 'Calcul'} · lancé en ligne de commande</span></div>
            <span className="flex items-center gap-1 text-[13px] text-zinc-500">Voir <ArrowRight className="h-4 w-4" /></span>
          </Carte>
        </Link>
      )}
      {(donnees?.videos ?? []).filter((v) => v.a_valider?.length).map((v) => (
        <Link key={v.id} to={`/videos/${v.id}/validation`} className="mb-4 block">
          <Carte className="flex flex-wrap items-center justify-between gap-3 border-amber-300 bg-amber-50/60 p-5 dark:border-amber-500/30 dark:bg-amber-500/[.05]">
            <div className="flex min-w-0 items-center gap-3"><ClipboardCheck className="h-5 w-5 shrink-0 text-amber-700 dark:text-amber-300" />
              <span className="min-w-0 text-[14.5px] font-medium">{v.titre} : {v.a_valider!.length} chapitre{v.a_valider!.length > 1 ? 's' : ''} à valider avant le rendu</span></div>
            <span className="flex items-center gap-1 text-[13.5px] font-medium text-amber-800 dark:text-amber-200">Valider <ArrowRight className="h-4 w-4" /></span>
          </Carte>
        </Link>
      ))}
      {avortee && (
        <Carte className="mb-6 flex flex-wrap items-center justify-between gap-3 border-red-300 p-5 dark:border-red-500/40">
          <div className="min-w-0">
            <div className="flex items-center gap-3"><Badge ton="erreur">{avortee.etat === 'echec' ? 'Échec' : 'Arrêté'}</Badge>
              <span className="truncate text-[14.5px] font-medium">Dernier traitement : {avortee.titre}</span></div>
            {avortee.message && <div className="mt-1.5 truncate text-[13px] text-red-600 dark:text-red-400">{avortee.message}</div>}
          </div>
          <div className="flex gap-2">
            <Bouton taille="sm" onClick={() => nav('/suivi')}>Voir</Bouton>
            <Bouton taille="sm" variante="principal" onClick={() => reessayer(avortee.id)}
              title="Reprend à la commande qui s'est arrêtée"><RotateCcw className="h-3.5 w-3.5" />Réessayer</Bouton>
          </div>
        </Carte>
      )}
      {(tache || ext) && (() => {
        const pct = tache ? tache.pourcentage : ext!.pourcentage
        const ex = tache ? tache.executions[tache.executions.length - 1] : ext!
        const cour = ex?.etapes.find((e) => e.etat === 'en_cours')
        return (
          <Link to="/suivi" className="mb-6 block">
            <Carte className="border-or/40 bg-gradient-to-br from-white to-or-pale/60 p-5 transition-colors hover:border-or/70 dark:from-[#1B1611] dark:to-or/[.06]">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <Badge ton="actif" point>En cours</Badge>
                  <span className="truncate text-[15px] font-semibold">{tache ? tache.titre : `${ext!.video} (ligne de commande)`}</span>
                </div>
                <span className="flex items-center gap-1 text-[13px] font-medium text-or-fonce dark:text-or">Suivre en direct <ArrowRight className="h-4 w-4" /></span>
              </div>
              <div className="mt-4 flex items-end justify-between gap-4">
                <span className="truncate text-[13px] text-zinc-600 dark:text-zinc-300">{cour ? `${cour.libelle}${cour.detail ? ` · ${cour.detail}` : ''}` : 'démarrage…'}</span>
                <span className="shrink-0 text-[22px] font-semibold leading-none tabular-nums text-or-fonce dark:text-or">{Math.round(pct)} %</span>
              </div>
              <div className="mt-2.5"><Barre valeur={Math.max(2, pct)} active taille="lg" /></div>
              {ex?.reste_s ? <div className="mt-2 text-right text-[12px] text-zinc-500">reste ≈ {duree(ex.reste_s, true)}</div> : null}
            </Carte>
          </Link>
        )
      })()}

      {erreur && <Erreur texte={erreur} />}
      {charge && !donnees ? <Chargement /> : t && (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
            <Tuile libelle="Vidéos traitées" valeur={t.videos} icone={Layers3} />
            <Tuile libelle="Heures de prédication" valeur={t.heures.toLocaleString('fr-BE')} icone={Clock3} />
            <Tuile libelle="Chapitres" valeur={t.chapitres} icone={Film} />
            <Tuile libelle="Films montés" valeur={t.films} icone={Clapperboard} />
            <Tuile libelle="Publiés (API)" valeur={t.publies} icone={Youtube} sous="envoyés par l’outil" />
          </div>

          <Carte className="mt-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="titre-section flex items-center gap-2"><Sparkles className="h-3.5 w-3.5" />Utilisation des modèles IA</h2>
              <span className="text-[12.5px] text-zinc-500">Tous les appels, quelle que soit la tâche</span>
            </div>
            <div className="mt-4 grid gap-5 sm:grid-cols-2">
              <div className="flex items-start gap-3">
                <span className="mt-1 h-3 w-3 shrink-0 rounded-full bg-gradient-to-br from-ambre to-or" />
                <div>
                  <div className="text-[13px] text-zinc-500">IA locale (ministral, gratuite)</div>
                  <div className="text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums">{compact(t.tokens_locaux)}</div>
                  <div className="text-[12.5px] text-emerald-700 dark:text-emerald-400">tokens traités gratuitement · {nombre(t.appels?.local)} appel(s) · {t.chapitres_local} chapitre(s) rédigé(s) en local</div>
                </div>
              </div>
              <div className="flex items-start gap-3">
                <span className="mt-1 h-3 w-3 shrink-0 rounded-full bg-terre" />
                <div>
                  <div className="text-[13px] text-zinc-500">Claude (repli, abonnement)</div>
                  <div className="text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums">{compact(t.tokens_claude)}</div>
                  <div className="text-[12.5px] text-zinc-500">tokens consommés · {nombre(t.appels?.claude)} appel(s) · {t.chapitres_claude} chapitre(s) rédigé(s) par Claude</div>
                </div>
              </div>
            </div>
            {(t.tokens_locaux + t.tokens_claude) > 0 && (
              <div className="mt-5">
                <div className="flex h-3 overflow-hidden rounded-full bg-zinc-200/70 dark:bg-white/[.07]">
                  <div className="bg-gradient-to-r from-ambre to-or" style={{ width: `${100 * t.tokens_locaux / (t.tokens_locaux + t.tokens_claude)}%` }} />
                  <div className="bg-terre" style={{ width: `${100 * t.tokens_claude / (t.tokens_locaux + t.tokens_claude)}%` }} />
                </div>
                <div className="mt-1.5 text-[12px] text-zinc-500">{Math.round(100 * t.tokens_locaux / (t.tokens_locaux + t.tokens_claude))} % des tokens traités en local</div>
              </div>
            )}
            {(t.tokens_taches ?? []).length > 0 && (
              <div className="mt-5 divide-y divide-zinc-100 border-t border-zinc-100 dark:divide-white/[.05] dark:border-white/[.05]">
                <div className="grid grid-cols-[1fr_auto_auto] gap-x-6 py-2 text-[11.5px] uppercase tracking-wide text-zinc-500">
                  <span>Tâche</span><span className="w-20 text-right">Local</span><span className="w-20 text-right">Claude</span>
                </div>
                {t.tokens_taches.map((x) => (
                  <div key={x.tache} className="grid grid-cols-[1fr_auto_auto] items-center gap-x-6 py-2 text-[13px]">
                    <span className="truncate">{x.tache}</span>
                    <span className="w-20 text-right tabular-nums">{x.local ? compact(x.local) : '—'}</span>
                    <span className={clsx('w-20 text-right tabular-nums', x.claude ? 'text-terre' : 'text-zinc-400')}>{x.claude ? compact(x.claude) : '—'}</span>
                  </div>
                ))}
              </div>
            )}
          </Carte>

          <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_340px]">
            <Carte className="p-5">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="titre-section">Avancement par vidéo</h2>
              </div>
              {graphe.length ? (
                <div className="h-[260px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={graphe} barGap={4} margin={{ left: -18, right: 8, top: 4 }}>
                      <CartesianGrid vertical={false} stroke="currentColor" className="text-zinc-200 dark:text-white/[.06]" />
                      <XAxis dataKey="nom" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: '#71717a' }} />
                      <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: '#71717a' }} />
                      <Tooltip cursor={{ fill: 'rgba(120,120,130,.08)' }} contentStyle={{ borderRadius: 10, border: '1px solid #e4e4e7', fontSize: 13 }} />
                      <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12.5, paddingTop: 8 }} />
                      <Bar dataKey="Chapitres" fill="#C9BBA6" radius={[5, 5, 0, 0]} maxBarSize={28} />
                      <Bar dataKey="Films" fill="#E3A43F" radius={[5, 5, 0, 0]} maxBarSize={28} />
                      <Bar dataKey="Publiés" fill="#10b981" radius={[5, 5, 0, 0]} maxBarSize={28} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : <Vide titre="Rien encore" />}
            </Carte>

            <Carte className="p-5">
              <h2 className="titre-section mb-4 flex items-center gap-2"><Cpu className="h-3.5 w-3.5" />Machine</h2>
              {sys ? (
                <>
                  <div className="grid grid-cols-2 gap-4">
                    <Jauge libelle="Mémoire" valeur={100 * sys.memoire.utilise_mo / sys.memoire.total_mo}
                      sous={`${go(sys.memoire.utilise_mo)} / ${go(sys.memoire.total_mo)}`} />
                    <Jauge libelle="Disque" valeur={100 * sys.disque.utilise_go / sys.disque.total_go}
                      sous={`${sys.disque.libre_go.toLocaleString('fr-BE')} Go libres`} ton={sys.disque.libre_go < 5 ? 'erreur' : sys.disque.libre_go < 15 ? 'attention' : 'ok'} />
                  </div>
                  <div className="mt-4 divide-y divide-zinc-100 dark:divide-white/[.05]">
                    <Ligne libelle="Modèle local">
                      {sys.ollama.actif ? (sys.ollama.charges[0] ? <span className="text-or-fonce dark:text-or">{sys.ollama.charges[0].nom} · chargé</span> : sys.ollama.installes.map((m) => m.nom).join(', ') || 'aucun') : <span className="text-red-500">Ollama arrêté</span>}
                    </Ligne>
                    <Ligne libelle="Claude (repli)">{sys.claude.disponible ? 'disponible' : <span className="text-amber-600">introuvable</span>}</Ligne>
                    <Ligne libelle="YouTube">{sys.youtube.connecte ? (sys.youtube.chaine || 'connecté') : <span className="text-amber-600">non connecté</span>}</Ligne>
                    <Ligne libelle="Processeur">{chargeCpu(sys.processeur.charge, sys.processeur.coeurs)} % occupé</Ligne>
                    <Ligne libelle="Swap">{go(sys.memoire.swap_utilise_mo)}</Ligne>
                    <Ligne libelle="Archives (SAVE)">
                      {sys.stockage?.monte ? `${sys.stockage.libre_go?.toLocaleString('fr-BE')} Go libres`
                        : <button onClick={(e) => { e.preventDefault(); api('/api/stockage/monter', { method: 'POST' }).catch((x) => alert(x.message)) }}
                            className="text-amber-700 underline-offset-2 hover:underline dark:text-amber-300">démonté · remonter</button>}
                    </Ligne>
                    <Ligne libelle="Mise en veille">{sys.veille.actif ? 'bloquée (calcul en cours)' : 'normale'}</Ligne>
                  </div>
                </>
              ) : <Chargement />}
            </Carte>
          </div>

          <Carte className="mt-6 overflow-hidden">
            <div className="flex items-center justify-between px-5 pb-3 pt-5">
              <h2 className="titre-section">Vidéos</h2>
              <span className="hidden items-center gap-3 text-[12px] text-zinc-500 sm:flex">
                <span className="flex items-center gap-1.5"><Pastille ok libelle="" />fait</span>
                <span className="flex items-center gap-1.5"><Pastille ok={false} partiel libelle="" />partiel</span>
                <span className="flex items-center gap-1.5"><Pastille ok={false} libelle="" />à faire</span>
                <span className="text-zinc-400">· transcription, thèmes, textes, sous-titres, films, publiés</span>
              </span>
            </div>
            {donnees!.videos.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-[13.5px]">
                  <thead>
                    <tr className="border-y border-zinc-100 text-left text-[12px] font-medium text-zinc-500 dark:border-white/[.05]">
                      <th className="px-5 py-2.5 font-medium">Vidéo</th><th className="px-3 font-medium">Date</th>
                      <th className="px-3 font-medium">Durée</th><th className="px-3 font-medium">Chapitres</th>
                      <th className="px-3 font-medium">Étapes</th><th className="px-3 font-medium">Rédaction</th><th className="px-5 font-medium text-right">À regarder</th>
                    </tr>
                  </thead>
                  <tbody>
                    {donnees!.videos.map((v) => (
                      <tr key={v.id} onClick={() => nav(`/videos/${v.id}`)}
                        className="cursor-pointer border-b border-zinc-100 transition-colors last:border-0 hover:bg-zinc-50 dark:border-white/[.04] dark:hover:bg-white/[.02]">
                        <td className="px-5 py-3.5">
                          <div className="flex items-center gap-2 font-medium">{v.titre}{v.en_cours && <Badge ton="actif" point>en cours</Badge>}</div>
                          <div className="text-[12px] text-zinc-500">{v.orateur || v.id}</div>
                        </td>
                        <td className="px-3 text-zinc-500">{date(v.date)}</td>
                        <td className="px-3 tabular-nums">{duree(v.duree_s, true)}</td>
                        <td className="px-3 tabular-nums">{v.chapitres}</td>
                        <td className="px-3"><EtatsSorties v={v} /></td>
                        <td className="px-3 text-[12.5px] text-zinc-500">
                          {v.agents.appels_locaux ? `${v.agents.chapitres_ok_local} local · ${v.agents.chapitres_ok_claude} Claude` : '—'}
                        </td>
                        <td className="px-5 text-right">
                          {v.a_reprendre.length ? <Badge ton="attention">{v.a_reprendre.length} à reprendre</Badge>
                            : v.alertes.nombre ? <Badge ton="attention">{v.alertes.nombre} alerte{v.alertes.nombre > 1 ? 's' : ''}</Badge>
                            : v.sorties.films ? <Badge ton="ok">ok</Badge> : <span className="text-zinc-300 dark:text-zinc-600">—</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="p-5"><Vide titre="Aucune vidéo traitée" texte="Lance un premier traitement à partir d’un fichier ou d’un lien YouTube." /></div>}
            <div className="px-5 pb-4 pt-2 text-[12px] text-zinc-400">{nombre(t.chapitres)} chapitres au total.</div>
          </Carte>
          <Archivage />
        </>
      )}
    </>
  )
}

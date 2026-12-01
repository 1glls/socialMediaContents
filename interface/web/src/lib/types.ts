// Types des réponses du serveur (interface/serveur/*.py).

export type Sorties = {
  transcription: boolean; themes: boolean; video_chapitres: boolean; sections_video: boolean
  textes: number; sous_titres: number; films: number; miniatures: number; publies: number
}

export type Fiche = {
  id: string; titre: string; orateur: string; evenement: string; jour: string; source: string; duree_s: number; date: string | null
  modele_themes: string; chapitres: number; sorties: Sorties; a_reprendre: number[]
  alertes: { priorite: number[]; nombre: number }
  agents: { tokens_claude: number; appels_claude: number; appels_locaux: number; secondes_locales: number
            modeles: string[]; chapitres_ok_local: number; chapitres_ok_claude: number }
  en_cours: boolean
  archive: { elements: number; go: number; dossier: string; date: string; films: number }
}

export type Totaux = { videos: number; heures: number; chapitres: number; films: number; publies: number
                       tokens_claude: number; tokens_locaux: number; chapitres_local: number; chapitres_claude: number }

export type Etape = { nom: string; libelle: string; etat: 'fait' | 'en_cours' | 'a_venir' | 'echec'
                      debut: number | null; fin: number | null; i: number | null; n: number | null
                      detail: string; duree: number | null; fraction: number }

export type Execution = { pipeline: string; debut: number; maj: number; etapes: Etape[]; etape: string; detail: string
                          pourcentage: number; ecoule_s: number; reste_s: number | null
                          infos: Record<string, unknown>; termine: boolean; erreur: string; actif: boolean }

export type Commande = { argv: string[]; libelle: string; pipeline: string; pour_chaque_projet?: boolean }

export type Tache = { id: string; titre: string; etat: 'en_attente' | 'en_cours' | 'fini' | 'echec' | 'annule'
                      cree: number; debut: number | null; fin: number | null; index: number; commandes: Commande[]
                      sorties: string[]; projet: string | null; message: string; source: string
                      options: Record<string, unknown> | null; estimation: Estimation
                      executions: Execution[]; pourcentage: number }

export type Systeme = {
  memoire: { total_mo: number; disponible_mo: number; utilise_mo: number; swap_total_mo: number; swap_utilise_mo: number }
  disque: { total_go: number; libre_go: number; utilise_go: number }
  processeur: { coeurs: number; charge: number[] }
  ollama: { actif: boolean; version?: string
            installes: { nom: string; taille_go: number; famille?: string; parametres?: string; quantification?: string }[]
            charges: { nom: string; memoire_go: number; contexte?: number; jusqua?: string }[] }
  claude: { disponible: boolean; chemin: string }
  youtube: { connecte: boolean; secret: boolean; expiration?: string; renouvelable?: boolean; chaine?: string }
  veille: { disponible: boolean; actif: boolean }
  stockage: { monte: boolean; dossier: string; etiquette: string; libre_go?: number; total_go?: number }
  reseau: { wifi: string; tailscale: string | null; tailscale_installe: boolean; nom: string }
}

export type Externe = { pid: number; commande: string; debut: number | null; video: string }
export type Flux = { taches: Tache[]; actives: (Execution & { video: string })[]; externes: Externe[]; systeme: Systeme; t: number }

export type Sortie = { id: string; pipeline: string; libelle: string; description: string; fichiers: string[]
                       depend: string[]; groupes: string[]; icone: string }
export type Module = { id: string; libelle: string; description: string; icone: string; a_venir: boolean
                       options_prevues: string[]; place: string }

export type Option = { id: string; cible: string; cle: string; groupe: string; libelle: string; aide: string
                       type: 'texte' | 'texte_long' | 'choix' | 'bool' | 'entier' | 'decimal' | 'modele_ollama' | 'chapitres' | 'heure' | 'date'
                       niveau: 'courant' | 'avance'; choix: string[] | null; defaut: unknown
                       min?: number; max?: number; pas?: number }

export type Estimation = { temps_s: number; disque_go: number; ram_go: number; chapitres_estimes: number
                           disque_libre_go?: number; ram_disponible_go?: number }

export type Plan = { plan: { sorties: string[]; etapes: { sortie: string; libelle: string; reutilise: boolean }[]
                             commandes: Commande[]; projet: string | null }
                     estimation: Estimation; alertes: string[] }

export type Analyse = { erreur?: string; source?: string; url?: string; type?: 'video' | 'playlist' | 'fichier' | 'dossier'
                        titre?: string; auteur?: string; duree_s?: number | null; miniature?: string; taille_mo?: number
                        entrees: { index: number; id?: string; titre: string; duree_s: number | null; miniature?: string
                                   disponible?: boolean; chemin?: string }[] }

export type Chapitre = { id: number; debut: number; fin: number; duree_s: number; theme: string; titre_section: string
                         methode: string; titre: string | null; youtube_titre: string | null; miniature_texte: string | null
                         youtube_description: string | null; verset_ref: string | null; extrait_texte: string | null
                         chapitres_youtube: string | null; publier: unknown; a_reprendre: string | null
                         film: string | null; film_archive?: boolean; miniature: string | null; sous_titres: string | null
                         youtube_id: string | null; etat_youtube: string | null; publish_at: string | null; alerte: string | null
                         accroche?: string | null; mot_fort?: string | null; bandeau?: string | null; surtitre?: string | null
                         corrigeable?: boolean; problemes?: Probleme[]; douteux?: Record<string, string[]>
                         sous_titres_douteux?: LigneDouteuse[] }

export type Probleme = { champ: string | null; message: string; type: 'texte' | 'technique' }
export type LigneDouteuse = { i: number; debut: number; fin: number; texte: string; mots: string[] }

export type Detail = Fiche & { chapitres_detail: Chapitre[]
                               rapport: { priorite: number[]; chapitres: Record<string, string>; textes: string[] }
                               fichiers: { nom: string; chemin: string; taille: number }[]; progression: Execution | null }

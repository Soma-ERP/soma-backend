# SOMA — Backend

> API REST + base de données de l'ERP scolaire SOMA.

Serveur unique consommé par le portail web/desktop `soma-education` et
l'application mobile `soma-parents-mobile`.

## Point de départ

**Le contrat API complet est spécifié dans
[`soma-education/docs/API-ENDPOINTS.md`](https://github.com/Soma-ERP/soma-education/blob/main/docs/API-ENDPOINTS.md)** —
endpoints, rôles, payloads, format d'erreurs, pagination, et checklist
d'implémentation ordonnée. Commencer par cette checklist.

## Exigences

- **Auth** : JWT + refresh, rôles `PROVISEUR | CENSEUR | PREFET | ENSEIGNANT |
  INTENDANT | INFIRMIERE | CAISSIER | PARENT`
- **Données** : enseignants, élèves, absences/appels, sanctions, paiements
  (FCFA, entiers), dossiers médicaux, notifications — modèles TypeScript de
  référence : `soma-education/src/types/index.ts`
- **Documents** : génération PDF (reçus, certificats, cartes d'élève, billets
  d'entrée, fiches d'émargement, dossier d'inspection MINESEC, exports CSV)
- **SMS** : passerelle locale (Orange/Mtn CM) — relances enseignants,
  notifications parents, mises en demeure d'impayés
- **i18n** : `Accept-Language: fr|en`, codes de statut stables
- **Base URL cible** : `/api/v1` (le frontend lit `NEXT_PUBLIC_API_URL`)

## Organisation `Soma-ERP`

| Repo | Rôle |
|------|------|
| [`soma-education`](https://github.com/Soma-ERP/soma-education) | Frontend web & desktop — Censeur, enseignants, intendance |
| [`soma-parents-mobile`](https://github.com/Soma-ERP/soma-parents-mobile) | Application mobile des parents |
| `soma-backend` (ce repo) | API REST + base de données |

## Stack proposée

Node.js (NestJS) ou équivalent + PostgreSQL — à arbitrer par l'équipe backend.

## Licence

Propriétaire — © SOMA ERP.

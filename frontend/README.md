# Dashboard métier – React

J'ai retenu l'**option B : JavaScript**. Le dashboard est fait avec React 19 et Vite, les graphiques avec Recharts et la carte avec React Leaflet (tuiles OpenStreetMap). Toutes les données viennent de l'API FastAPI (`/api/*`) : aucune valeur n'est codée en dur.

## Lancer

```bash
# Stack complète (nginx sert le build et relaie /api vers l'API)
docker compose up -d --build        # http://localhost:8080

# Développement (rechargement à chaud, /api relayé vers localhost:8000)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

## Fonctionnalités

| Exigence | Réalisation |
|---|---|
| 8 indicateurs (KPI) | Véhicules, disponibles, taux de disponibilité, batterie moyenne, critiques (< 20 %), désactivés, réservés, autonomie moyenne |
| 7 graphiques | Niveaux de batterie (barres colorées par niveau), distribution des autonomies, répartition des statuts, véhicules par niveau de batterie, évolution de la batterie moyenne, évolution du nombre de critiques, météo et flotte disponible |
| Carte interactive | Environ 5 000 points affichés en mode canvas. Couleur rouge sous 20 %, orange de 20 à 40 %, verte au-delà. Un clic sur un point ouvre sa fiche de détail |
| Filtres | Batterie min et max, autonomie min, disponibilité, statut, type de véhicule, période de l'historique |
| Cas d'usage | Le bouton **« Batterie < 20 % »** s'applique en un clic à la carte, aux KPI, aux graphiques et au tableau. Le tableau liste les véhicules par batterie croissante |
| Actualisation | Rechargement automatique toutes les 60 s (désactivable), plus un bouton « Actualiser ». L'en-tête affiche la date et l'âge de la dernière ingestion ; il passe en rouge si elle date de plus de 15 min |

Les courbes d'évolution s'appuient sur `kpi_history`, qui porte sur toute la flotte. Les autres blocs respectent les filtres.

## Tests

```bash
npm run test:coverage   # Vitest + Testing Library, rapport lcov dans coverage/ (envoyé à SonarQube)
```

`main.jsx`, qui ne fait que monter l'application dans le DOM, est exclu de la couverture. Dans les tests, la carte Leaflet est remplacée par une version factice, car jsdom ne sait pas dessiner sur un canvas.

## Image Docker

Le build se fait en plusieurs étapes : Node construit l'application, puis `nginx-unprivileged` la sert, sans droits root, sur le port 8080. La variable `API_UPSTREAM` (par défaut `api:8000`) indique l'adresse de l'API vers laquelle nginx relaie `/api`. Le endpoint `/healthz` sert aux sondes Kubernetes.

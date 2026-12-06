# Chaîne CI/CD : GitHub Actions

Le pipeline est défini dans [.github/workflows/ci-cd.yml](../.github/workflows/ci-cd.yml). Il démarre à chaque push sur `dev`, `main` ou `Arnaud`, à chaque tag `v*`, à chaque pull request vers `dev` ou `main`, et peut aussi être lancé à la main.

## Pourquoi GitHub Actions au lieu de Jenkins

Le cahier des charges cite Jenkins, et le formateur a autorisé GitHub Actions à la place. Les deux enchaînent les mêmes étapes. GitHub Actions s'exécute dans le dépôt lui-même : il n'y a pas de serveur Jenkins à héberger et à sécuriser, chaque job tourne sur un runner neuf, et les secrets sont gérés par GitHub. Le tableau ci-dessous fait correspondre chaque étape Jenkins demandée au job qui la réalise.

| Étape demandée (Jenkins) | Job / step GitHub Actions | Comportement |
|---|---|---|
| Checkout | `actions/checkout` dans chaque job | Code du fork, branche du push. Historique complet pour Sonar |
| Préparation | `setup-python` et `setup-node` (avec cache), `pip install`, `npm ci` | Environnement reproductible |
| Tests | `test-python`, `test-frontend` | ruff, pytest, Vitest. Rapports `coverage.xml`, `pytest.xml` et `lcov.info` publiés comme artefacts. **Échec si la couverture passe sous 80 %** |
| Analyse qualité | `sonar` | SonarQube Cloud avec `sonar.qualitygate.wait=true` : **un Quality Gate en échec fait échouer le job, ce qui bloque tous les jobs suivants** |
| Build Docker | `build-push`, en matrice etl / api / dashboard | Buildx, avec cache GitHub Actions |
| Publication | `build-push` | Push sur Docker Hub, uniquement après la réussite de Sonar, et jamais pour une PR |
| (contrôle des images) | `verify-images` | Pull des 3 images sur un runner vierge, puis exécution : imports Python, page servie par nginx |
| Déploiement | `deploy` | `kubectl set image` avec le tag `sha-<commit>` sur le cluster K3s. Activé par `DEPLOY_ENABLED=true` |
| Vérification | `deploy` (step « Vérification ») | `rollout status`, `get pods,svc,pvc`, `curl /api/health` depuis le cluster |

## Tags des images (traçabilité)

Images : `<user>/mobility-etl`, `<user>/mobility-api` et `<user>/mobility-dashboard`.

| Tag | Quand | Usage |
|---|---|---|
| `sha-<7 caractères>` | À chaque build | **Tag immuable, relié au commit.** C'est celui que le déploiement utilise |
| `<branche>` (`dev`, `Arnaud`…) | Push sur une branche | Dernière version d'une branche |
| `1.2.3` | Tag git `v1.2.3` | Version publiée |
| `latest` | Push sur `main` | Dernière version stable |

Les images portent aussi les labels OCI `org.opencontainers.image.revision` (le commit) et `org.opencontainers.image.source` (le dépôt).

## Configuration à faire une fois

### Docker Hub
1. Docker Hub → *Account settings → Personal access tokens → Generate*, avec la permission *Read & Write*.
2. GitHub → dépôt → *Settings → Secrets and variables → Actions* :
   - **Variable** `DOCKERHUB_USERNAME` : ton identifiant Docker Hub. Ce n'est pas un secret ;
   - **Secret** `DOCKERHUB_TOKEN` : le token créé à l'étape 1.

### SonarQube Cloud
1. https://sonarcloud.io → connexion avec GitHub → *Import an organization* (ton compte GitHub) → *Analyze new project*, puis choisir le fork.
2. *Administration → Analysis Method* : **désactiver « Automatic Analysis »**, puisque l'analyse est faite par la CI.
3. *My Account → Security* : générer un token.
4. GitHub :
   - **Secret** `SONAR_TOKEN` ;
   - **Variables** `SONAR_ORGANIZATION` (clé de l'organisation) et `SONAR_PROJECT_KEY` (clé du projet, du type `Panason1c_efrei-real-time-urban-mobility-starter`).
5. Quality Gate : SonarQube Cloud applique **« Sonar way »** sur le nouveau code (couverture ≥ 80 %, duplication ≤ 3 %, notes A). Avec une offre qui permet les Quality Gates personnalisés, ajoute les conditions sur le code global : *Coverage* < 80 % et *Duplicated Lines (%)* > 3 % → échec. Dans tous les cas, **le seuil de 80 % sur l'ensemble du code est aussi imposé par la CI** (`--cov-fail-under=80` et les `thresholds` Vitest).

### Déploiement (phase Kubernetes)
- **Variable** `DEPLOY_ENABLED=true` quand le cluster est prêt.
- VPS : **secret** `KUBECONFIG_B64`, qui contient le kubeconfig du cluster encodé en base64 (`base64 -w0 k3s.yaml`).
- VM locale : runner auto-hébergé installé dans la VM, plus la **variable** `DEPLOY_RUNNER=self-hosted`.
- *Settings → Environments → production* : on peut y ajouter une approbation manuelle avant chaque déploiement.

## Périmètre de couverture

Le périmètre mesuré comprend `data_pipeline/`, `backend/`, `starter/api/` et `frontend/src/`. Quelques fichiers en sont exclus, toujours avec la même règle : ils ne contiennent que le branchement aux vraies connexions, sans logique métier. Cette logique métier est entièrement testée par ailleurs, et le branchement est validé par docker compose et par le déploiement.

| Exclu | Raison |
|---|---|
| `starter/main.py` | Démo console du starter kit, non utilisée par la plateforme |
| `data_pipeline/__main__.py` | Point d'entrée : connexions réelles et boucle de collecte |
| `backend/app/db.py` | Création du pool PostgreSQL et de la session Cassandra |
| `frontend/src/main.jsx` | Montage React dans le DOM |
| `frontend/src/setupTests.js`, `testData.js` | Configuration et jeux de données des tests |

Couverture mesurée en local : **95 % côté Python** (92 tests) et **100 % côté dashboard** (37 tests).

## Dépendances des images (sécurité de la chaîne d'approvisionnement)

Les images Python installent `requirements.lock` (versions figées + hashes SHA-256) avec
`pip install --no-deps --require-hashes --only-binary :all:` : uniquement des wheels vérifiées,
aucun script `setup.py` exécuté (règles Sonar `docker:S8541` et `docker:S8544`).
Après modification d'un `requirements.txt`, régénérer le lock en Python 3.12 :

```bash
docker run --rm -v "$PWD:/w" -w /w python:3.12-slim sh -c "pip install -q pip-tools && \
  pip-compile -q --generate-hashes --strip-extras -o backend/requirements.lock backend/requirements.txt && \
  pip-compile -q --generate-hashes --strip-extras -o data_pipeline/requirements.lock data_pipeline/requirements.txt"
```

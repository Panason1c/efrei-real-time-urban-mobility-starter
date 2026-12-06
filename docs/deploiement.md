# Déploiement Kubernetes : installation, mise à jour, retour arrière

## Architecture déployée

```
                Internet ──► Traefik (Ingress K3s, port 80)
                               │  /            ─► mobility-dashboard (Deployment ×2, nginx)
                               │  /api, /docs  ─► mobility-api       (Deployment ×2, FastAPI)
                               ▼
   mobility-etl (CronJob */5) ─┬─► postgres   (StatefulSet ×1, PVC 2 Gi)
   mobility-api ───────────────┘
                               └─► cassandra-0/1/2 (StatefulSet ×3, PVC 3 Gi chacun, RF=3)
```

Les composants sans état (API, dashboard) tournent dans des **Deployments**, mis à jour progressivement avec `maxUnavailable: 0`. Les bases tournent dans des **StatefulSets**, avec un volume persistant par pod. La configuration non sensible est dans une **ConfigMap**, et le mot de passe dans un **Secret** créé hors Git. Chaque conteneur a ses **probes** de disponibilité et de vivacité, ainsi que des **ressources CPU et mémoire** (requests et limits).

## 1. Préparer le VPS (cible finale)

Prévois au minimum **4 vCPU et 16 Go de RAM** sous Ubuntu 24.04 : Cassandra occupe 3 × 1,5 Go au maximum, et l'application et le monitoring ont besoin de place aussi. Par exemple, un Hetzner CX42 ou un OVH VPS-3.

```bash
# Sur le VPS (en root ou avec sudo)
apt update && apt -y upgrade
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp
ufw allow from <TON_IP>/32 to any port 6443 proto tcp   # API Kubernetes : réservée à ton IP
ufw enable

curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="--tls-san <IP_DU_VPS>" sh -
kubectl get nodes        # le nœud doit être Ready
```

K3s fournit déjà Traefik (Ingress) et `local-path` (stockage persistant par défaut).

Ensuite, depuis ton poste :

```bash
scp root@<IP_DU_VPS>:/etc/rancher/k3s/k3s.yaml ./.kube/vps.yaml
sed -i 's/127.0.0.1/<IP_DU_VPS>/' ./.kube/vps.yaml     # .kube/ est ignoré par Git
export KUBECONFIG=$PWD/.kube/vps.yaml
kubectl get nodes
```

## 2. Premier déploiement

```bash
./k8s/scripts/deploy.sh
```

Le script :
1. crée le namespace ;
2. crée le Secret avec un mot de passe aléatoire, s'il n'existe pas encore ;
3. applique les manifests ;
4. attend que les 3 nœuds Cassandra, PostgreSQL, l'API et le dashboard soient prêts ;
5. lance une première collecte.

L'application est ensuite accessible sur `http://<IP_DU_VPS>/`, et la documentation de l'API sur `http://<IP_DU_VPS>/docs`.

## 3. Déploiement continu (GitHub Actions)

Le job `deploy` du workflow tourne après des tests verts, un Quality Gate validé et des images publiées et vérifiées.

| Où | Nom | Valeur |
|---|---|---|
| Secret | `KUBECONFIG_B64` | `base64 -w0 .kube/vps.yaml` |
| Variable | `DEPLOY_ENABLED` | `true` |

Le job lance `kubectl set image ... :sha-<commit>` sur l'API, le dashboard et le CronJob ETL, puis attend `rollout status`. Il vérifie enfin les pods et services et appelle `/api/health` depuis le cluster.

## 4. Mise à jour manuelle vers une version donnée

```bash
TAG=sha-abc1234 ./k8s/scripts/deploy.sh
# ou seulement l'API :
kubectl -n mobility set image deployment/mobility-api api=panason1c/mobility-api:sha-abc1234
kubectl -n mobility rollout status deployment/mobility-api
```

Le RollingUpdate démarre d'abord un nouveau pod (`maxSurge: 1`). Il ne retire un ancien pod qu'une fois le nouveau marqué **Ready**, c'est-à-dire quand `/api/health` répond (`maxUnavailable: 0`) : le service n'est jamais coupé.

## 5. Retour à une version précédente (rollback)

```bash
kubectl -n mobility rollout history deployment/mobility-api    # révisions (change-cause = commit)
kubectl -n mobility rollout undo deployment/mobility-api       # revient à la révision précédente
kubectl -n mobility rollout undo deployment/mobility-api --to-revision=3
kubectl -n mobility rollout undo deployment/mobility-dashboard
# CronJob ETL : il n'a pas d'historique, on redéploie un tag connu
kubectl -n mobility set image cronjob/mobility-etl etl=panason1c/mobility-etl:sha-<ancien>
```

Les Deployments conservent 10 révisions (`revisionHistoryLimit`). Comme chaque image est taguée avec son commit, on peut aussi revenir à n'importe quelle version publiée avec `TAG=sha-<ancien> ./k8s/scripts/deploy.sh`.

## 6. Vérifications après un déploiement

```bash
kubectl -n mobility get pods,svc,endpoints,pvc,ingress -o wide
kubectl -n mobility get cronjob,jobs
kubectl -n mobility logs job/<dernier-job-etl>
kubectl -n mobility exec cassandra-0 -- nodetool status              # 3 nœuds UN
kubectl -n mobility exec cassandra-0 -- cqlsh -e "DESCRIBE KEYSPACE mobility" | head -3   # RF 3
curl http://<IP_DU_VPS>/api/health                                    # {"status":"ok",...}
```

## Répétition en local (avant le VPS)

```bash
./k8s/scripts/local-cluster.sh up                 # K3s dans Docker, ports 6443 et 80
export KUBECONFIG=$PWD/.kube/k3s-local.yaml       # sous Git Bash : $(pwd -W)/.kube/k3s-local.yaml
./k8s/scripts/deploy.sh                           # http://localhost/
./k8s/scripts/local-cluster.sh down
```

Ce cluster local sert uniquement à tester les manifests. Le cahier des charges exige que la démonstration finale tourne sur un VPS ou un cloud.

# Cassandra : réplication (RF=3) et niveaux de cohérence

## Configuration

| Élément | Valeur |
|---|---|
| Déploiement | StatefulSet `cassandra` avec **3 réplicas** (`cassandra-0/1/2`), `podManagementPolicy: OrderedReady` ([k8s/cassandra.yaml](../k8s/cassandra.yaml)) |
| Stockage | Un PVC de 3 Gi **par pod** (`volumeClaimTemplates`), qui survit au redémarrage du pod |
| Découverte | Service **headless** `cassandra` : un nom DNS stable par pod, de la forme `cassandra-N.cassandra.mobility.svc.cluster.local`. La graine (seed) est `cassandra-0` |
| Topologie | Datacenter `datacenter1`, rack `rack1`, `GossipingPropertyFileSnitch` |
| Keyspace | `CREATE KEYSPACE mobility WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': 3}`, créé par le Job `cassandra-init` |
| Tables | `vehicle_snapshots_by_vehicle`, `vehicle_snapshots_by_hour` (historique, TTL de 30 jours) et `consistency_tests` (tests ci-dessous) |
| Cohérence de l'application | L'ETL écrit en `LOCAL_QUORUM` et l'API lit en `LOCAL_QUORUM`, d'où W + R = 2 + 2 > 3 |
| Protection | PodDisruptionBudget `maxUnavailable: 1` : une maintenance planifiée ne peut pas arrêter deux nœuds en même temps, ce qui préserve le QUORUM |

Topologie vérifiée avec `nodetool status` : les 3 nœuds sont `UN` (Up/Normal), avec 16 tokens chacun et **Owns (effective) = 100 %**. Avec RF = 3 sur 3 nœuds, chaque nœud possède une copie de toutes les données. `nodetool getendpoints mobility consistency_tests s1-ONE` renvoie les **3 adresses IP** : chaque clé est bien répliquée sur les trois nœuds.

## RF et niveau de cohérence : la différence

- **Le facteur de réplication (RF)** est une propriété du *keyspace*. Il fixe **combien de copies** de chaque donnée existent dans le cluster. Ici, RF = 3 : toute écriture est envoyée aux 3 réplicas, quel que soit le niveau de cohérence.
- **Le niveau de cohérence (CL)** se choisit *pour chaque requête*. Il fixe **combien de réplicas doivent répondre** pour que le coordinateur déclare l'opération réussie.

| CL | Réponses exigées (RF=3) | Pannes tolérées |
|---|---|---|
| ONE | 1 | 2 nœuds |
| QUORUM | ⌊3/2⌋ + 1 = 2 | 1 nœud |
| ALL | 3 | aucune |

Une lecture voit la dernière écriture validée si **R + W > RF**. Par exemple QUORUM + QUORUM : 2 + 2 > 3. Avec ONE + ONE (1 + 1 ≤ 3), on peut lire une valeur périmée : on gagne en disponibilité et en latence, on perd en cohérence.

> Les niveaux de cohérence ne remplacent pas une stratégie applicative de résolution des conflits. Cassandra applique la règle *last-write-wins* : la valeur avec le timestamp le plus récent l'emporte. Deux écritures concurrentes ne sont donc pas fusionnées.

## Protocole

Le script [cassandra-tests/run_scenarios.sh](../cassandra-tests/run_scenarios.sh) exécute les tests et enregistre tout dans `cassandra-tests/results/` : chaque commande, son CL, l'état des nœuds et la sortie brute.

```bash
export KUBECONFIG=...            # cluster K3s
./cassandra-tests/run_scenarios.sh                  # scénarios 1 à 5
SCENARIOS="2 3" ./cassandra-tests/run_scenarios.sh  # sélection
```

- **Simuler une panne** : `kubectl scale statefulset/cassandra --replicas=2`, puis `=1`. `cassandra-2`, puis `cassandra-1`, s'arrêtent proprement (`nodetool drain`) ; leurs volumes sont conservés. Les nœuds restent déclarés dans l'anneau et apparaissent `DN` (Down/Normal). Le cluster sait donc qu'il lui manque des réplicas.
- **Retour du nœud** : `--replicas=3`. Le pod redémarre avec son volume, sous la même identité (même Host ID), mais avec une IP différente.
- **Isoler un nœud** (scénario 5) : `nodetool disablegossip` sur `cassandra-0` et `cassandra-1`. `cassandra-2` les voit alors `DN` et ne peut plus lire que sa propre copie.
- Les commandes CQL passent par `kubectl exec <pod> -- cqlsh -e "CONSISTENCY <CL>; <requête>"`. Le pod choisi joue le rôle de **coordinateur**.

Chaque exécution utilise des **clés qui lui sont propres** (`r<heure>-s2-ONE`, etc.) : aucune donnée laissée par un run précédent ne peut fausser une preuve. La collecte ETL est **suspendue** pendant les tests, ce qui évite les écritures parasites et la charge inutile, puis réactivée automatiquement.

Journaux d'exécution :
- **[run-20261206T132857Z.log](../cassandra-tests/results/run-20261206T132857Z.log)** : **exécution de référence**, scénarios 1 à 5 d'un seul bloc, avec la preuve locale du scénario 3. Les résultats ci-dessous en sont tirés ;
- [run-20261206T104734Z.log](../cassandra-tests/results/run-20261206T104734Z.log) et [run-20261206T105340Z.log](../cassandra-tests/results/run-20261206T105340Z.log) : premières exécutions, avant l'isolation du nœud dans les scénarios 3 et 5.

Un essai intermédiaire a été écarté : la machine locale était saturée (Prometheus actif), et des `WriteTimeout` apparaissaient même en ONE. Le `TRUNCATE` initial avait aussi échoué. C'est ce qui a conduit à utiliser des clés uniques par exécution.

## Résultats

### Scénario 1 : cluster sain (3 nœuds UN)

| Opération (coordinateur cassandra-0) | ONE | QUORUM | ALL |
|---|---|---|---|
| `INSERT` | ✅ | ✅ | ✅ |
| `SELECT` | ✅ `écrit en ONE` | ✅ `écrit en QUORUM` | ✅ `écrit en ALL` |

**Interprétation** : les 3 réplicas répondent, donc tous les niveaux réussissent. La seule différence est le nombre d'accusés de réception attendus, donc la latence. Même en ONE, l'écriture part vers les 3 réplicas, puisque c'est le RF qui fixe le nombre de copies.

### Scénario 2 : un nœud indisponible (cassandra-2 DN)

| Opération | ONE | QUORUM | ALL |
|---|---|---|---|
| `INSERT` | ✅ | ✅ | ❌ `Unavailable : required_replicas 3, alive_replicas 2` |
| `SELECT` | ✅ | ✅ | ❌ `Unavailable : required_replicas 3, alive_replicas 2` |

**Interprétation** : il reste 2 réplicas vivants. Cela suffit pour ONE (1) et QUORUM (2), mais pas pour ALL (3). Le coordinateur refuse ALL **avant même de l'exécuter** (`UnavailableException`), parce qu'il sait par le gossip qu'un réplica est down. Pour les écritures réussies, le coordinateur garde un **hint** destiné à cassandra-2.

### Scénario 3 : retour du nœud, réintégration et convergence

| Étape | Commande | État des nœuds | Résultat |
|---|---|---|---|
| 1 | `kubectl scale … --replicas=3` puis `nodetool status` | 3 UN | cassandra-2 revient avec **le même Host ID** (`7af5b2ba…`) et son volume, mais une IP différente |
| 2 | Attente de 20 s, puis `nodetool listpendinghints` sur cassandra-0 | 3 UN | Aucun hint en attente : ils ont été livrés |
| 3 | `nodetool disablegossip` sur cassandra-0 et -1, puis `nodetool status` vu par cassandra-2 | cassandra-2 voit les deux autres `DN` | cassandra-2 est **isolé** : une lecture ne peut porter que sur sa copie locale |
| 4 | Sur cassandra-2 : `CONSISTENCY ONE; SELECT … WHERE id = 'r132857-s2-ONE'`, puis `'r132857-s2-QUORUM'` | idem | ✅ **Les deux lignes, écrites pendant son absence, sont présentes dans sa copie locale** |
| 5 | `enablegossip`, puis `nodetool repair -full mobility consistency_tests` | 3 UN | `Repair completed successfully` |
| 6 | `CONSISTENCY ALL; SELECT … WHERE id IN (…s2-ONE, …s2-QUORUM)` | 3 UN | ✅ 2 lignes, les 3 réplicas répondent |

**Interprétation :**
- Pendant la panne, cassandra-0, qui coordonnait les écritures, a conservé des **hints** destinés à cassandra-2. Il les a rejoués dès que le gossip a signalé le retour du nœud.
- L'étape 4 le prouve sans ambiguïté. Le nœud est isolé, donc la lecture ONE ne peut pas être servie par un autre réplica. Et les clés sont uniques à cette exécution, donc aucune ancienne donnée ne peut répondre à leur place. Le nœud a bien **convergé avant toute réparation**.
- La **réparation** (anti-entropie, par comparaison d'arbres de Merkle) reste nécessaire en exploitation. Elle rattrape ce que les hints ne couvrent pas : une panne plus longue que `max_hint_window` (3 h), un hint perdu, une écriture en échec.
- `listpendinghints` affichait aussi « aucun hint » juste après les écritures du scénario 2. Les hints sont d'abord gardés **en mémoire** et ne sont écrits sur disque que toutes les 10 s environ (`hints_flush_period`), or la commande ne lit que le disque. Le script attend désormais 15 s avant de l'appeler.

### Scénario 4 : deux nœuds indisponibles (cassandra-1 et cassandra-2 DN)

| Opération | ONE | QUORUM | ALL |
|---|---|---|---|
| `INSERT` | ✅ | ❌ `required 2, alive 1` | ❌ `required 3, alive 1` |
| `SELECT` | ✅ | ❌ `required 2, alive 1` | ❌ `required 3, alive 1` |

**Interprétation** : avec un seul réplica vivant, seul ONE fonctionne. C'est la limite de disponibilité : QUORUM exige une majorité (2 sur 3). Pendant cette phase, l'application reste disponible grâce à PostgreSQL : les collectes ETL marquent leur historisation Cassandra en `partial`, sans bloquer le dashboard.

### Scénario 5 : cohérence (ONE contre QUORUM, réplica en retard)

Test maîtrisé : le hinted handoff est désactivé (`nodetool disablehandoff`), pour qu'un réplica reste réellement en retard.

| Étape | Commande | État des nœuds | Résultat |
|---|---|---|---|
| 0 | `INSERT s5 = 'v1'` en **ALL** | 3 UN | ✅ v1 sur les 3 réplicas |
| 5a | `UPDATE s5 = 'v2'` en **ONE** | cassandra-2 DN | ✅ v2 sur cassandra-0 et -1 uniquement |
| 5b | `SELECT` en **ONE**, coordinateur cassandra-2 isolé | cassandra-0 et -1 vus DN par cassandra-2 | ✅ mais renvoie **`v1`**, **donnée périmée** |
| 5b | `SELECT` en **QUORUM**, même situation | idem | ❌ `required 2, alive 1` |
| 5c | `SELECT value, writetime(value)` en **QUORUM** | 3 UN | ✅ **`v2`** : la version au timestamp le plus récent l'emporte |
| 5d | `UPDATE s5 = 'v3'` en **QUORUM**, puis `SELECT` en **QUORUM** depuis un autre coordinateur | 3 UN | ✅ **`v3`** |
| 5e | `nodetool repair`, puis `SELECT` en **ONE** sur cassandra-2 de nouveau isolé | cassandra-2 seul | ✅ **`v3`** : la copie locale a convergé |

**Interprétation :**
- **5b** : avec W = ONE et R = ONE, on a R + W = 2 ≤ RF. La lecture peut tomber sur le réplica qui a manqué l'écriture : c'est la cohérence *à terme* (eventual consistency). ONE privilégie la disponibilité : la requête répond quand même, mais avec une valeur ancienne.
- **5c** : une lecture QUORUM interroge 2 réplicas, et au moins l'un d'eux a v2. Le coordinateur compare les timestamps, renvoie la valeur la plus récente et répare le réplica en retard (*read repair*).
- **5d** : avec W = QUORUM et R = QUORUM, on a 2 + 2 > 3. Les deux ensembles de réplicas se recouvrent forcément, donc la lecture voit la dernière écriture validée. C'est le choix fait dans l'application (`LOCAL_QUORUM`).
- **5e** : la réparation garantit que **toutes** les copies convergent, y compris celles qu'aucune lecture n'a touchées.
- Dans la première exécution du scénario 5 (premier journal), cassandra-2 n'était pas isolé. Sa lecture en ONE a été servie par cassandra-1 (`reading data from /10.42.0.35` dans la trace) et a donc renvoyé la valeur à jour. Un niveau ONE ne lit pas forcément sur le nœud coordinateur : le *dynamic snitch* choisit le réplica le plus réactif. Une lecture périmée en ONE est **possible, mais pas systématique**.

(Dans le journal de référence, la clé `s5` s'appelle `r132857-s5`, et les résultats v1, refus, v2, v3, v3 sont identiques.)

## Limite connue : trois nœuds sur une seule machine

Les 3 nœuds Cassandra sont distincts : chacun a son pod, son volume, son Host ID et sa place dans l'anneau. Les tests le prouvent, puisqu'arrêter ou isoler un nœud n'affecte pas les deux autres. Mais sur un VPS unique, ils partagent la même machine physique : une panne du serveur entier les arrêterait tous les trois. En production, on placerait chaque nœud sur une machine différente, voire dans des racks ou des zones distincts. Les manifests le prévoient déjà : `podAntiAffinity` sur `kubernetes.io/hostname` répartit automatiquement les pods dès que le cluster compte plusieurs nœuds Kubernetes. Il faudrait alors déclarer `CASSANDRA_RACK` en conséquence.

## Conclusion

| Besoin | CL recommandé |
|---|---|
| Collecte (écritures) et lecture de l'historique par l'API | **LOCAL_QUORUM** : tolère la panne d'un nœud et garantit des lectures cohérentes |
| Métriques à très haut débit où une valeur légèrement ancienne est acceptable | ONE |
| Opération qui doit être vue par toutes les copies tout de suite (rare) | ALL : la moindre panne la rend indisponible |

Avec RF = 3 et QUORUM, le cluster supporte la perte d'un nœud **sans perte de disponibilité ni de cohérence**. La perte de deux nœuds n'entraîne aucune perte de données : les copies restent sur les volumes, et seul le niveau ONE reste disponible.

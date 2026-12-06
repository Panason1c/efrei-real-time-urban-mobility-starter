#!/usr/bin/env bash
# Tests de réplication et de cohérence Cassandra (RF=3, 3 nœuds) — cahier des charges §5.8.
# Chaque commande, son niveau de cohérence, l'état des nœuds et le résultat sont journalisés.
#   KUBECONFIG=... ./cassandra-tests/run_scenarios.sh            # scénarios 1 à 5
#   SCENARIOS="5" ./cassandra-tests/run_scenarios.sh             # un scénario précis
# Panne d'un nœud = réduction du StatefulSet (cassandra-2 puis cassandra-1 s'arrêtent proprement,
# leurs volumes sont conservés) : ils restent déclarés dans l'anneau et apparaissent « DN ».
set -uo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")"
NS=mobility
KS=mobility
TABLE="$KS.consistency_tests"
mkdir -p results
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
LOG="results/run-$STAMP.log"
# Clés propres à cette exécution : aucune ligne d'un run précédent ne peut fausser une preuve.
RUN="r$(date -u +%H%M%S)"
exec > >(tee "$LOG") 2>&1

k() { kubectl -n "$NS" "$@"; }
title() { printf '\n==================== %s ====================\n' "$*"; }

# Test maîtrisé : la collecte ETL est suspendue pendant les tests (charge et écritures parasites),
# puis réactivée quoi qu'il arrive.
k patch cronjob/mobility-etl -p '{"spec":{"suspend":true}}' >/dev/null
trap 'k patch cronjob/mobility-etl -p "{\"spec\":{\"suspend\":false}}" >/dev/null; echo "# CronJob ETL réactivé"' EXIT
echo "# Exécution $RUN — CronJob ETL suspendu pendant les tests"

# Exécute une requête CQL sur un pod (coordinateur) avec un niveau de cohérence donné.
cql() {
  local pod=$1 cl=$2 stmt=$3
  printf '\n$ [%s] CONSISTENCY %s; %s\n' "$pod" "$cl" "$stmt"
  k exec "$pod" -- cqlsh --request-timeout=20 -e "CONSISTENCY $cl; $stmt" 2>&1 \
    | grep -v -e '^Consistency level set' -e '^$'
  local rc=${PIPESTATUS[0]}
  [ "$rc" -eq 0 ] && echo "=> RÉSULTAT : SUCCÈS" || echo "=> RÉSULTAT : ÉCHEC (code $rc)"
}

ring() {   # topologie vue par un nœud (cassandra-0 par défaut)
  local pod=${1:-cassandra-0}
  printf '\n$ nodetool status (vu par %s)\n' "$pod"
  k exec "$pod" -- nodetool status | grep -E '^(UN|DN|UJ|UL|DL|--)'
}

wait_down() {   # attend que N nœuds soient vus « DN » par un pod donné
  local n=$1 pod=${2:-cassandra-0}
  for _ in $(seq 1 60); do
    [ "$(k exec "$pod" -- nodetool status | grep -c '^DN')" -ge "$n" ] && return 0
    sleep 5
  done
  echo "Timeout en attendant $n nœud(s) DN"; return 1
}

wait_all_up() {
  for _ in $(seq 1 60); do
    [ "$(k exec cassandra-0 -- nodetool status | grep -c '^UN')" -eq 3 ] && return 0
    sleep 5
  done
  echo "Timeout en attendant 3 nœuds UN"; return 1
}

scale() {
  printf '\n$ kubectl scale statefulset/cassandra --replicas=%s\n' "$1"
  k scale statefulset/cassandra --replicas="$1"
  if [ "$1" -eq 3 ]; then k rollout status statefulset/cassandra --timeout=10m; wait_all_up; fi
}

gossip() {   # gossip on|off sur cassandra-0 et cassandra-1 (isole cassandra-2 de ses pairs)
  for p in cassandra-0 cassandra-1; do
    printf '$ [%s] nodetool %sgossip\n' "$p" "$([ "$1" = off ] && echo disable || echo enable)"
    k exec "$p" -- nodetool "$([ "$1" = off ] && echo disable || echo enable)gossip"
  done
}

handoff() {  # hinted handoff on|off sur les 3 nœuds
  for p in cassandra-0 cassandra-1 cassandra-2; do
    k exec "$p" -- nodetool "$([ "$1" = off ] && echo disable || echo enable)handoff"
  done
  echo "# hinted handoff : $1"
}

# Écriture + lecture à chaque niveau de cohérence
rw_all_levels() {
  local pod=$1 prefix=$2
  for cl in ONE QUORUM ALL; do
    cql "$pod" "$cl" "INSERT INTO $TABLE (id, value, written_at) VALUES ('$RUN-$prefix-$cl', 'écrit en $cl', toTimestamp(now()));"
    cql "$pod" "$cl" "SELECT id, value FROM $TABLE WHERE id = '$RUN-$prefix-$cl';"
  done
}

prepare() {
  title "Préparation : topologie et keyspace"
  ring
  k exec cassandra-0 -- cqlsh -e "DESCRIBE KEYSPACE $KS" | grep "CREATE KEYSPACE"
  # Table vidée à chaque exécution : aucune donnée d'un run précédent ne peut fausser les preuves
  k exec cassandra-0 -- cqlsh --request-timeout=30 -e "CREATE TABLE IF NOT EXISTS $TABLE (id text PRIMARY KEY, value text, written_at timestamp); TRUNCATE $TABLE;"
  printf '\n$ nodetool getendpoints %s consistency_tests s1-ONE   (réplicas de la clé)\n' "$KS"
  k exec cassandra-0 -- nodetool getendpoints "$KS" consistency_tests "$RUN-s1-ONE"
}

scenario1() {
  title "Scénario 1 — cluster sain (3/3 nœuds UP)"
  rw_all_levels cassandra-0 s1
}

scenario2() {
  title "Scénario 2 — un nœud indisponible (cassandra-2 arrêté)"
  scale 2
  wait_down 1
  ring
  rw_all_levels cassandra-0 s2
  # Les hints sont d'abord en mémoire, écrits sur disque toutes les ~10 s (hints_flush_period)
  sleep 15
  printf '\n$ [cassandra-0] nodetool listpendinghints   (écritures gardées pour le nœud absent)\n'
  k exec cassandra-0 -- nodetool listpendinghints
}

scenario3() {
  title "Scénario 3 — retour du nœud, réintégration et convergence"
  scale 3
  ring
  echo "# Laisse le temps au hinted handoff de rejouer les écritures manquées"
  sleep 20
  printf '\n$ [cassandra-0] nodetool listpendinghints   (doit être vide : hints livrés)\n'
  k exec cassandra-0 -- nodetool listpendinghints
  echo; echo "# Preuve locale : cassandra-2 isolé de ses pairs -> une lecture ONE ne lit QUE sa propre copie"
  gossip off
  wait_down 2 cassandra-2
  ring cassandra-2
  for cl in ONE QUORUM; do cql cassandra-2 ONE "SELECT id, value FROM $TABLE WHERE id = '$RUN-s2-$cl';"; done
  gossip on
  wait_all_up
  printf '\n$ nodetool repair -full %s consistency_tests   (anti-entropie)\n' "$KS"
  k exec cassandra-2 -- nodetool repair -full "$KS" consistency_tests | tail -1
  echo; echo "# Après réparation : écritures du scénario 2 lisibles en ALL (3 réplicas d'accord)"
  cql cassandra-0 ALL "SELECT id, value FROM $TABLE WHERE id IN ('$RUN-s2-ONE', '$RUN-s2-QUORUM');"
}

scenario4() {
  title "Scénario 4 — deux nœuds indisponibles (cassandra-1 et cassandra-2 arrêtés)"
  scale 1
  wait_down 2
  ring
  rw_all_levels cassandra-0 s4
  scale 3
}

scenario5() {
  title "Scénario 5 — cohérence : réplica en retard, ONE vs QUORUM, convergence"
  echo "# Test maîtrisé : hinted handoff désactivé pour qu'un réplica reste réellement en retard"
  handoff off
  cql cassandra-0 ALL "INSERT INTO $TABLE (id, value, written_at) VALUES ('$RUN-s5', 'v1', toTimestamp(now()));"

  echo; echo "# 5a — cassandra-2 en panne, mise à jour écrite en ONE (reçue par cassandra-0 et cassandra-1)"
  scale 2
  wait_down 1
  cql cassandra-0 ONE "UPDATE $TABLE SET value = 'v2', written_at = toTimestamp(now()) WHERE id = '$RUN-s5';"
  scale 3
  ring

  echo; echo "# 5b — cassandra-2 revenu mais isolé de ses pairs : une lecture ONE ne peut lire que sa copie locale"
  gossip off
  wait_down 2 cassandra-2
  ring cassandra-2
  cql cassandra-2 ONE "SELECT id, value FROM $TABLE WHERE id = '$RUN-s5';"
  cql cassandra-2 QUORUM "SELECT id, value FROM $TABLE WHERE id = '$RUN-s5';"
  gossip on
  wait_all_up

  echo; echo "# 5c — lecture QUORUM : 2 réplicas sur 3 consultés, la valeur la plus récente (timestamp) l'emporte"
  cql cassandra-2 QUORUM "SELECT id, value, writetime(value) AS ts FROM $TABLE WHERE id = '$RUN-s5';"
  echo; echo "# 5d — écriture QUORUM puis lecture QUORUM (W + R = 2 + 2 > RF = 3)"
  cql cassandra-0 QUORUM "UPDATE $TABLE SET value = 'v3', written_at = toTimestamp(now()) WHERE id = '$RUN-s5';"
  cql cassandra-2 QUORUM "SELECT id, value FROM $TABLE WHERE id = '$RUN-s5';"

  echo; echo "# 5e — convergence : réparation puis relecture locale de cassandra-2 isolé"
  printf '\n$ nodetool repair -full %s consistency_tests\n' "$KS"
  k exec cassandra-0 -- nodetool repair -full "$KS" consistency_tests | tail -1
  gossip off
  wait_down 2 cassandra-2
  cql cassandra-2 ONE "SELECT id, value FROM $TABLE WHERE id = '$RUN-s5';"
  gossip on
  wait_all_up
  handoff on
}

prepare
for s in ${SCENARIOS:-1 2 3 4 5}; do "scenario$s"; done
title "Fin — état final du cluster"
ring
echo; echo "Journal : cassandra-tests/$LOG"

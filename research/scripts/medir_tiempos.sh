#!/usr/bin/env bash
# medir_tiempos.sh - Prueba piloto de tiempos de respuesta del Chat Empresarial en Codespaces (o Linux).
# Mide lo mismo que medir_tiempos.ps1, pero con todo en la misma maquina (sin la red de dos sedes).
# Uso:  bash medir_tiempos.sh            (usa ana -> luis, 30 repeticiones)
#       USUARIO=darwin DESTINO=jose REPETICIONES=30 bash medir_tiempos.sh
# Resultado: piloto_codespaces.csv
set -euo pipefail

AUTH="${AUTH:-http://127.0.0.1:8000}"
CHAT="${CHAT:-http://127.0.0.1:8080}"
USUARIO="${USUARIO:-ana}"
DESTINO="${DESTINO:-luis}"
REPETICIONES="${REPETICIONES:-30}"
ARCHIVO="${ARCHIVO:-piloto_codespaces.csv}"
SEDE="${SEDE:-L}"   # L = local (misma maquina), no es la Sede A ni la B

read -r -s -p "Clave de $USUARIO: " CLAVE; echo
TOKEN=$(curl -s -X POST "$AUTH/auth/login" -H "Content-Type: application/json" \
  -d "$(python3 -c 'import json,sys; print(json.dumps({"username":sys.argv[1],"password":sys.argv[2]}))' "$USUARIO" "$CLAVE")" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
unset CLAVE
echo "Sesion iniciada como $USUARIO. Midiendo $REPETICIONES repeticiones..."

medir() {  # $1 metodo, $2 url, $3 cuerpo (opcional) -> "codigo,segundos"
  if [ "$1" = "POST" ]; then
    curl -s -o /dev/null -w "%{http_code},%{time_total}" -X POST "$2" \
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "$3" || echo "0,"
  else
    curl -s -o /dev/null -w "%{http_code},%{time_total}" "$2" -H "Authorization: Bearer $TOKEN" || echo "0,"
  fi
}

medir GET "$AUTH/health" > /dev/null   # calentamiento, no se guarda
echo "n,sede,operacion,codigo,segundos,fecha_hora" > "$ARCHIVO"
for i in $(seq 1 "$REPETICIONES"); do
  ahora=$(date "+%Y-%m-%d %H:%M:%S")
  echo "$i,$SEDE,health,$(medir GET "$AUTH/health"),$ahora" >> "$ARCHIVO"
  echo "$i,$SEDE,enviar,$(medir POST "$CHAT/api/mensajes" "{\"to\":\"$DESTINO\",\"text\":\"Medicion $i (piloto)\"}"),$ahora" >> "$ARCHIVO"
  echo "$i,$SEDE,historial,$(medir GET "$CHAT/api/historial?con=$DESTINO"),$ahora" >> "$ARCHIVO"
  echo "  repeticion $i de $REPETICIONES"
  sleep 1
done
curl -s -o /dev/null -X POST "$AUTH/auth/logout" -H "Authorization: Bearer $TOKEN" || true
echo "Listo: $ARCHIVO. Descargalo (clic derecho > Download) y mandalo."

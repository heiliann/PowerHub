set -ea
. ./.env
export PATH="$PWD/.local/mosquitto-2.0.22/src:$PWD/.local/mosquitto-2.0.22/apps/mosquitto_passwd:$PATH"
export PH_FILE=.local/mqtt-passwords
exec sh infra/mqtt.sh

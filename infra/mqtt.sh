set -eu
umask 077
file=${PH_FILE:-/tmp/ph-passwords}
printf 'simulator:%s\ncollector:%s\n' "$MQTT_PASSWORD" "$MQTT_PASSWORD" > "$file"
mosquitto_passwd -U "$file"
if [ -z "${PH_FILE:-}" ]; then
 chown mosquitto:mosquitto "$file"
 exec mosquitto -c /mosquitto/config/mosquitto.conf
fi
exec mosquitto -c .local/mqtt.conf

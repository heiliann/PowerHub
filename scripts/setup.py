import secrets,os
from pathlib import Path
if not Path('.env').exists():
 with os.fdopen(os.open('.env',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
    for k in ['SECRET_KEY','POSTGRES_PASSWORD','MQ_PASSWORD','MQTT_PASSWORD','DEMO_PASSWORD']:
        print(k+'='+secrets.token_hex(24),file=f)

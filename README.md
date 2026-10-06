# SG-Gateway 24.01

Fresh implementation started from an empty working tree.

No application code from previous SG-Gateway branches is carried into this branch.

Implemented pages:
- System
- Connections
- Clients
- Outbounds
- Routing
- Cascade
- Security
- Maintenance
- Практическая справка

Architecture:
- Flask entrypoint: `app.panel.app:app`
- state files: `/var/lib/sg-gateway/*-24.01.json`
- panel port: 63443
- clean installer and RUN builder
- CI blocks legacy application imports and legacy frontend markers

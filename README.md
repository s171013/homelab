# homelab


Mijn self-hosted setup voor het vak DevOps, op lennyslab.be.

## Diensten (gepland)
| Adres | Dienst |
|---|---|
| info.lennyslab.be | Infopagina over de setup |
| abo.lennyslab.be | Eigen app: abonnementen bijhouden |
| fotos.lennyslab.be | Immich: foto's van mijn gsm |
| sync.lennyslab.be | Syncthing: bestanden tussen pc en laptop |
| status.lennyslab.be | Uptime Kuma: zijn alle diensten online? |

## Server
- VPS bij Contabo (Cloud VPS), Ubuntu 24.04
- Gebruiker `deploy` met sudo, inloggen enkel met SSH-sleutel
- Root-login en wachtwoorden uitgeschakeld (`/etc/ssh/sshd_config.d/10-hardening.conf`)
- Firewall (ufw): enkel 22, 80 en 443
- Automatische beveiligingsupdates (unattended-upgrades)
- 4 GB swap, als extra buffer wanneer er een ram tekort is en dat hij niet belangerijke zaken afsluit.
- Docker Engine + Compose plugin uit de officiële repository van Docker
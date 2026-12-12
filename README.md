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

## Traefik (reverse proxy)

### Algemeen doel
Traefik is een reverse proxy: het is de enige container die bereikbaar is vanaf het internet. Alle verkeer komt binnen op poort 80 (HTTP) of 443 (HTTPS). Traefik kijkt naar het adres dat de bezoeker opvraagt, bijvoorbeeld `info.lennyslab.be`, en stuurt de aanvraag door naar de juiste container. Daarnaast haalt Traefik automatisch HTTPS-certificaten op bij Let's Encrypt en vernieuwt het die op tijd.

### Motivatie


Ik heb voor Traefik gekozen omdat we het in de lessen gebruikt hebben en omdat het goed samenwerkt met Docker. Elke dienst beschrijft zijn eigen route met labels in zijn eigen `docker-compose.yml`. Voeg ik een dienst toe, dan hoef ik Traefik zelf niet aan te passen. Zo staat alles in Git en kan het geautomatiseerd uitgerold worden.

Nginx Proxy Manager is populairder bij beginners, maar wordt ingesteld via een webinterface. Die instellingen zitten dan in een database en niet in mijn repository, wat ingaat tegen het idee van automatisatie. Caddy is ook eenvoudig, maar heeft minder ingebouwde ondersteuning voor Docker-labels en voor forwardAuth met Authelia.

### Technische opmerkingen
- **Alleen Traefik publiceert poorten (80 en 443).** Docker schrijft zijn eigen firewallregels en omzeilt daardoor `ufw`. Een container met `ports:` zou dus rechtstreeks bereikbaar zijn, ook als de firewall dat niet toelaat. Daarom heeft geen enkele andere container een `ports:`-sectie.
- **`exposedByDefault: false`**: een container komt pas online als hij het label `traefik.enable=true` heeft. Zo kan een database of interne dienst niet per ongeluk publiek worden.
- **Redirect van HTTP naar HTTPS** op het entrypoint `web`. Poort 80 blijft open omdat Let's Encrypt die nodig heeft voor de HTTP-challenge.
- **Let's Encrypt via de HTTP-challenge.** Eerst getest met de staging-server van Let's Encrypt, omdat de echte server maar een beperkt aantal certificaten per week uitgeeft. Pas toen alles werkte, ben ik overgeschakeld naar de productieserver. De certificaten staan in het volume `letsencrypt`, zodat ze een herstart overleven.
- **Twee configuratiebestanden**: `traefik.yml` bevat de instellingen die bij het opstarten gelezen worden (entrypoints, providers, certificaten). `dynamic.yml` bevat de middlewares, die door alle diensten gedeeld worden.
- **Middleware `security-headers`** op elke route: HSTS voor een jaar, `nosniff`, `SAMEORIGIN` tegen clickjacking en een strikte referrer policy.
- **Middleware `auth`**: een forwardAuth naar Authelia. Diensten die een login nodig hebben, krijgen het label `middlewares=auth@file`.
- **`readTimeout: 600s`** zodat grote uploads naar Immich niet afgebroken worden.
- **De Docker-socket is read-only gemount.** Traefik moet kunnen zien welke containers er draaien, maar mag niets aanpassen.
- **Netwerk `proxy`**: een extern Docker-netwerk dat alle webdiensten delen met Traefik. Databases hangen niet aan dit netwerk.
- **Het dashboard** staat op `traefik.lennyslab.be`, achter Authelia met 2FA.
- **Vaste versie van de image** (`traefik:v3.7.20`), nooit `latest`, zodat een update geen onverwachte wijzigingen veroorzaakt.

---

## Authelia (authenticatie)

### Algemeen doel
Authelia is een loginportaal voor al mijn diensten. Bij elke aanvraag vraagt Traefik aan Authelia of de bezoeker binnen mag (forwardAuth). Is de bezoeker niet ingelogd, dan wordt hij doorgestuurd naar `auth.lennyslab.be`. Daar logt hij in met een wachtwoord en een code uit een authenticator-app op zijn gsm (2FA). Eén keer inloggen geldt voor alle subdomeinen (single sign-on).

### Motivatie


Ik wil mijn beheerdiensten, zoals het dashboard van Traefik, Uptime Kuma en Syncthing, niet zonder login op het internet zetten. Sommige van die diensten hebben zelf een zwakke of geen login. Met Authelia beveilig ik ze allemaal op één plaats, met tweestapsverificatie.

Ik koos Authelia boven Authentik die heeft een aparte databaseserver en meer geheugen nodig. Authelia gebruikt een eenvoudig gebruikersbestand en SQLite, en draait in één kleine container. Voor één gebruiker is dat ruim voldoende.

### Technische opmerkingen
- **`default_policy: deny`**: alles wat niet expliciet in de regels staat, wordt geweigerd. Zo blijft niets per ongeluk open staan.
- **`two_factor`** voor `traefik.`, `status.`, `sync.` en `abo.`.
- **Bypass voor `status.lennyslab.be/api/push/`**: het backupscript meldt aan Uptime Kuma dat de backup gelukt is. Dat script kan niet inloggen, dus alleen dat ene pad is zonder login bereikbaar.
- **Immich staat niet achter Authelia**, omdat de gsm-app van Immich niet met een loginpagina ervoor overweg kan. Immich gebruikt zijn eigen login.
- **Sessiecookie op het hoofddomein** `lennyslab.be`, zodat de login geldt voor alle subdomeinen.
- **Regulation**: na 3 foute pogingen binnen 2 minuten is de gebruiker 10 minuten geblokkeerd, als bescherming tegen het raden van wachtwoorden.
- **Gebruikers in `users_database.yml`**, met het wachtwoord als argon2id-hash. Dit bestand staat in `.gitignore`. In Git staat enkel een voorbeeld (`users_database.example.yml`).
- **Geheimen via Docker Compose secrets**: de JWT-secret, de session-secret en de encryptiesleutel van de opslag worden gegenereerd met `openssl rand -hex 64`. Ze staan in de map `secrets/`, buiten Git, en worden als bestand in de container gemount (`*_FILE`-variabelen).
- **Template-filter** (`X_AUTHELIA_CONFIG_FILTERS=template`): het domein wordt ingevuld uit de variabele `DOMAIN`, zodat het maar op één plaats staat.
- **Filesystem-notifier** in plaats van een mailserver: de verificatiecodes worden naar `/data/notification.txt` geschreven. Voor één gebruiker is een SMTP-server niet nodig.
- **`password_reset` staat uit**: zonder mailserver kan dat toch niet veilig werken.

---

## Infopagina

### Algemeen doel
Een statische website op `lennyslab.be` en `info.lennyslab.be` met deze documentatie. Ze wordt geserveerd door een Apache-webserver (`httpd`) in een container.

### Motivatie


De opdracht vraagt een publieke informatiepagina over de setup. Een statische pagina is hiervoor genoeg: ze heeft geen database nodig en is daardoor veilig en licht. Ik koos Apache (`httpd:2.4-alpine`) omdat het een kleine, bekende image is. Een CMS zoals WordPress zou voor één pagina overbodig zwaar zijn.

### Technische opmerkingen
- De HTML staat in `stacks/info/site/` en wordt **read-only** in de container gemount. Een update van de pagina is dus gewoon een commit.
- De pagina is bereikbaar op zowel het hoofddomein als het subdomein `info.`.
- Ze staat bewust **niet** achter Authelia, omdat ze publiek moet zijn.

---

## Uptime Kuma

### Algemeen doel
Zorgt voor het controleren en monitoren van al mijn andere diensten. Onder andere voor mijn backups.

### Motivatie
Ik wil weten wanneer een dienst niet meer werkt, zonder elke dag alles zelf te moeten openen. Uptime Kuma is eenvoudig in te stellen, licht, en draait in één container. 

### Technische opmerkingen
- Staat achter Authelia met 2FA (`middlewares=auth@file`), en heeft daarnaast een eigen admin-login
- Uitzondering in Authelia: het pad `/api/push/` is zonder login bereikbaar, zodat het backupscript zijn heartbeat kan sturen.
- SQLite als database, in het volume `uptime-kuma`. Geen aparte databasecontainer nodig.
- Monitors: HTTP(s) voor elke publieke dienst, met een melding wanneer het certificaat bijna vervalt.
- Geen `ports:`: enkel bereikbaar via Traefik.

---

## Syncthing

### Algemeen doel
Zorgt voor de filesharing tussen men pc en laptop.

### Motivatie
Ik zocht al lang een tool om bestanden tussen men pc en laptop te syncen. Nu ik dan met dit project bezig was leek me dit een goede kans om het te doen. Syncthing is daarvoor volges mij het beste, het doet maar 1 ding, maar doet het wel goed.

### Technische opmerkingen
- De webinterface staat achter Authelia met 2FA, en heeft daarnaast een eigen GUI-login (defense in depth).
- Poort 22000 (het synchronisatieprotocol) is niet gepubliceerd op de server. De server legt zelf de verbinding met mijn toestellen. Mijn pc is via UPnP op de thuisrouter rechtstreeks bereikbaar (QUIC), en anders valt Syncthing terug op zijn relays, die alleen versleuteld verkeer doorgeven. Zo heeft de server naast Traefik geen extra open poort.
- `hostname: homelab` geeft de server een herkenbare naam voor de andere toestellen.
- Instellingen en gesynchroniseerde bestanden staan in het volume `syncthing-data`, gemount op `/var/syncthing`. Gedeelde mappen op de server krijgen daarom een pad onder `/var/syncthing`, zodat ze bewaard blijven en mee in de backup gaan.
**een les die ik geleerd heb**
- Elke gedeelde map gebruikt het type *Send & Receive* op alle toestellen, zonder encryptiewachtwoord. Een *Receive Encrypted*-map is bedoeld voor een toestel dat je niet vertrouwt, en slaat de bestanden versleuteld op.
- Gedeelde map `sync`: van de pc gedeeld met de server, en door de server met de laptop.

---

## Immich

### Algemeen doel
Immich is een self-hosted alternatief voor bijvoorbeeld Google foto's.  De app op mijn gsm maakt automatisch een backup van mijn foto's en video's naar mijn server. Via `fotos.lennyslab.be` kan ik ze bekijken, in albums ordenen en delen. Immich gebruikt een PostgreSQL-database voor de gegevens over de foto's, en Redis (Valkey) als wachtrij voor achtergrondtaken, zoals het maken van miniaturen.

### Motivatie
Ik heb een paar weken geleden het probleem gehad dat een aantal van mijn foto's corrupt waren, deze waren dan ook overgenomen in Google foto's. Dit wil ik nu dus tegen gaan door ze zelf te backupen, wat ook nog eens heel makkelijk is door de optie via immich

### Technische opmerkingen
- Drie containers: `immich-server`, `database` (PostgreSQL met de vectorextensies die Immich nodig heeft) en `redis` (Valkey).
- De database en Redis hangen alleen aan het netwerk `internal` (`internal: true`): geen internettoegang, en niet bereikbaar voor Traefik of van buitenaf. Alleen `immich-server` hangt aan zowel `proxy` als `internal`. Dit is de applicatie met een niet-publieke database uit de opdracht.
- Healthchecks op de database (`pg_isready`) en Redis (`valkey-cli ping`), met `depends_on: condition: service_healthy`: de server start pas als beide echt klaar zijn.
- Immich staat **niet** achter Authelia, omdat de gsm-app geen loginpagina van een andere dienst ondersteunt. Immich heeft een eigen login met een sterk wachtwoord. De eerste gebruiker is admin.
- Het databasewachtwoord wordt op de server gegenereerd met `openssl rand -hex 24`, en staat alleen in `.env` (`chmod 600`), niet in Git.
- De images van de database en Valkey zijn vastgezet op een digest (`@sha256:...`), zoals Immich aanraadt. Een update van de database gebeurt zo nooit per ongeluk.
- De container voor machine learning (gezichtsherkenning, slim zoeken) is bewust weggelaten (`IMMICH_MACHINE_LEARNING_ENABLED=false`): die vraagt enkele GB RAM, en is voor mijn gebruik niet nodig.
- `readTimeout: 600s` in Traefik, zodat grote video-uploads niet afgebroken worden.
- Volumes: `immich-library` (de foto's) en `immich-db` (de database). Beide gaan mee in de backup. De ingebouwde database-backup van Immich staat ook aan.

---

## Abo (eigen app)

### Algemeen doel
*(volgt)*

### Motivatie
*(volgt)*

### Technische opmerkingen
*(volgt)*

---

# Deployment

## Hosting en bereikbaarheid
Ik heb thuis geen hardware die 24/7 kan draaien. Daarom draait alles op een **VPS bij Contabo** (Cloud VPS, Ubuntu 24.04), na akkoord van de docent. Contabo biedt veel geheugen voor een lage prijs, en dat is nodig voor Immich.

Het domein **lennyslab.be** is geregistreerd bij **Easyhost**. In de DNS staan twee A-records die naar het publieke IP-adres van de VPS wijzen:

| Naam | Type | Waarde |
|---|---|---|
| `@` | A | IP van de VPS |
| `*` | A | IP van de VPS |

Door het wildcard-record (`*`) werkt elk subdomein meteen. Een nieuwe dienst heeft dus geen nieuw DNS-record nodig, alleen een nieuw label in Traefik.

```
              internet
                 │  poort 80 / 443
          ┌──────▼──────┐
          │   Traefik   │──── forwardAuth ───► Authelia
          └──────┬──────┘
   ──────────────┴───────── netwerk "proxy" ─────────────
     │         │          │          │          │
   info    Uptime Kuma  Syncthing  Immich    abo-app
                                     │          │
                                 ─internal─ ─internal─
                                     │          │
                                 Immich-db    abo-db
```

## Server
- VPS bij Contabo (Cloud VPS), Ubuntu 24.04
- Gebruiker `deploy` met sudo, inloggen enkel met SSH-sleutel
- Root-login en wachtwoorden uitgeschakeld (`/etc/ssh/sshd_config.d/10-hardening.conf`)
- Firewall (ufw): enkel 22, 80 en 443
- Automatische beveiligingsupdates (unattended-upgrades)
- 4 GB swap, als extra buffer wanneer er een ram tekort is en dat hij niet belangerijke zaken afsluit.
- Docker Engine + Compose plugin uit de officiële repository van Docker

## Diensten starten
Elke dienst staat in een eigen map onder `stacks/`, met een eigen `docker-compose.yml`. Waar nodig staat er ook een `.env.example`, met de instellingen die op de server ingevuld moeten worden.

```
stacks/
├── traefik/      reverse proxy en HTTPS
├── authelia/     login met 2FA
├── info/         deze infopagina
└── ...
```

Eerste keer, per dienst:
```bash
cd /opt/homelab/stacks/<dienst>
cp .env.example .env        # aanvullen waar nodig
docker compose up -d
```

Traefik moet als eerste gestart worden, omdat de andere diensten via Traefik bereikbaar worden.

### Authelia: eenmalige extra stappen
```bash
cd /opt/homelab/stacks/authelia
mkdir secrets
openssl rand -hex 64 > secrets/jwt_secret
openssl rand -hex 64 > secrets/session_secret
openssl rand -hex 64 > secrets/storage_encryption_key
chmod 600 secrets/*
docker run --rm -it authelia/authelia:4.39.28 authelia crypto hash generate argon2
cp users_database.example.yml users_database.yml   # hash en e-mail invullen
docker compose up -d
```

Bij het registreren van 2FA staat de verificatiecode in het bestand van de notifier:
```bash
docker compose exec authelia cat /data/notification.txt
```

Toestel met de authenticator-app kwijt? De 2FA van een gebruiker opnieuw instellen:
```bash
docker compose exec authelia authelia storage user totp delete lenny --config /config/configuration.yml
```

### Werkwijze met Git
Elk onderdeel wordt op een aparte branch gemaakt, bijvoorbeeld `deel-traefik` of `deel-authelia`, en via een pull request samengevoegd met `main`. Zo bevat `main` altijd een werkende versie, en toont de Git-historiek per onderdeel wat er veranderde.

## CI/CD met GitHub Actions
*(volgt)*

## Backups
*(volgt)*
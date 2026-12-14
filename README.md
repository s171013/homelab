# homelab

Mijn self-hosted setup voor het vak DevOps (AP Hogeschool), op **lennyslab.be**.
Lennert Hoydonckx

Alle configuratie staat in deze repository. Wachtwoorden en sleutels staan er bewust niet in.

> **Voor de lectoren:** de inloggegevens staan in de `README.md` van de ingediende zip op DigitAP, helemaal onderaan in de sectie *Toegang voor de lectoren*. Op GitHub en op deze website staan ze bewust niet.

## Overzicht

| Adres | Dienst | Login |
|---|---|---|
| [lennyslab.be](https://lennyslab.be) / [info.lennyslab.be](https://info.lennyslab.be) | Infopagina over de setup | publiek |
| [music.lennyslab.be](https://music.lennyslab.be) | Eigen app: live muziek-dashboard (Spotify) | publiek, koppelen via Authelia + 2FA |
| [fotos.lennyslab.be](https://fotos.lennyslab.be) | Immich: foto's van mijn gsm | eigen login van Immich |
| [sync.lennyslab.be](https://sync.lennyslab.be) | Syncthing: bestanden tussen pc en laptop | Authelia + 2FA |
| [status.lennyslab.be](https://status.lennyslab.be) | Uptime Kuma: zijn alle diensten online? | Authelia + 2FA |
| [backup.lennyslab.be](https://backup.lennyslab.be) | Backrest: backups van de server | Authelia + 2FA + eigen login |
| [traefik.lennyslab.be](https://traefik.lennyslab.be) | Dashboard van Traefik | Authelia + 2FA |
| [auth.lennyslab.be](https://auth.lennyslab.be) | Authelia: het loginportaal | – |

---

# Diensten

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

Ik koos Authelia boven Authentik, omdat Authentik een aparte databaseserver en meer geheugen nodig heeft. Authelia gebruikt een eenvoudig gebruikersbestand en SQLite, en draait in één kleine container. Voor één gebruiker is dat ruim voldoende.

### Technische opmerkingen
- **`default_policy: deny`**: alles wat niet expliciet in de regels staat, wordt geweigerd. Zo blijft niets per ongeluk open staan.
- **`two_factor`** voor `traefik.`, `status.`, `sync.` en `backup.`, en voor de paden `/login` en `/callback` van `music.` (het koppelen van een Spotify-account).
- **Gastaccount `lector`** in de groep `lectoren`, voor de beoordeling van dit project. Een aparte regel geeft die groep toegang tot `traefik.`, `status.`, `sync.` en `backup.` met alleen een wachtwoord (`one_factor`), omdat de lectoren mijn authenticator-app niet hebben. Mijn eigen account houdt 2FA. Authelia neemt de eerste regel die past, daarom staat de regel voor `lectoren` bovenaan. Het koppelen van Spotify (`music./login`) blijft voor iedereen 2FA. Na de beoordeling wordt het account verwijderd.
- **Geen uitzonderingen (bypass)**: Backrest meldt zijn backups aan Uptime Kuma via het interne Docker-netwerk, niet via het internet. Daardoor hoeft er geen enkel pad zonder login open te staan.
- **Immich staat niet achter Authelia**, omdat de gsm-app van Immich niet met een loginpagina ervoor overweg kan. Immich gebruikt zijn eigen login.
- **Sessiecookie op het hoofddomein** `lennyslab.be`, zodat de login geldt voor alle subdomeinen.
- **Regulation**: na 3 foute pogingen binnen 2 minuten is de gebruiker 10 minuten geblokkeerd, als bescherming tegen het raden van wachtwoorden.
- **Gebruikers in `users_database.yml`**, met het wachtwoord als argon2id-hash. Dit bestand staat in `.gitignore`. In Git staat enkel een voorbeeld (`users_database.example.yml`).
- **Geheimen via Docker Compose secrets**: de JWT-secret, de session-secret en de encryptiesleutel van de opslag worden gegenereerd met `openssl rand -hex 64`. Ze staan in de map `secrets/`, buiten Git, en worden als bestand in de container gemount (`*_FILE`-variabelen). Zo zijn ze niet zichtbaar via `docker inspect`, wat bij gewone omgevingsvariabelen wel het geval is.
- **Template-filter** (`X_AUTHELIA_CONFIG_FILTERS=template`): het domein wordt ingevuld uit de variabele `DOMAIN`, zodat het maar op één plaats staat.
- **Filesystem-notifier** in plaats van een mailserver: de verificatiecodes worden naar `/data/notification.txt` geschreven. Voor één gebruiker is een SMTP-server niet nodig.
- **`password_reset` staat uit**: zonder mailserver kan dat toch niet veilig werken.

---

## Infopagina

### Algemeen doel
Een statische website op `lennyslab.be` en `info.lennyslab.be` met de documentatie van mijn setup. Ze wordt geserveerd door een Apache-webserver (`httpd`) in een container.

### Motivatie
De opdracht vraagt een publieke informatiepagina over de setup. Een statische pagina is hiervoor genoeg: ze heeft geen database nodig en is daardoor veilig en licht. Ik koos Apache (`httpd:2.4-alpine`) omdat het een kleine, bekende image is. Een CMS zoals WordPress zou voor één pagina overbodig zwaar zijn.

### Technische opmerkingen
- Statische HTML-pagina's in `stacks/info/site/`: een startpagina (`index.html`) met het overzicht, en een aparte pagina per dienst en per onderdeel van de deployment. Elke pagina heeft links een menu en onderaan links naar de vorige en volgende pagina. Eén gedeeld `style.css`. Geen JavaScript, geen externe lettertypes of CDN: de bezoeker wordt niet gevolgd door een derde partij, en de pagina werkt ook als een andere server plat ligt.
- De opmaak past zich aan op een gsm, en volgt de donkere of lichte modus van het toestel.
- De map `stacks/info/site/` wordt **read-only** in de container gemount.
- De pagina is bereikbaar op zowel het hoofddomein als het subdomein `info.`.
- Ze staat bewust **niet** achter Authelia, omdat ze publiek moet zijn.

---

## Uptime Kuma

### Algemeen doel
Uptime Kuma controleert elke minuut of al mijn andere diensten bereikbaar zijn, en toont dat in een dashboard op `status.lennyslab.be`. Valt een dienst uit of vervalt een certificaat bijna, dan krijg ik een melding. Het bewaakt ook mijn backups: na elke backup stuurt Backrest een heartbeat. Komt die niet, dan weet ik dat de backup mislukt is.

### Motivatie
Ik wil weten wanneer een dienst niet meer werkt, zonder elke dag alles zelf te moeten openen. Uptime Kuma is eenvoudig in te stellen, licht, en draait in één container. 

### Technische opmerkingen
- Staat achter Authelia met 2FA (`middlewares=auth@file`), en heeft daarnaast een eigen admin-login.
- Push-monitor **Backup**: Backrest roept na elke backup `http://uptime-kuma:3001/api/push/...` aan, via het netwerk `proxy`. Komt er 25 uur lang geen heartbeat, of meldt Backrest een fout, dan staat de monitor op rood.
- **Statuspagina** op `status.lennyslab.be/status/homelab`: een overzicht van alle monitors, zonder de admin-login van Uptime Kuma (wel achter Authelia).
- SQLite als database, in het volume `uptime-kuma`. Geen aparte databasecontainer nodig.
- Monitors: HTTP(s) voor elke publieke dienst, met een melding wanneer het certificaat bijna vervalt. Voor Immich en de muziek-app gebruik ik hun health-adressen (`/api/server/ping` en `/healthz`), die tonen of de app zelf werkt en niet alleen Traefik.
- Geen `ports:`: enkel bereikbaar via Traefik.

---

## Syncthing

### Algemeen doel
Syncthing synchroniseert mappen tussen mijn toestellen, zonder cloudopslag van een derde partij. Mijn server werkt als toestel dat altijd online is: mijn pc en laptop synchroniseren elk met de server, zodat bestanden ook doorkomen als een van beide uit staat. Pc en laptop hoeven dus nooit tegelijk aan te staan, en ook niet op hetzelfde netwerk te zitten.

### Motivatie
Ik zocht al lang een tool om bestanden tussen mijn pc en laptop te syncen. Nu ik met dit project bezig was, leek me dit een goede kans om het te doen. Syncthing is daarvoor volgens mij het beste: het doet maar één ding, maar doet het wel goed. OneDrive en Google Drive bewaren mijn bestanden bij een extern bedrijf, en Nextcloud is veel zwaarder (een volledige webapplicatie met een eigen database).

### Technische opmerkingen
- De webinterface staat achter Authelia met 2FA, en heeft daarnaast een eigen GUI-login (defense in depth).
- Poort 22000 (het synchronisatieprotocol) is niet gepubliceerd op de server. De server legt zelf de verbinding met mijn toestellen. Mijn pc is via UPnP op de thuisrouter rechtstreeks bereikbaar (QUIC), en anders valt Syncthing terug op zijn relays, die alleen versleuteld verkeer doorgeven. Zo heeft de server naast Traefik geen extra open poort.
- `hostname: homelab` geeft de server een herkenbare naam voor de andere toestellen.
- Instellingen en gesynchroniseerde bestanden staan in het volume `syncthing-data`, gemount op `/var/syncthing`. Gedeelde mappen op de server krijgen daarom een pad onder `/var/syncthing`, zodat ze bewaard blijven en mee in de backup gaan.
- De container heeft een healthcheck. Traefik stuurt pas verkeer naar Syncthing zodra die *healthy* is. Vlak na een herstart geeft het adres daarom even een 404.

**Een les die ik geleerd heb:**
- Elke gedeelde map gebruikt het type *Send & Receive* op alle toestellen, zonder encryptiewachtwoord. Een *Receive Encrypted*-map is bedoeld voor een toestel dat je niet vertrouwt, en slaat de bestanden versleuteld op.
- Gedeelde map `sync`: van de pc gedeeld met de server, en door de server met de laptop.

---

## Immich

### Algemeen doel
Immich is een self-hosted alternatief voor bijvoorbeeld Google Foto's. De app op mijn gsm maakt automatisch een backup van mijn foto's en video's naar mijn server. Via `fotos.lennyslab.be` kan ik ze bekijken, in albums ordenen en delen. Immich gebruikt een PostgreSQL-database voor de gegevens over de foto's, en Redis (Valkey) als wachtrij voor achtergrondtaken, zoals het maken van miniaturen.

### Motivatie
Een paar weken geleden waren een aantal van mijn foto's corrupt, en die beschadigde versies waren ook overgenomen in Google Foto's. Dat wil ik nu tegengaan door ze zelf te backuppen, wat met de automatische backup van de Immich-app ook nog eens heel makkelijk is.

### Technische opmerkingen
- Drie containers: `immich-server`, `database` (PostgreSQL met de vectorextensies die Immich nodig heeft) en `redis` (Valkey).
- De database en Redis hangen alleen aan het netwerk `internal` (`internal: true`): geen internettoegang, en niet bereikbaar voor Traefik of van buitenaf. Alleen `immich-server` hangt aan zowel `proxy` als `internal`. Dit is de applicatie met een niet-publieke database uit de opdracht.
- Healthchecks op de database (`pg_isready`) en Redis (`valkey-cli ping`), met `depends_on: condition: service_healthy`: de server start pas als beide echt klaar zijn.
- Immich staat **niet** achter Authelia, omdat de gsm-app geen loginpagina van een andere dienst ondersteunt. Immich heeft een eigen login met een sterk wachtwoord. De eerste gebruiker is admin.
- Het databasewachtwoord wordt op de server gegenereerd met `openssl rand -hex 24`, en staat alleen in `.env` (`chmod 600`), niet in Git.
- De images van de database en Valkey zijn vastgezet op een digest (`@sha256:...`), zoals Immich aanraadt. Een update van de database gebeurt zo nooit per ongeluk.
- De container voor machine learning (gezichtsherkenning, slim zoeken) is bewust weggelaten (`IMMICH_MACHINE_LEARNING_ENABLED=false`): die vraagt enkele GB RAM, en is voor mijn gebruik niet nodig.
- `readTimeout: 600s` in Traefik, zodat grote video-uploads niet afgebroken worden.
- Volumes: `immich-library` (de foto's) en `immich-db` (de database). De ingebouwde database-backup van Immich staat aan: Immich maakt elke nacht zelf een dump van de database in `immich-library`. Die dump gaat mee in de backup. Het volume `immich-db` zelf sla ik over, omdat een kopie van de bestanden van een draaiende database niet betrouwbaar is.
- De gsm-app op mijn OnePlus (Android) uploadde eerst niets: Android remde de app op de achtergrond af. Na het uitzetten van de batterijoptimalisatie voor Immich en het toestaan van toegang tot alle foto's werkt de automatische backup.
- Monitor in Uptime Kuma op `/api/server/ping`, het adres dat Immich voorziet om te controleren of de server werkt.

---

## Music-dashboard (eigen app)

### Algemeen doel
Een zelfgemaakte webapp op `music.lennyslab.be` die live toont wat ik op Spotify beluister: het nummer dat nu speelt (met een voortgangsbalk, het toestel en wat er hierna komt), mijn cijfers (minuten muziek, aantal artiesten), mijn toplijsten van de laatste 4 weken, 6 maanden en aller tijden, mijn recent beluisterde nummers, op welk uur ik het meest luister, nummers die ik al even niet meer hoorde en nieuwe artiesten. De pagina werkt zichzelf bij.

### Motivatie
Ik luister veel muziek, en Spotify toont mijn statistieken maar één keer per jaar (Wrapped). Met deze app zie ik ze altijd, en live. Ook kan ik altijd terugvinden welke nummers ik wilde opslaan maar die me ontglipt zijn, zonder te moeten terugspoelen. Ik koos voor Python met Flask, omdat dat eenvoudig en leesbaar is: de hele backend zit in één bestand dat ik volledig begrijp.

### Technische opmerkingen
- **Backend:** Python 3.13 met Flask (webserver) en requests (Spotify Web API), in `apps/music/app.py`. De backend geeft alleen JSON terug op `/api/now` (wat speelt er nu) en `/api/stats` (toplijsten en statistieken).
- **Frontend:** `templates/index.html`, `static/style.css` en `static/app.js`. Het JavaScript vraagt `/api/now` elke 3 seconden en `/api/stats` elke 30 seconden op, en laat de voortgangsbalk elke seconde meelopen, zonder dat de pagina herlaadt. De indeling past zich aan op een gsm.
- **Inloggen bij Spotify** via OAuth 2.0 *authorization code*, met een `state`-parameter tegen vervalste aanvragen. Client ID en Client Secret staan in `.env` op de server (`chmod 600`), niet in Git. Heeft een opgeslagen koppeling niet alle rechten (scopes) die de app vraagt, dan vraagt de app vanzelf om opnieuw te koppelen.
- Het **token** wordt bewaard in het volume `music-data` (`/data`), en automatisch vernieuwd als het verloopt. De koppeling overleeft dus een herstart, en gaat mee in de backup.
- **Caching:** antwoorden van Spotify worden kort hergebruikt (2 seconden voor het huidige nummer, 25 seconden voor de geschiedenis, 10 minuten voor de toplijsten). Zo blijft de app binnen de limieten van de API, ook als meerdere mensen kijken.
- **Twee routers in Traefik** op hetzelfde adres: het dashboard is openbaar, maar `/login` en `/callback` hebben een hogere prioriteit (`priority=100`) en lopen via Authelia met 2FA. Alleen ik kan dus een account koppelen.
- **Eigen `Dockerfile`** op basis van `python:3.13-slim`. De image wordt niet op de server gebouwd, maar door GitHub Actions, en staat op `ghcr.io/s171013/homelab-music` (zie CI/CD). De image draait de app met gunicorn (één proces met 4 threads, zodat de cache en de login-sessie in hetzelfde geheugen zitten), als niet-root-gebruiker, met een healthcheck op `/healthz`. Die gebruikt ook Uptime Kuma.
- **Tests** met pytest voor de rekenfuncties en de routes (`apps/music/tests/`). Ze draaien automatisch bij elke push en elke pull request.
- De app heeft **geen eigen database**: Spotify geeft alleen de laatste 50 nummers terug, en alles wordt live opgehaald. De applicatie met een database in deze opdracht is Immich.

---

## Backrest (backups)

### Algemeen doel
Backrest is een webinterface voor **restic**, een bekend backupprogramma. Op `backup.lennyslab.be` stel ik in wat er gebackupt wordt, wanneer, en hoelang de backups bewaard blijven. Elke nacht maakt Backrest een versleutelde backup van alle Docker-volumes en van de bestanden die niet in Git staan (`.env`, `secrets/`, `users_database.yml`). Via dezelfde webinterface kan ik bestanden bekijken en terugzetten.

### Motivatie
Ik wilde een backup die ik kan opvolgen zonder in te loggen op de server. Een zelfgeschreven script met `tar` en `cron` werkt ook, maar dan moet ik zelf zorgen voor versleuteling, het opruimen van oude backups en het terugzetten. Restic doet dat allemaal: het versleutelt alles, slaat bestanden die niet veranderd zijn maar één keer op (deduplicatie), en heeft een `check` om te controleren of de backup nog in orde is. Backrest voegt daar een webinterface, een planning en meldingen aan toe. Duplicati is een alternatief, maar dat gebruikt een lokale database die kan beschadigd raken, en is trager bij het terugzetten.

### Technische opmerkingen
- **Wat gaat mee:** `/var/lib/docker/volumes` (alle volumes, gemount op `/source/volumes`) en `/opt/homelab` (op `/source/homelab`). Beide zijn **read-only** gemount: Backrest kan mijn data lezen, maar niet aanpassen.
- **Wat niet meegaat:** het volume van de Immich-database (de dump van Immich gaat wel mee), en de cache- en tmp-volumes van Backrest zelf.
- **Waar:** de restic-repository staat in `/srv/backups/restic`, versleuteld met een wachtwoord dat alleen in mijn wachtwoordbeheerder staat. Zonder dat wachtwoord is de backup onbruikbaar, ook voor mij.
- **Wanneer:** elke nacht om 03:00. **Bewaren:** de laatste 7 dagen en 4 weken. Oude backups worden wekelijks opgeruimd (*prune*), en restic controleert de repository wekelijks (*check*).
- **Melding:** na een geslaagde backup stuurt Backrest een heartbeat naar Uptime Kuma, bij een fout een melding `down`. Dat gebeurt via het interne netwerk (`http://uptime-kuma:3001`), dus zonder uitzondering in Authelia.
- **Offsite kopie:** `/srv/backups` wordt read-only gedeeld met Syncthing (*Send Only*), en mijn pc ontvangt het als *Receive Only*. Zo staat er ook een kopie buiten de VPS. Omdat de repository versleuteld is, kan die kopie veilig op een ander toestel staan.
- Backrest draait als root in de container, omdat de volumes van andere containers alleen voor root leesbaar zijn. Na elke backup zet een hook de eigenaar van `/srv/backups` op uid 1000, zodat Syncthing de bestanden kan lezen.
- Dubbele login: Authelia met 2FA, en daarna de eigen login van Backrest (defense in depth).
- Kleine databases (SQLite van Authelia en Uptime Kuma) worden gekopieerd terwijl de dienst draait. Bij zo weinig schrijfwerk is dat risico klein; als een bestand toch beschadigd is, gebruik ik de backup van de dag ervoor.
- Vaste versie van de image (`ghcr.io/garethgeorge/backrest:v1.12.1`).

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
     │         │          │          │          │          │
   info    Uptime Kuma  Syncthing  Immich    music-app   Backrest ──► /srv/backups
                                     │           │
                                     │           └──► Spotify API
                                     │
                              ── netwerk "internal" ──  (geen internet, niet bereikbaar van buiten)
                                 │              │
                            PostgreSQL     Redis (Valkey)
```

## Server opzetten
- VPS bij Contabo (Cloud VPS), Ubuntu 24.04
- Gebruiker `deploy` met sudo, inloggen enkel met SSH-sleutel
- Root-login en wachtwoorden uitgeschakeld (`/etc/ssh/sshd_config.d/10-hardening.conf`)
- Firewall (ufw): enkel 22, 80 en 443
- Automatische beveiligingsupdates (unattended-upgrades)
- 4 GB swap, als extra buffer bij een tekort aan RAM, zodat de kernel geen belangrijke containers (zoals een database) afsluit.
- Docker Engine + Compose plugin uit de officiële repository van Docker
- De repository staat in `/opt/homelab`, backups komen in `/srv/backups`
- Gedeeld netwerk voor alle webdiensten: `docker network create proxy`

## Diensten starten
Elke dienst staat in een eigen map onder `stacks/`, met een eigen `docker-compose.yml`. Waar nodig staat er ook een `.env.example`, met de instellingen die op de server ingevuld moeten worden.

```
.github/
└── workflows/
    └── ci-cd.yml testen, image bouwen en deployen
apps/
└── music/        broncode van mijn eigen app (Flask)
scripts/
└── deploy.sh     wordt door GitHub Actions op de server uitgevoerd
stacks/
├── traefik/      reverse proxy en HTTPS
├── authelia/     login met 2FA
├── info/         deze infopagina
├── uptime-kuma/  monitoring
├── syncthing/    bestanden tussen pc en laptop
├── immich/       foto's, met PostgreSQL en Redis
├── music/        mijn eigen app
└── backrest/     backups met restic
```

Eerste keer, per dienst:
```bash
cd /opt/homelab/stacks/<dienst>
cp .env.example .env        # aanvullen waar nodig
docker compose up -d
```

Traefik moet als eerste gestart worden, omdat de andere diensten via Traefik bereikbaar worden.

### Immich: databasewachtwoord
```bash
cd /opt/homelab/stacks/immich
cp .env.example .env
sed -i "s/VERANDER_MIJ/$(openssl rand -hex 24)/" .env   # vóór de eerste start
chmod 600 .env
docker compose up -d
```

### Music: Spotify-gegevens
```bash
cd /opt/homelab/stacks/music
cp .env.example .env        # Client ID en Client Secret van developer.spotify.com invullen
chmod 600 .env
docker compose up -d        # de image komt van ghcr.io
```
Daarna één keer koppelen via `https://music.lennyslab.be/login`. In het Spotify-dashboard moet `https://music.lennyslab.be/callback` als Redirect URI staan.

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

Met `.gitattributes` worden alle tekstbestanden met Linux-regeleindes (LF) opgeslagen, zodat bestanden die op Windows bewerkt worden ook op de Linux-server werken.

### Bereikbaarheid op het schoolnetwerk
Het schoolnetwerk blokkeert `lennyslab.be` via een webfilter (FortiGuard), omdat het een nieuw geregistreerd domein is. Via een ander netwerk of 4G/5G werkt alles. Een herclassificatie is aangevraagd.

## Secrets en omgevingsvariabelen

Geen enkel secret staat in Git. Hieronder staat welke secrets er zijn, waar ze op de server staan en hoe ze gemaakt worden.

### Gewone omgevingsvariabelen
Elke stack heeft een `.env.example`. Op de server kopieer je die naar `.env` en vul je hem aan. De enige gewone variabele is `DOMAIN=lennyslab.be`; die staat in elke stack.

### Secrets
| Secret | Waar op de server | Hoe gemaakt |
|---|---|---|
| JWT-secret, session-secret en encryptiesleutel van Authelia | `stacks/authelia/secrets/` (`chmod 600`), als Compose secrets gemount | `openssl rand -hex 64` |
| Gebruikers van Authelia (wachtwoorden als argon2id-hash) | `stacks/authelia/users_database.yml` | voorbeeld in `users_database.example.yml`, hash met `authelia crypto hash generate argon2` |
| Databasewachtwoord van Immich (`DB_PASSWORD`) | `stacks/immich/.env` (`chmod 600`) | `openssl rand -hex 24` |
| Spotify Client ID en Client Secret | `stacks/music/.env` (`chmod 600`) | eigen app op developer.spotify.com |
| Spotify-token (koppeling met mijn account) | volume `music-data` | wordt gemaakt bij het koppelen via `/login` |
| Wachtwoord van de restic-repository | in de instellingen van Backrest (volume `backrest-config`) en in mijn wachtwoordbeheerder | gegenereerd in Backrest |
| Push-token van Uptime Kuma | in de hooks van Backrest | gegenereerd door Uptime Kuma |
| Logins van Immich, Uptime Kuma, Syncthing en Backrest | in de volumes van elke dienst | ingesteld bij de eerste start via de webinterface |
| `SSH_KEY`, `SSH_HOST`, `SSH_KNOWN_HOSTS` | GitHub → Settings → Secrets and variables → Actions | zie CI/CD |

Alle `.env`-bestanden, `secrets/`, `users_database.yml` en `spotify-token.json` staan in `.gitignore`. Ze gaan wel mee in de nachtelijke backup (`/opt/homelab` zit in het plan van Backrest).

## CI/CD met GitHub Actions

Bij elke push naar `main` wordt alles automatisch getest, gebouwd en online gezet. Ik hoef zelf niet meer in te loggen op de server.

```
push naar main
     │
     ▼
 ┌────────┐   ┌──────────────────────┐   ┌──────────────────────────┐
 │  test  │──►│ build                │──►│ deploy                   │
 │ pytest │   │ image → ghcr.io      │   │ SSH → scripts/deploy.sh  │
 └────────┘   └──────────────────────┘   └──────────────────────────┘
```

De workflow staat in `.github/workflows/ci-cd.yml` en heeft drie jobs. Elke job start pas als de vorige gelukt is:

1. **test**: installeert Python 3.13 en de packages, en voert de pytest-tests van de music-app uit. Faalt een test, dan stopt alles en komt er niets online.
2. **build**: bouwt de Docker-image van de music-app en pusht die naar de GitHub Container Registry (`ghcr.io/s171013/homelab-music`), met twee tags: `latest` en de commit-hash (`github.sha`). Via die hash weet ik altijd welke commit er in een image zit. De build-cache van GitHub (`type=gha`) zorgt ervoor dat ongewijzigde lagen niet opnieuw gebouwd worden.
3. **deploy**: logt via SSH in op de server, waar `scripts/deploy.sh` draait. Dat script doet `git pull`, downloadt de nieuwe image en voert `docker compose up -d` uit voor elke stack. Docker herstart alleen de containers waarvan de instellingen of de image veranderd zijn.

Bij een **pull request** draait alleen de job `test`, zodat ik vóór het mergen weet of de code werkt.

### Beveiliging
- **Aparte SSH-sleutel** voor GitHub, zonder wachtwoord, alleen voor dit doel. In `~/.ssh/authorized_keys` op de server staat ze met `command="/opt/homelab/scripts/deploy.sh",restrict`. Wie deze sleutel steelt, kan dus alleen het deployscript starten, en krijgt geen shell, geen port forwarding en geen terminal.
- De sleutel, het IP-adres en de fingerprint van de server staan als **GitHub Secrets** (`SSH_KEY`, `SSH_HOST`, `SSH_KNOWN_HOSTS`), niet in de code. Met `known_hosts` controleert GitHub dat het echt met mijn server verbindt.
- De workflow krijgt alleen de rechten die hij nodig heeft (`contents: read`, `packages: write`).
- Het image-pakket op ghcr.io is publiek, zodat de server het kan downloaden zonder in te loggen. De image bevat geen geheimen: die staan in `.env` op de server.
- `git pull --ff-only`: als er op de server iets lokaal aangepast werd, stopt het script in plaats van iets te overschrijven.

## Backups

### Strategie
| | |
|---|---|
| **Wat** | alle Docker-volumes (behalve de Immich-database, waarvan Immich zelf een dump maakt) en `/opt/homelab` met `.env`, `secrets/` en `users_database.yml` |
| **Hoe** | Backrest met restic: versleuteld, gededupliceerd |
| **Waar** | `/srv/backups/restic` op de VPS, plus een kopie op mijn pc via Syncthing |
| **Wanneer** | elke nacht om 03:00 |
| **Bewaren** | 7 dagelijkse en 4 wekelijkse backups |
| **Controle** | heartbeat naar Uptime Kuma na elke backup, wekelijks `restic check` |

Wat **niet** in de backup moet: alles wat in Git staat (dat staat al op GitHub), en de images (die kan Docker opnieuw downloaden).

### Eerste keer instellen
```bash
sudo mkdir -p /srv/backups/restic /srv/backups/.stfolder
cd /opt/homelab/stacks/backrest
cp .env.example .env
docker compose up -d
```
Daarna in `https://backup.lennyslab.be`:
1. Instance ID `homelab`, gebruiker en wachtwoord aanmaken.
2. Repository toevoegen: URI `/repos/restic`, een sterk wachtwoord (bewaard in mijn wachtwoordbeheerder). Prune en check: wekelijks.
3. Plan toevoegen: paden `/source/volumes` en `/source/homelab`, de uitzonderingen hierboven, schema `0 3 * * *`, bewaren 7 dagen en 4 weken.
4. Twee hooks op het plan: bij succes de eigenaar aanpassen en `status=up` naar Uptime Kuma sturen, bij een fout `status=down`.

### Terugzetten
In Backrest: plan openen → snapshot kiezen → map of bestand selecteren → **Restore to path**, bijvoorbeeld `/tmp/restore`. Daarna de bestanden met `docker cp` naar de juiste plaats kopiëren, of een volume vervangen terwijl de dienst gestopt is.

Volledige ramp (VPS weg): nieuwe server opzetten zoals hierboven, de repository clonen, Backrest starten, de restic-repository van mijn pc terug naar `/srv/backups/restic` kopiëren, en die repository met hetzelfde wachtwoord toevoegen in Backrest. Daarna alles terugzetten en de diensten starten.

### Getest
Op 14/12/2026 heb ik de map van het volume `music_music-data` uit de nachtelijke snapshot teruggezet naar `/tmp/restore-test`. Het bestand `spotify-token.json` was aanwezig, en `cmp` toonde dat het identiek was aan het origineel. Daarna heb ik de testmap verwijderd.
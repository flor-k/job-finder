# Buscador de trabajo personal

Cada hora busca ofertas nuevas de **administración, operaciones y automatización / mejora de procesos**, full-time,
que sean **100% remotas de alcance internacional y abiertas a personas en LATAM**.
Descarta las híbridas, las presenciales, las remotas limitadas a un solo país (incluida Argentina) y las que no podés aplicar
(senior, solo EE.UU./Europa, part-time, 5+ años, etc.), les pone un puntaje según tu perfil,
te avisa por **Telegram y/o e-mail** y publica todo en una **página web** donde marcás cada oferta como aplicada o descartada.

Corre gratis en GitHub (GitHub Actions + GitHub Pages). No necesitás tener la compu prendida.

## Cómo funciona

```
cada hora (GitHub Actions)
  └─ main.py
       ├─ jobfinder/sources.py   baja ofertas de Get on Board, Remote OK, We Work Remotely, Himalayas, Jobicy, Remotive
       ├─ jobfinder/filters.py   descarta las que no aplican y calcula el puntaje (reglas en config.yaml)
       ├─ jobfinder/notify.py    avisa las nuevas por Telegram y/o e-mail
       └─ jobfinder/render.py    genera docs/index.html (tu página)
  └─ guarda data/ y docs/ en el repo
```

## Puesta en marcha (una sola vez, ~20 minutos)

### 1. Crear el repositorio
1. En GitHub: **New repository** → nombre `job-finder` → **Public** (GitHub Pages gratis requiere repo público; los secretos no se ven).
2. **Add file → Upload files** y subí todo el contenido de esta carpeta (incluida la carpeta oculta `.github`).
   Si usás git: `git init && git add . && git commit -m "Inicio" && git branch -M main && git remote add origin https://github.com/flor-k/job-finder.git && git push -u origin main`

### 2. Notificaciones por Telegram (recomendado: llegan al instante)
1. En Telegram abrí **@BotFather** → `/newbot` → elegí nombre → te da un **token** (`123456:ABC...`).
2. Abrí tu bot nuevo y mandale cualquier mensaje (por ejemplo "hola").
3. En el navegador abrí `https://api.telegram.org/bot<TOKEN>/getUpdates` y buscá `"chat":{"id": 123456789` → ese número es tu **chat id**.

### 3. Notificaciones por e-mail (opcional)
Con Gmail necesitás una **contraseña de aplicación** (no tu contraseña normal):
cuenta de Google → Seguridad → Verificación en 2 pasos (activada) → **Contraseñas de aplicaciones** → crear una para "job-finder".

### 4. Cargar los secretos
En el repo: **Settings → Secrets and variables → Actions → New repository secret**:

| Nombre | Valor |
|---|---|
| `TELEGRAM_BOT_TOKEN` | el token de BotFather |
| `TELEGRAM_CHAT_ID` | tu chat id |
| `EMAIL_USER` | tu Gmail (opcional) |
| `EMAIL_APP_PASSWORD` | la contraseña de aplicación (opcional) |
| `EMAIL_TO` | a dónde mandar (opcional; si no, a `EMAIL_USER`) |

Podés usar uno solo de los dos canales o ambos.

### 5. Primera corrida
1. Pestaña **Actions** → si pregunta, habilitá los workflows.
2. **Buscar ofertas → Run workflow**. Tarda 1–2 minutos.
3. Abrí el log del paso "Buscar, filtrar y avisar": vas a ver cuántas ofertas trajo cada fuente y los motivos de descarte.
   La primera corrida **no avisa** (guarda lo que ya existe); desde la siguiente, solo te llegan las nuevas.

### 6. Activar la página
**Settings → Pages → Build and deployment → Deploy from a branch → `main` / `/docs` → Save**.
En un par de minutos queda en `https://flor-k.github.io/job-finder/`.

## Ajustar qué te llega

Todo está en **`config.yaml`** (editable desde GitHub con el lápiz):

- `min_score`: subilo si te llegan demasiadas, bajalo si te llegan pocas.
- `title_keywords` / `skill_keywords`: palabras que suman puntos.
- `exclude_title` / `exclude_description`: palabras que descartan una oferta.
- `require_explicit_latam`: en `false` (por defecto) también muestra las ofertas abiertas a todo el mundo ("Worldwide",
  "Anywhere"); en `true`, solo las que mencionan LATAM / Latin America / Argentina.
- `latam_locations` / `worldwide_locations` / `remote_blocked_locations`: qué ubicaciones se aceptan o descartan.
- `allow_unknown_job_type`: muchas fuentes no dicen si es full-time. En `true` las muestra marcadas "Jornada sin informar".
- `sources`: prender/apagar fuentes y cambiar las búsquedas de Get on Board.

Para ver por qué se descartó cada oferta: corré localmente `python main.py --dry-run --explain`.

## Probarlo en tu compu

```bash
pip install -r requirements.txt
python -m pytest -q                                      # tests con datos de ejemplo, sin internet
python main.py --fixtures tests/fixtures --dry-run       # corrida completa offline → build/index.html
python main.py --dry-run --explain                       # corrida real sin mandar avisos
```

## Cosas para saber

- **LinkedIn, Bumeran, ZonaJobs y Computrabajo no están**: no tienen API pública y bloquean el scraping.
  Para esas, creá alertas de empleo en cada sitio (con tus mismas palabras clave) para que te lleguen al mail.
- **Get on Board** solo aporta sus ofertas 100% remotas abiertas a varios países o sin restricción. Su tipo de jornada se lee del campo
  `modality`; si en la primera corrida ves muchas marcadas mal, revisá `GETONBOARD_MODALITY` en `jobfinder/sources.py`.
- **Remotive** se consulta cada 6 horas como máximo, porque piden no consultarlos seguido.
- Cada fuente se consulta con búsquedas de tus roles (en `config.yaml` → `sources`): Himalayas filtra por Argentina y
  full-time, Jobicy por LATAM/worldwide y palabra clave, We Work Remotely por categorías afines.
  Para sumar o sacar búsquedas, editá esas listas.
- Remote OK y Jobicy piden mencionarlos como fuente y enlazar al aviso original: la página ya lo hace ("vía …").
- GitHub puede demorar unos minutos las tareas programadas. Si pausa el workflow por inactividad, te avisa por mail y se reactiva con un clic en Actions.
- El estado "aplicada/descartada" se guarda en el navegador donde lo marcás.

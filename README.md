# TruthLens: Deepfake Image and Video Detection

Upload a photo or a short video. TruthLens finds every face, says how likely it was made or changed by a computer, and
shows which parts of the face made the network suspicious. If the evidence is weak, it says "Not certain".

![Start page](docs/screenshots/start.png)

| Check a file | Result with heatmap | Video result |
| --- | --- | --- |
| ![Check a file](docs/screenshots/check.png) | ![Result with heatmap](docs/screenshots/analysis.png) | ![Video result](docs/screenshots/video.png) |

## Features

- **Photos and videos:** up to 6 faces per photo, up to 24 frames per video.
- **Scenes:** cuts in a video are found, and every scene gets its own result. One manipulated scene in a long video is not hidden by the average.
- **Signature of the file:** reads Content Credentials (C2PA), the signed history that new cameras, Photoshop and image generators write. A broken signature is shown.
- **Heatmap:** shows which areas raise or lower the score.
- **Three answers:** likely fake, no signs found, or not certain. The limits come from validation pictures.
- **Results over time** for videos, so one bad frame does not decide.
- **Queue:** uploads wait in the database and are checked one after the other, without a second program.
- **Private files:** only the owner can open them, not even an administrator. The original is deleted after the check, everything else after 30 days.
- **Feedback, history, CSV export**, notifications, admin overview, audit log, dark theme, layouts for phone, tablet, laptop and large screens. Installable as an app, with HTTPS in the home network and a QR code.

## Machine learning results

EfficientNetV2-B0 with ImageNet start weights, trained with 9,960 face pictures from three sources. Results on 2,102
pictures that were not used for training:

| Accuracy | Fakes found | Right when it says fake | ROC AUC |
| --- | --- | --- | --- |
| 91.9% | 93.7% | 91.0% | 0.980 |

It is not equally good for every kind of picture:

| Test pictures | Number | Likely fake | Not certain | No signs found |
| --- | --- | --- | --- | --- |
| Swapped faces (OpenForensics) | 779 | 89.0% | 9.2% | 1.8% |
| Generated faces (StyleGAN2) | 178 | 93.8% | 6.2% | 0.0% |
| Edited by hand (Photoshop) | 139 | 23.7% | 74.1% | 2.2% |
| Real faces in photos | 842 | 1.8% | 8.9% | 89.3% |
| Real portraits | 164 | 5.5% | 76.8% | 17.7% |

**Three training steps, always the same test pictures.** Share of pictures that get more than 50% for fake. The app asks the networks of step 2 and step 3 and takes the average:

| Test pictures | Step 1: one source | Step 2: three sources, random zoom | Step 3: own edits, 320 pixels | **App: 2 and 3 together** |
| --- | --- | --- | --- | --- |
| Swapped faces, should be 100% | 95% | 95% | 94% | **96%** |
| Generated faces, should be 100% | 55% | 99% | 100% | **100%** |
| Photoshop edits, should be 100% | 50% | 65% | 78% | **76%** |
| Real faces in photos, should be 0% | 5% | 5% | 12% | **5%** |
| Real portraits, should be 0% | 63% | 46% | 34% | **36%** |

The first model had a validation AUC of 0.99, but only on pictures of its own kind. All its real training faces were small in the
picture, so it had learned that a large face is suspicious. More sources and a random zoom helped. For the Photoshop edits there were
only a few hundred examples, so the third step has 3,585 edits that I made with a program: eyes, nose or mouth of another person, or a face that is
moved a little and blended over itself (the idea of "self-blended images"). The pictures are also larger, because small edits disappear at 224 pixels.

The third network alone was not simply better: it called 78% of the edits fake (before: 65%), but also 12% of the real faces in
photos (before: 5%). So I compared four ways to use both networks on the **validation** pictures: only one of them, the average of their weights,
and the average of their answers. The average of the answers was the best (validation AUC 0.978, single networks 0.972 and 0.964, average of the weights 0.970). It needs twice the time for each face.

**What is still weak.** 24% of the Photoshop edits are called "likely fake" (version 1: 14%). 5% of the real portraits are
wrongly called fake, and for 77% the app answers "Not certain" (version 1: 93%).

**Be honest about this:** new image generators leave other traces and were not tested. "No signs found" never means that a
picture is real. Do not use the result as proof against a person.

## Technology

| Part | Used |
| --- | --- |
| Frontend | React 19, TypeScript, Tailwind CSS, TanStack Query, Vite |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Database | PostgreSQL 17, Redis (optional: cache and rate limits) |
| Machine learning | TensorFlow and Keras (training), ONNX Runtime (prediction), OpenCV |
| File signature | c2pa-python, the official library for Content Credentials |
| Face finder | BlazeFace (Google, Apache 2.0), converted to ONNX |
| Testing | Pytest with a real PostgreSQL, Vitest, Playwright |
| Delivery | Docker, Docker Compose, GitHub Actions |

## Architecture

```mermaid
flowchart LR
  B[React] -->|upload| A[FastAPI route]
  A -->|waiting row| D[(PostgreSQL)]
  W[Worker thread] -->|takes the oldest row| D
  W --> V[Open the file: scenes, C2PA signature]
  V --> F[BlazeFace: find faces]
  F --> E[Two EfficientNetV2 networks: score and heatmap]
  E -->|probability, verdict, small pictures| D
  D --> A
  A --> B
```

The upload returns at once. A thread of the same program takes waiting rows with `FOR UPDATE SKIP LOCKED`, so two threads
never check the same file. The page asks for the result until it is ready.

## Database

```mermaid
erDiagram
  USERS ||--o{ ANALYSES : uploads
  ANALYSES ||--o{ FACES : contains
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ REFRESH_TOKENS : has
  USERS ||--o{ AUDIT_LOGS : causes
```

## Run it

### With Docker (easiest)

```bash
cp .env.example .env
```

Fill in `JWT_SECRET`, `POSTGRES_PASSWORD` and `DEMO_PASSWORD` in `.env`, then:

```bash
docker compose up --build -d
```

```bash
docker compose exec app python -m app.cli seed
```

Open http://localhost:8000. Demo accounts: `user@example.com` and `admin@example.com`.

### On a phone, tablet or another computer

1. Connect both devices to the same Wi-Fi and open **Settings** in the app.
2. Type the IP address of the computer (Windows: `ipconfig`, Linux: `hostname -I`) and scan the QR code with the phone.
3. The phone opens `https://<IP address>:8403`. The first time it warns about the certificate, because the
   computer made it itself: choose "Advanced" and continue.

The layout changes with the screen: a bar at the bottom on phones, a menu button on tablets, a fixed menu on laptops.
"Add to Home Screen" puts the app on the phone. A real installation with an offline copy needs a trusted certificate,
so it works on `localhost` and after a deployment. A browser test opens every page in five sizes, from 360 to 1920 pixels.
If the phone finds no page, allow port 8403 in the firewall of the computer.

### Without Docker

You need Python 3.13, Node 22 and PostgreSQL. Create a database called `truthlens` and set
`DATABASE_URL` and `JWT_SECRET` in `.env`.

```bash
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
alembic upgrade head && python -m app.cli seed && uvicorn app.main:app --reload
```

In a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173.

### Environment variables

| Name | Needed | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | yes | PostgreSQL address |
| `JWT_SECRET` | yes | At least 32 random characters |
| `ENVIRONMENT` | no | `production` turns on secure cookies (needs HTTPS) |
| `REDIS_URL` | no | Without it, cache and limits stay in memory |
| `DEMO_PASSWORD` | no | Password for the demo accounts |

## Tests

```bash
cd backend && pytest
```

```bash
cd frontend && npm test
```

```bash
cd frontend && BASE_URL=http://localhost:8000 DEMO_PASSWORD=your-demo-password npm run e2e
```

`pytest` needs a PostgreSQL server at `postgres:postgres@localhost:5432` (or set
`TEST_DATABASE_URL`). See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for the last results.

## API

Interactive documentation is at `/api/docs`. Main routes (all start with `/api/v1`):

| Method and path | What |
| --- | --- |
| `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | Sessions |
| `POST /analyses` | Upload a photo or video |
| `GET /analyses`, `GET, DELETE /analyses/{id}` | History and result |
| `PUT /analyses/{id}/feedback` | Say if the result is right |
| `GET /analyses/{id}/preview`, `GET /faces/{id}/crop`, `GET /faces/{id}/heatmap` | Pictures of the owner |
| `GET /analyses/export.csv` | History as a file |
| `GET /dashboard`, `GET /model-card` | Totals and test results |
| `GET /admin/overview` | Numbers for the administrator, no files |
| `/admin/users`, `/admin/audit` | Administration |

## Train the model again

The trained model is in `backend/app/ml/artifacts`. To train again, install `backend/ml/requirements.txt` and get the three
data sets named in `backend/ml/prepare_data.py`. Then run in `backend/`:

```bash
python -m ml.prepare_data <openforensics> <stylegan2> <portraits real> <portraits edited>
```

```bash
python -m ml.train first
```

```bash
python -m ml.export second && python -m ml.evaluate first
```

```bash
python -m ml.train second
```

```bash
python -m ml.export second && python -m ml.evaluate second
```

```bash
python -m ml.make_edits
```

```bash
python -m ml.train third
```

```bash
python -m ml.export third && python -m ml.evaluate third
```

```bash
python -m ml.evaluate
```

## Deploy and publish

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/GITHUB.md](docs/GITHUB.md). More about the
decisions is in [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## License

MIT for the code. The training pictures (OpenForensics, StyleGAN2 faces, CIPLAB Real and Fake Face Detection) are for research and are not part of this repository. BlazeFace and EfficientNetV2: Google, Apache 2.0. The demo faces were made by StyleGAN2; the astronaut photo is from NASA (public domain).

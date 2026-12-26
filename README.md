# Human Behaviour Analysis: using Wireless Mobile Communication

A phone in the pocket recognizes sitting, walking, stairs, running and falls, also without a connection. After a fall it asks "Are you fine?", and
without an answer the family gets an alarm. The motion goes over the mobile network to the server, which learns what a
usual day of this person looks like, and tells them and their family when a day is different: much less motion, a long
time without any, or walking around at night. When the connection breaks, the motion waits on the phone and nothing gets lost.

![A day with something unusual, seen by the family](docs/screenshots/days.png)

| Start page with three real minutes | Measuring | What the server recognized |
| --- | --- | --- |
| ![Start page with three real minutes](docs/screenshots/start.png) | ![Measuring](docs/screenshots/measure.png) | ![What the server recognized](docs/screenshots/result.png) |

## Features

- **Live measurement:** the browser of a phone reads the motion sensor and a network on the phone shows after three seconds what the person is doing.
- **Fall alarm:** a second network on the phone finds falls. Without an answer in 30 seconds the family gets an alarm on every page, and one of them can say "I take care of it".
- **The alarm survives a bad connection:** it is sent again until the server confirms it, and it still exists only once.
- **Bad connections are no problem:** every sample stays on the phone until the server has confirmed it. A button cuts the connection to try it.
- **The rhythm of four weeks:** every day is a strip of 24 hours, so habits can be seen at once.
- **Compared with yourself:** the usual minutes for each hour come from the last 28 days of the same person.
- **Notes about unusual days:** much less or more motion, a long time without motion, motion at night.
- **Sharing:** only the owner can give access, and both can end it at any time.
- **Pocket screen:** a dark screen that ignores touches while the phone is in the pocket.
- **Example without a phone:** three minutes of a real person go the same way through the app.
- **Privacy:** no place, no sound, no picture. The motion is deleted after it was recognized.
- Roles for users and administrators, audit log, notifications, dark theme, mobile layout.

## Machine learning results

**1. Which activity is it?** A small network in Keras (three Conv1D layers and a bidirectional GRU, 74,820 weights) gets windows of
2.56 seconds with acceleration and rotation. It learned from 16 people of the MotionSense data. The test uses 5 other people:

| | Right | Macro F1 |
| --- | --- | --- |
| **Network** | **95.2%** of 4,698 windows | **0.94** |
| The same, phone turned in any direction | 95.2% | 0.94 |
| Random forest with calculated values | 90.0% | 0.88 |

Most mistakes are between walking and stairs: 12% of the walking windows are called stairs. The app uses the mean of two
windows and removes changes that are shorter than five seconds.

**2. How much mobile data is needed?** (`bench/link.py`)

| Samples per second | Bytes per number | Data in one hour | Right |
| --- | --- | --- | --- |
| 50 | 2 | 2.16 MB | 94.7% |
| 25 | 2 | 1.08 MB | 95.2% |
| **25** (used) | 1 | 0.54 MB | 95.3% |
| 12.5 | 1 | 0.27 MB | 93.5% |
| 6.25 | 1 | 0.14 MB | 77.3% |
| 3.125 | 1 | 0.07 MB | 64.5% |

One byte for each number is enough. Below 12 samples per second the steps are not visible any more.

**3. What arrives over a bad network?** Half an hour with calculated losses. The same idea as in the app, compared with a phone that sends every packet
only once:

| Lost on the way | This app | Sent once | Extra data |
| --- | --- | --- | --- |
| 0% | 100.0% | 100.0% | 0% |
| 10% | 100.0% | 89.7% | 26% |
| 30% | 100.0% | 70.0% | 92% |
| 50% | 99.9% | 50.2% | 280% |
| 10%, and 5 minutes in a tunnel | 100.0% | 74.0% | 18% |

At 50% loss the last samples were still on the way when the half hour ended.

**4. Does it notice a fall?** A simple rule finds every hit above 1.6 g. A small Conv1D network (31,777 weights) looks at the four seconds around
it. It learned from MobiFall (24 people fell on a mattress in four ways) and MotionSense. Every person was tested by a network that did not know this person:

| | Network | Simple rule: a hit, no motion, another angle |
| --- | --- | --- |
| Falls that were found (288) | 97.9% | 97.2% |
| False alarms: sitting down on a chair, 54 times | 6 | 6 |
| False alarms: getting into or out of a car, 108 times | 8 | 30 |
| False alarms: stairs, 108 times | 0 | 0 |
| False alarms: running or jumping for 30 seconds, 54 times | 0 | 0 |
| False alarms in 7.8 hours of normal motion | 1 | 3 |

These people were healthy, most of them under 40, and fell on purpose. Real falls of old people look different, so the real result will be lower.
The question "Are you fine?" is there because of the false alarms.

**The rules for unusual days are statistics, not machine learning:** more than two standard deviations away from the usual days of the
same person. There is no public data with labels for "unusual day", so I cannot give an accuracy for them.

## Technology

| Part | Used |
| --- | --- |
| Frontend | React 19, TypeScript, Tailwind CSS, TanStack Query, Vite |
| Backend | Python 3.13, Flask, SQLAlchemy 2, Alembic, Pydantic |
| Database | MySQL 8.4 |
| Machine learning | TensorFlow and Keras (training), ONNX Runtime on the server, ONNX Runtime Web (WebAssembly) on the phone, scikit-learn, NumPy, Pandas |
| Phone | Web page with the DeviceMotion API and Wake Lock, own packet format with numbered samples |
| Testing | Pytest with a real MySQL, Vitest, Playwright |
| Delivery | Docker, Docker Compose, GitHub Actions |

## Architecture

```mermaid
flowchart LR
  P[Phone: motion sensor] -->|60 events per second| S[Sampler: 25 samples per second]
  S --> R[recognizer.ts: activity and fall networks]
  R -->|fall, no answer in 30 s| X[alarms.py]
  X --> F
  S --> L[Link: keeps everything that is not confirmed]
  L <-->|packets of 2 s, confirmed number| A[Flask: stream.py]
  A --> N[Activity network, ONNX]
  N --> G[Segments: walking 9:02 to 9:19]
  G --> D[(MySQL)]
  D --> B[behaviour.py: usual day, unusual day]
  B -->|notification| F[Person and family]
```

The phone shows the activity and finds falls itself, because both must work without a connection. The server runs the same activity network again for
the saved days, so it does not have to trust the phone. Only segments are saved, for example "walking from 9:02 to 9:19", and the last three seconds of
motion that the next window still needs.

## Database

```mermaid
erDiagram
  USERS ||--o{ RECORDINGS : measures
  RECORDINGS |o--o{ SEGMENTS : contains
  USERS ||--o{ SEGMENTS : has
  USERS ||--o{ SHARES : "gives and receives"
  USERS ||--o{ FINDINGS : has
  USERS ||--o{ ALARMS : sends
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ REFRESH_TOKENS : has
  USERS ||--o{ AUDIT_LOGS : causes
```

## Run it

### With Docker (easiest)

```bash
cp .env.example .env
```

Fill in `JWT_SECRET`, `MYSQL_PASSWORD` and `DEMO_PASSWORD` in `.env`, then:

```bash
docker compose up --build -d
```

```bash
docker compose exec app python -m app.cli seed
```

Open http://localhost:8000. Demo accounts: `user@example.com` and `family@example.com` and `admin@example.com`.

### On a phone, tablet or another computer

1. Connect both devices to the same Wi-Fi and open **Settings** in the app.
2. Type the IP address of the computer (Windows: `ipconfig`, Linux: `hostname -I`) and scan the QR code with the phone.
3. The phone opens `https://<IP address>:8412`. The first time it warns about the certificate, because the
   computer made it itself: choose "Advanced" and continue.

The layout changes with the screen: a bar at the bottom on phones, a menu button on tablets, a fixed menu on laptops.
"Add to Home Screen" puts the app on the phone. A real installation with an offline copy needs a trusted certificate,
so it works on `localhost` and after a deployment. A browser test opens every page in five sizes, from 360 to 1920 pixels.
If the phone finds no page, allow port 8412 in the firewall of the computer.

### Without Docker

You need Python 3.13, Node 22 and MySQL 8. Create a database called `behaviour` and set
`DATABASE_URL` and `JWT_SECRET` in `.env`.

```bash
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
alembic upgrade head && python -m app.cli seed && flask --app app.main run --port 8000 --debug
```

In a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173.

### Environment variables

| Name | Needed | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | yes | MySQL address |
| `JWT_SECRET` | yes | At least 32 random characters |
| `ENVIRONMENT` | no | `production` turns on secure cookies (needs HTTPS) |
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

`pytest` needs a MySQL server at `root:mysql@127.0.0.1:3306` (or set
`TEST_DATABASE_URL`). See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for the last results.

## API

Main routes (all start with `/api/v1`):

| Method and path | What |
| --- | --- |
| `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | Sessions |
| `POST /recordings` | Start a measurement |
| `POST /recordings/{id}/packets?first=` | Samples as bytes. The answer is the number of samples that arrived without a gap |
| `GET /recordings/{id}` | Activities and packets of one measurement |
| `GET /recordings/example` | Three minutes of a test person |
| `GET /day?person=&day=` | One day: activities, minutes for each hour, what is usual and unusual |
| `GET /days?person=&count=` | Many days as strips |
| `GET /link` | Packets and data of the last measurements |
| `GET /shares`, `POST /shares`, `DELETE /shares/{id}` | Who sees whose days |
| `PUT /alarms/{id}` | A fall. The phone chooses the id, so sending it twice is harmless |
| `GET /alarms`, `POST /alarms/{id}/take` | Open alarms of people who share with me, and "I take care of it" |
| `GET /model-card` | Results of the network and the connection |
| `/admin/users`, `/admin/audit` | Administration |

## Train the model again

The trained model and the results are in `backend/app`. To make them again, download
[motion-sense](https://github.com/mmalekzadeh/motion-sense), unpack `data/A_DeviceMotion_data.zip`, install `tensorflow`, `tf2onnx`, `scikit-learn` and `pandas`, and run in `backend/`:

```bash
python -m ml.train_activity <motion-sense>/data
```

```bash
python -m ml.train_falls <MobiFall v2> <motion-sense>/data
```

```bash
python -m bench.link <motion-sense>/data
```

```bash
python -m ml.make_example <motion-sense>/data
```

## Try it with a real phone

Browsers give the motion sensor only to pages with HTTPS or on `localhost`. There are three ways:

- **In the same Wi-Fi:** use the QR code in **Settings**, it opens the HTTPS address of your computer.
- **After deployment:** open the HTTPS address on the phone.
- **Android with a USB cable:** switch on USB debugging and forward the port. Then the phone finds your computer under its own
  `http://localhost:8000`:

```bash
adb reverse tcp:8000 tcp:8000
```

I tested the measurement in a browser that got recorded motion and a calculated fall as sensor events, not with a real phone in a pocket.

## Deploy and publish

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/GITHUB.md](docs/GITHUB.md). More about the
decisions is in [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## License

MIT. The network was trained with MotionSense by Mohammad Malekzadeh, Richard G. Clegg, Andrea Cavallaro and Hamed Haddadi (MIT License). `backend/app/data/example.bin`
is made from recordings of test person 14 of this data. The people and days in the demo data are invented.
The fall network was trained with MobiFall v2 by George Vavoulas, Matthew Pediaditis, Charikleia Chatzaki, Emmanouil Spanakis and Manolis Tsiknakis (Hellenic Mediterranean
University). The data was made for research and is not part of this repository.

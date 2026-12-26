# Development progress

| Phase | Status |
| --- | --- |
| 1 Planning and architecture | Done |
| 2 Frontend | Done |
| 3 Backend | Done |
| 4 Database | Done |
| 5 Machine learning | Done |
| 6 Security and performance | Done |
| 7 Testing | Done |
| 8 Docker | Done. Online deployment: **not done**, needs your hosting account |
| 9 Documentation | Done. Publishing: `docs/GITHUB.md` |
| 10 Resume and interview | Done |

## Last test run

| Tests | Result |
| --- | --- |
| Backend (Pytest, MySQL 8.4) | 48 passed |
| Frontend (Vitest) | 22 passed |
| Browser (Playwright, against the Docker container) | 6 passed |
| Docker image | builds, container is healthy, migrations and seed work |

## Version 2: weak points and what was done

| Weak point | Change | Result |
| --- | --- | --- |
| It did not notice falls | Second network, trained with 288 recorded falls of 24 people | 97.9% found, 15 false alarms (simple rule 97.2% and 39) |
| Nothing was recognized without a connection | Both networks run on the phone with ONNX Runtime Web | browser test: a fall while offline reaches the family later |
| The family only got a note in a list | Alarm on every page, one person can take it | tested, also with lost answers |
| Only a website for a laptop | Layouts for phone, tablet and large screens, installable app, HTTPS in the home network with QR code (needed for the sensor) | every page tested in five sizes |

## Known limits

- No password reset by email (needs a mail provider).
- Not tested with a real phone in a pocket. The browser test sends recorded motion as sensor events.
- A web page can only measure while the screen is on. For whole days a native app that runs in the background would be needed.
- It is not a medical device. The fall network learned from healthy people who fell on a mattress on purpose, so it can miss real falls, and it calls some hard sit-downs a fall.
- The family sees an alarm while the app is open. For a sleeping phone Web Push or an SMS service would be needed.
- All training people are 18 to 46 years old and had the phone in the front pocket. Older people walk differently, so the network has to be tested with them first.
- Cycling, driving and lying are not known. The network gives one of its four answers.
- The rules for unusual days were tested with invented days only.
- All days are shown in the time zone of the last measurement, so after a long journey older days move.
- The GitHub Actions workflow had not run on GitHub yet when this was written. The linter, the tests and the Docker build were run by hand.

## Next step

Publish to GitHub and deploy (see `docs/GITHUB.md` and `docs/DEPLOYMENT.md`).

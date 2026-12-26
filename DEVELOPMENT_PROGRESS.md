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
| Backend (Pytest, PostgreSQL 17) | 44 passed |
| Frontend (Vitest) | 14 passed |
| Browser (Playwright, against the Docker container) | 5 passed |
| Docker image | builds, container is healthy, migrations and seed work |

## Version 2: weak points and what was done

| Weak point | Change | Result |
| --- | --- | --- |
| Few Photoshop edits found | Second network with 3,585 own edits and 320 pixels, average of both networks | called "likely fake" 14% to 24%, more than 50% for fake 65% to 76% |
| Nearly all real portraits got "not certain" | The same step, real portraits count more | not certain 93% to 77%, wrongly fake 5% to 5% |
| Accuracy on all test pictures | as above | 90.3% to 91.9%, ROC AUC 0.974 to 0.980 |
| The average of a video could hide one manipulated scene | Scene detection with color histograms, result for each scene | test with a video of several scenes |
| Only simple file information | Content Credentials (C2PA) with check of the signature, SHA-256 of the file | tests with signed and changed files |
| Only a website for a laptop | Layouts for phone, tablet and large screens, installable app, HTTPS in the home network with QR code | every page tested in five sizes |

## Known limits

- No password reset by email (needs a mail provider).
- Real close-up portraits often get "Not certain".
- Edits by hand are still hard to find, see the table on the model page.
- A slow fade between two scenes is not found as a cut.
- Not tested with pictures of the newest generators.
- Faces that are very small, turned away or covered are often not found or not certain.
- Only the picture is checked, not the sound of a video.
- Strong compression makes the result worse. The numbers are on the model page.
- One worker thread: many large videos at the same time have to wait.
- The GitHub Actions workflow had not run on GitHub yet when this was written. The linter, the tests and the Docker build were run by hand.

## Next step

Publish to GitHub and deploy (see `docs/GITHUB.md` and `docs/DEPLOYMENT.md`).

# Project plan

**Problem.** Faces in pictures and videos can be swapped or invented, and people cannot see it. Many online detectors give one number without any reason.

**Solution.** A detector that shows where it looked, admits when it is not certain, and publishes its own weak points.

**Users.** People who want to check a file, and an administrator who watches the system but cannot open files.

## Functional requirements

1. Check photos and short videos with one or more faces.
2. Show a probability, a verdict and a heatmap for each face.
3. Keep files private and delete them automatically.
4. Show honest test results in the app.

## Non-functional requirements

- The upload answers at once, the check runs in the background.
- A broken or dangerous file never stops the server.
- No answer when the model is not certain enough.
- Security: Argon2 password hashes, short access tokens, rotating refresh cookies, rate limits, audit log. Data of other users answers 404.

## Three answers instead of two

On the validation pictures I looked for the limits where the answer is right in 97% of the cases. A real picture that is called fake can hurt a
person, so there is a second rule: at most 7% of the real pictures of each source may be called fake. That gives "likely fake"
from 84% and "no signs found" up to 23%. In between the app does not decide.

## A video is as suspicious as its worst scene

In version 1 the average of the whole video decided. If only 10 seconds of a news video are manipulated, the average hides them. Now the colors of
neighbouring frames are compared (histograms). A large change is a cut. Each scene has its own average, and the highest one decides. Inside a scene the average stays,
so one blurred frame does not raise an alarm.

## Signature and network answer different questions

The C2PA signature says who made the file and if it was changed after that. This is cryptography, not a guess. But most files have no signature, and a missing one says nothing. So the
network always runs, and the signature is shown beside it.

## Heatmap from the last layer

The score is the average of a 10 x 10 map. So the map itself shows exactly how much each area adds. No extra method
like Grad-CAM is needed.

## Temperature scaling

Networks are often too sure. Dividing the score by one number (1.123) makes 80% mean roughly 80%.

## The database is the queue

One table with a status is enough for this size. Nothing is lost when the server restarts, and there is no extra
program to explain or to run.

## Folder structure

```
backend/
  app/ml/         faces.py (find and cut faces), detector.py (score, limits, heatmap)
  app/services/   analyzer.py (queue and result), media.py (open files safely, scenes, signature)
  ml/             data preparation, own edits, training, export, evaluation
  app/api/        routes: check input and owner, call services
  app/db/         tables and database session
  app/core/       settings, security, errors, cache, logging
  alembic/        database migrations
  tests/
frontend/src/     pages, components, lib, test
frontend/e2e/     browser test
```

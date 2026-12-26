# Resume and interview preparation

Read the code before you use this. If you cannot explain a line below in your own words, look at
the file that is named next to it.

## Resume entry

**TruthLens: Deepfake Image and Video Detection** | Python, FastAPI, React, TypeScript, PostgreSQL, TensorFlow/Keras, OpenCV, ONNX Runtime, Docker

- Built a deepfake detector for photos and videos (FastAPI, React, PostgreSQL) that gives a probability, a heatmap and a "not certain" answer for each face, covered by 63 automated tests.
- Fine-tuned EfficientNetV2 with Keras on 9,960 faces from three sources and reached a ROC AUC of 0.98 on 2,102 test pictures, with calibrated probabilities.
- Found that a first model with 0.99 validation AUC recognised only 3% of StyleGAN2 faces because it had learned the face size, and raised this to 94% (with 5% false alarms on real portraits) with more varied data and random zoom.

## 60-second explanation

"TruthLens checks if a face in a photo or video was made or changed by a computer. The server finds the scenes and the faces, two
fine-tuned EfficientNetV2 networks give each one a probability, and a heatmap shows where they looked. If the evidence is weak, the
app says that it is not certain. The most interesting part was a mistake: my first model had a validation AUC of 0.99, but it
recognised only 3% of the faces from another generator. It had learned the size of the face and not the traces of manipulation. I added
other data and a random zoom, and now it recognises 94%. Close-up portraits are still hard, so the app often says "not certain"
there. It is a help for people and not a proof."

## Architecture in short

Upload, FastAPI route, waiting row in PostgreSQL. The worker thread in `analyzer.py` opens the file (`media.py`), finds faces
(`faces.py`), asks both networks (`detector.py`) and saves small pictures, probability and verdict.

## 20 questions and answers

1. **What is transfer learning?** I start with a network that already knows edges and textures from ImageNet and train only the later blocks with my pictures.
2. **Why EfficientNetV2-B0?** It is small enough for a normal CPU and accurate. A larger network would make videos slow.
3. **How does the heatmap work?** The last feature map is weighted with the weights of the final layer (class activation map). Its average is the score.
4. **Why was 0.99 misleading?** Training and test pictures came from the same source and shared the same hint: the size of the face. On another source the hint was wrong. That is called shortcut learning.
5. **How did you find this?** I tested with real portraits from another source and compared small and large crops of the same face.
6. **How did you stop duplicates between training and test?** Pictures with almost the same dHash are in one group, and a group is never split.
7. **What is temperature scaling?** The score is divided by one number that is found on validation pictures. The order stays the same, but the probabilities become more honest.
8. **How does a video get one result?** Cuts divide it into scenes. In each scene I take the highest face of every frame and then the average. The most suspicious scene decides.
9. **How do you find a cut?** I compare the color histograms of neighbouring frames. If the correlation is below 0.6, a new scene starts.
10. **What is C2PA?** A standard for signed file history. The camera or program signs a list of what happened with a private key. If somebody changes the file later, the hash does not fit any more.
11. **What are self-blended images?** A real face is changed a little in size and color and put back over itself. The edge looks like the edge of a face swap, so the network learns the trace and not a special program.
12. **Why two networks?** One sees the face with 224 pixels and is good for swapped faces, the other one sees 320 pixels and learned from more small edits. They make different mistakes, so the average is better than each of them. I chose this with the validation pictures.
13. **Why a queue in PostgreSQL?** `FOR UPDATE SKIP LOCKED` gives each waiting row to one worker only. It needs no extra service and survives a restart.
14. **How do you handle dangerous uploads?** Limits for size and pixels, the type is checked by opening the file and not by its name, and the picture is saved again as a new JPEG.
15. **Can an administrator see the pictures?** No. The query filters by the owner. A test checks that the administrator gets 404.
16. **Can I use it as proof in court?** No. It is wrong for a part of the pictures and was not tested with new generators.
17. **What would you measure in production?** The share of "not certain", the feedback of users, and the results on a new test set with pictures of new generators.
18. **How does login work?** The server checks the Argon2 hash and returns a short access token (JWT) that stays in memory, plus a refresh token in an HttpOnly cookie. JavaScript cannot read that cookie, so an XSS bug cannot steal it (`api/auth.py`).
19. **What is refresh token rotation?** Every use returns a new refresh token, and the old one ends 30 seconds later. The 30 seconds are needed because a page can be reloaded before the new cookie arrives. Without them, a fast double reload signed the user out, which I found while testing.
20. **How do you stop a user from reading data of others?** Every query filters by owner. A foreign ID gives 404, not 403, so nobody learns that it exists. There are tests for this.

## Questions about devices

- **How does the app work on different devices?** One React app with responsive Tailwind classes. Phones get a bar at the bottom, tablets a menu button, laptops a fixed menu. `frontend/e2e/devices.spec.ts` opens every page in five sizes and fails when something is too wide.
- **What makes it installable?** A manifest with name and icons, and a service worker (`frontend/public/sw.js`) that keeps the files of the app. It never saves answers of the API, because they can hold personal data.
- **Why is there a Caddy container?** Browsers give the camera, the sensors and the service worker only to HTTPS or `localhost`. Caddy makes a certificate for the home network and passes the requests to the app.

## Challenges and solutions

| Challenge | Solution |
| --- | --- |
| Only a few hundred examples of edits by hand | Own edits made with a program from training faces, and larger pictures |
| The new network found more edits but was worse for normal photos | Keep both networks and take the average of their answers, chosen on the validation pictures |
| The first model learned the size of the face | Portraits, generated faces and random zoom in a second training step |
| The same picture was in the data more than once | Groups with dHash before the split |
| Probabilities were too close to 0 and 1 | Temperature scaling and two limits from the validation pictures |
| The converted model listed constants as inputs | Remove them from the ONNX graph and compare the results with Keras |

## Possible improvements

- Train one small network that imitates the average of both (distillation). It would be twice as fast.
- Collect pictures of current generators and measure them separately.
- Look at the change between video frames, not only at single frames.
- Check the sound of a video.

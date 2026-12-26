# Resume and interview preparation

Read the code before you use this. If you cannot explain a line below in your own words, look at
the file that is named next to it.

## Resume entry

**Human Behaviour Analysis: using Wireless Mobile Communication** | Python, Flask, React, TypeScript, MySQL, TensorFlow/Keras, ONNX, DeviceMotion API, Docker

- Built a human activity recognition system that streams smartphone motion over mobile networks and classifies it with a Keras Conv1D and GRU network, reaching 95.2% accuracy on 5 people not seen in training (90.0% for a random forest), for any phone orientation.
- Designed a compact packet protocol with cumulative acknowledgements that lost no data at 30% simulated packet loss (sending once: 30% lost) and cut mobile data by 75% to 0.54 MB per hour without losing accuracy.
- Developed a Flask, React and MySQL application that learns each person's usual day, reports unusual behaviour to family members with their consent, and is covered by 76 automated tests.
- Trained a fall detector on 288 recorded falls of 24 people that finds 97.9% with 15 false alarms (rule: 39), and ran it in the browser with ONNX Runtime Web so that alarms work offline.

## 60-second explanation

"This project finds out how the day of a person goes, only with the phone in the pocket. The web page reads the motion sensor and sends 25
samples per second over the mobile network. A neural network recognizes sitting, walking, stairs and running, with 95.2% accuracy for people it has never seen.
Mobile connections break, so every sample has a number and stays on the phone until the server has confirmed it. I also measured how much
data is really needed: one hour takes about half a megabyte. From the activities the app learns the usual day of this person. When
a day is very different, for example hardly any motion, it tells the person and the family members who were allowed to see it. A second network on
the phone finds falls without a connection and starts an alarm when the person does not answer. Next
I would build a native app, because a web page can only measure while the screen is on."

## Architecture in short

`motion.ts` makes 25 regular samples per second out of the sensor events, and `link.ts` keeps them until they are confirmed. On the server `stream.py`
puts the packets together, asks the network and saves segments. `behaviour.py` compares a day with the last 28 days.

## 20 questions and answers

1. **What happens when the connection breaks?** The samples wait in the memory of the page. With the next connection they are sent in packets of up to 20 seconds. The start time and the sample number give the right time for each one.
2. **What if the answer gets lost, but the packet arrived?** The phone sends the same samples again. The server sees that it already has the first ones and skips them. A test loses 40% of the requests and 30% of the answers and gets exactly the same segments.
3. **Why not WebSockets?** Requests every two seconds are enough and work through every proxy. With WebSockets I would still need the numbers, because a socket also breaks.
4. **What does the network see?** 64 samples (2.56 seconds) with three values for the acceleration and three for the rotation. The Conv1D layers find short patterns like a step, the GRU looks at their order.
5. **Why split by person?** With a random split, windows of the same walk would be in both parts. The result would be higher, but wrong for new people.
6. **How do you handle different phone positions?** Random rotations in training. The rotation matrix comes from a QR decomposition of random numbers, so all directions have the same chance.
7. **Why is the random forest worse?** It gets 46 calculated values, for example mean and frequencies, and has 90.0%. Mostly it mixes walking and stairs, because the order of the motion is lost.
8. **Why 25 samples per second?** I measured it. With 50 it is not better, with 6 the accuracy falls to 77%. A step has about two beats per second, but the hit of the foot is much shorter.
9. **How do you save numbers in one byte?** Acceleration in steps of 0.05 g, rotation in steps of 0.1 rad/s. That covers up to 6.4 g and 12.8 rad/s.
10. **The sensor sends 60 or 100 events per second. How do you get 25?** `Sampler` collects all events of 40 milliseconds and takes the mean. After a silence of more than a second it starts a new recording.
11. **How do you find unusual days?** Mean and standard deviation of the minutes in motion until this hour, over the last 28 days of the same person. More than two standard deviations away is unusual.
12. **Why no machine learning for that?** There are no labelled unusual days, and a family has to understand the note. "7 minutes, on other days 67" is clear.
13. **A bug you found with a test?** India is 5 hours and 30 minutes away from UTC. I cut the hours in UTC, so 8:45 was counted in the wrong hour. A test with this time zone showed it.
14. **How do you protect the data?** Only the owner can share, other people get "not found". The motion is deleted after the prediction. Each request checks the owner in the database.
15. **How does the fall detection work without internet?** The browser runs the ONNX file with WebAssembly. The page keeps the last four seconds, and a hit above 1.6 g starts the network.
16. **How do you handle false alarms?** The app asks for 30 seconds. One touch ends it, and the family hears nothing.
17. **Two packets arrive at the same time. What happens?** The recording row is locked with `SELECT ... FOR UPDATE`, so the second packet waits.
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
| A failed request does not say if the server got the data | Every sample has a number and the server answers how many it has. Sending twice is harmless |
| Everybody carries the phone in another direction, and Android and iPhone use opposite signs | Random rotations and random signs in training, plus the length of the vectors as extra input |
| Single wrong answers cut a walk into many pieces | Mean of two windows, and a change shorter than five seconds is removed |
| A person at a desk got an alarm for "no movement" every day | The limit grows with the usual days of the same person |
| Browsers give sensor data only on HTTPS and only when the person allows it | A clear message, an example with real motion, and `adb reverse` for a test on Android |

## Possible improvements

- A native Android app that measures in the background and saves the samples on the phone.
- Test and train with older people.
- Send alarms with Web Push or SMS, so that they arrive when the app is closed.
- Test the fall network with recorded falls of older people.

# Project plan

**Problem.** Older people who live alone often do not say when something is wrong. A camera at home is too much, and a watch has to be bought and charged. But almost everybody already carries a phone.

**Solution.** The phone sends its motion over the mobile network. A neural network recognizes the activity, and simple statistics compare the day with the usual days of the same person. Family members see it when the person allows it.

**Users.** A person who wants to know their own habits, family members who may see the days, and an administrator who manages accounts.

## Functional requirements

1. Recognize sitting or standing, walking, stairs and running from the motion of a phone.
2. Lose no sample when the connection breaks.
3. Show the days of the last weeks and what is usual for each hour.
4. Tell the person and the family about unusual days, each kind only once a day.
5. Give access only when the owner allows it.
6. Find a fall on the phone and tell the family when nobody answers, also after a bad connection.

## Non-functional requirements

- It works for people who are not in the training data and with every position of the phone in the pocket.
- Less than 1 MB of mobile data in one hour.
- The motion itself is not kept.
- The page works on a small screen.
- Security: Argon2 password hashes, short access tokens, rotating refresh cookies, rate limits, audit log. Data of other users answers 404.

## Why do the networks run on the phone and on the server?

In the first version only the server recognized the activity. A fall alarm must not depend on the connection, so now ONNX Runtime Web runs both
networks in the browser. The server still calculates the saved days itself: it cannot trust numbers from a phone, and with one byte
for each number the data is small enough (0.54 MB in one hour).

## Falls: first a rule, then a network

The network costs battery, so it only runs when a hit is stronger than 1.6 g. All 288 falls of the data have such a hit. A jogger has two hits per
second, so the network has to say no very often. Half of every training batch are falls, the other half are steps, jumps, stairs and cars.
The phone of MobiFall cannot measure more than 2 g. I cut the other data at 2 g too, otherwise the network would learn to tell two phones apart.

## An alarm is sent with PUT and an id from the phone

When the answer gets lost, the phone sends the same alarm again. With the same id nothing happens twice (idempotent).

## Numbered samples

Every sample has a number. The phone sends all samples that are not confirmed, and the server answers how many it has without a gap. This is
the idea of the acknowledgement number in TCP. TCP alone is not enough: when a request fails, the phone cannot know if the server got it.
With the numbers a packet can come twice and nothing is counted twice.

## The phone can be in the pocket in any direction

In training every window is turned in a random direction in every epoch. The network also gets the length of both vectors, which does not
change when the phone is turned. The test with turned windows gives the same accuracy.

## Sitting and standing are one group

In the pocket they differ only in the angle of the leg, and that depends on the trousers. I would have to guess, so the app says
"sitting or standing".

## Split by person

Windows of the same person look alike. If they were in the training and in the test, the accuracy would be too good. The 5 test people
are completely new to the network.

## What is unusual?

A day is compared only with the last 28 days of the same person, and only the hours that are over. The limit is two standard deviations.
Before five measured days the app says nothing, because it does not know the person yet. Somebody who works at a desk sits
longer, so the limit for "no movement" also grows with the usual days.

## Folder structure

```
backend/
  app/api/        Flask routes (recordings.py and days.py are the main ones)
  app/services/   stream.py (packets, segments), behaviour.py (usual and unusual days)
  app/ml/         signal.py (samples and windows), activity.py and falls.py (the networks)
  bench/          data use and bad connections
  ml/             training
  ../frontend/src/lib/   motion.ts (sensor), link.ts (packets), recognizer.ts (networks on the phone), alarms.ts
  app/api/        routes: check input and owner, call services
  app/db/         tables and database session
  app/core/       settings, security, errors, cache, logging
  alembic/        database migrations
  tests/
frontend/src/     pages, components, lib, test
frontend/e2e/     browser test
```

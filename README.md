# Case Buddy

A two-person BCG case practice site. One of you plays the interviewer and sees the answer keys. The other plays the candidate and sees only the prompt and the exhibits they've been handed. An interviewer-controlled timer is shared between you, and a scorecard keeps a running history.

## Use it
1. Open the site and go to **Settings**. Enter both names, then copy the invite link and send it to your buddy. Everyone who uses the same link shares the timer and history.
2. Pick a case and choose a role:
   - Interviewer: read the prompt aloud and say "open Exhibit N" when the candidate earns it.
   - Candidate: solve on paper and unlock exhibits when told.
3. After the case, the interviewer clicks **Score this run**. The candidate gives their self-scores first.

Casey cases are solo, timed and one-way, like BCG's chatbot assessment. The fit tab gives you random behavioral questions with a 2-minute STAR timer.

## One-time Firebase setup (about 5 minutes; needed for the shared timer and history)
Without it the site still works, but the timer and scores stay in each browser.
1. Go to https://console.firebase.google.com, click **Add project**, give it any name, and skip Analytics.
2. Go to **Build → Authentication → Get started**. Under **Sign-in method**, enable **Anonymous**.
3. Go to **Build → Realtime Database → Create database**. Pick any location and choose **locked mode**. Then open the **Rules** tab, paste in `database.rules.json`, and click **Publish**.
4. Go to **Project settings (gear) → Your apps → Web (</>)**. Register the app (no hosting needed) and copy the `firebaseConfig` object.
5. In `firebase-config.js`, replace `null` with that object. Then commit and push.

## Add or edit cases
Cases live in `cases/<id>.json`. Run `python3 validate.py` to check every case and rebuild `cases/index.json`. Validation checks the schema and the math, and it checks that every number used in an answer key appears in data the candidate can see.

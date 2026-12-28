# social-post

Post to X and LinkedIn from any repo. An agent prepares the draft, you read it, tap Touch ID once, and it goes out through the official APIs. macOS only.

```
/plugin install social-post@claude-skills
```

- **You approve every post.** `send` shows the exact text, media and X's price, then waits for your fingerprint. Agents cannot send, and there is no schedule.
- **Or post by hand.** `open` copies the text, shows the media in Finder and opens the site, so you post or schedule it there. No app, sign-in or API needed.
- **Nothing goes out twice.** Each site's result is recorded. If a site never confirms a post, the tool stops and asks you to look.
- **Sign-ins stay on your Mac,** sealed to the Secure Enclave.
- **You can test it first.** `check` signs in and uploads without posting; `test` posts one line and deletes it.

X charges $0.015 a post, or $0.20 with a link (December 2026). LinkedIn charges nothing.

LinkedIn's API terms forbid using the APIs "to automate posting". Read them and decide whether a tool where you approve each post is fine for you.

It needs macOS with Touch ID, Python 3.9 or later and the Xcode command line tools. Setup and use: [SKILL.md](skills/social-post/SKILL.md).

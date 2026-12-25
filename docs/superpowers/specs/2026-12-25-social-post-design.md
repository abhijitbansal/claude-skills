# social-post: post to X and LinkedIn after one approval

Status: approved by the owner on 2026-12-25, with LinkedIn through its API.

## Goal

From any repo, an agent prepares a post for X, LinkedIn or both. The owner reads exactly what will go out and what it costs, approves with Touch ID, and the tool posts it through the official APIs.

Must hold:

- Nothing is posted without the owner's tap, given after the exact text was on screen.
- Nothing is posted twice.
- Every part can be tested before the first real post (see Testing).

Not in this version: schedules, threads, replies, mentions, analytics, company pages, browser automation.

## How it is used

1. **Prepare (agent).** `draft` takes text for each site and optionally images with alt text, one video, or a link. It checks each site's limits, copies the media into a draft folder outside the repo, and prints a preview with the X price. It reads no secret and uses no network.
2. **Approve and post (owner, own terminal).** `send <id>` prints the final text, media and price again and asks for one tap. It refuses without a terminal.
3. **Result.** It prints both links and records them in the draft. A draft that was posted to a site is never sent to that site again.

X and LinkedIn each need their own text. The tool refuses two identical texts, so each post suits its site. A drafting command such as an existing `/linkedin-post` can hand its text to `draft`.

## Approaches

| Approach | For | Against |
|---|---|---|
| **Official APIs, approved per post (chosen)** | Allowed route on X, reliable, testable, returns the post link | X charges per post; LinkedIn sign-in every 60 days; a LinkedIn clause to weigh (below) |
| Drive the browser | No API setup | X forbids it and may suspend the account for good; LinkedIn can restrict the account; breaks when a page changes |
| Copy the text and open the site | No account setup, no terms question | The owner pastes and attaches media by hand |

The third is also the fallback for LinkedIn.

## The LinkedIn clause

LinkedIn's API Terms list "Use the Content or the APIs to automate posting on the LinkedIn Services" among the things not allowed. LinkedIn also offers a self-serve product, "Share on LinkedIn", whose purpose is to post for a member, and its help page says official APIs are permitted. No page found says whether a tool that posts one item after a person approves it counts as automating. The design stays on the careful side: a person sees, can change and approves every post; no schedule; no agent can send. The owner decides whether that is enough. If not, LinkedIn uses the fallback and X is unaffected.

## Parts

A new plugin, `plugins/social-post`, so that only people who want it install it. Python standard library only; macOS only.

- `draft.py`: the draft folder, limits and preview.
- `x_api.py`, `linkedin_api.py`: sign-in, media upload, create, delete.
- `send.py`: the terminal check, the tap, the order of calls and the record.
- `vault/`: a small Swift helper that seals tokens to the Secure Enclave, so a read needs a fingerprint. It is adapted from the owner's existing helper in a private repo, about 400 lines, with its own folder and key.
- `SKILL.md`: when to use it, how to write for each site, and that only the owner runs `send`.

Drafts and records live in `~/Library/Application Support/social-post/`, readable only by the owner.

## Rules for posting

- **Order:** upload media, wait until the site has processed it, save "sending", create the post, save the link.
- **Lost answer:** when the create call gets no answer, the post may exist. The tool never tries again by itself. On X it looks for the text in the account's latest posts. LinkedIn does not let this app list posts, so it asks the owner to look, then to run `resolve`.
- **One site fails:** the other still goes out, and a rerun sends only what is missing.
- **X sign-in:** the refresh token works once, so the new one is stored before anything else happens.
- **LinkedIn sign-in:** the owner creates a token in LinkedIn's developer portal and stores it, about every 60 days. The tool says when it is close to expiring. No client secret is kept.
- Tokens are never printed, logged, put in an argument or written outside the vault.

## Cost

X: $0.015 a post, $0.20 with a link, plus $0.005 for alt text on each image. X does not list a price for uploads or name one for a delete; the live test shows it in the X console. The owner sets a monthly limit there. LinkedIn: no fee.

## Limits built in

- **X:** 280 weighted characters (a link counts 23, emoji 2); images to 5 MB; video to 512 MB and 20 minutes.
- **LinkedIn:** 3,000 characters; images; MP4 of 3 s to 30 min and to 500 MB; special characters escaped. A post has media or a link card, not both; with media, the link goes in the text.
- At most 4 images on either site.

## Testing

Four levels, cheapest first. Each must pass before the next.

| Level | What it proves | Who sees it | Cost |
|---|---|---|---|
| 1. Offline tests | Limits, escaping, uploads in parts, lost answers, crashes, no double post, no secret in output. Local stand-ins for both sites; runs in CI | Nobody | None |
| 2. `check` | Real sign-in to both sites and a real image and video upload, with no post created | Nobody | Probably none; X does not list a price for uploads |
| 3. `test` | A real post on each site, deleted at once | X: public for some seconds. LinkedIn: your connections only, for some seconds | About $0.03 on X |
| 4. First real post | The whole path | Everyone | $0.015 or $0.20 |

Level 2 also answers what the documents leave open: whether a self-serve LinkedIn app may use the current posting endpoints, and whether it may ask if a video is processed. If LinkedIn fails there, it uses the fallback.

If `test` posts but cannot delete, it prints the link and says to delete it by hand.

## Owner setup

- **X:** a developer app of type Native App with callback `http://127.0.0.1:<fixed port>/callback`, prepaid credits, a monthly limit.
- **LinkedIn:** a developer app with "Share on LinkedIn" and "Sign In with LinkedIn using OpenID Connect". Its form asks for a LinkedIn Page and a privacy policy address; whether an individual can use a default page is not certain.
- **Mac:** build the vault helper and record its hash.

## Build order

1. Drafts, limits, preview and offline stand-ins.
2. Vault helper, then X through level 3.
3. LinkedIn through level 3, or its fallback.
4. Skill text, docs, catalog counts, security review, PR.

## Not confirmed

- X: whether a hand-approved personal tool needs the "Automated" label; whether uploads are billed; the price of a delete.
- LinkedIn: the clause above; the page requirement; the endpoints for a self-serve app; the API's own text limit.

## Sources (read 2026-12-25)

- X: <https://docs.x.com/x-api/getting-started/pricing>, <https://docs.x.com/x-api/posts/create-post>, <https://docs.x.com/x-api/media/quickstart/media-upload-chunked>, <https://docs.x.com/fundamentals/developer-apps>, <https://docs.x.com/developer-guidelines>
- LinkedIn: <https://www.linkedin.com/legal/l/api-terms-of-use>, <https://www.linkedin.com/help/linkedin/answer/a1340567>, <https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api>, <https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api>, <https://learn.microsoft.com/en-us/linkedin/shared/authentication/developer-portal-tools>

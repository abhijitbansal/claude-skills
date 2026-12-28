---
name: social-post
description: "Prepare a post for X, LinkedIn or both, with images, a video or a link, and let the user post it by hand (text copied, site opened) or send it through the official APIs after one Touch ID tap (macOS). Use when the user asks to post, share or announce something on X, Twitter or LinkedIn, to turn a draft file into a post, or to set up or fix the social-post sign-ins."
---

# social-post

You prepare the post. The user reads it and sends it. Never send for them.

**Commands:** `python3 <this skill's folder>/scripts/social_post.py <command>`. `--help` lists every option.

- **Yours:** `draft`, `show`, `list`, `open`. They read no secret and call no site API. Run `open` only when the user is ready to post: it replaces the clipboard and opens their browser.
- **The user's, in their own terminal:** `setup`, `signin`, `signout`, `check`, `test`, `send`, `resolve`. Never run these, never wrap one in a pseudo-terminal, and never edit files in `~/Library/Application Support/social-post`.

## Prepare a post

1. Write a separate text for each site. The tool refuses the same text twice.
   - **X:** 280 characters, where a link counts 23 and an emoji 2. One idea. A link makes the post cost $0.20 instead of $0.015, so add one only when it earns it.
   - **LinkedIn:** up to 3,000 characters. The first two lines decide whether people open the rest. `#word` becomes a hashtag. Plain text only, no Markdown.
2. Use only facts the user gave you or that you can point to. Add no names, numbers or quotes of your own.
3. Save it. Put long text in files, in the scratch folder and not in the repo:

   ```
   python3 <skill>/scripts/social_post.py draft --x-file x.txt --linkedin-file linkedin.txt --image shot.png --alt "What the picture shows"
   ```

   - Up to 4 images (PNG or JPEG, 5 MB), each followed by its `--alt`, or one `--video` (MP4, 3 seconds to 20 minutes, 500 MB).
   - `--link` goes into the X text. On LinkedIn it becomes a card, which needs `--link-title`; next to media it goes into the text.
   - `--ai-media` when a picture or video was made with AI. X labels the post. LinkedIn has no such field here, so say it in the text if it matters.
   - A draft file with frontmatter: pass only the post text, not the frontmatter or notes.
4. Show the user the preview, then ask how they want to post it: by hand (`open`, below, no setup needed) or through the API. For the API, give them one line to run in a new terminal, with the real path filled in: `python3 <skill>/scripts/social_post.py send <id>`. Say what X will charge.

A draft cannot be edited. Make a new one, and the old one just stays unsent. If the old one was opened, ask first whether it is posted or scheduled.

## Post by hand with `open`

`python3 <skill>/scripts/social_post.py open <id>` copies the text, shows the media in Finder and opens the site's composer. The user pastes, adds the media and posts or schedules it there. It needs no sign-in and no setup.

- A draft for two sites needs `--only x` or `--only linkedin`, one at a time, because the clipboard holds one text.
- LinkedIn makes its card from the link, so the link is in the copied text. Alt text and the AI label are not carried over: the command prints them for the user to set.
- The draft is then `opened`: `send` skips it, and `open` needs `--again`, so it cannot go out twice. Leave it so while the post is scheduled. When it is up, give the user the printed `resolve ... --posted` line. `--not-posted` and `--again` are only for a post the user says is neither posted nor scheduled.

## After `send`

- **Posted:** the links are printed. Running `send` again posts nothing.
- **One site failed:** the reason is printed. Running `send` again sends only what is missing.
- **"never confirmed the post":** it may be there. The user looks at their profile, then runs the `resolve` line that was printed. Do not make a new draft with the same text before that, because it could be posted twice.

## Set up once

Give the user one step at a time. Each command needs their own terminal.

1. **Mac:** `setup` builds the Touch ID helper. It needs the Xcode command line tools.
2. **X:** in the X developer console, make an app of type **Native App** with read and write access and the callback `http://127.0.0.1:8723/callback`. Buy prepaid credits and set a monthly spending limit. Then `signin x --client-id <Client ID>`.
3. **LinkedIn:** at `https://www.linkedin.com/developers/apps`, make an app and add the products **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**. In the portal's OAuth token tool, make a token with `openid`, `profile` and `w_member_social`. Then run `signin linkedin` right away and paste it: the 60 days are counted from then. Repeat about every 60 days.
4. `check` signs in and uploads a plain square to each site and posts nothing. `check --video clip.mp4` also tries a video.
5. `test` posts one line on each site and deletes it at once. X shows it publicly for some seconds and charges about $0.03; on LinkedIn only connections can see it.

LinkedIn's API terms forbid using the APIs "to automate posting". This tool posts only what a person read and approved, one post at a time, and has no schedule. Whether LinkedIn sees that the same way is the user's risk to accept, so say so at setup.

## Troubleshooting

| Message | What to do |
|---|---|
| "Sign in again: signin x" | X's renewal token works once and lasts about 6 months. Sign in again. |
| "the Touch ID helper changed since setup" | Find out what changed it before running `setup` again. |
| "the vault key opens without Touch ID" | Someone replaced the key. Remove both apps' access on the sites first, then ask for help. |
| "LinkedIn sign-in failed (HTTP 401)" | The token ended or was removed. Make a new one and run `signin linkedin`. |
| "holds a hidden character" | Something invisible was pasted in. Type that part again. Joiners outside emoji, as some scripts use, are refused too. |
| LinkedIn HTTP 426 | LinkedIn retired the API version. Update `VERSION` in `linkedin_api.py`. |
| X "duplicate content" | X refuses a text that was posted lately. Change it. |

## What this does not protect against

The sign-ins are sealed to this Mac and open only with a fingerprint. A program running as the user could still change this tool's code, or a draft before it is shown. So the user reads the whole preview, and taps only when their own terminal is waiting for it.

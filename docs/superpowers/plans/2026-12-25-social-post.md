# social-post implementation plan

**Goal:** an agent prepares a post; the owner approves it with one tap; it goes to X and LinkedIn through their APIs, never twice.

**Spec:** `docs/superpowers/specs/2026-12-25-social-post-design.md`

**Shape:** `plugins/social-post/skills/social-post/` holds `SKILL.md`, `scripts/social_post.py` (the command), the package `scripts/socialpost/` and `vault/` (Swift). Python 3.11, standard library only. Tests: `tests/pytest/test_social_post_*.py`, with local HTTP stand-ins in `tests/pytest/social_post_fakes.py`.

## Constraints

- Only `send`, `check`, `test` and `signin` read a secret, and each refuses unless stdin and stdout are a terminal.
- No token in output, errors, arguments or files outside the vault. A token goes only to the site's own origin.
- No test contacts a real site or the real vault folder.

## Tasks

1. **Drafts and limits.** `limits.py`: `x_length(text)`, `x_has_link(text)`, `linkedin_commentary(text)`, `check_text(text)`; `media.py`: `inspect(path)`; `drafts.py`: `create`, `load`, `save_site`, `preview`, `locked`. Done when limits, escaping, hidden characters, identical texts, changed media and the price are tested.
2. **Sites and sending.** `http.py`: `request`, `Rejected` (a definite no), `NoAnswer` (unknown); `x_api.py`: `X`; `linkedin_api.py`: `LinkedIn`; `send.py`: `send(draft, sites, ...)`, `resolve`. Done when lost answers, 5xx, a crash after "sending", one site failing, reruns and token safety are tested.
3. **Vault, sign-in, live tests, command.** `vault/*.swift`, `vault.py`, `signin.py`, `live.py` (`check`, `test`), `social_post.py`. Done when the helper compiles and refuses a read without a tap, sign-in checks state and PKCE, a rotated X token is stored before use, and `test` always tries to delete.
4. **Skill, docs, review, PR.** `SKILL.md`, `README.md`, marketplace entry, catalog rows, counts, personal-data scan, one fresh security review, PR.

## Review focus

1. A create call that times out after the site made the post: never a second post.
2. Text that looks different in the terminal from what is posted (control or right-to-left characters).
3. A draft or its media changed between the preview and the upload.
4. The X refresh token lost between its use and its storage: the owner is told to sign in again.
5. A `test` post that cannot be deleted: the link is printed.

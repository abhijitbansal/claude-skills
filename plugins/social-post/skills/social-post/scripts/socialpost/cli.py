"""The command. `draft`, `show`, `list` and `open` are for anyone; every other command is the owner's and needs a terminal."""

import argparse
import getpass
import re
import shlex
import sys
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

from . import drafts, handoff, linkedin_api, live, send, signin, x_api
from .common import HOME, NAMES, SITES, Refused, lock, private_dir
from .http import NoAnswer, Rejected
from .vault import Vault

OWNER = {"setup", "signin", "signout", "check", "test", "send", "resolve"}
WARN_DAYS = 7
HOSTS = {"x": ("x.com", "twitter.com"), "linkedin": ("linkedin.com",)}


class Env:
    """What the command touches, in one place so the tests can use stand-ins."""

    def __init__(self, home=HOME, vault=None, x_base=x_api.BASE, linkedin_base=linkedin_api.BASE, sleep=time.sleep):
        self.home, self.vault, self.posts = home, vault or Vault(home), home / "posts"
        self.x_base, self.linkedin_base, self.sleep = x_base, linkedin_base, sleep
        self.browser, self.port, self.ask_secret = webbrowser.open, signin.PORT, getpass.getpass
        self.mac = handoff.run_mac


COMMAND = f"python3 {shlex.quote(str(Path(__file__).resolve().parents[1] / 'social_post.py'))}"


def is_terminal():
    return sys.stdin.isatty() and sys.stdout.isatty()


def _parser():
    parser = argparse.ArgumentParser(prog="social_post.py", description="Prepare a post for X and LinkedIn; the owner sends it.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, text):
        return commands.add_parser(name, help=text, description=text, allow_abbrev=False)

    p = add("draft", "check a post and save it; sends nothing")
    for site in SITES:
        group = p.add_mutually_exclusive_group()
        group.add_argument(f"--{site}", metavar="TEXT", help=f"the {NAMES[site]} text")
        group.add_argument(f"--{site}-file", metavar="FILE", type=Path, help=f"a file with the {NAMES[site]} text")
    p.add_argument("--image", action="append", default=[], metavar="FILE", help="up to 4, each with its own --alt")
    p.add_argument("--alt", action="append", default=[], metavar="TEXT")
    p.add_argument("--video", metavar="FILE")
    p.add_argument("--link", metavar="URL")
    p.add_argument("--link-title", metavar="TEXT", help="the title on LinkedIn's link card")
    p.add_argument("--ai-media", action="store_true", help="X labels the post as made with AI")
    add("show", "show a draft and what happened to it").add_argument("id")
    add("list", "list the drafts")
    p = add("open", "copy the text, show the media and open the site, for a person to post by hand")
    p.add_argument("id")
    p.add_argument("--only", choices=SITES)
    p.add_argument("--again", action="store_true", help="it was opened before, and it was neither posted nor scheduled")
    add("setup", "owner: build the Touch ID helper")
    p = add("signin", "owner: sign in to a site")
    p.add_argument("site", choices=SITES)
    p.add_argument("--client-id", help="X only: the Client ID of your X app")
    add("signout", "owner: remove a stored sign-in").add_argument("site", choices=SITES)
    p = add("check", "owner: sign in and upload for real, post nothing")
    p.add_argument("--only", choices=SITES)
    p.add_argument("--video", metavar="FILE", help="also upload this MP4")
    add("test", "owner: post a test on each site and delete it at once").add_argument("--only", choices=SITES)
    p = add("send", "owner: read the post, tap once, and it goes out")
    p.add_argument("id")
    p.add_argument("--only", choices=SITES)
    p = add("resolve", "owner: say what became of a post that was opened, or that a site never confirmed")
    p.add_argument("id")
    p.add_argument("site", choices=SITES)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--posted", metavar="URL", help="it is there, at this address")
    group.add_argument("--not-posted", action="store_true", help="it is not there, not scheduled either, and may be sent again")
    return parser


def _clients(env, sites, reason, say, visibility="PUBLIC"):
    """One tap, then a client for each site whose sign-in works."""
    missing = [s for s in sites if not env.vault.has(f"{s}-login")]
    if missing:
        raise Refused("not signed in: run " + " and ".join(f"signin {s}" for s in missing))
    logins = dict(zip(sites, env.vault.get([f"{s}-login" for s in sites], reason)))
    clients = {}
    if "x" in logins:
        try:
            login = signin.renew_x(logins["x"], env.x_base, lambda fresh: env.vault.put("x-login", fresh))
            clients["x"] = x_api.X(login["access"], base=env.x_base, sleep=env.sleep)
        except Refused as err:
            say(f"X: {err}")
    if "linkedin" in logins:
        days = (logins["linkedin"]["expires"] - time.time()) / 86400
        if days <= 0:
            say("LinkedIn: the sign-in ended. Make a new token and run: signin linkedin")
        else:
            if days < WARN_DAYS:
                say(f"LinkedIn: the sign-in ends in about {int(days)} days; run signin linkedin soon")
            clients["linkedin"] = linkedin_api.LinkedIn(logins["linkedin"]["access"], base=env.linkedin_base, sleep=env.sleep, visibility=visibility)
    return clients


def _report(draft, sites, say):
    """What happened on each site. True when everything is posted."""
    for site in sites:
        now = draft.state(site)
        if now["state"] == "posted":
            say(f"{NAMES[site]}: posted {now['url']}")
            continue
        if now["state"] == "opened":
            say(f"{NAMES[site]}: opened, for you to post by hand; send skips it. Leave it so while it is scheduled. Then:\n"
                f"    once it is up:  {COMMAND} resolve {draft.id} {site} --posted <address>\n"
                f"    only if it is neither posted nor scheduled:  {COMMAND} resolve {draft.id} {site} --not-posted")
            continue
        say(f"{NAMES[site]}: {now.get('error', 'not sent')}")
        if now["state"] == "unknown":
            say(f"  Look at your {NAMES[site]} profile, then run one of:\n"
                f"    {COMMAND} resolve {draft.id} {site} --posted <address>\n    {COMMAND} resolve {draft.id} {site} --not-posted")
    return all(draft.state(s)["state"] == "posted" for s in sites)


def _draft(env, args, say):
    if len(args.image) != len(args.alt):
        raise Refused("give one --alt for each --image")
    texts = {}
    for site in SITES:
        path = getattr(args, f"{site}_file")
        try:
            texts[site] = path.read_text(encoding="utf-8") if path else getattr(args, site)
        except (OSError, UnicodeError) as err:
            raise Refused(f"{path} cannot be read") from err
    draft = drafts.create(**texts, images=list(zip(args.image, args.alt)), video=args.video, link=args.link,
                          link_title=args.link_title, ai_media=args.ai_media, root=env.posts)
    say(drafts.preview(draft))
    say(f"\nSaved as {draft.id}. Nothing was sent. To post it by hand:")
    for site in draft.sites:
        try:
            handoff.text_for(draft, site)
            say(f"    {COMMAND} open {draft.id}" + (f" --only {site}" if len(draft.sites) > 1 else ""))
        except Refused as err:
            say(f"    not for {NAMES[site]}: {err}")
    say(f"Or the owner sends it through the API with:\n    {COMMAND} send {draft.id}")
    return True


def _open(env, args, say):
    draft = drafts.load(args.id, root=env.posts)
    if args.only is None and len(draft.sites) > 1:
        raise Refused("the draft is for two sites and the clipboard holds one text: add --only x or --only linkedin")
    site = args.only or draft.sites[0]
    if site not in draft.sites:
        raise Refused(f"the draft has no text for {NAMES[site]}")
    failed = handoff.hand_over(draft, site, env.mac, args.again)
    if failed is None:
        _report(draft, [site], say)
        if draft.state(site)["state"] == "opened":
            say("It was opened before, so it may be posted or scheduled already. If it is neither, add --again.")
        return False
    say(f"The {NAMES[site]} text is on the clipboard. Paste it at {handoff.COMPOSE[site]}, then post or schedule it there.")
    for problem in failed:
        say(f"{problem}: do that step yourself")
    for item in draft.media:
        say(f"Add {item.path}" + (f"\n    alt text: {item.alt}" if item.alt else ""))
    if draft.ai_media:
        say("The media was made with AI: set the site's own label for that.")
    _report(draft, [site], say)
    return True


def _send(env, args, say):
    draft = drafts.load(args.id, root=env.posts)
    sites = [args.only] if args.only else draft.sites
    if not set(sites) <= set(draft.sites):
        raise Refused(f"the draft has no text for {NAMES[args.only]}")
    ready = [s for s in sites if draft.state(s)["state"] == "ready"]
    # An unconfirmed X post can be looked up; LinkedIn does not allow that, so there is nothing to do there.
    todo = ready + [s for s in sites if s == "x" and draft.state(s)["state"] == "unknown"]
    if todo:
        if ready:
            say(drafts.preview(draft, ready))
        say("\nTouch ID now sends this. Cancel it to stop.\n" if ready else "Touch ID now lets the tool look for the unconfirmed X post. It sends nothing.")
        clients = _clients(env, todo, f"send:{draft.id}", say)
        send.send(draft, clients)
    return _report(draft, sites, say)


def _signin(env, args, say):
    if args.site == "x":
        client_id = args.client_id or input("Client ID of your X app: ").strip()
        if not re.fullmatch(r"[\w-]{1,100}", client_id):
            raise Refused("that is not a Client ID")
        say("Your browser opens X's sign-in page. Allow the app there.")
        login = signin.x(client_id, base=env.x_base, browser=env.browser, port=env.port)
        who = x_api.X(login["access"], base=env.x_base).me()
    else:
        if args.client_id:
            raise Refused("--client-id is only for X")
        login, who = signin.linkedin(env.ask_secret("LinkedIn token, made just now (hidden while you paste): "), base=env.linkedin_base)
    env.vault.put(f"{args.site}-login", login)
    say(f"{NAMES[args.site]}: signed in as {who['name']}")
    return True


def _signout(env, args, say):
    env.vault.delete(f"{args.site}-login")
    say(f"{NAMES[args.site]}: the stored sign-in is gone. To end it on the site too, remove the app in your account settings there.")
    return True


def _setup(env, args, say):
    env.vault.setup(Path(__file__).resolve().parents[2] / "vault")
    say("The Touch ID helper is ready. Next: signin x, signin linkedin, check.")
    return True


def _check(env, args, say):
    sites = [args.only] if args.only else list(SITES)
    clients = _clients(env, sites, "check", say)
    return live.check(clients, args.video, say) and len(clients) == len(sites)


def _test(env, args, say):
    sites = [args.only] if args.only else list(SITES)
    say("This posts one short test on each site and deletes it at once. X: public for some seconds, about $0.03.\n"
        "LinkedIn: your connections only, for some seconds. Touch ID starts it; cancel it to stop.")
    texts = live.test_drafts(sites)
    for site in sites:
        say(f"  {NAMES[site]}: {texts[site].text(site)}")
    clients = _clients(env, sites, "test", say, visibility="CONNECTIONS")
    return live.test(clients, texts, say) and len(clients) == len(sites)


def _resolve(env, args, say):
    draft = drafts.load(args.id, root=env.posts)
    if args.posted:
        url = urlsplit(args.posted)
        host = url.hostname or ""
        if url.scheme != "https" or not args.posted.isprintable() or not any(host == h or host.endswith("." + h) for h in HOSTS[args.site]):
            raise Refused(f"that is not an address on {NAMES[args.site]}")
    send.resolve(draft, args.site, args.posted)
    say("Noted." if args.posted else f"Noted. To send it:\n    {COMMAND} send {draft.id} --only {args.site}")
    return True


def _show(env, args, say):
    draft = drafts.load(args.id, root=env.posts)
    say(drafts.preview(draft))
    _report(draft, draft.sites, say)
    return True


def _list(env, args, say):
    for folder in sorted(env.posts.glob("*-*")):
        try:
            draft = drafts.load(folder.name, root=env.posts)
        except Refused as err:
            say(str(err))
            continue
        states = ", ".join(f"{NAMES[s]} {draft.state(s)['state']}" for s in draft.sites)
        say(f"{draft.id}  {states}  {draft.record['sites'][draft.sites[0]]['text'].splitlines()[0][:60]}")
    return True


def main(argv=None, env=None, out=None):
    args = _parser().parse_args(argv)
    env = env or Env()

    def say(text):
        print(text, file=out or sys.stdout, flush=True)

    try:
        run = globals()[f"_{args.command}"]
        if args.command not in OWNER:
            return 0 if run(env, args, say) else 1
        if not is_terminal():
            raise Refused(f"{args.command} is for the owner, in their own terminal")
        private_dir(env.home)
        # One owner command at a time: two at once would both use X's single-use refresh token.
        with lock(env.home / "lock", "another social-post command is running"):
            return 0 if run(env, args, say) else 1
    except (Refused, Rejected, NoAnswer) as err:
        say(str(err))
        return 1
    except KeyboardInterrupt:
        say("\nStopped. Run the same command again to see where it stands.")
        return 1

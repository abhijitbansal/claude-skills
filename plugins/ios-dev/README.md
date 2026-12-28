# ios-dev

Build an iOS app, see the screenshot on your phone and ship it, all from chat. Needs a Mac with Xcode.

```
/plugin marketplace add abhijitbansal/claude-skills
/plugin install ios-dev@claude-skills
```

Then run `/ios-init` once in the app's repo. It writes `.claude/app.yml` (name, scheme, bundle ID, team ID, URL scheme), which every other command reads. `/ios-init --migrate` upgrades an older file, and `--force` overwrites one.

Every skill and command is listed in the [catalog](../../docs/skills-catalog.md).

## See the app

```
/preview                           # home screen
/preview scan                      # open one screen, if the app handles that deep link
/preview doc?path=path/to/doc.pdf  # with a parameter
/preview --no-build                # use the last build
/fix the home row padding looks too loose, tighten it by 4pt
```

`/preview` builds on the booted simulator and takes a screenshot. When you are away from the Mac, Claude sends the picture to your phone as a file. Where it cannot, the picture goes to iCloud Drive and an iMessage tells you it is there; that message needs your Apple ID or phone number in `IMESSAGE_TO`. Screenshots are kept per git branch. `/fix` changes the code first, then does the same.

When a problem spans several screens, describe it and the `app-preview` skill builds once and captures them all.

## Build for a device

The `ios-build` skill drives the app's `build.sh`:

```
./build.sh                     # simulator
./build.sh -s "iPhone 16 Pro"  # another simulator
./build.sh -d                  # the connected iPhone
./build.sh -d --debug          # the same, with the Debug configuration
./build.sh --no-launch         # build only
```

## Release

```
/release testflight            # next build number, checks, archive, upload
/release testflight --dry-run  # stop before the upload
/release appstore              # new version, release notes, checks, upload, tag
```

It refuses a dirty working tree, stops at every failed check and asks before the upload. It needs an App Store Connect API key; the first run explains how to make one.

`/ios-scaffold` sets up the files a release needs. `/site create`, `/site deploy` and `/site verify` look after the app's marketing site.

## Skills for specific problems

Most of the skills were written after a real bug: launch crashes, SwiftData with CloudKit, camera capture, app lock, widgets, signing, Xcode Cloud. Claude loads one when it meets that problem.

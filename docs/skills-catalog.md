# Skills & Tools Catalog

> Searchable version: [catalog](catalog.html), built from this file by `python3 scripts/build_catalog.py --write`.
> One row per item, under the heading of its plugin. `Group` and `Title` are what the site shows; write both, and the last column, in plain words.

Four plugins, one Copilot extension, one adapter script (and a companion plugin that lives in its own repo). Install only what you need:

```
/plugin marketplace add abhijitbansal/claude-skills
```

## ios-dev (plugin)

The iOS app lifecycle: build, screenshot, deliver to your phone, ship to the App Store,
standardize the repo, deploy the marketing site — plus a knowledge-skill catalog mined
from real portfolio bugs. Needs `.claude/app.yml` (schema v2) in the target app repo — `/ios-init` writes it.

| Name | Kind | Group | Title | What it does |
| --- | --- | --- | --- | --- |
| `/ios-init` | command | Commands you type | Set up an app for these commands | Finds the app’s settings and writes them to `.claude/app.yml`. Run it once in each app’s repo; every other command reads that file. |
| `/preview` | command | Commands you type | Build it and see a screenshot | Builds the app on the simulator and takes a screenshot. When you are away from the Mac, it sends the picture to your phone. |
| `/fix` | command | Commands you type | Fix what looks wrong, with proof | Describe what looks wrong. Claude changes the SwiftUI code, rebuilds and shows you a new screenshot. |
| `/release` | command | Commands you type | Ship to TestFlight or the App Store | Checks the app, uploads it and tags the release. It stops at every failed check. Add `--dry-run` to stop before the upload. |
| `/site` | command | Commands you type | Make and publish the app’s website | Creates, deploys and checks the app’s marketing site. |
| `/ios-scaffold` | command | Commands you type | Bring a repo up to standard | Compares the repo with the standard layout and walks through each difference with you. |
| `app-preview` | skill | Build and see it | Screenshots on your phone | Builds the app, opens the screen you name and sends you the screenshot. If the file cannot be sent, it goes through iMessage and iCloud Drive. |
| `ios-build` | skill | Build and see it | Build for simulator or iPhone | Builds for the simulator or a connected iPhone and works out signing and provisioning profiles for you. |
| `demo-recording` | skill | Build and see it | Record a feature demo | Records the same demo video or GIF from the simulator every time, driven by a UI test. |
| `parallel-ios-agent-fixes-single-sim` | skill (mined) | Build and see it | Many agents, a simulator each | Lets several agents fix separate problems at once. Each gets its own files, its own simulator and its own build folder. |
| `xcodebuild-plugin-macro-validation-per-invocation` | skill (mined) | Build and see it | Package plugins that block a build | A Swift package with a build plugin or macro stops `xcodebuild` until you trust it. This passes the right flags on each build instead of changing the whole machine. |
| `release` | skill | Ship it | Release with checks at every step | Takes finished code to App Store Connect: checks permission texts, entitlements and known crash causes, raises the version, writes the notes, uploads and tags. |
| `ios-scaffold` | skill | Ship it | One standard layout for app repos | Adds the missing release files, notes and checklists to an app repo. It reports differences and never overwrites your files. |
| `fastlane-archive-multi-target-signing` | skill (mined) | Ship it | Sign an app that has extensions | The archive works, but the export fails after you add a widget or share extension. Every signed target needs its own profile, not only the app. |
| `xcode-cloud-post-clone-contract` | skill | Ship it | Xcode Cloud finds no project | Xcode Cloud cannot find the project or resolves other package versions. Four rules for `ci_post_clone.sh`, plus a workflow recipe. |
| `xcode-cloud-validate` | skill | Ship it | Why Xcode Cloud rejects an archive | Runs the export check on your Mac to find the real App Store error behind a vague Xcode Cloud failure. |
| `inapp-whatsnew-popup-and-about-buildinfo` | skill | Ship it | What’s New and About screens | Ready-to-paste SwiftUI for a What’s New sheet that shows once per version, and an About screen with the build’s commit. |
| `release-inapp-vs-asc-whatsnew-surfaces` | skill (mined) | Ship it | Two What’s New texts that drift | The text inside the app and the text in App Store Connect are separate. This checks both before a release. |
| `mainactor-launch-watchdog-audit` | skill (mined) | Crashes and hangs | Killed at launch, 0x8BADF00D | iOS kills the app because heavy work runs on the main thread at launch, sometimes at every launch. Finds that work and moves it off. |
| `mainactor-runtime-isolation-trap` | skill (mined) | Crashes and hangs | Random crash while drawing | The app stops with `brk 1` while SwiftUI draws, often from a dynamic colour or image. Shows how to read the crash log and fix the closure. |
| `swift6-mainactor-compile-fixes` | skill (mined) | Crashes and hangs | Swift 6 isolation errors | Errors after turning on Swift 6 or main-actor isolation by default. Shows which types to mark `nonisolated`, and what to do about `Decodable`. |
| `navigationsplitview-single-stack-per-detail-column` | skill (mined) | Crashes and hangs | iPad-only navigation crash | `NavigationSplitView` crashes when several `NavigationStack`s stay mounted in one column. Mount only the active one. |
| `file-handoff-inbox-backstop` | skill (mined) | Crashes and hangs | One bad share crashes every launch | A shared file, such as a very large photo, crashes the app at every start. Counts the attempts and sets the bad file aside. |
| `scan-crash-recovery-store` | skill (mined) | Crashes and hangs | Keep a long scan after a crash | A long room or AR scan is lost when processing hangs. Saves the raw result first, so the next launch can recover it. |
| `devicectl-crashlog-oslog-cli-diagnostics` | skill (mined) | Crashes and hangs | Crash logs from a real iPhone | Pulls the crash log and system logs from a connected iPhone before anyone guesses, with the `devicectl` flags that work. |
| `field-log-duration-clustering-race-diagnosis` | skill (mined) | Crashes and hangs | Prove a race from field logs | A bug happens only on real devices. Failures that cluster near a timeout in the logs point to a race, so you need not reproduce it. |
| `swiftdata-cloudkit-model-rules` | skill (mined) | SwiftData and iCloud | Models that sync without crashing | The rules CloudKit adds to SwiftData models: defaults, relationships, reserved names, and a fallback when the store will not open. |
| `swiftdata-cloudkit-production-schema` | skill (mined) | SwiftData and iCloud | Move the schema to Production | What to check before you deploy a CloudKit schema, why `CD_` fields appear, and why renaming a synced property can lose data. |
| `swiftdata-inmemory-test-harness` | skill (mined) | SwiftData and iCloud | SwiftData tests that don’t crash | The test runner crashes on the second store test, or suites break each other. A test setup that avoids both. |
| `swiftdata-predicate-optional-coalesce-contains-trap` | skill (mined) | SwiftData and iCloud | A query that compiles, then throws | A `#Predicate` with `??` inside `contains()` compiles, then throws “bad LHS” when it runs. Shows a form that works. |
| `swiftdata-rollback-attribute-restore` | skill (mined) | SwiftData and iCloud | Undo a save that failed halfway | After a failed save, the screen can show values that were never stored. Keep the old values and put them back yourself. |
| `ios-photo-sidecar-store` | skill (mined) | SwiftData and iCloud | Where to keep people’s photos | Keeps photo files on disk beside the database, with thumbnails, a trash, iCloud sync and cover photos. |
| `swiftui-tabbar-swipe-nav-tradeoff` | skill (mined) | SwiftUI and screens | Tab bar and swipe together | SwiftUI gives you a labelled tab bar or swiping between pages, not both. Compares the options and fixes links that open the wrong tab. |
| `swiftui-pushed-list-tabbar-scroll-clearance` | skill (mined) | SwiftUI and screens | Last row hidden by the tab bar | A custom tab bar covers the end of a list on a pushed screen. Shows where to add the missing space. |
| `swiftui-sheet-in-sheet-uikit-present-bridge` | skill (mined) | SwiftUI and screens | Share sheet flashes and closes | A share sheet, camera or mail screen opened from inside a sheet closes at once. Present it from the top view controller instead. |
| `ios26-toolbar-leading-title-truncation` | skill (mined) | SwiftUI and screens | Title cut to one letter | On iOS 26 a title on the leading side of the toolbar shrinks to one letter and dots. Shows how to keep it whole. |
| `realityview-fullscreencover-black-defer-mount` | skill (mined) | SwiftUI and screens | 3D view shows only black | A RealityKit view is black when it opens full screen, because the scene starts during the animation. Wait, then mount it. |
| `alternate-app-icons` | skill | SwiftUI and screens | Let people pick an app icon | Adds a choice of app icons to an app built with XcodeGen, and keeps the new icon as the default. |
| `query-derived-typeahead-vocabulary` | skill (mined) | SwiftUI and screens | Suggestions that stay fresh | Builds typing suggestions from what people have saved, not from a fixed list that goes out of date. |
| `avfoundation-capture-delivery-watchdog` | skill (mined) | Camera and scanning | Camera stuck after a photo | The shutter button never comes back and there is no error. Adds a timeout and explains the race behind it. |
| `scan-capture-quality-gates` | skill (mined) | Camera and scanning | Blurry scans and bad names | Warns about blurry photos without blocking plain objects, and stops background text from becoming an item’s name. |
| `vision-barcode-cidetector-fallback` | skill (mined) | Camera and scanning | QR codes not found on the simulator | Vision finds nothing in a valid QR code on the simulator. Falls back to `CIDetector`, which reads QR codes only. |
| `nonsendable-hardware-handle-inline-io` | skill (mined) | Camera and scanning | NFC and Bluetooth in Swift 6 | An NFC tag or Bluetooth device cannot be passed to a background helper in Swift 6. Read it in place and move out only the logic. |
| `vision-layout-ocr-grounding` | skill (mined) | On-device AI | Answers that match the document | The on-device model misreads a scan. Feed it text with its layout from Vision, not the plain text of the PDF. |
| `ondevice-generable-anti-hallucination` | skill (mined) | On-device AI | Output that hangs or invents | Apple’s on-device model never answers, or fills in made-up values. Keep the output type flat, ask for exact quotes and trim long input. |
| `ondevice-model-eval-harness-kill-criteria` | skill (mined) | On-device AI | Choose a model by testing it | Runs the candidate models offline on your own cases, with the reasons to reject one written down first. |
| `ml-actor-lazy-load-graded-eviction` | skill (mined) | On-device AI | Load a big model without a freeze | Loads a heavy model only when it is needed, remembers a failed load, and on a memory warning waits for work in progress before freeing it. |
| `async-enrichment-silent-loss-outcome-states` | skill (mined) | On-device AI | AI results that vanish silently | A background AI result is dropped and nobody can tell. Gives “not ready” and “ran, but not used” their own visible states. |
| `background-assets-apple-hosted-packs` | skill (mined) | On-device AI | Model downloads that fail to unpack | A pack hosted by Apple fails to download or unpack, sometimes only in TestFlight. Walks through the known causes. |
| `background-assets-manifest-drift-blind-redownload` | skill (mined) | On-device AI | Don’t download a big model twice | Gets the current manifest format from Apple’s tool and checks your local copy before downloading a large model again. |
| `biometric-applock` | skill | Privacy and system features | A Face ID lock that holds | Builds or reviews a Face ID and passcode lock, with four real ways past it and how to close them. |
| `deep-link-resolver-applock-pathtraversal` | skill (mined) | Privacy and system features | Links that slip past the lock | A link can open a document on top of the lock screen. Sends every link through one check that also rejects bad paths. |
| `pasteboard-universal-clipboard-egress` | skill (mined) | Privacy and system features | Copied text leaving the phone | Text you copy in the app reaches your other devices and stays there. Limits each copy to this device and lets it expire. |
| `diagnostic-export-error-redaction-boundary` | skill (mined) | Privacy and system features | Error reports that leak content | A “share diagnostics” button can send file paths and scanned text. Exports only the error’s domain and code. |
| `widget-appgroup-snapshot-bridge` | skill (mined) | Privacy and system features | Widgets that go blank | A widget goes blank after a sync or shows private items while the app is locked. Shares one safe snapshot between app and widget. |
| `siri-app-intents-ios26-reliability` | skill (mined) | Privacy and system features | Siri phrases that work | Siri ignores a phrase or opens another app. Covers phrase limits, phrases with values, and words you teach it. |
| `shared-action-overload-callsite-audit` | skill (mined) | Privacy and system features | One action, too many callers | You change a shared action for one screen and break the others. Check every place that uses it first. |
| `shared-resource-per-owner-scoping` | skill (mined) | Privacy and system features | One screen stops another’s work | Closing one screen stops the camera or recording another still needs. Tracks who owns the session before stopping it. |
| `xcodegen-test-targets` | skill | Privacy and system features | Add tests to an app without any | Adds unit and UI test targets to an XcodeGen app, set up so that the tests really run. |
| `site-pages-deploy-kit` | skill | The app’s website | Marketing site on GitHub Pages | A standard site for an app: the source stays in the app’s repo and is published to a public GitHub Pages repo. |
| `site-og-favicon-verify` | skill (mined) | The app’s website | Link previews without a picture | A shared link shows no picture or a stretched one. Checks the preview image, page tags and icons. |
| `pillow-favicon-set-no-rasterizer` | skill (mined) | The app’s website | Icons from a simple logo | Makes every icon size from a simple logo with Python, when no SVG converter is installed. |
| `legal-pages-css-scoping-bleed` | skill (mined) | The app’s website | Broken privacy and support pages | The home page’s styles leak into the privacy, support and legal pages. Separates them and keeps one menu and footer. |
| `github-pages-flat-deploy-subdir-404` | skill (mined) | The app’s website | Deployed, but the page is a 404 | The deploy is green, but a page in a subfolder is missing. The copy step left that folder out. |
| `subpage-nav-anchor-baseurl-ssr-label-drift` | skill (mined) | The app’s website | Menu links that break on subpages | Links such as `#work` fail on every page but the home page. Fixes the paths, and labels that differ when the page loads. |

## core-workflow (plugin)

The everyday glue, useful in any repo.

| Name | Kind | Group | Title | What it does |
| --- | --- | --- | --- | --- |
| `/learn` | command | Commands you type | Turn a lesson into a skill | Turns a lesson from this session into a skill and opens a pull request. It extends an existing skill when there is one. |
| `/cleanup-branches` | command | Commands you type | Delete branches that are merged | Deletes branches whose pull request GitHub shows as merged. Everything else stays. Add `--list` to only look. |
| `/contribute-skill` | command | Commands you type | Send a new skill back here | Starts a new skill in the plugin you choose, on its own branch. You fill it in, then open the pull request. |
| `tests-with-teeth` | skill | Everyday work | Fewer tests that catch more | Lists what could break, breaks it on purpose, and keeps only the tests that catch something no other test does. Also finds the cause of a test that fails by chance, and why a suite or CI is slow. |
| `branch-test-checklist` | skill | Everyday work | What a human must still test | Makes an interactive page of what you must still try by hand before merging. Needs `portable-artifacts`; without it you get a plain list. |
| `dev-tracker-portable` | skill (mined) | Everyday work | Track bugs inside the repo | Keeps features, issues and tasks in a Markdown file in the repo, with an archive. Ask to add, list or fix one. |
| `learn-lesson` | skill | Everyday work | Save what this session taught you | Writes down the symptom, cause, fix and proof as a skill. Looks for a similar skill first, so there are no copies. |
| `contribute` | skill | Everyday work | Improve these skills from any repo | Makes a branch, runs the checks and opens a pull request here, wherever you are working. |
| `chrome-form-widgets` | skill (mined) | Everyday work | Web forms that don’t really fill | Claude in Chrome says a dropdown or checkbox is set when it is not. A recipe for each widget, and a check that the value stuck. |
| `subagent-dispatch` | skill | Working with subagents | The right model for each job | Picks the model and effort for a job, and words the prompt so the agent knows what it may do and how to report. |
| `subagent-report-truncation-delivery-contract` | skill (mined) | Working with subagents | Reports cut off halfway | Long reports lose their end. Asks for the verdict first, a length limit and an end marker. |
| `subagent-buildverify-tool-grant-check` | skill (mined) | Working with subagents | An agent that waits forever | An agent told to run a build has no permission to run commands, so it stalls. Check its tools before you send it. |
| `blast-radius-rm-hold-unattended-subagent-stall` | skill (mined) | Working with subagents | A delete that stalls an agent | A safety hook holds `rm -rf` for 10 minutes while nobody is there to answer. Have the agent leave its files for you to remove. |
| `worktree-isolation-guard-refuses-complex-bash` | skill (mined) | Working with subagents | Commands refused in a worktree | A guard refuses long shell commands in a worktree. Run one plain command at a time and write files with the Write tool. |
| `implementer` | agent | Working with subagents | Builds one task, test first | Builds one task, writing the failing test first. It commits only if you allow it, and reports once. |
| `reviewer` | agent | Working with subagents | Reviews a change, edits nothing | Lists every problem it finds in a change, with severity and how sure it is. It never edits code. |
| `web-researcher` | agent | Working with subagents | Looks things up, with sources | Reads documentation and web pages, and returns a short answer with links. |
| `image-parser` | agent | Working with subagents | Reads screenshots | Reads text from pictures, compares screenshots and answers questions such as “is the title cut off?” |
| `repo-bootstrap` | skill | GitHub and publishing | Set up a new repo in one pass | Sets up branch protection, code owners, Claude reviews, a README and agent notes. Asks once before anything leaves your machine. |
| `github-repo-go-public-preflight-scan` | skill | GitHub and publishing | Find secrets before going public | Looks for secrets in the files and in the whole git history before a private repo becomes public. |
| `github-solo-branch-protection-codeowners` | skill | GitHub and publishing | Protect a repo you own alone | Other people’s pull requests need your approval, and you can still merge your own. |
| `skills-sh-audit-warn-socket-anomaly-trust-hub-tags` | skill (mined) | GitHub and publishing | Clear a skills.sh warning | Explains what each skills.sh security warning means and what to change to clear it. |
| `launchd-git-automation-self-heal` | skill (mined) | Automation and hooks | Scheduled git jobs that die quietly | A scheduled job stops after one bad run. Makes the next run recover from leftover changes, a missing clone or an old branch. |
| `unattended-claude-p-launchd-auth-status-truthfulness` | skill (mined) | Automation and hooks | Claude on a schedule, honestly | A scheduled `claude -p` loses its sign-in, or says it worked when it did not. Checks first and reports the real result. |
| `hook-merge-base-diff-command-regex-anchoring` | skill (mined) | Automation and hooks | A hook that never fires | A hook compares with the wrong commit or matches the wrong command. Shows how to compare and match correctly. |
| `declarative-hook-rules-inert-without-dispatcher` | skill (mined) | Automation and hooks | Hook rules nobody loads | A rule file does nothing unless something reads it. Check what loads it before you write rules. |
| `claude-mod-store-race-host-rules-checklist` | skill (mined) | Automation and hooks | Write a Claude Code mod safely | A checklist for mods: updates that overwrite each other, what the host refuses, and what to do when a hook fails. |
| `claude-transcript-purge-accreting-stats-archive` | skill (mined) | Automation and hooks | Stats that outlive the logs | Claude Code deletes session logs after about 30 days. Keeps a growing archive, so all-time numbers stay right. |
| `xcode-license-blocks-git-exit-69` | skill (mined) | Automation and hooks | Every git command fails, exit 69 | After an Xcode update, git stops until you accept the licence. Spots it once and tells you the command to run. |
| `shellcheck-on-edit` | hook | Automation and hooks | Checks each shell script you edit | A hook that runs shellcheck on a `.sh` file right after Claude edits it, if shellcheck is installed. |
| `skill-hint` | hook | Automation and hooks | Spots an error it has seen before | A hook that names the right skill when one of a few known errors appears in a command’s output. |

## portable-artifacts (companion plugin, own repo)

Dashboards, diagrams, explainer pages, 3D scenes and animated videos from a prompt, built locally and offline by any coding agent (`make-dashboard`, `make-demo`, `make-diagram`, `make-explainer`, `make-motion`, `make-scene`). It moved to its own repo, [abhijitbansal/portable-artifacts](https://github.com/abhijitbansal/portable-artifacts), and its skills are not counted or listed here. This marketplace still lists it with a `git-subdir` source, so `portable-artifacts@claude-skills` keeps installing it.

```
/plugin marketplace add abhijitbansal/portable-artifacts
/plugin install portable-artifacts@portable-artifacts
```

Guide and gallery: [abhijitbansal.github.io/portable-artifacts](https://abhijitbansal.github.io/portable-artifacts/).

## session-compass (plugin)

Session compass: a timeline of each session (done, now, next, waiting on you), its open pull request and what it produced, as a compass band, a /compass pane and a compass_status tool.

| Name | Kind | Group | Title | What it does |
| --- | --- | --- | --- | --- |
| `session-compass` | mod | The plugin | Goal, next step and what waits on you | A band above the prompt with the goal, the current and next step, the open pull request and what waits on you. `/compass` opens the full timeline. |

Guide: [session-compass](features/session-compass.html).

## cache-clock (Copilot extension)

A prompt-cache clock for GitHub Copilot CLI and VS Code's Copilot chat.

| Name | Kind | Group | Title | What it does |
| --- | --- | --- | --- | --- |
| `/cache-clock` | extension | The plugin | When the cache goes cold and what it costs | Shows when the prompt cache goes cold and what the next message costs, and asks before a costly cold message goes out. |

Guide: [cache-clock](features/cache-clock.html).

## social-post (plugin)

Post to X and LinkedIn from any repo: an agent prepares the draft, you read it, tap Touch ID once, and it goes out through the official APIs (macOS).

| Name | Kind | Group | Title | What it does |
| --- | --- | --- | --- | --- |
| `social-post` | skill | The plugin | Draft once, post to X and LinkedIn | Writes a post for X, LinkedIn or both, with images, a video or a link. You post it by hand, or send it with one tap after seeing the price. Nothing is posted twice. |

Guide: [social-post](features/social-post.html).

## adapters (multi-tool)

SKILL.md is tool-agnostic — one script wires the same skills everywhere.

| Mode | Target | What it does |
| --- | --- | --- |
| `codex` | `~/.agents/skills` | Symlinks every plugin skill into the folder Codex reads (the same one `portable-artifacts/bin/install.mjs` uses). Skips cleanly if `~/.codex` is missing; `CODEX_SKILLS_DIR` overrides. Links an older run left in `~/.codex/skills` are not pruned. |
| `copilot` | `~/.copilot/skills` | Same for Copilot CLI; `COPILOT_SKILLS_DIR` overrides. |
| `agents-md` | any `AGENTS.md` | Maintains a marker-delimited index block — every skill's name, description, and path — for Hermes and anything AGENTS.md-aware. Idempotent. |
| `all` | everything above | All three modes; prunes links it created for removed skills. |

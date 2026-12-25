// social-post-vault: seals the X and LinkedIn sign-ins to a Touch ID gated Secure Enclave key.
//
//   social-post-vault [--vault-dir <dir>] init
//   social-post-vault [--vault-dir <dir>] put <name>                       value on stdin
//   social-post-vault [--vault-dir <dir>] get [--script <reason>] [--no-ui] <name> [<name>...]
//   social-post-vault [--vault-dir <dir>] has <name>
//   social-post-vault [--vault-dir <dir>] delete <name>
//
// Exit codes: 0 ok (has: present); 1 failed; 2 usage; 3 not found (has: absent); 4 auth refused (any LAError, or OSStatus -128, -25293, -25308);
// 5 exists (init on a vault whose key is the gated one); 6 the box does not open; 7 untrusted vault key (the key on disk
// opens without Touch ID: init, put and get all refuse). Never prompts on stdin.
import Foundation

struct Invocation {
  var vaultDir: URL
  var command: String
  var names: [String]
  var script: String
  var noUI: Bool
}

let commands = ["init", "put", "get", "has", "delete"]
let namePattern = "^[a-z0-9][a-z0-9-]{0,63}$"
let scriptPattern = "^[a-z0-9:-]{1,40}$"
let defaultScript = "a-script"

func isLowerAlnum(_ b: UInt8) -> Bool { (b >= 0x61 && b <= 0x7a) || (b >= 0x30 && b <= 0x39) }

func isValidName(_ name: String) -> Bool {
  let bytes = Array(name.utf8)
  guard (1...64).contains(bytes.count), isLowerAlnum(bytes[0]) else { return false }
  return bytes.dropFirst().allSatisfy { isLowerAlnum($0) || $0 == 0x2d }
}

func isValidScript(_ script: String) -> Bool {
  let bytes = Array(script.utf8)
  return (1...40).contains(bytes.count) && bytes.allSatisfy { isLowerAlnum($0) || $0 == 0x3a || $0 == 0x2d }
}

func defaultVaultDir() -> URL {
  FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Application Support/social-post/vault")
}

func flagsFor(_ command: String) -> [String] { command == "get" ? ["--script", "--no-ui"] : [] }

func usageError(_ problem: String, command: String? = nil) -> VaultError {
  let accepted = command.map { "accepted flags for \($0): " + (flagsFor($0).isEmpty ? "(none)" : flagsFor($0).joined(separator: ", ")) }
    ?? "accepted: --vault-dir <dir> (before the command); commands: " + commands.joined(separator: ", ")
  return .usage("\(problem); \(accepted); names match \(namePattern); --script matches \(scriptPattern)")
}

func parse(_ args: [String]) throws -> Invocation {
  var rest = args[...]
  var vaultDir: URL?
  while let first = rest.first, first.hasPrefix("-") {
    guard first == "--vault-dir", rest.count > 1, vaultDir == nil else {
      throw usageError(first == "--vault-dir" ? "--vault-dir needs one value" : "unknown flag \(first)")
    }
    vaultDir = URL(fileURLWithPath: rest[rest.startIndex + 1])
    rest = rest.dropFirst(2)
  }
  guard let command = rest.first else { throw usageError("a command is required") }
  guard commands.contains(command) else { throw usageError("unknown command \(command)") }
  var inv = Invocation(vaultDir: vaultDir ?? defaultVaultDir(), command: command, names: [], script: defaultScript, noUI: false)
  var script: String?
  var tail = rest.dropFirst()
  while let arg = tail.popFirst() {
    if arg.hasPrefix("-") {
      guard flagsFor(command).contains(arg) else { throw usageError("unknown flag \(arg)", command: command) }
      if arg == "--no-ui" { inv.noUI = true; continue }
      guard script == nil, let value = tail.popFirst() else { throw usageError("--script needs one value", command: command) }
      script = value
    } else {
      inv.names.append(arg)
    }
  }
  if let script { inv.script = script }
  try validate(inv, scriptGiven: script != nil)
  return inv
}

func validate(_ inv: Invocation, scriptGiven: Bool) throws {
  let wanted = inv.command == "init" ? 0 : (inv.command == "get" ? -1 : 1)
  if (wanted >= 0 && inv.names.count != wanted) || (wanted < 0 && inv.names.isEmpty) {
    throw usageError("\(inv.command) takes \(wanted < 0 ? "one or more names" : "\(wanted) name(s)"), got \(inv.names.count)", command: inv.command)
  }
  if let bad = inv.names.first(where: { !isValidName($0) }) {
    throw usageError("name \"\(bad)\" is not allowed", command: inv.command)
  }
  if scriptGiven && !isValidScript(inv.script) { throw usageError("--script value is not allowed", command: inv.command) }
}

/// Reads all of stdin and strips nothing. Refuses a terminal (never prompts), an empty value and any byte under 0x20 or 0x7F.
func readValue() throws -> Data {
  if isatty(0) != 0 { throw VaultError.usage("put reads the value from stdin, and stdin is a terminal") }
  let value = FileHandle.standardInput.readDataToEndOfFile()
  if value.isEmpty { throw VaultError.usage("the value on stdin is empty") }
  if !Box.isStorable(value) {
    throw VaultError.usage("the value holds a control byte or a line break; only single-line values are stored")
  }
  return value
}

func execute(_ inv: Invocation) throws {
  let vault = Vault(dir: inv.vaultDir)
  switch inv.command {
  case "init": try vault.initKey()
  case "put": try vault.put(name: inv.names[0], value: try readValue())
  case "get":
    let values = try vault.get(names: inv.names, script: inv.script, noUI: inv.noUI)
    var out = Data()
    for value in values { out.append(value); out.append(0x0a) }
    FileHandle.standardOutput.write(out)
  case "has": if !vault.hasBox(inv.names[0]) { throw VaultError.notFound("no box for \(inv.names[0])") }
  default: try vault.delete(name: inv.names[0])
  }
}

do {
  try execute(try parse(Array(CommandLine.arguments.dropFirst())))
  exit(0)
} catch {
  let err = VaultError.classify(error, doing: "finish")
  FileHandle.standardError.write(Data("social-post-vault: \(err.message)\n".utf8))
  exit(err.exitCode)
}

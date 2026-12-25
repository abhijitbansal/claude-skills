// The vault: one Secure Enclave key (enclave-key.blob) and one box per secret (<name>.box) in a directory.
// Secret values travel on stdin and stdout only. No message built here ever holds a value or box bytes.
import CryptoKit
import Foundation
import LocalAuthentication

enum VaultError: Error {
  case usage(String)
  case failed(String)
  case notFound(String)
  case auth(String)
  case exists(String)
  case noOpen(String)
  case untrusted(String)

  var exitCode: Int32 {
    switch self {
    case .failed: return 1
    case .usage: return 2
    case .notFound: return 3
    case .auth: return 4
    case .exists: return 5
    case .noOpen: return 6
    case .untrusted: return 7
    }
  }

  var message: String {
    switch self {
    case .usage(let m), .failed(let m), .notFound(let m), .exists(let m), .noOpen(let m), .untrusted(let m): return m
    case .auth(let reason): return "auth refused (\(reason))"
    }
  }

  /// What a refused, cancelled or impossible authentication can surface as when no LAError sits underneath:
  /// errSecUserCanceled, errSecAuthFailed, errSecInteractionNotAllowed.
  static let authStatuses: Set<Int> = [-128, -25293, -25308]

  /// "LAError <code>" or "OSStatus <code>" for the first auth error in the chain (NSUnderlyingErrorKey at any
  /// depth, and CryptoKit's wrapped status), if there is one.
  static func authReason(_ error: Error) -> String? {
    var current: Error? = error
    var depth = 0
    while let e = current, depth < 8 {
      if case CryptoKitError.underlyingCoreCryptoError(let status) = e, authStatuses.contains(Int(status)) {
        return "OSStatus \(status)"
      }
      let ns = e as NSError
      if ns.domain == LAError.errorDomain { return "LAError \(ns.code)" }
      if ns.domain == NSOSStatusErrorDomain, authStatuses.contains(ns.code) { return "OSStatus \(ns.code)" }
      current = ns.userInfo[NSUnderlyingErrorKey] as? Error
      depth += 1
    }
    return nil
  }

  static func classify(_ error: Error, doing what: String) -> VaultError {
    if let error = error as? VaultError { return error }
    if let reason = authReason(error) { return .auth(reason) }
    return .failed("could not \(what)")
  }
}

struct Vault {
  let dir: URL

  var blobURL: URL { dir.appendingPathComponent("enclave-key.blob") }
  func boxURL(_ name: String) -> URL { dir.appendingPathComponent("\(name).box") }
  func hasBox(_ name: String) -> Bool { FileManager.default.fileExists(atPath: boxURL(name).path) }

  /// Creates the enclave key. Refuses (exists) when the vault already has one, so no box is ever orphaned.
  func initKey() throws {
    guard SecureEnclave.isAvailable else { throw VaultError.failed("Secure Enclave not available") }
    if FileManager.default.fileExists(atPath: blobURL.path) {
      try requireGatedKey(try readBlob())
      throw VaultError.exists("the vault already has a key: \(blobURL.path)")
    }
    try ensureDir()
    var cfError: Unmanaged<CFError>?
    guard let access = SecAccessControlCreateWithFlags(
      nil, kSecAttrAccessibleWhenUnlockedThisDeviceOnly, [.privateKeyUsage, .biometryAny], &cfError)
    else { throw VaultError.failed("could not set up the access control") }
    let blob: Data
    do { blob = try SecureEnclave.P256.KeyAgreement.PrivateKey(accessControl: access).dataRepresentation } catch {
      throw VaultError.failed("could not create the Secure Enclave key")
    }
    try writeFile(blob, to: blobURL, replacing: false)
  }

  /// Sealing needs only the public key, derived from the blob with interaction not allowed: no tap, no dialog.
  func put(name: String, value: Data) throws {
    let blob = try readBlob()
    try requireGatedKey(blob)
    let ctx = LAContext()
    ctx.interactionNotAllowed = true
    let pub: P256.KeyAgreement.PublicKey
    do {
      pub = try SecureEnclave.P256.KeyAgreement.PrivateKey(dataRepresentation: blob, authenticationContext: ctx).publicKey
    } catch { throw VaultError.classify(error, doing: "read the vault key") }
    try writeFile(try Box.seal(value, vault: pub, name: name), to: boxURL(name), replacing: true)
  }

  /// All-or-nothing: every box and the key are read from disk before the enclave is used, and any failure throws.
  /// One LAContext and one key object serve every name, so a command costs one tap.
  func get(names: [String], script: String, noUI: Bool) throws -> [Data] {
    let boxes = try names.map { name -> Data in
      guard let box = try? Data(contentsOf: boxURL(name)) else { throw VaultError.notFound("no box for \(name)") }
      return box
    }
    let blob = try readBlob()
    try requireGatedKey(blob)
    let ctx = LAContext()
    ctx.touchIDAuthenticationAllowableReuseDuration = 0
    ctx.localizedReason = "social-post: \(script)"
    ctx.interactionNotAllowed = noUI
    let priv: SecureEnclave.P256.KeyAgreement.PrivateKey
    do {
      priv = try SecureEnclave.P256.KeyAgreement.PrivateKey(dataRepresentation: blob, authenticationContext: ctx)
    } catch { throw VaultError.classify(error, doing: "load the vault key") }
    return try zip(names, boxes).map { name, box in
      let value = try Box.open(box, with: priv, name: name)
      guard Box.isStorable(value) else { throw VaultError.noOpen("the box for \(name) holds a value that is not one line") }
      return value
    }
  }

  func delete(name: String) throws {
    guard FileManager.default.fileExists(atPath: blobURL.path) else {
      throw VaultError.notFound("vault key not found: \(blobURL.path); run init")
    }
    guard hasBox(name) else { throw VaultError.notFound("no box for \(name)") }
    do { try FileManager.default.removeItem(at: boxURL(name)) } catch {
      throw VaultError.failed("could not delete the box for \(name)")
    }
  }

  /// Proves the key on disk is the gated one this helper makes. A genuine vault key (biometry required) always refuses
  /// one key agreement when interaction is not allowed, with an auth error and no dialog (expected LAError -1004). A key
  /// that agrees without a tap was planted by someone else: sealing to it or reading with it would defeat the vault.
  private func requireGatedKey(_ blob: Data) throws {
    let ctx = LAContext()
    ctx.interactionNotAllowed = true
    let priv: SecureEnclave.P256.KeyAgreement.PrivateKey
    do {
      priv = try SecureEnclave.P256.KeyAgreement.PrivateKey(dataRepresentation: blob, authenticationContext: ctx)
    } catch { throw VaultError.classify(error, doing: "read the vault key") }
    do {
      _ = try priv.sharedSecretFromKeyAgreement(with: P256.KeyAgreement.PrivateKey().publicKey)
    } catch {
      guard VaultError.authReason(error) != nil else { throw VaultError.failed("could not check the vault key") }
      return
    }
    throw VaultError.untrusted(
      "untrusted vault key: enclave-key.blob opens without Touch ID; do not store or read secrets; see Troubleshooting in SKILL.md")
  }

  private func readBlob() throws -> Data {
    guard let blob = try? Data(contentsOf: blobURL) else {
      throw VaultError.notFound("vault key not found: \(blobURL.path); run init")
    }
    return blob
  }

  /// The dir is made 0700 and set to 0700 again, so a dir that already exists with looser bits is tightened.
  private func ensureDir() throws {
    let fm = FileManager.default
    do {
      try fm.createDirectory(at: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
      try fm.setAttributes([.posixPermissions: 0o700], ofItemAtPath: dir.path)
    } catch { throw VaultError.failed("could not prepare the vault dir \(dir.path)") }
  }

  /// Written to a temp name (0600, set explicitly with fchmod), synced, then renamed into place. `replacing: false`
  /// links instead, so an existing file is never overwritten (exists).
  private func writeFile(_ data: Data, to url: URL, replacing: Bool) throws {
    let tmp = dir.appendingPathComponent(".tmp-\(UUID().uuidString)").path
    let fd = open(tmp, O_WRONLY | O_CREAT | O_EXCL, 0o600)
    guard fd >= 0 else { throw VaultError.failed("could not create a file in \(dir.path)") }
    var ok = fchmod(fd, 0o600) == 0
    if ok { ok = data.withUnsafeBytes { writeAll(fd, $0) } }
    if ok { ok = fsync(fd) == 0 }
    ok = close(fd) == 0 && ok
    defer { unlink(tmp) }
    guard ok else { throw VaultError.failed("could not write \(url.lastPathComponent)") }
    if replacing {
      guard rename(tmp, url.path) == 0 else { throw VaultError.failed("could not write \(url.lastPathComponent)") }
    } else if link(tmp, url.path) != 0 {
      if errno == EEXIST { throw VaultError.exists("\(url.lastPathComponent) already exists") }
      throw VaultError.failed("could not write \(url.lastPathComponent)")
    }
  }

  private func writeAll(_ fd: Int32, _ bytes: UnsafeRawBufferPointer) -> Bool {
    var offset = 0
    while offset < bytes.count {
      let n = write(fd, bytes.baseAddress! + offset, bytes.count - offset)
      if n < 0 { if errno == EINTR { continue }; return false }
      offset += n
    }
    return true
  }
}

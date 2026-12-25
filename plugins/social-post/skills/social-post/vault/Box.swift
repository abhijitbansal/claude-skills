// A box is one sealed secret. Layout: "SPV1" (4 bytes) | ephemeral public key, X9.63 (65) | AES-GCM combined
// (12 nonce + ciphertext + 16 tag). Sealing needs only the vault public key; opening needs the enclave key.
// The secret name is bound through the HKDF info string, so a box cannot be renamed into another secret.
import CryptoKit
import Foundation

enum Box {
  static let magic = Data("SPV1".utf8)
  static let ephemeralLength = 65
  static let nonceLength = 12
  static let tagLength = 16
  static var headerLength: Int { magic.count + ephemeralLength }
  static var minimumLength: Int { headerLength + nonceLength + tagLength }

  /// A storable value is non-empty and has no byte under 0x20 or 0x7F, so `get` can print one value per line.
  static func isStorable(_ value: Data) -> Bool {
    !value.isEmpty && !value.contains(where: { $0 < 0x20 || $0 == 0x7f })
  }

  static func key(
    _ shared: SharedSecret, eph: P256.KeyAgreement.PublicKey, vault: P256.KeyAgreement.PublicKey, name: String
  ) -> SymmetricKey {
    shared.hkdfDerivedSymmetricKey(
      using: SHA256.self,
      salt: eph.x963Representation + vault.x963Representation,
      sharedInfo: Data("social-post-vault/v1/\(name)".utf8), outputByteCount: 32)
  }

  /// A fresh ephemeral key per box, ECDH with the vault public key, AES-GCM.
  static func seal(_ value: Data, vault: P256.KeyAgreement.PublicKey, name: String) throws -> Data {
    do {
      let eph = P256.KeyAgreement.PrivateKey()
      let shared = try eph.sharedSecretFromKeyAgreement(with: vault)
      let symmetric = key(shared, eph: eph.publicKey, vault: vault, name: name)
      let sealed = try AES.GCM.seal(value, using: symmetric)
      guard let combined = sealed.combined else { throw VaultError.failed("could not seal the value") }
      return magic + eph.publicKey.x963Representation + combined
    } catch let error as VaultError {
      throw error
    } catch {
      throw VaultError.failed("could not seal the value")
    }
  }

  /// A box that is too short, has no magic, or fails the GCM check is `noOpen`. A failure of the enclave step is
  /// classified by `VaultError.classify` (an `LAError` anywhere in the chain is an auth refusal).
  static func open(_ box: Data, with priv: SecureEnclave.P256.KeyAgreement.PrivateKey, name: String) throws -> Data {
    let bytes = Data(box)
    guard bytes.count >= minimumLength, bytes.prefix(magic.count) == magic else {
      throw VaultError.noOpen("the box for \(name) is not a vault box")
    }
    let ephBytes = bytes.subdata(in: magic.count..<headerLength)
    let eph: P256.KeyAgreement.PublicKey
    do { eph = try P256.KeyAgreement.PublicKey(x963Representation: ephBytes) } catch {
      throw VaultError.noOpen("the box for \(name) has no valid ephemeral key")
    }
    let shared: SharedSecret
    do { shared = try priv.sharedSecretFromKeyAgreement(with: eph) } catch {
      throw VaultError.classify(error, doing: "open the box for \(name)")
    }
    let symmetric = key(shared, eph: eph, vault: priv.publicKey, name: name)
    do {
      let sealed = try AES.GCM.SealedBox(combined: bytes.subdata(in: headerLength..<bytes.count))
      return try AES.GCM.open(sealed, using: symmetric)
    } catch {
      throw VaultError.noOpen("the box for \(name) does not open")
    }
  }
}

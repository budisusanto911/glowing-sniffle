import Foundation
import Security

protocol KeyStore: Sendable {
    func read() throws -> String?
    func save(_ key: String) throws
    func remove() throws
}

/// Stores only the opaque App Attest key identifier, scoped to this app and device.
struct KeychainStore: KeyStore {
    let service: String
    let account: String

    private var query: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecAttrSynchronizable as String: false
        ]
    }

    func read() throws -> String? {
        var lookup = query
        lookup[kSecReturnData as String] = true
        lookup[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(lookup as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data,
              let id = String(data: data, encoding: .utf8), !id.isEmpty else {
            throw IntegrityError.keychainFailure
        }
        return id
    }

    func save(_ key: String) throws {
        var attributes = query
        attributes[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        attributes[kSecValueData as String] = Data(key.utf8)
        guard SecItemAdd(attributes as CFDictionary, nil) == errSecSuccess else {
            throw IntegrityError.keychainFailure
        }
    }

    func remove() throws {
        let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else {
            throw IntegrityError.keychainFailure
        }
    }
}

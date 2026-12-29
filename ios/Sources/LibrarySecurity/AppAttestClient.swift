import CryptoKit
import DeviceCheck
import Foundation

protocol AttestationService: Sendable {
    var isSupported: Bool { get }
    func generate() async throws -> String
    func attest(_ key: String, hash: Data) async throws -> Data
    func sign(_ key: String, hash: Data) async throws -> Data
}

private struct AppleService: AttestationService {
    var isSupported: Bool { DCAppAttestService.shared.isSupported }

    func generate() async throws -> String {
        try await DCAppAttestService.shared.generateKey()
    }

    func attest(_ key: String, hash: Data) async throws -> Data {
        try await DCAppAttestService.shared.attestKey(key, clientDataHash: hash)
    }

    func sign(_ key: String, hash: Data) async throws -> Data {
        try await DCAppAttestService.shared.generateAssertion(key, clientDataHash: hash)
    }
}

/// Keep one client per signed-in account and installation. Use a distinct opaque account scope.
public actor AppAttestClient {
    private let service: AttestationService
    private let store: KeyStore
    private var busy = false
    private var retryKey: String?

    public init(expectedBundleID: String, accountScope: String) throws {
        guard !expectedBundleID.isEmpty, Bundle.main.bundleIdentifier == expectedBundleID else {
            throw IntegrityError.bundleMismatch
        }
        guard !accountScope.isEmpty, accountScope.utf8.count <= 128 else {
            throw IntegrityError.invalidInput
        }
        self.service = AppleService()
        self.store = KeychainStore(service: expectedBundleID + ".librarysecurity.attest", account: accountScope)
    }

    init(service: AttestationService, store: KeyStore) {
        self.service = service
        self.store = store
    }

    public var isSupported: Bool { service.isSupported }

    /// Send this opaque ID only to the authenticated backend when requesting an operation.
    public func registeredKeyID() throws -> String? {
        try store.read()
    }

    private func begin() throws {
        try Task.checkCancellation()
        guard service.isSupported else { throw IntegrityError.unsupported }
        guard !busy else { throw IntegrityError.busy }
        busy = true
    }

    /// Pass a fresh server challenge as literal UTF-8 text. Save only after server acknowledgement.
    public func register(
        challenge: String,
        isCurrent: @Sendable () async -> Bool,
        confirm: @Sendable (_ keyID: String, _ attestation: Data) async throws -> Bool
    ) async throws {
        guard validChallenge(challenge) else { throw IntegrityError.invalidInput }
        try begin()
        defer { busy = false }
        guard await isCurrent() else { throw IntegrityError.sessionChanged }
        if try store.read() != nil { return }
        let key: String
        if let pending = retryKey {
            key = pending
        } else {
            key = try await service.generate()
        }
        try Task.checkCancellation()
        guard !key.isEmpty else { throw IntegrityError.proofUnavailable }
        let hash = Data(SHA256.hash(data: Data(challenge.utf8)))
        retryKey = nil
        let object: Data
        do {
            object = try await service.attest(key, hash: hash)
        } catch let error as DCError where error.code == .serverUnavailable {
            retryKey = key
            throw error
        }
        guard await isCurrent() else { throw IntegrityError.sessionChanged }
        try Task.checkCancellation()
        guard !object.isEmpty else { throw IntegrityError.proofUnavailable }
        guard try await confirm(key, object) else { throw IntegrityError.registrationRejected }
        try store.save(key)
    }

    /// No retry or weaker fallback. Check server status if a transport error leaves the result unknown.
    public func submit(
        _ action: IntegrityAction,
        isCurrent: @Sendable () async -> Bool,
        send: @Sendable (SignedAction) async throws -> Decision
    ) async throws -> Decision {
        try begin()
        defer { busy = false }
        try await action.claim()
        guard await isCurrent() else { throw IntegrityError.sessionChanged }
        guard let key = try store.read() else { throw IntegrityError.missingKey }
        try Task.checkCancellation()
        let assertion = try await service.sign(key, hash: action.clientDataHash)
        guard !assertion.isEmpty else { throw IntegrityError.proofUnavailable }
        guard await isCurrent() else { throw IntegrityError.sessionChanged }
        try Task.checkCancellation()
        return try await send(SignedAction(operationID: action.operationID, body: action.body,
                                           keyID: key, assertion: assertion))
    }

    /// Call only after revocation on the backend or confirmed key invalidation.
    public func forgetRegistration() throws {
        guard !busy else { throw IntegrityError.busy }
        try store.remove()
        retryKey = nil
    }
}

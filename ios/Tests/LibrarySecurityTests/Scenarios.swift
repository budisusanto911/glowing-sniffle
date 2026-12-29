import Foundation
import DeviceCheck
@testable import LibrarySecurity

private struct FixtureService: AttestationService {
    var isSupported = true
    var emptyProof = false

    func generate() async throws -> String { "test-key" }
    func attest(_ key: String, hash: Data) async throws -> Data { hash }
    func sign(_ key: String, hash: Data) async throws -> Data { emptyProof ? Data() : hash }
}

// Access is serialized by AppAttestClient in these scenarios.
private final class TestStore: KeyStore, @unchecked Sendable {
    private var value: String?
    func read() throws -> String? { value }
    func save(_ key: String) throws { value = key }
    func remove() throws { value = nil }
}

private actor UnavailableOnce: AttestationService {
    nonisolated let isSupported = true
    private var generations = 0
    private var failed = false
    func generate() async throws -> String {
        generations += 1
        return "key-\(generations)"
    }
    func attest(_ key: String, hash: Data) async throws -> Data {
        if !failed {
            failed = true
            throw DCError(.serverUnavailable)
        }
        return hash
    }
    func sign(_ key: String, hash: Data) async throws -> Data { hash }
}

private actor SessionCheck {
    private var calls = 0
    func firstOnly() -> Bool {
        calls += 1
        return calls == 1
    }
}

private enum Failure: Error { case assertion }
private func require(_ ok: Bool) throws {
    if !ok { throw Failure.assertion }
}

private func expect(_ error: IntegrityError, _ block: () async throws -> Void) async throws {
    do {
        try await block()
        throw Failure.assertion
    } catch let actual as IntegrityError {
        try require(error == actual)
    }
}

enum Scenarios {
    static let challenge = String(repeating: "a", count: 32)
    static let body = Data("item-42".utf8)
    static let prohibited: @Sendable (SignedAction) async throws -> Decision = { _ in
        throw Failure.assertion
    }

    static func action() throws -> IntegrityAction {
        try IntegrityAction(operationID: challenge, action: "cart.remove", body: body)
    }

    static func vector() async throws {
        let attempt = try action()
        let hex = attempt.clientDataHash.map { String(format: "%02x", $0) }.joined()
        try require(hex == "5ed6a9cc8e0bc694ee7b667dab8145bfed2fbabb17f2c506ba986da3020f6258")
        try await expect(.invalidInput) {
            _ = try IntegrityAction(operationID: "short", action: "cart.remove", body: body)
        }
        try await expect(.invalidInput) {
            _ = try IntegrityAction(operationID: challenge, action: "cart\nremove", body: body)
        }
    }

    static func enrollment() async throws {
        let store = TestStore()
        let client = AppAttestClient(service: FixtureService(), store: store)
        try await expect(.registrationRejected) {
            try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in false }
        }
        try require(try store.read() == nil)
        try await client.register(challenge: challenge, isCurrent: { true }) { key, proof in
            key == "test-key" && proof.count == 32
        }
        try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in throw Failure.assertion }
        try require(try store.read() == "test-key")
        try await client.forgetRegistration()
        try await expect(.missingKey) {
            _ = try await client.submit(action(), isCurrent: { true }, send: prohibited)
        }
    }

    static func singleSubmission() async throws {
        let client = AppAttestClient(service: FixtureService(), store: TestStore())
        try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in true }
        let attempt = try action()
        let decision = try await client.submit(attempt, isCurrent: { true }) { signed in
            try require(signed.operationID == challenge && signed.body == body)
            try require(signed.keyID == "test-key" && signed.assertion == attempt.clientDataHash)
            return .stepUp
        }
        try require(decision == .stepUp)
        try await expect(.alreadyAttempted) {
            _ = try await client.submit(attempt, isCurrent: { true }, send: prohibited)
        }
    }

    static func logout() async throws {
        let client = AppAttestClient(service: FixtureService(), store: TestStore())
        try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in true }
        let session = SessionCheck()
        try await expect(.sessionChanged) {
            _ = try await client.submit(action(), isCurrent: { await session.firstOnly() }, send: prohibited)
        }
    }

    static func unsupported() async throws {
        let client = AppAttestClient(service: FixtureService(isSupported: false), store: TestStore())
        try await expect(.unsupported) {
            try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in throw Failure.assertion }
        }
    }

    static func unavailable() async throws {
        let client = AppAttestClient(service: FixtureService(emptyProof: true), store: TestStore())
        try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in true }
        try await expect(.proofUnavailable) {
            _ = try await client.submit(action(), isCurrent: { true }, send: prohibited)
        }
    }

    static func retryEnrollment() async throws {
        let client = AppAttestClient(service: UnavailableOnce(), store: TestStore())
        do {
            try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in false }
            throw Failure.assertion
        } catch let error as DCError {
            try require(error.code == .serverUnavailable)
        }
        try require(try await client.registeredKeyID() == nil)
        try await client.register(challenge: String(repeating: "b", count: 32), isCurrent: { true }) { key, _ in
            key == "key-1"
        }
        try require(try await client.registeredKeyID() == "key-1")
    }

    static func registrationLogout() async throws {
        let client = AppAttestClient(service: FixtureService(), store: TestStore())
        let session = SessionCheck()
        try await expect(.sessionChanged) {
            try await client.register(challenge: challenge, isCurrent: { await session.firstOnly() }) { _, _ in
                throw Failure.assertion
            }
        }
        try require(try await client.registeredKeyID() == nil)
    }

    static func transportFailure() async throws {
        let client = AppAttestClient(service: FixtureService(), store: TestStore())
        try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in true }
        let attempt = try action()
        do {
            _ = try await client.submit(attempt, isCurrent: { true }) { _ in throw URLError(.timedOut) }
            throw Failure.assertion
        } catch let error as URLError {
            try require(error.code == .timedOut)
        }
        try await expect(.alreadyAttempted) {
            _ = try await client.submit(attempt, isCurrent: { true }, send: prohibited)
        }
    }

    static func publicInitializer() async throws {
        try await expect(.bundleMismatch) {
            _ = try AppAttestClient(expectedBundleID: "com.example.unrelated", accountScope: "opaque")
        }
    }

    static func overlappingSubmission() async throws {
        let client = AppAttestClient(service: FixtureService(), store: TestStore())
        try await client.register(challenge: challenge, isCurrent: { true }) { _, _ in true }
        let result = try await client.submit(action(), isCurrent: { true }) { _ in
            try await expect(.busy) {
                _ = try await client.submit(action(), isCurrent: { true }, send: prohibited)
            }
            return .allow
        }
        try require(result == .allow)
    }
}

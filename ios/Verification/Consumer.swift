import Foundation
import LibrarySecurity

/// Implement with a TLS client bound to one authenticated session.
/// The backend owns the session, the challenge, and the final decision.
protocol CartTransport: Sendable {
    func isCurrent() async -> Bool
    func challenge() async throws -> String
    func register(challenge: String, keyID: String, proof: Data) async throws -> Bool
    func issue(keyID: String, body: Data) async throws -> String
    func remove(_ action: SignedAction) async throws -> Decision
}

struct ProtectedCart {
    let client: AppAttestClient
    let api: CartTransport

    init(accountScope: String, api: CartTransport) throws {
        client = try AppAttestClient(expectedBundleID: "com.example.cart", accountScope: accountScope)
        self.api = api
    }

    func prepare(itemID: String) async throws -> IntegrityAction {
        guard await client.isSupported else { throw IntegrityError.unsupported }
        if try await client.registeredKeyID() == nil {
            let challenge = try await api.challenge()
            try await client.register(challenge: challenge, isCurrent: { await api.isCurrent() }) { key, proof in
                try await api.register(challenge: challenge, keyID: key, proof: proof)
            }
        }
        guard await api.isCurrent() else { throw IntegrityError.sessionChanged }
        guard let key = try await client.registeredKeyID() else { throw IntegrityError.missingKey }
        let body = Data(itemID.utf8)
        let operation = try await api.issue(keyID: key, body: body)
        return try IntegrityAction(operationID: operation, action: "cart.remove", body: body)
    }

    func submit(_ attempt: IntegrityAction) async throws -> Decision {
        try await client.submit(attempt, isCurrent: { await api.isCurrent() }) { signed in
            try await api.remove(signed)
        }
    }
}

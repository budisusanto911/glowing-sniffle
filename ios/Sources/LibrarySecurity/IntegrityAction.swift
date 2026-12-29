import CryptoKit
import Foundation

public enum IntegrityError: Error, Equatable {
    case invalidInput, bundleMismatch, unsupported, busy, alreadyAttempted
    case missingKey, registrationRejected, proofUnavailable, sessionChanged, keychainFailure
}

/// Only the backend decides whether the operation committed.
public enum Decision: String, Codable, Sendable {
    case allow = "ALLOW"
    case deny = "DENY"
    case stepUp = "STEP_UP"
    case retryLater = "RETRY_LATER"
}

func validChallenge(_ value: String) -> Bool {
    (22...128).contains(value.utf8.count) && value.utf8.allSatisfy {
        (65...90).contains($0) || (97...122).contains($0) || (48...57).contains($0) || $0 == 45 || $0 == 95
    }
}

/// A single attempt. Use the same instance for repeated UI events.
public actor IntegrityAction {
    public nonisolated let operationID: String
    public nonisolated let body: Data
    public nonisolated let clientDataHash: Data
    private var attempted = false

    public init(operationID: String, action: String, body: Data) throws {
        guard validChallenge(operationID), (1...64).contains(action.utf8.count),
              let first = action.utf8.first, (97...122).contains(first),
              action.utf8.allSatisfy({ (97...122).contains($0) || (48...57).contains($0)
                  || $0 == 95 || $0 == 46 || $0 == 45 }) else {
            throw IntegrityError.invalidInput
        }
        self.operationID = operationID
        self.body = body
        var hash = SHA256()
        hash.update(data: Data("librarysecurity-v1\n\(action)\n\(operationID)\n".utf8))
        hash.update(data: body)
        self.clientDataHash = Data(hash.finalize())
    }

    func claim() throws {
        guard !attempted else { throw IntegrityError.alreadyAttempted }
        attempted = true
    }
}

/// Pass the original body verbatim to the transport. Encode binary fields only at the wire boundary.
public struct SignedAction: Sendable {
    public let operationID: String
    public let body: Data
    public let keyID: String
    public let assertion: Data
}

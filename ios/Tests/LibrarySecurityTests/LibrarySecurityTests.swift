import XCTest

final class LibrarySecurityTests: XCTestCase {
    func testVector() async throws { try await Scenarios.vector() }
    func testEnrollment() async throws { try await Scenarios.enrollment() }
    func testSingleSubmission() async throws { try await Scenarios.singleSubmission() }
    func testLogout() async throws { try await Scenarios.logout() }
    func testUnsupported() async throws { try await Scenarios.unsupported() }
    func testUnavailable() async throws { try await Scenarios.unavailable() }
    func testRetryEnrollment() async throws { try await Scenarios.retryEnrollment() }
    func testRegistrationLogout() async throws { try await Scenarios.registrationLogout() }
    func testTransportFailure() async throws { try await Scenarios.transportFailure() }
    func testPublicInitializer() async throws { try await Scenarios.publicInitializer() }
    func testOverlappingSubmission() async throws { try await Scenarios.overlappingSubmission() }
}

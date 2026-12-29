import Foundation

// Standalone runner for Apple command line toolchains that do not include XCTest.
@main
struct RunScenarios {
    static func main() async throws {
        try await Scenarios.vector()
        try await Scenarios.enrollment()
        try await Scenarios.singleSubmission()
        try await Scenarios.logout()
        try await Scenarios.unsupported()
        try await Scenarios.unavailable()
        try await Scenarios.overlappingSubmission()
        try await Scenarios.retryEnrollment()
        try await Scenarios.registrationLogout()
        try await Scenarios.transportFailure()
        try await Scenarios.publicInitializer()
        print("11 Swift scenarios passed with a synthetic attestation service")
    }
}

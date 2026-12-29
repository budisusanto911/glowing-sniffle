# Hasil uji LibrarySecurity 0.1.0-pilot.2

Pengujian lokal dari salinan bersih [commit `a19cae3`](https://github.com/budisusanto911/glowing-sniffle/tree/a19cae31b1ffdc951056cb683353ad7336e5ad12). Waktu mulai `2026-12-29T07:27:25+0700` dan selesai `2026-12-29T07:35:44+0700`. Pengujian menggunakan macOS 12.7.6, JDK 17.0.8, Gradle 8.2 dan emulator Android 13 API 33 x86_64 terpisah.

Laporan ini merangkum XML JUnit dan kutipan keluaran Gradle, lint, aplikasi uji dan unittest. Identitas mesin, jalur lokal dan data penandatanganan tidak dicantumkan. Data uji dan bukti integritas bersifat sintetis. Laporan ini tidak mencakup pengujian perangkat fisik, kompilasi Swift, kredensial produksi atau layanan atestasi asli.

## Cara mengulang pengujian

Siapkan SDK dan satu emulator khusus pengujian sesuai [petunjuk di README](../../README.md#verifikasi). Untuk menguji revisi yang sama, jalankan perintah berikut di salinan baru dari commit yang ditautkan di atas. Sesuaikan serial emulator serta versi Python dengan lingkungan uji.

```sh
export ANDROID_SERIAL=emulator-5554
./gradlew --max-workers=2 :security:check :security:lintRelease :security:exportAar --no-build-cache
./gradlew --max-workers=2 :security:connectedDebugAndroidTest
python3.15 tools/verify_consumer.py --play --emulator "$ANDROID_SERIAL"
python3.15 -m unittest discover -s tools -v
python3.15 -m unittest discover -s integrations/backend -v
(cd ios/Backend && uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover -v)
```

Saat uji ini, build AAR, konsumen R8 dan backend iOS memakai dependensi dari cache lokal dengan opsi `--offline`. Percobaan instrumentasi offline berhenti sebelum tes karena satu dependensi Android belum tersedia. Gradle mengunduh dependensi tersebut saat dijalankan ulang, lalu menjalankan lima tes.

## AAR dan aplikasi uji R8

```text
BUILD SUCCESSFUL in 42s
77 actionable tasks: 77 executed
Lint debug    No issues found.
Lint release  No issues found.

Testing AAR SHA-256 6cf0f6147b2447a18b17a3e85d2e56ed589b8aa2f2b6322c3b142461bc1cff96
BUILD SUCCESSFUL in 2m 20s
Supplied manifest and network XML pass the release baseline.
Release consumer passed on emulator-5584
```

[Aplikasi uji](../../tools/consumer/SmokeActivity.kt) memeriksa hasil `SUBMITTED`, `ALREADY_ATTEMPTED` dan `LOCAL_DENIAL` serta memastikan hanya satu pemanggilan transport terjadi. [Pemeriksa konsumen](../../tools/verify_consumer.py) memvalidasi penanda sukses khusus eksekusi itu setelah memasang dan menjalankan APK rilis di emulator.

## Instrumentasi Android

5 kasus lulus. Daftar berasal dari XML hasil instrumentasi di `security/build/outputs/androidTest-results/connected/`.

```text
Starting 5 tests on Proof33(AVD) - 13
BUILD SUCCESSFUL in 2m 8s
```

- `AndroidRaspDeviceTest.appliesWindowAndTouchProtection`
- `AndroidRaspDeviceTest.filtersSyntheticTouchFlagsIncludingPartialOcclusion`
- `AndroidRaspDeviceTest.platformReportsTheTestApkAndDeniesAnUnknownSigner`
- `WebViewPolicyDeviceTest.cookieIsHostOnlyAndCanBeCleared`
- `WebViewPolicyDeviceTest.initialNavigationValidatesBeforeCallingWebView`

## Unit test Kotlin

XML dari `security/build/test-results/` memuat daftar kasus yang sama untuk debug dan release. Masing-masing varian lulus 32 kasus. Tidak ada kegagalan, error atau tes dilewati pada hasil XML unit dan instrumentasi.

- `AndroidRaspTest.actionFailuresAreNotSwallowedOrRetried`
- `AndroidRaspTest.eachFindingBlocksTheSensitiveOperation`
- `AndroidRaspTest.healthyBuildRunsTheActionExactlyOnce`
- `AndroidRaspTest.rejectsEmptyOrMalformedConfiguration`
- `AndroidRaspTest.requiresTheEntireSignerSetAndSnapshotsConfiguration`
- `AndroidRaspTest.runtimeChecksAreRepeatedForEachOperation`
- `AndroidRaspTest.unavailableServicesFailClosed`
- `IntegrityActionTest.blockedBeforeProviderIsCalled`
- `IntegrityActionTest.checksAgainAfterWaitingForProof`
- `IntegrityActionTest.concurrentSubmissionsHaveOneWinner`
- `IntegrityActionTest.logoutWhileWaitingCancels`
- `IntegrityActionTest.malformedOrAmbiguousHeadersAreRejected`
- `IntegrityActionTest.matchesServerVectorAndFreezesBytes`
- `IntegrityActionTest.proofFailureNeverFallsBackToUnverifiedTransport`
- `IntegrityActionTest.rotationUsesOnlyCurrentCertificate`
- `IntegrityActionTest.transportFailureIsNotRetried`
- `RaspMonitorTest.concurrentChecksAndDrainsDoNotLoseCounts`
- `RaspMonitorTest.countsDecisionsAndFindingsSeparately`
- `RaspMonitorTest.failedInspectionIsRecordedAndStillBlocks`
- `RaspMonitorTest.nearestRankUsesBoundedRollingWindow`
- `WebViewPolicyTest.aFailedWriteDoesNotReportSuccess`
- `WebViewPolicyTest.changesToInputSetDoNotExpandTrust`
- `WebViewPolicyTest.cookieAttributesAndOriginAreFixedAndCompletionIsAsynchronous`
- `WebViewPolicyTest.cookieManagerUnavailableDoesNotLeavePendingState`
- `WebViewPolicyTest.exactHostsUseHttpsAndTheStandardPort`
- `WebViewPolicyTest.invalidConfigurationFailsAtConstruction`
- `WebViewPolicyTest.invalidCookieValuesAreNeverWritten`
- `WebViewPolicyTest.invalidOrAmbiguousUrlsCannotNavigateOrWriteCookies`
- `WebViewPolicyTest.logoutOnlyExpiresTheConfiguredCookie`
- `WebViewPolicyTest.logoutWaitsForPendingWriteAndCancelsItsNavigation`
- `WebViewPolicyTest.navigationHostDoesNotInheritCookiePermission`
- `WebViewPolicyTest.sessionIsDisabledByDefaultEvenForAllowedNavigation`

## Backend Android · Python 3.15.3

```text
test_active_signals_require_step_up_without_cart_mutation (test_cart.CartTest.test_active_signals_require_step_up_without_cart_mutation) ... ok
test_android_vector (test_cart.CartTest.test_android_vector) ... ok
test_concurrent_submissions_commit_once (test_cart.CartTest.test_concurrent_submissions_commit_once) ... ok
test_decoder_timeout_or_malformed_proof (test_cart.CartTest.test_decoder_timeout_or_malformed_proof) ... ok
test_expired_operation (test_cart.CartTest.test_expired_operation) ... ok
test_expiry_while_decoder_runs (test_cart.CartTest.test_expiry_while_decoder_runs) ... ok
test_google_decoder_http_contract (test_cart.CartTest.test_google_decoder_http_contract) ... ok
test_installation_alone_is_neutral (test_cart.CartTest.test_installation_alone_is_neutral) ... ok
test_invalid_configuration_cannot_disable_enforcement (test_cart.CartTest.test_invalid_configuration_cannot_disable_enforcement) ... ok
test_invalid_proof_or_different_action (test_cart.CartTest.test_invalid_proof_or_different_action) ... ok
test_logout_during_decode (test_cart.CartTest.test_logout_during_decode) ... ok
test_logout_hides_result_but_does_not_reverse_commit (test_cart.CartTest.test_logout_hides_result_but_does_not_reverse_commit) ... ok
test_observe_only_emits_enum (test_cart.CartTest.test_observe_only_emits_enum) ... ok
test_observer_outage_does_not_affect_decision (test_cart.CartTest.test_observer_outage_does_not_affect_decision) ... ok
test_opt_in_observer_only_receives_decision (test_cart.CartTest.test_opt_in_observer_only_receives_decision) ... ok
test_owner_success_and_repeated_request (test_cart.CartTest.test_owner_success_and_repeated_request) ... ok
test_ownership_must_still_hold_at_commit (test_cart.CartTest.test_ownership_must_still_hold_at_commit) ... ok
test_policy_rollback_preserves_baseline_and_ownership (test_cart.CartTest.test_policy_rollback_preserves_baseline_and_ownership) ... ok
test_rejects_fractional_and_boolean_numeric_claims (test_cart.CartTest.test_rejects_fractional_and_boolean_numeric_claims) ... ok
test_required_signal_unavailable_or_malformed (test_cart.CartTest.test_required_signal_unavailable_or_malformed) ... ok
test_rotated_session_requires_new_operation (test_cart.CartTest.test_rotated_session_requires_new_operation) ... ok
test_session_expires_while_operation_is_still_fresh (test_cart.CartTest.test_session_expires_while_operation_is_still_fresh) ... ok
test_unavailable_device_verdict (test_cart.CartTest.test_unavailable_device_verdict) ... ok
test_wrong_owner_session_or_object (test_cart.CartTest.test_wrong_owner_session_or_object) ... ok
test_absolute_expiration (test_session_registry.SessionTest.test_absolute_expiration) ... ok
test_cannot_rebind_or_revoke_another_subject (test_session_registry.SessionTest.test_cannot_rebind_or_revoke_another_subject) ... ok
test_concurrent_logout_cannot_leave_successor_active (test_session_registry.SessionTest.test_concurrent_logout_cannot_leave_successor_active) ... ok
test_failed_rotation_keeps_original_active (test_session_registry.SessionTest.test_failed_rotation_keeps_original_active) ... ok
test_logout_covers_every_rotation_and_survives_reopen (test_session_registry.SessionTest.test_logout_covers_every_rotation_and_survives_reopen) ... ok

Ran 29 tests in 1.486s

OK
```

## Backend iOS · Python 3.12.16

Kedua backend menjalankan lima kasus yang sama dari [test_session_registry.py](../../integrations/backend/test_session_registry.py). Hasil ini menguji server dengan kunci dan sertifikat uji lokal.

```text
test_android_vector (test_app_attest.CartTests.test_android_vector) ... ok
test_concurrent_submit (test_app_attest.CartTests.test_concurrent_submit) ... ok
test_expired_registration (test_app_attest.CartTests.test_expired_registration) ... ok
test_expiry_and_revocation (test_app_attest.CartTests.test_expiry_and_revocation) ... ok
test_fresh_operation_requires_higher_counter (test_app_attest.CartTests.test_fresh_operation_requires_higher_counter) ... ok
test_item_authorization_at_commit (test_app_attest.CartTests.test_item_authorization_at_commit) ... ok
test_logout_during_assertion (test_app_attest.CartTests.test_logout_during_assertion) ... ok
test_logout_during_registration (test_app_attest.CartTests.test_logout_during_registration) ... ok
test_real_anchor_rejects_synthetic_chain (test_app_attest.CartTests.test_real_anchor_rejects_synthetic_chain) ... ok
test_registration_constraints (test_app_attest.CartTests.test_registration_constraints) ... ok
test_rollback_and_observer (test_app_attest.CartTests.test_rollback_and_observer) ... ok
test_rotation_preserves_device_but_not_pending_ticket (test_app_attest.CartTests.test_rotation_preserves_device_but_not_pending_ticket) ... ok
test_session_expiry_blocks_fresh_ticket (test_app_attest.CartTests.test_session_expiry_blocks_fresh_ticket) ... ok
test_signed_build_policy (test_app_attest.CartTests.test_signed_build_policy) ... ok
test_wrong_proof_and_session (test_app_attest.CartTests.test_wrong_proof_and_session) ... ok
test_absolute_expiration (test_session_registry.SessionTest.test_absolute_expiration) ... ok
test_cannot_rebind_or_revoke_another_subject (test_session_registry.SessionTest.test_cannot_rebind_or_revoke_another_subject) ... ok
test_concurrent_logout_cannot_leave_successor_active (test_session_registry.SessionTest.test_concurrent_logout_cannot_leave_successor_active) ... ok
test_failed_rotation_keeps_original_active (test_session_registry.SessionTest.test_failed_rotation_keeps_original_active) ... ok
test_logout_covers_every_rotation_and_survives_reopen (test_session_registry.SessionTest.test_logout_covers_every_rotation_and_survives_reopen) ... ok

Ran 20 tests in 3.205s

OK
```

## Alat pemeriksaan · Python 3.15.3

```text
test_allowlist_compares_full_names (test_check_release.ReleaseTest.test_allowlist_compares_full_names) ... ok
test_build_flags (test_check_release.ReleaseTest.test_build_flags) ... ok
test_cleartext_must_be_denied_even_for_nested_domains (test_check_release.ReleaseTest.test_cleartext_must_be_denied_even_for_nested_domains) ... ok
test_debug_activity_cannot_be_allowlisted (test_check_release.ReleaseTest.test_debug_activity_cannot_be_allowlisted) ... ok
test_exported_components_and_implicit_visibility (test_check_release.ReleaseTest.test_exported_components_and_implicit_visibility) ... ok
test_mismatched_network_resource_is_an_error (test_check_release.ReleaseTest.test_mismatched_network_resource_is_an_error) ... ok
test_reviewed_launcher_passes (test_check_release.ReleaseTest.test_reviewed_launcher_passes) ... ok
test_p95_is_per_control (test_evaluate_pilot.PilotTest.test_p95_is_per_control) ... ok
test_rejects_mixed_versions_and_extra_fields (test_evaluate_pilot.PilotTest.test_rejects_mixed_versions_and_extra_fields) ... ok
test_unavailable_is_not_a_detection (test_evaluate_pilot.PilotTest.test_unavailable_is_not_a_detection) ... ok

Ran 10 tests in 0.030s

OK
```

Lihat [perintah verifikasi](../../README.md#verifikasi) dan [prosedur pengujian](../SECURITY-VERIFICATION.md).

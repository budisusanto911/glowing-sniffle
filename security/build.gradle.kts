import org.gradle.api.artifacts.component.ModuleComponentIdentifier
import org.gradle.api.artifacts.result.UnresolvedDependencyResult

plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

version = providers.gradleProperty("librarySecurityVersion").get()

android {
    namespace = "dev.librarysecurity"
    compileSdk = 34

    defaultConfig {
        minSdk = 24
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_1_8
        targetCompatibility = JavaVersion.VERSION_1_8
    }
    kotlinOptions {
        jvmTarget = "1.8"
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.1.5")
    androidTestImplementation("androidx.test:runner:1.5.2")
}

tasks.register<Copy>("exportAar") {
    group = "build"
    description = "Build the release Android library and copy it to dist/LibrarySecurity.aar"
    dependsOn("assembleRelease")
    val verifiedChecksum = rootProject.layout.projectDirectory.file("dist/LibrarySecurity.aar.sha256")
    doFirst {
        // Only verify_sdk.py may publish the verification checksum for a new export.
        verifiedChecksum.asFile.delete()
    }
    from(layout.buildDirectory.file("outputs/aar/security-release.aar"))
    into(rootProject.layout.projectDirectory.dir("dist"))
    rename { "LibrarySecurity.aar" }
}

tasks.register("runtimeInventory") {
    group = "verification"
    description = "List resolved release runtime modules for the core AAR"
    val report = layout.buildDirectory.file("reports/runtime-modules.txt")
    outputs.file(report)
    outputs.upToDateWhen { false }
    doLast {
        val graph = configurations.getByName("releaseRuntimeClasspath").incoming.resolutionResult
        check(graph.allDependencies.none { it is UnresolvedDependencyResult })
        val modules = graph.allComponents.mapNotNull { it.id as? ModuleComponentIdentifier }
            .map { it.displayName }.distinct().sorted()
        report.get().asFile.writeText(modules.joinToString("\n", postfix = "\n"))
    }
}

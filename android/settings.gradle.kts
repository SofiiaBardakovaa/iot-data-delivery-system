pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "iot-data-mule"
include(":core")
// `-PcoreOnly` runs the protocol and synchronization tests on a machine without the Android SDK.
if (!providers.gradleProperty("coreOnly").isPresent) include(":app")

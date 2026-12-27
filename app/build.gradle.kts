import java.util.Properties

plugins {
    id("com.android.application")
}

// Release signing: -PkeystoreProperties=<file with storeFile, storePassword, keyAlias, keyPassword>.
// Without it, or with one of these missing, the release stays unsigned.
val ksFile = (findProperty("keystoreProperties") as String?)?.let { file(it) }
val ks = Properties().apply { if (ksFile?.exists() == true) ksFile.inputStream().use { load(it) } }
val canSign = listOf("storeFile", "storePassword", "keyAlias", "keyPassword").all { !ks.getProperty(it).isNullOrEmpty() }

android {
    namespace = "indopak.quran"
    compileSdk = 36
    defaultConfig {
        applicationId = "indopak.quran.offline"
        minSdk = 33
        targetSdk = 36
        versionCode = (findProperty("quranVersionCode") as String?)?.toInt() ?: 1
        versionName = (findProperty("quranVersionName") as String?) ?: "1.0"
    }
    signingConfigs {
        if (canSign) create("release") {
            storeFile = file(ks.getProperty("storeFile"))
            storePassword = ks.getProperty("storePassword")
            keyAlias = ks.getProperty("keyAlias")
            keyPassword = ks.getProperty("keyPassword")
        }
    }
    buildTypes {
        release {
            if (canSign) signingConfig = signingConfigs.getByName("release")
        }
    }
    // release builds do not run lint, so that building needs no further downloads
    lint { checkReleaseBuilds = false }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

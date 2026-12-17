import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

// Signing key: keystore.properties (not in git) has storeFile, storePassword, keyAlias and
// keyPassword. Without it (F-Droid's build server) release builds unsigned.
val keystoreProperties = Properties().apply {
    val file = rootProject.file("keystore.properties")
    if (file.exists()) file.inputStream().use { load(it) }
}

android {
    namespace = "dev.josesantosl.tokiponaiconpack"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "dev.josesantosl.tokiponaiconpack"
        minSdk = 26
        targetSdk = 37
        versionCode = 7
        versionName = "1.6"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    // Dos apps desde el mismo código: líneas blancas para fondos oscuros (la original, su
    // applicationId no se puede tocar) y líneas negras para fondos claros. El tema de la app
    // va fijo según el flavor (BuildConfig.DARK_UI), no según el del sistema.
    flavorDimensions += "tema"
    productFlavors {
        create("dark") {
            dimension = "tema"
            buildConfigField("boolean", "DARK_UI", "true")
        }
        create("light") {
            dimension = "tema"
            applicationIdSuffix = ".light"
            buildConfigField("boolean", "DARK_UI", "false")
        }
    }

    signingConfigs {
        if (keystoreProperties.isNotEmpty()) {
            create("release") {
                storeFile = file(keystoreProperties.getProperty("storeFile"))
                storePassword = keystoreProperties.getProperty("storePassword")
                keyAlias = keystoreProperties.getProperty("keyAlias")
                keyPassword = keystoreProperties.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.findByName("release")
            optimization {
                enable = true
                packageScope = setOf("androidx.**", "kotlin.**", "kotlinx.**")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    // F-Droid: sin el bloque cifrado de dependencias que AGP mete en la firma del APK
    // (solo lo puede leer Google Play y el escáner de F-Droid lo rechaza).
    dependenciesInfo {
        includeInApk = false
        includeInBundle = false
    }
    buildFeatures {
        compose = true
        // BuildConfig.DEBUG separa las herramientas de desarrollo (asignar + sync por ADB)
        // de la versión para la tienda.
        buildConfig = true
    }
}

dependencies {
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.core.ktx)
    implementation(libs.material)

    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    debugImplementation(libs.androidx.compose.ui.tooling)

    testImplementation(libs.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
}

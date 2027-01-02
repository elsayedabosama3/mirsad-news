package org.mirsad.app

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodes
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.onRoot
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * صور الشاشات بتتولد من نفس الكود ومن نفس ملفات البيانات الحقيقية في data/.
 * مش بيانات مكتوبة في الكود، عشان الصور تعكس اللي المستخدم هيشوفه.
 */
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [33], qualifiers = "ar-rEG-w411dp-h891dp-xhdpi")
class ScreenshotTest {

    @get:Rule
    val compose = createComposeRule()

    private fun dataDir(): File {
        val dir = System.getProperty("mirsad.data.dir") ?: "../../data"
        return File(dir)
    }

    private fun news(): NewsData? = runCatching {
        Parse.news(File(dataDir(), "news.json").readText())
    }.getOrNull()

    private fun gold(): GoldData? = runCatching {
        Parse.gold(File(dataDir(), "gold-readings.json").readText())
    }.getOrNull()

    private fun vm(): AppVm {
        val v = AppVm(ApplicationProvider.getApplicationContext(), autoLoad = false)
        v.setPreviewState(news(), gold())
        return v
    }

    private fun shot(name: String, mode: ThemeMode, block: @androidx.compose.runtime.Composable (AppVm) -> Unit) {
        val model = vm()
        compose.setContent {
            MirsadTheme(mode, 1f) {
                Surface(color = MaterialTheme.colorScheme.background, modifier = Modifier.fillMaxSize()) {
                    block(model)
                }
            }
        }
        compose.waitForIdle()
        // الصور بتيجي من الشبكة؛ اللقطة بتاخد قبل ما توصل = بلوك فاضي في الصورة.
        // بنستنى لحد ٨ ثواني عشان اللقطة تعكس اللي المستخدم بيشوفه فعلًا.
        val deadline = System.currentTimeMillis() + 8_000
        while (System.currentTimeMillis() < deadline) {
            Thread.sleep(200)
            compose.waitForIdle()
        }
        compose.onRoot().captureRoboImage("build/roborazzi/$name.png")
    }

    @Test fun homeLight() = shot("01-home-light", ThemeMode.LIGHT) { m -> HomeScreen(m) {} }
    @Test fun homeDark() = shot("02-home-dark", ThemeMode.DARK) { m -> HomeScreen(m) {} }
    @Test fun newsLight() = shot("03-news-light", ThemeMode.LIGHT) { m -> NewsScreen(m, null) {} }
    @Test fun articleLight() = shot("04-article-light", ThemeMode.LIGHT) { m ->
        val item = m.state.news?.items?.firstOrNull()
        if (item != null) ArticleScreen(m, item, {}, {})
    }
    @Test fun watchLight() = shot("05-watch-light", ThemeMode.LIGHT) { m -> WatchScreen(m) {} }
    @Test fun analysisLight() = shot("06-analysis-light", ThemeMode.LIGHT) { m -> AnalysisScreen(m) {} }
    @Test fun settingsDark() = shot("07-settings-dark", ThemeMode.DARK) { m -> SettingsScreen(m) {} }
    @Test fun forecastLight() = shot("08-forecast-light", ThemeMode.LIGHT) { _ -> ForecastScreen({}) }
    @Test fun privacyDark() = shot("09-privacy-dark", ThemeMode.DARK) { _ -> PrivacyScreen({}) }

    @Test fun settingsLight() = shot("11-settings-light", ThemeMode.LIGHT) { m -> SettingsScreen(m) {} }

    /** البحث بنتيجة حقيقية: بندخل كلمة من بيانات الموقع وبنصوّر الشاشة زي ما المستخدم هيشوفها. */
    @Test fun searchLight() {
        val m = vm()
        compose.setContent {
            MirsadTheme(ThemeMode.LIGHT, 1f) {
                Surface(color = MaterialTheme.colorScheme.background, modifier = Modifier.fillMaxSize()) {
                    SearchScreen(m, {}, {})
                }
            }
        }
        compose.waitForIdle()
        runCatching {
            compose.onAllNodes(hasSetTextAction()).onFirst().performTextInput("مصر")
        }
        compose.waitForIdle()
        val deadline = System.currentTimeMillis() + 6_000
        while (System.currentTimeMillis() < deadline) {
            Thread.sleep(200)
            compose.waitForIdle()
        }
        compose.onRoot().captureRoboImage("build/roborazzi/10-search-light.png")
    }
}

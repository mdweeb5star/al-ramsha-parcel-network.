package ly.alramsha.driver

import android.app.Application
import ly.alramsha.driver.data.AppContainer

class DriverApplication : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}

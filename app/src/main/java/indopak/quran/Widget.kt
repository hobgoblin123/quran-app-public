package indopak.quran

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews

class Widget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) = draw(context)

    companion object {
        const val READ = "read"

        fun draw(context: Context) {
            val text = context.getSharedPreferences("phone", Context.MODE_PRIVATE).getString("widget", null)
                ?: context.getString(R.string.widget_empty)
            val views = RemoteViews(context.packageName, R.layout.widget)
            views.setTextViewText(R.id.name, text)
            views.setContentDescription(R.id.widget, "$text. ${context.getString(R.string.continue_reading)}")
            val open = Intent(context, MainActivity::class.java).putExtra(READ, true)
            views.setOnClickPendingIntent(R.id.widget, PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_IMMUTABLE))
            AppWidgetManager.getInstance(context).updateAppWidget(ComponentName(context, Widget::class.java), views)
        }

        fun pin(context: Context): Boolean {
            val manager = AppWidgetManager.getInstance(context)
            return manager.isRequestPinAppWidgetSupported &&
                manager.requestPinAppWidget(ComponentName(context, Widget::class.java), null, null)
        }
    }
}

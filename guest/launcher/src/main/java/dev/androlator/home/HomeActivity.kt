package dev.androlator.home

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.widget.*

class HomeActivity : Activity() {
    private fun dp(n: Int) = (resources.displayMetrics.density * n).toInt()
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.statusBarColor = Color.rgb(11,23,48)
    }
    override fun onResume() {
        super.onResume()
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.rgb(11,23,48))
            setPadding(dp(20),dp(24),dp(20),dp(24))
        }
        body.addView(TextClock(this).apply { textSize = 36f; setTextColor(Color.WHITE) })
        body.addView(TextView(this).apply {
            text = "Androlator    /    Apps"
            setTextColor(Color.rgb(132,192,255))
            setPadding(0,dp(6),0,dp(24))
            textSize = 18f
        })
        val columns = (resources.configuration.screenWidthDp / 104).coerceIn(3,8)
        val grid = GridLayout(this).apply { columnCount = columns }
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        packageManager.queryIntentActivities(launcher,0)
            .filter { it.activityInfo.packageName != packageName }
            .sortedBy { it.loadLabel(packageManager).toString().lowercase() }
            .forEach { app ->
                val cell = TextView(this).apply {
                    val icon = app.loadIcon(packageManager)
                    icon.setBounds(0,0,dp(48),dp(48))
                    setCompoundDrawables(null,icon,null,null)
                    compoundDrawablePadding = dp(8)
                    text = app.loadLabel(packageManager)
                    setTextColor(Color.WHITE)
                    maxLines = 2
                    gravity = Gravity.CENTER
                    isFocusable = true
                    setOnClickListener {
                        runCatching {
                            startActivity(Intent.makeMainActivity(android.content.ComponentName(
                                app.activityInfo.packageName,app.activityInfo.name)))
                        }.onFailure { Toast.makeText(context,"App unavailable",Toast.LENGTH_SHORT).show() }
                    }
                }
                grid.addView(cell, GridLayout.LayoutParams().apply {
                    width = (resources.displayMetrics.widthPixels - dp(40)) / columns
                    height = dp(110)
                })
            }
        body.addView(ScrollView(this).apply { addView(grid) })
        setContentView(body)
    }
}
